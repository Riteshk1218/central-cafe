from decimal import Decimal

from django.db.models import Prefetch, Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import BusinessError
from apps.core.tenancy import CafeContextMixin
from apps.core.utils import audit
from apps.tenants.models import CafeMembership

from . import services
from .models import KitchenTicket, Order, OrderItem
from .pricing import calculate_bill, lines_from_resolved, resolve_items
from .serializers import (OrderCreateSerializer, OrderDetailSerializer, OrderListSerializer, PaymentInputSerializer,
                          TicketSerializer)


def _manual_discount_allowed(request, pct):
    pct = Decimal(pct or 0)
    if pct <= 0:
        return Decimal("0")
    if not request.membership.has_perm("billing.discount"):
        raise PermissionDenied("You are not allowed to give manual discounts.")
    cap = request.cafe.settings.max_manual_discount_percent
    if pct > cap:
        raise ValidationError({"manual_discount_percent": f"Maximum manual discount is {cap}%."})
    return pct


class OrderViewSet(CafeContextMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_map = {
        "list": "orders.view", "retrieve": "orders.view", "create": "orders.create", "add_items": "orders.create",
        "cancel_item": "orders.create", "bill": "orders.create", "status": "orders.update_status",
        "request_bill": "orders.create", "pay": "billing.payment", "refund": "billing.refund",
        "transfer": "floor.operate", "merge": "floor.operate", "split": "floor.operate", "quote": "orders.create",
        "receipt": "orders.view",
    }
    filterset_fields = ["status", "payment_status", "order_type", "source", "table", "is_open"]
    search_fields = ["=number", "customer_name", "customer_phone", "table__number"]
    ordering_fields = ["created_at", "grand_total", "number"]

    def get_queryset(self):
        qs = Order.objects.filter(cafe=self.request.cafe).select_related("table", "area", "waiter__user")
        if self.action == "list":
            qs = qs.prefetch_related("items")
            date = self.request.query_params.get("date")
            if date:
                qs = qs.filter(created_at__date=date)
        else:
            qs = qs.prefetch_related(Prefetch("items", queryset=OrderItem.objects.prefetch_related("addons")),
                                     "discounts", "payments", "refunds", "status_history__changed_by")
        # Waiters without broader rights only see their tables' orders + their own
        m = self.request.membership
        if m.role.key == "waiter" and not m.is_owner:
            qs = qs.filter(Q(waiter=m) | Q(created_by=self.request.user) | Q(table__assigned_waiter=m))
        return qs

    def get_serializer_class(self):
        return OrderListSerializer if self.action == "list" else OrderDetailSerializer

    def _detail(self, order):
        order = self.get_queryset().get(pk=order.pk)
        return OrderDetailSerializer(order).data

    def create(self, request):
        s = OrderCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        pct = _manual_discount_allowed(request, d.get("manual_discount_percent"))
        waiter = None
        if d.get("waiter"):
            waiter = CafeMembership.objects.filter(cafe=request.cafe, pk=d["waiter"], is_active=True).first()
        elif request.membership.role.key == "waiter":
            waiter = request.membership
        if d["order_type"] == "dine_in" and not d.get("table") and not d.get("area"):
            raise ValidationError({"table": "Select a table (or a dining area) for dine-in."})
        order = services.create_order(
            request.cafe, user=request.user, order_type=d["order_type"], source="pos", table_id=d.get("table"),
            area_id=d.get("area"), items=d["items"], customer_name=d.get("customer_name", ""),
            customer_phone=d.get("customer_phone", ""), delivery_address=d.get("delivery_address", ""),
            notes=d.get("notes", ""), coupon_code=d.get("coupon_code", ""), manual_discount_percent=pct, waiter=waiter,
            guests=d.get("guests"), idempotency_key=request.headers.get("X-Idempotency-Key"),
            entitlements=self.get_entitlements(request))
        audit(request, "order.created", "order", order.pk, f"#{order.number}")
        return Response(self._detail(order), status=201)

    @action(detail=False, methods=["post"])
    def quote(self, request):
        """Price a cart without saving (POS live total). Same engine as real orders."""
        s = OrderCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        pct = _manual_discount_allowed(request, d.get("manual_discount_percent"))
        area_id = d.get("area")
        if d.get("table"):
            from apps.floor.models import RestaurantTable

            t = RestaurantTable.objects.filter(cafe=request.cafe, pk=d["table"]).first()
            area_id = t.area_id if t else None
        if d["order_type"] != "dine_in":
            area_id = None
        resolved = resolve_items(request.cafe, d["items"], d["order_type"], "pos", area_id)
        customer = None
        if d.get("customer_phone"):
            from apps.crm.models import Customer

            customer = Customer.objects.filter(cafe=request.cafe, phone=d["customer_phone"].strip()).first()
        bill = calculate_bill(request.cafe, lines_from_resolved(resolved), order_type=d["order_type"], source="pos",
                              area_id=area_id, customer=customer, coupon_code=d.get("coupon_code", ""),
                              manual_discount_percent=pct, entitlements=self.get_entitlements(request))
        data = bill.as_dict()
        for ln, it in zip(data["lines"], resolved):
            ln["product_name"] = it.product.name
            ln["variant_name"] = it.variant.name if it.variant else ""
        return Response(data)

    @action(detail=True, methods=["post"], url_path="add-items")
    def add_items(self, request, pk=None):
        order = self.get_object()
        from .serializers import ItemInputSerializer

        s = ItemInputSerializer(data=request.data.get("items", []), many=True)
        s.is_valid(raise_exception=True)
        services.add_items(order, s.validated_data, request.user, self.get_entitlements(request))
        return Response(self._detail(order))

    @action(detail=True, methods=["post"], url_path="cancel-item")
    def cancel_item(self, request, pk=None):
        order = self.get_object()
        if not request.membership.has_perm("orders.cancel") and order.items.filter(
                pk=request.data.get("item"), ticket__status__in=["preparing", "ready", "served"]).exists():
            raise PermissionDenied("Only staff with cancel permission can remove items that the kitchen has started.")
        services.cancel_item(order, request.data.get("item"), request.user, self.get_entitlements(request))
        audit(request, "order.item_cancelled", "order", order.pk, f"#{order.number}", data={"item": request.data.get("item")})
        return Response(self._detail(order))

    @action(detail=True, methods=["post"])
    def bill(self, request, pk=None):
        """Apply/remove coupon, manual discount, or attach customer. Totals are recalculated on the server."""
        order = self.get_object()
        pct = request.data.get("manual_discount_percent")
        if pct is not None:
            pct = _manual_discount_allowed(request, pct)
        order, message = services.update_bill_options(
            order, coupon_code=request.data.get("coupon_code"), manual_discount_percent=pct,
            customer_phone=request.data.get("customer_phone"), customer_name=request.data.get("customer_name"),
            entitlements=self.get_entitlements(request))
        if pct:
            audit(request, "order.manual_discount", "order", order.pk, f"#{order.number} {pct}%")
        data = self._detail(order)
        data["coupon_message"] = message
        return Response(data)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        order = self.get_object()
        to = request.data.get("status")
        if to == "cancelled" and not request.membership.has_perm("orders.cancel"):
            raise PermissionDenied("You do not have permission to cancel orders.")
        if to == "completed" and not request.membership.has_perm("billing.payment"):
            raise PermissionDenied("Only billing staff can complete orders.")
        services.change_status(order, to, request.user, request.data.get("note", ""))
        audit(request, f"order.{to}", "order", order.pk, f"#{order.number}")
        return Response(self._detail(order))

    @action(detail=True, methods=["post"], url_path="request-bill")
    def request_bill(self, request, pk=None):
        order = services.request_bill(self.get_object(), request.user)
        return Response(self._detail(order))

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        order = self.get_object()
        s = PaymentInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        order, payment = services.record_payment(order, s.validated_data["method"], s.validated_data["amount"],
                                                 s.validated_data.get("reference", ""), request.user,
                                                 request.headers.get("X-Idempotency-Key"))
        audit(request, "order.payment", "order", order.pk, f"#{order.number} {payment.method} {payment.amount}")
        return Response(self._detail(order))

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        order = self.get_object()
        order, refund = services.record_refund(order, request.data.get("amount") or 0, request.data.get("reason", ""),
                                               request.data.get("method", "cash"), request.user)
        audit(request, "order.refund", "order", order.pk, f"#{order.number} refund {refund.amount}")
        return Response(self._detail(order))

    @action(detail=True, methods=["post"])
    def transfer(self, request, pk=None):
        order = services.transfer_table(self.get_object(), request.data.get("table"), request.user)
        audit(request, "order.transfer", "order", order.pk, f"#{order.number}")
        return Response(self._detail(order))

    @action(detail=True, methods=["post"])
    def merge(self, request, pk=None):
        order = services.merge_tables(self.get_object(), request.data.get("source_order"), request.user,
                                      self.get_entitlements(request))
        return Response(self._detail(order))

    @action(detail=True, methods=["post"])
    def split(self, request, pk=None):
        order, new = services.split_table(self.get_object(), request.data.get("items") or [], request.data.get("table"),
                                          request.user, self.get_entitlements(request))
        return Response({"original": self._detail(order), "new": self._detail(new)})

    @action(detail=True, methods=["get"])
    def receipt(self, request, pk=None):
        from apps.tenants.serializers import CafeProfileSerializer

        order = self.get_object()
        data = self._detail(order)
        data["cafe"] = CafeProfileSerializer(request.cafe).data
        data["bill_footer"] = request.cafe.settings.bill_footer
        data["prices_include_tax"] = request.cafe.settings.prices_include_tax
        return Response(data)


class KitchenView(CafeContextMixin, APIView):
    permission_map = {"read": "kitchen.view", "write": "kitchen.view"}
    required_feature = "kitchen_display"

    def get(self, request):
        qs = (KitchenTicket.objects.filter(cafe=request.cafe, order__is_open=True)
              .exclude(status__in=["served", "cancelled"])
              .select_related("order__table")
              .prefetch_related(Prefetch("items", queryset=OrderItem.objects.prefetch_related("addons")))
              .order_by("created_at"))
        data = [t for t in TicketSerializer(qs, many=True).data if t["items"]]
        return Response(data)

    def post(self, request):
        ticket = KitchenTicket.objects.filter(cafe=request.cafe, pk=request.data.get("ticket")).first()
        if ticket is None:
            raise BusinessError("Ticket not found.")
        status = request.data.get("status")
        if status not in ("preparing", "ready", "served"):
            raise BusinessError("Invalid status.")
        services.kitchen_ticket_update(ticket, status, request.user)
        return Response({"detail": "Updated"})
