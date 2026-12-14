"""Public customer website API. No login. Only public, non-sensitive data is returned.

Cafe is resolved from the URL slug (subdomain on the frontend maps to the same slug).
Table QR links carry a random token, never a database id or any private information.
Prices, offers and totals are always computed on the server.
"""
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import BusinessError
from apps.floor.models import RestaurantTable
from apps.menu.models import MenuCategory, MenuProduct, ProductAddon, ProductVariant
from apps.offers.engine import public_offer_queryset
from apps.orders import services as order_services
from apps.orders.models import Order
from apps.orders.pricing import calculate_bill, lines_from_resolved, resolve_items
from apps.orders.serializers import ItemInputSerializer
from apps.subscriptions.services import get_entitlements
from apps.tenants.models import Cafe


def get_public_cafe(slug):
    cafe = Cafe.objects.select_related("settings").filter(slug=slug.lower(), status="active").first()
    if cafe is None:
        raise NotFound("Cafe not found.")
    ent = get_entitlements(cafe)
    if not ent.get("customer_website") or not cafe.settings.website_enabled:
        raise NotFound("This cafe's website is not available right now.")
    return cafe, ent


def media_url(request, f):
    return request.build_absolute_uri(f.url) if f else None


def get_table(cafe, ent, token):
    if not token:
        return None
    table = RestaurantTable.objects.select_related("area").filter(cafe=cafe, qr_token=token, is_active=True).first()
    if table is None:
        raise NotFound("This table QR code is not valid. Please ask the staff.")
    if not ent.get("qr_ordering") or not table.area.qr_ordering_enabled or not table.area.is_active:
        raise PermissionDenied("QR ordering is not available for this table. Please order with the staff.")
    return table


