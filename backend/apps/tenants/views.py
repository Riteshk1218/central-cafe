from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import CafeContextMixin, TenantViewSet
from apps.core.utils import audit

from .models import Attendance, CafeMembership, CafeRole, CafeSettings
from .permissions_catalog import PERMISSIONS
from .serializers import (AttendanceSerializer, CafeProfileSerializer, CafeSettingsSerializer, EmployeeSerializer,
                          RoleSerializer)

# Sidebar modules: (key, label, permission needed, feature needed or None)
MODULES = [
    ("dashboard", "Dashboard", "dashboard.view", None),
    ("floor", "Cafe Floor Map", "floor.view", None),
    ("pos", "POS / Billing", "orders.create", None),
    ("orders", "Orders", "orders.view", None),
    ("kitchen", "Kitchen Display", "kitchen.view", "kitchen_display"),
    ("areas", "Dining Areas", "floor.manage_layout", None),
    ("tables", "Table Management", "floor.manage_layout", None),
    ("menu", "Menu Management", "menu.manage", None),
    ("offers", "Offers and Coupons", "offers.manage", None),
    ("customers", "Customers", "customers.view", None),
    ("employees", "Employees", "employees.manage", None),
    ("inventory", "Inventory", "inventory.manage", "inventory"),
    ("suppliers", "Suppliers", "inventory.manage", "inventory"),
    ("expenses", "Expenses", "expenses.manage", None),
    ("reports", "Reports", "reports.view", "reports"),
    ("website", "Cafe Website", "website.manage", "customer_website"),
    ("integrations", "Delivery Platforms", "integrations.manage", "delivery_integrations"),
    ("subscription", "Subscription", "subscription.manage", None),
    ("settings", "Settings", "settings.manage", None),
]


class CafeContextView(CafeContextMixin, APIView):
    """Everything the frontend needs to render the cafe panel: permissions, plan features, modules."""

    allow_when_suspended = True

    def get(self, request):
        from apps.subscriptions.features import FEATURES
        from apps.subscriptions.services import subscription_state

        m = request.membership
        cafe = request.cafe
        ent = self.get_entitlements(request)
        state = subscription_state(cafe)
        perms = m.permissions
        modules = []
        for key, label, perm, feature in MODULES:
            if perm not in perms:
                continue
            modules.append({"key": key, "label": label, "locked": bool(feature and not ent.get(feature)), "feature": feature})
        return Response({
            "cafe": CafeProfileSerializer(cafe).data,
            "membership": {"id": m.id, "role": m.role.name, "role_key": m.role.key, "is_owner": m.is_owner},
            "permissions": perms,
            "entitlements": ent,
            "feature_labels": {k: label for k, label, _t, _d in FEATURES},
            "subscription": {
                "status": state.status, "plan": state.plan.name if state.plan else None,
                "plan_code": state.plan.code if state.plan else None, "end_date": state.end_date,
                "days_left": state.days_left, "grace_until": state.grace_until,
            },
            "modules": modules,
            "settings": {"currency": cafe.settings.currency, "tax_rate": cafe.settings.tax_rate,
                         "prices_include_tax": cafe.settings.prices_include_tax,
                         "max_manual_discount_percent": cafe.settings.max_manual_discount_percent},
        })