class PublicBase(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []


class PublicCafeView(PublicBase):
    def get(self, request, slug):
        cafe, ent = get_public_cafe(slug)
        s = cafe.settings
        return Response({
            "name": cafe.name, "slug": cafe.slug, "phone": cafe.phone, "email": cafe.email,
            "address": ", ".join(p for p in [cafe.address, cafe.city, cafe.state, cafe.pincode] if p),
            "logo": media_url(request, s.logo), "banner": media_url(request, s.banner),
            "primary_color": s.primary_color, "secondary_color": s.secondary_color, "tagline": s.tagline,
            "about": s.about, "opening_hours": s.opening_hours, "social_links": s.social_links, "map_url": s.map_url,
            "accepts_takeaway": s.accepts_takeaway, "accepts_delivery": s.accepts_delivery,
            "delivery_fee": s.delivery_fee, "min_delivery_order": s.min_delivery_order,
            "qr_ordering": bool(ent.get("qr_ordering")), "coupons": bool(ent.get("coupons")),
            "currency": s.currency, "prices_include_tax": s.prices_include_tax, "tax_rate": s.tax_rate,
            "online_payment": False,
        })


class PublicMenuView(PublicBase):
    def get(self, request, slug):
        from apps.orders.pricing import resolve_unit_price

        cafe, ent = get_public_cafe(slug)
        table = get_table(cafe, ent, request.query_params.get("table"))
        order_type = "dine_in" if table else request.query_params.get("order_type", "takeaway")
        if order_type not in ("takeaway", "delivery", "dine_in"):
            order_type = "takeaway"
        source = "qr" if table else "website"
        area_id = table.area_id if table else None
        products = (MenuProduct.objects.filter(cafe=cafe, is_available=True, category__is_active=True)
                    .prefetch_related("area_prices", "channel_prices", "images",
                                      Prefetch("variants", queryset=ProductVariant.objects.filter(is_available=True)),
                                      Prefetch("addons", queryset=ProductAddon.objects.filter(is_available=True))))
        cats = {c.id: {"id": c.id, "name": c.name, "description": c.description, "products": []}
                for c in MenuCategory.objects.filter(cafe=cafe, is_active=True)}
        for p in products:
            if p.category_id not in cats:
                continue
            price = resolve_unit_price(p, order_type, source, area_id)
            cats[p.category_id]["products"].append({
                "id": p.id, "name": p.name, "description": p.description, "food_type": p.food_type, "price": price,
                "in_stock": p.in_stock, "is_featured": p.is_featured, "is_popular": p.is_popular,
                "prep_time_minutes": p.prep_time_minutes,
                "images": [media_url(request, i.image) for i in p.images.all()],
                "variants": [{"id": v.id, "name": v.name, "price": price + v.price_delta, "is_default": v.is_default}
                             for v in p.variants.all()],
                "addons": [{"id": a.id, "name": a.name, "price": a.price} for a in p.addons.all()],
            })
        return Response({"order_type": order_type,
                         "table": {"number": table.number, "area": table.area.name} if table else None,
                         "categories": [c for c in cats.values() if c["products"]]})


class PublicOffersView(PublicBase):
    def get(self, request, slug):
        cafe, ent = get_public_cafe(slug)
        out = []
        for o in public_offer_queryset(cafe):
            if o.is_advanced and not ent.get("advanced_discounts"):
                continue
            if o.requires_coupon and not ent.get("coupons"):
                continue
            out.append({"id": o.id, "title": o.title, "description": o.description, "tag": o.tag,
                        "offer_type": o.offer_type, "value": o.value, "min_bill": o.min_bill, "max_discount": o.max_discount,
                        "end_date": o.end_date, "start_time": o.start_time, "end_time": o.end_time,
                        "days_of_week": o.days_of_week,
                        "coupon_codes": [c.code for c in o.coupons.all() if c.is_active] if o.requires_coupon else [],
                        "tiers": [{"min_bill": t.min_bill, "percent": t.percent} for t in o.tiers.all()]})
        return Response(out)


class PublicTableView(PublicBase):
    def get(self, request, slug, token):
        cafe, ent = get_public_cafe(slug)
        table = get_table(cafe, ent, token)
        return Response({"number": table.number, "area": table.area.name, "capacity": table.capacity})


class CheckoutSerializer(serializers.Serializer):
    order_type = serializers.ChoiceField(choices=["dine_in", "takeaway", "delivery"])
    table_token = serializers.CharField(required=False, allow_blank=True)
    items = ItemInputSerializer(many=True)
    customer_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    customer_phone = serializers.RegexField(r"^[0-9+\- ]{7,20}$", required=False, allow_blank=True)
    delivery_address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True)
    coupon_code = serializers.CharField(max_length=30, required=False, allow_blank=True)
    client_request_id = serializers.CharField(max_length=40, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["order_type"] == "dine_in" and not attrs.get("table_token"):
            raise ValidationError({"table_token": "Scan the QR code on your table to order for dine-in."})
        if attrs["order_type"] in ("takeaway", "delivery"):
            if not attrs.get("customer_name") or not attrs.get("customer_phone"):
                raise ValidationError({"customer_phone": "Name and phone number are required."})
        if attrs["order_type"] == "delivery" and not attrs.get("delivery_address"):
            raise ValidationError({"delivery_address": "Enter your delivery address."})
        return attrs


def _checkout_context(cafe, ent, d):
    s = cafe.settings
    table = get_table(cafe, ent, d.get("table_token")) if d["order_type"] == "dine_in" else None
    if d["order_type"] == "takeaway" and not s.accepts_takeaway:
        raise BusinessError("Takeaway orders are not accepted online right now.")
    if d["order_type"] == "delivery" and not s.accepts_delivery:
        raise BusinessError("Delivery is not available right now.")
    source = "qr" if table else "website"
    fee = s.delivery_fee if d["order_type"] == "delivery" else 0
    return table, source, fee


class PublicQuoteView(PublicBase):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "anon"

    def post(self, request, slug):
        from apps.crm.models import Customer

        cafe, ent = get_public_cafe(slug)
        s = CheckoutSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        table, source, fee = _checkout_context(cafe, ent, d)
        resolved = resolve_items(cafe, d["items"], d["order_type"], source, table.area_id if table else None, public=True)
        customer = Customer.objects.filter(cafe=cafe, phone=(d.get("customer_phone") or "").strip()).first() if d.get("customer_phone") else None
        bill = calculate_bill(cafe, lines_from_resolved(resolved), order_type=d["order_type"], source=source,
                              area_id=table.area_id if table else None, customer=customer,
                              coupon_code=d.get("coupon_code", ""), entitlements=ent, delivery_fee=fee)
        data = bill.as_dict()
        for ln, it in zip(data["lines"], resolved):
            ln["product_name"] = it.product.name
            ln["variant_name"] = it.variant.name if it.variant else ""
        if d["order_type"] == "delivery" and bill.subtotal < cafe.settings.min_delivery_order:
            data["warning"] = f"Minimum order for delivery is Rs {cafe.settings.min_delivery_order}."
        return Response(data)


class PublicOrderView(PublicBase):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_order"

    def post(self, request, slug):
        from apps.notifications.order_alerts import alert_new_online_order

        cafe, ent = get_public_cafe(slug)
        s = CheckoutSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        table, source, fee = _checkout_context(cafe, ent, d)
        idem = f"web:{d['client_request_id']}" if d.get("client_request_id") else None
        if table:
            open_order = Order.objects.filter(table=table, is_open=True).first()
            if open_order:
                order_services.add_items(open_order, d["items"], None, ent)
                order = open_order
            else:
                order = order_services.create_order(cafe, order_type="dine_in", source="qr", table_id=table.id,
                                                    items=d["items"], customer_name=d.get("customer_name", ""),
                                                    customer_phone=d.get("customer_phone", ""), notes=d.get("notes", ""),
                                                    coupon_code=d.get("coupon_code", ""), idempotency_key=idem,
                                                    entitlements=ent)
        else:
            from decimal import Decimal

            resolved = resolve_items(cafe, d["items"], d["order_type"], source, None, public=True)
            subtotal = sum((r.unit_price + r.addons_total) * r.quantity for r in resolved)
            if d["order_type"] == "delivery" and subtotal < cafe.settings.min_delivery_order:
                raise BusinessError(f"Minimum order for delivery is Rs {cafe.settings.min_delivery_order}.")
            order = order_services.create_order(cafe, order_type=d["order_type"], source="website", items=d["items"],
                                                customer_name=d.get("customer_name", ""),
                                                customer_phone=d.get("customer_phone", ""),
                                                delivery_address=d.get("delivery_address", ""), notes=d.get("notes", ""),
                                                coupon_code=d.get("coupon_code", ""), idempotency_key=idem,
                                                entitlements=ent, delivery_fee=Decimal(fee))
        # Portal alert is always sent; email / WhatsApp only if the cafe admin turned them on.
        alert_new_online_order(order)
        return Response(_public_order(order), status=201)


def _public_order(order):
    return {
        "number": order.number, "token": order.public_token, "status": order.status,
        "status_label": order.get_status_display(), "order_type": order.order_type,
        "payment_status": order.payment_status, "table": order.table.number if order.table else None,
        "items": [{"name": i.product_name, "variant": i.variant_name, "quantity": i.quantity, "total": i.line_subtotal}
                  for i in order.items.filter(is_cancelled=False)],
        "subtotal": order.subtotal, "discount_total": order.discount_total, "tax_total": order.tax_total,
        "delivery_fee": order.delivery_fee, "grand_total": order.grand_total, "created_at": order.created_at,
        "pay_note": "Pay at the counter / to the delivery person (cash or UPI).",
    }


class PublicOrderStatusView(PublicBase):
    def get(self, request, slug, token):
        cafe, _ = get_public_cafe(slug)
        if len(token) < 10:
            raise NotFound()
        order = Order.objects.filter(cafe=cafe, public_token=token).select_related("table").first()
        if order is None:
            raise NotFound("Order not found.")
        return Response(_public_order(order))


class PublicTableRequestView(PublicBase):
    """Customer taps 'Call waiter' or 'Request bill' from the QR page."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "public_request"

    def post(self, request, slug, token):
        from apps.notifications.services import notify_cafe_permission
        from apps.orders.services import set_table_status

        cafe, ent = get_public_cafe(slug)
        table = get_table(cafe, ent, token)
        kind = request.data.get("kind")
        if kind == "assistance":
            table.assistance_requested_at = timezone.now()
            table.save(update_fields=["assistance_requested_at", "updated_at"])
            notify_cafe_permission(cafe, "floor.operate", "table_request", f"Table {table.number} needs assistance")
            return Response({"detail": "A staff member will be with you shortly."})
        if kind == "bill":
            order = Order.objects.filter(table=table, is_open=True).first()
            if order is None:
                raise BusinessError("There is no open order on this table.")
            order_services.request_bill(order)
            notify_cafe_permission(cafe, "billing.payment", "table_request", f"Table {table.number} requested the bill",
                                   f"Order #{order.number} - Rs {order.grand_total}")
            return Response({"detail": "Your bill has been requested."})
        raise BusinessError("Unknown request.")


class ResolveHostView(PublicBase):
    """Map a hostname (subdomain or custom domain) to a cafe slug for the frontend."""

    def get(self, request):
        from django.conf import settings

        host = (request.query_params.get("host") or "").split(":")[0].lower()
        cafe = Cafe.objects.filter(custom_domain=host, status="active").first()
        if cafe is None and "." in host:
            sub = host.split(".")[0]
            if sub not in settings.RESERVED_SLUGS:
                cafe = Cafe.objects.filter(slug=sub, status="active").first()
        return Response({"slug": cafe.slug if cafe else None})