class CafeProfileView(CafeContextMixin, APIView):
    permission_map = {"read": "dashboard.view", "write": "settings.manage"}

    def get(self, request):
        return Response(CafeProfileSerializer(request.cafe).data)

    def patch(self, request):
        s = CafeProfileSerializer(request.cafe, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        audit(request, "cafe.profile_updated", "cafe", request.cafe.pk)
        return Response(s.data)


class CafeSettingsView(CafeContextMixin, APIView):
    permission_map = {"read": "settings.manage", "write": "settings.manage"}
    branding_fields = {"logo", "banner", "primary_color", "secondary_color", "tagline", "about", "opening_hours",
                       "social_links", "map_url", "website_enabled", "accepts_takeaway", "accepts_delivery",
                       "delivery_fee", "min_delivery_order"}

    def get_required_permission(self, request):
        # Website/branding fields can also be edited by users with website.manage
        if request.method == "PATCH" and set(request.data.keys()) <= self.branding_fields and request.membership.has_perm("website.manage"):
            return "website.manage"
        if request.method == "GET" and request.membership.has_perm("website.manage"):
            return "website.manage"
        return "settings.manage"

    def get(self, request):
        return Response(CafeSettingsSerializer(request.cafe.settings, context={"request": request}).data)

    def patch(self, request):
        s = CafeSettingsSerializer(request.cafe.settings, data=request.data, partial=True, context={"request": request})
        s.is_valid(raise_exception=True)
        s.save()
        audit(request, "cafe.settings_updated", "cafe_settings", request.cafe.pk, data={"fields": list(request.data.keys())[:30]})
        return Response(s.data)


class OrderAlertTestView(CafeContextMixin, APIView):
    """Send a sample email/WhatsApp order alert to the saved recipients, so the admin can check the setup."""

    permission_map = {"read": "settings.manage", "write": "settings.manage"}

    def post(self, request):
        from apps.core.exceptions import BusinessError
        from apps.notifications.order_alerts import send_test_alert

        s = request.cafe.settings
        if not s.order_alert_email_enabled and not s.order_alert_whatsapp_enabled:
            raise BusinessError("Switch on email or WhatsApp alerts and save first.")
        try:
            results = send_test_alert(request.cafe)
        except ValueError as exc:
            raise BusinessError(str(exc)) from None
        audit(request, "cafe.order_alert_test", "cafe_settings", request.cafe.pk, data={"sent": len(results)})
        return Response({"results": results})


class OrderAlertLogView(CafeContextMixin, APIView):
    """The last 30 email/WhatsApp order alerts and whether they were delivered."""

    permission_map = {"read": "settings.manage", "write": "settings.manage"}

    def get(self, request):
        from apps.notifications.models import OrderAlertLog

        rows = OrderAlertLog.objects.filter(cafe=request.cafe).select_related("order")[:30]
        return Response([{"id": r.id, "channel": r.channel, "recipient": r.recipient, "title": r.title,
                          "status": r.status, "error": r.error, "is_test": r.is_test,
                          "order": r.order_id, "order_number": r.order.number if r.order else None,
                          "created_at": r.created_at} for r in rows])


class PermissionCatalogView(CafeContextMixin, APIView):
    permission_map = {"read": "employees.manage"}

    def get(self, request):
        return Response([{"code": k, "label": v} for k, v in PERMISSIONS.items()])


class RoleViewSet(TenantViewSet):
    queryset = CafeRole.objects.all()
    serializer_class = RoleSerializer
    permission_map = {"read": "employees.manage", "write": "employees.manage"}
    pagination_class = None
    audit_entity = "role"

    def perform_update(self, serializer):
        if serializer.instance.key == "owner":
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("The owner role always has every permission.")
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        from apps.core.exceptions import BusinessError

        if instance.is_system:
            raise BusinessError("Built-in roles cannot be deleted. You can change their permissions.")
        if instance.members.exists():
            raise BusinessError("Move employees to another role before deleting this role.")
        super().perform_destroy(instance)


class EmployeeViewSet(TenantViewSet):
    queryset = CafeMembership.objects.select_related("user", "role")
    serializer_class = EmployeeSerializer
    permission_map = {"read": "employees.manage", "write": "employees.manage", "list": "orders.view"}
    limit_feature = "max_employees"
    search_fields = ["user__full_name", "user__username", "designation", "phone"]
    filterset_fields = ["role", "is_active"]
    audit_entity = "employee"

    def get_required_permission(self, request):
        # Staff (e.g. cashier) may list colleagues to pick a waiter; only managers can see details/edit.
        return super().get_required_permission(request)

    def get_serializer_class(self):
        return EmployeeSerializer

    def list(self, request, *args, **kwargs):
        if not request.membership.has_perm("employees.manage"):
            qs = self.get_queryset().filter(is_active=True)
            return Response([{"id": m.id, "full_name": m.user.full_name or m.user.username, "role_name": m.role.name}
                             for m in qs])
        return super().list(request, *args, **kwargs)

    def limit_count(self):
        return self.get_queryset().filter(is_owner=False, is_active=True).count()

    def perform_destroy(self, instance):
        from apps.core.exceptions import BusinessError

        if instance.is_owner:
            raise BusinessError("The cafe owner cannot be removed.")
        # Deactivate instead of deleting so order history keeps the employee name.
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        audit(self.request, "employee.deactivated", "employee", instance.pk)

    def perform_update(self, serializer):
        if serializer.validated_data.get("is_active") and not serializer.instance.is_active:
            from apps.subscriptions.services import check_limit

            check_limit(self.request.cafe, "max_employees", self.limit_count(), entitlements=self.get_entitlements(self.request))
        super().perform_update(serializer)


class AttendanceViewSet(TenantViewSet):
    queryset = Attendance.objects.select_related("membership__user")
    serializer_class = AttendanceSerializer
    permission_map = {"read": "employees.manage", "write": "employees.manage", "me": "dashboard.view",
                      "check_in": None, "check_out": None}
    filterset_fields = ["membership", "date", "status"]

    def get_required_permission(self, request):
        if self.action in ("check_in", "check_out"):
            return None  # every active member can record their own attendance
        return super().get_required_permission(request)

    @action(detail=False, methods=["post"], url_path="check-in")
    def check_in(self, request):
        today = timezone.localdate()
        att, _ = Attendance.objects.get_or_create(cafe=request.cafe, membership=request.membership, date=today)
        if not att.check_in:
            att.check_in = timezone.now()
            att.save()
        return Response(AttendanceSerializer(att).data)

    @action(detail=False, methods=["post"], url_path="check-out")
    def check_out(self, request):
        today = timezone.localdate()
        att, _ = Attendance.objects.get_or_create(cafe=request.cafe, membership=request.membership, date=today)
        att.check_out = timezone.now()
        att.save()
        return Response(AttendanceSerializer(att).data)


class OwnerDashboardView(CafeContextMixin, APIView):
    permission_map = {"read": "dashboard.view"}

    def get(self, request):
        from apps.expenses.models import Expense
        from apps.floor.models import RestaurantTable
        from apps.inventory.models import Ingredient
        from apps.offers.engine import public_offer_queryset
        from apps.orders.models import Order, OrderItem
        from apps.platform_admin.models import Announcement
        from apps.subscriptions.services import subscription_state

        cafe = request.cafe
        today = timezone.localdate()
        orders_today = Order.objects.filter(cafe=cafe, created_at__date=today)
        completed_today = orders_today.filter(status="completed")
        sales = completed_today.aggregate(total=Sum("grand_total"), tax=Sum("tax_total"), disc=Sum("discount_total"))
        tables = RestaurantTable.objects.filter(cafe=cafe, is_active=True)
        total_tables = tables.count()
        busy = tables.filter(status__in=["occupied", "order_placed", "bill_requested"]).count()
        expenses_today = Expense.objects.filter(cafe=cafe, date=today).aggregate(s=Sum("amount"))["s"] or Decimal("0")
        gross = sales["total"] or Decimal("0")
        tax = sales["tax"] or Decimal("0")
        popular = (OrderItem.objects.filter(cafe=cafe, is_cancelled=False, order__status="completed",
                                            order__created_at__date__gte=today - timedelta(days=30))
                   .values("product_name").annotate(qty=Sum("quantity"), revenue=Sum("line_subtotal")).order_by("-qty")[:5])
        week = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            s = Order.objects.filter(cafe=cafe, status="completed", completed_at__date=d).aggregate(t=Sum("grand_total"))["t"]
            week.append({"date": d, "sales": s or 0})
        low_stock = list(Ingredient.objects.filter(cafe=cafe, is_active=True, stock_quantity__lte=F("low_stock_threshold"))
                         .values("id", "name", "stock_quantity", "unit")[:10])
        state = subscription_state(cafe)
        now = timezone.now()
        announcements = Announcement.objects.filter(is_active=True).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now)).filter(Q(ends_at__isnull=True) | Q(ends_at__gte=now))[:3]
        recent = Order.objects.filter(cafe=cafe).select_related("table")[:8]
        return Response({
            "today_sales": gross,
            "net_sales": gross - tax,
            "tax_collected": tax,
            "discounts": sales["disc"] or 0,
            "expenses_today": expenses_today,
            "total_orders": orders_today.count(),
            "pending_orders": Order.objects.filter(cafe=cafe, is_open=True).count(),
            "completed_orders": completed_today.count(),
            "cancelled_orders": orders_today.filter(status="cancelled").count(),
            "tables": {"total": total_tables, "occupied": busy, "available": tables.filter(status="available").count(),
                       "occupancy_percent": round(busy * 100 / total_tables) if total_tables else 0},
            "popular_items": list(popular),
            "low_stock": low_stock,
            "active_offers": len(public_offer_queryset(cafe)),
            "subscription": {"status": state.status, "plan": state.plan.name if state.plan else None,
                             "end_date": state.end_date, "days_left": state.days_left},
            "week_sales": week,
            "announcements": [{"id": a.id, "title": a.title, "body": a.body, "level": a.level} for a in announcements],
            "recent_orders": [{"id": o.id, "number": o.number, "status": o.status, "order_type": o.order_type,
                               "table": o.table.number if o.table else None, "grand_total": o.grand_total,
                               "created_at": o.created_at} for o in recent],
        })
