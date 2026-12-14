"""Central Super Admin APIs. Only users with is_platform_admin=True can call these."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import BusinessError
from apps.core.models import AuditLog
from apps.core.tenancy import CafeContextMixin, PlatformAdminPermission
from apps.core.utils import audit
from apps.notifications.services import notify_cafe_owners, notify_user
from apps.subscriptions import services as sub_services
from apps.subscriptions.models import (CafeSubscription, Invoice, PaymentProof, PaymentTransaction, PlatformSettings,
                                       SubscriptionHistory, SubscriptionPlan)
from apps.subscriptions.serializers import (HistorySerializer, InvoiceSerializer, PaymentSerializer, PlanSerializer,
                                            PlatformSettingsSerializer)
from apps.tenants.models import Cafe, CafeMembership

from .models import Announcement, SupportMessage, SupportTicket
from .serializers import (AdminCafeCreateSerializer, AdminCafeSerializer, AnnouncementSerializer,
                          SupportTicketSerializer)

User = get_user_model()


class AdminMixin:
    permission_classes = [PlatformAdminPermission]


def mrr_value():
    total = Decimal("0")
    today = timezone.localdate()
    for sub in CafeSubscription.objects.filter(status="active", end_date__gte=today).select_related("plan"):
        price = sub.custom_price if sub.custom_price is not None else sub.plan.price_monthly
        if sub.billing_cycle == "yearly" and sub.plan.price_yearly and sub.custom_price is None:
            price = sub.plan.price_yearly / 12
        total += price
    return total.quantize(Decimal("0.01"))


class AdminDashboardView(AdminMixin, APIView):
    def get(self, request):
        today = timezone.localdate()
        subs = CafeSubscription.objects.all()
        grace = PlatformSettings.load().grace_days
        revenue_by_month = (PaymentTransaction.objects.filter(status="approved").annotate(m=TruncMonth("reviewed_at"))
                            .values("m").annotate(total=Sum("amount")).order_by("m"))
        return Response({
            "total_cafes": Cafe.objects.count(),
            "active_cafes": Cafe.objects.filter(status="active").count(),
            "suspended_cafes": Cafe.objects.filter(status="suspended").count(),
            "trial_cafes": subs.filter(status="trial", end_date__gte=today).count(),
            "active_subscriptions": subs.filter(status="active", end_date__gte=today).count(),
            "grace_subscriptions": subs.filter(status="active", end_date__lt=today, end_date__gte=today - timedelta(days=grace)).count(),
            "expired_subscriptions": subs.filter(Q(status="expired") | Q(end_date__lt=today - timedelta(days=grace))).count(),
            "mrr": mrr_value(),
            "total_revenue": PaymentTransaction.objects.filter(status="approved").aggregate(s=Sum("amount"))["s"] or 0,
            "pending_payments": PaymentTransaction.objects.filter(status="pending").count(),
            "open_support": SupportTicket.objects.filter(status__in=["open", "in_progress"]).count(),
            "upcoming_renewals": [
                {"cafe_id": s.cafe_id, "cafe": s.cafe.name, "plan": s.plan.name, "status": s.status, "end_date": s.end_date,
                 "days_left": (s.end_date - today).days}
                for s in subs.filter(end_date__gte=today, end_date__lte=today + timedelta(days=14)).select_related("cafe", "plan").order_by("end_date")[:10]
            ],
            "recent_registrations": AdminCafeSerializer(Cafe.objects.select_related("owner", "subscription__plan").order_by("-created_at")[:8], many=True).data,
            "recent_activity": [
                {"id": a.id, "action": a.action, "message": a.message, "cafe": a.cafe.name if a.cafe else None,
                 "user": a.user.username if a.user else None, "at": a.created_at}
                for a in AuditLog.objects.select_related("cafe", "user")[:15]
            ],
            "revenue_by_month": [{"month": r["m"].date().isoformat() if r["m"] else None, "total": r["total"]} for r in revenue_by_month][-12:],
            "cafes_by_plan": list(subs.values("plan__name").annotate(count=Count("id")).order_by("plan__name")),
        })


class AdminCafeViewSet(AdminMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                       viewsets.GenericViewSet):
    queryset = Cafe.objects.select_related("owner", "subscription__plan").order_by("-created_at")
    serializer_class = AdminCafeSerializer
    search_fields = ["name", "slug", "email", "phone", "city", "owner__full_name", "owner__email"]
    filterset_fields = ["status", "subscription__status", "subscription__plan"]

    def create(self, request):
        s = AdminCafeCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if User.objects.filter(email__iexact=d["owner_email"]).exists():
            owner = User.objects.get(email__iexact=d["owner_email"])
        else:
            from django.contrib.auth.password_validation import validate_password

            validate_password(d["owner_password"])
            base = d["owner_email"].split("@")[0][:20]
            username, i = base, 1
            while User.objects.filter(username=username).exists():
                i += 1
                username = f"{base}{i}"
            owner = User.objects.create_user(username=username, email=d["owner_email"].lower(), password=d["owner_password"],
                                             full_name=d["owner_full_name"], phone=d.get("owner_phone", ""))
        from apps.tenants.services import create_cafe

        with transaction.atomic():
            cafe = create_cafe(name=d["name"], slug=d["slug"], owner=owner, city=d.get("city", ""), created_by=request.user)
            if d.get("plan") and d.get("end_date"):
                plan = SubscriptionPlan.objects.get(pk=d["plan"])
                sub_services.admin_change_plan(cafe, plan, d["end_date"], request.user, note="Set on creation")
        audit(request, "admin.cafe_created", "cafe", cafe.pk, cafe.name, cafe=cafe)
        return Response(AdminCafeSerializer(cafe).data, status=201)

    def perform_update(self, serializer):
        cafe = serializer.save()
        audit(self.request, "admin.cafe_updated", "cafe", cafe.pk, cafe.name, cafe=cafe)

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        cafe = self.get_object()
        reason = request.data.get("reason", "")
        if not reason:
            raise BusinessError("Give a reason for suspending this cafe.")
        cafe.status = "suspended"
        cafe.suspended_reason = reason[:255]
        cafe.save(update_fields=["status", "suspended_reason", "updated_at"])
        audit(request, "admin.cafe_suspended", "cafe", cafe.pk, reason, cafe=cafe)
        notify_cafe_owners(cafe, "account", "Your cafe has been suspended", reason)
        return Response(AdminCafeSerializer(cafe).data)

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        cafe = self.get_object()
        cafe.status = "active"
        cafe.suspended_reason = ""
        cafe.save(update_fields=["status", "suspended_reason", "updated_at"])
        audit(request, "admin.cafe_reactivated", "cafe", cafe.pk, cafe=cafe)
        notify_cafe_owners(cafe, "account", "Your cafe is active again", "Welcome back to Central Cafe.")
        return Response(AdminCafeSerializer(cafe).data)

    @action(detail=True, methods=["post"], url_path="change-plan")
    def change_plan(self, request, pk=None):
        from django.utils.dateparse import parse_date

        cafe = self.get_object()
        plan = SubscriptionPlan.objects.filter(pk=request.data.get("plan")).first()
        end = parse_date(request.data.get("end_date") or "")
        if not plan or not end:
            raise BusinessError("Choose a plan and an end date.")
        status = request.data.get("status", "active")
        if status not in ("active", "trial"):
            raise BusinessError("Status must be active or trial.")
        sub = sub_services.admin_change_plan(cafe, plan, end, request.user, status, request.data.get("note", ""))
        if request.data.get("custom_price") not in (None, ""):
            sub.custom_price = Decimal(str(request.data["custom_price"]))
            sub.save(update_fields=["custom_price"])
        audit(request, "admin.plan_changed", "cafe", cafe.pk, f"{plan.name} until {end}", cafe=cafe)
        return Response(AdminCafeSerializer(cafe).data)

    @action(detail=True, methods=["get"])
    def profile(self, request, pk=None):
        from apps.orders.models import Order

        cafe = self.get_object()
        return Response({
            "cafe": AdminCafeSerializer(cafe).data,
            "subscription_history": HistorySerializer(SubscriptionHistory.objects.filter(cafe=cafe).select_related("plan")[:50], many=True).data,
            "payments": PaymentSerializer(PaymentTransaction.objects.filter(cafe=cafe).select_related("plan", "cafe", "invoice").prefetch_related("proofs")[:50], many=True).data,
            "invoices": InvoiceSerializer(Invoice.objects.filter(cafe=cafe).select_related("plan", "cafe", "payment")[:50], many=True).data,
            "members": [{"id": m.id, "name": m.user.full_name or m.user.username, "email": m.user.email, "role": m.role.name,
                         "is_active": m.is_active} for m in CafeMembership.objects.filter(cafe=cafe).select_related("user", "role")],
            # Aggregate usage only - the platform does not read cafes' operational records here.
            "usage": {"orders_total": Order.objects.filter(cafe=cafe).count(),
                      "orders_30d": Order.objects.filter(cafe=cafe, created_at__gte=timezone.now() - timedelta(days=30)).count()},
        })


class AdminUserSerializer(serializers.ModelSerializer):
    cafes = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "full_name", "phone", "is_active", "is_platform_admin", "last_login",
                  "date_joined", "cafes"]
        read_only_fields = ["username", "last_login", "date_joined"]

    def get_cafes(self, obj):
        return [f"{m.cafe.name} ({m.role.name})" for m in obj.memberships.all()]


class AdminUserViewSet(AdminMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                       viewsets.GenericViewSet):
    queryset = User.objects.prefetch_related("memberships__cafe", "memberships__role").order_by("-date_joined")
    serializer_class = AdminUserSerializer
    search_fields = ["username", "email", "full_name", "phone"]
    filterset_fields = ["is_active", "is_platform_admin"]

    def perform_update(self, serializer):
        if serializer.instance == self.request.user and serializer.validated_data.get("is_active") is False:
            raise BusinessError("You cannot deactivate your own account.")
        u = serializer.save()
        audit(self.request, "admin.user_updated", "user", u.pk, u.username)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        from django.contrib.auth.password_validation import validate_password

        u = self.get_object()
        pw = request.data.get("password", "")
        validate_password(pw, u)
        u.set_password(pw)
        u.save()
        audit(request, "admin.password_reset", "user", u.pk, u.username)
        return Response({"detail": "Password updated."})


class AdminPlanViewSet(AdminMixin, viewsets.ModelViewSet):
    queryset = SubscriptionPlan.objects.prefetch_related("features")
    serializer_class = PlanSerializer
    pagination_class = None

    def perform_destroy(self, instance):
        if instance.subscriptions.exists() or PaymentTransaction.objects.filter(plan=instance).exists():
            raise BusinessError("This plan is used by cafes. Deactivate it instead of deleting.")
        instance.delete()

    def perform_update(self, serializer):
        plan = serializer.save()
        audit(self.request, "admin.plan_updated", "plan", plan.pk, plan.name)


class AdminPaymentViewSet(AdminMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = PaymentTransaction.objects.select_related("cafe", "plan", "invoice", "reviewed_by").prefetch_related("proofs")
    serializer_class = PaymentSerializer
    filterset_fields = ["status", "method", "cafe"]
    search_fields = ["utr", "cafe__name"]

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        payment, sub, invoice = sub_services.approve_payment(pk, request.user, request.data.get("note", ""))
        audit(request, "admin.payment_approved", "payment", payment.pk, f"{payment.cafe.name} {payment.amount}", cafe=payment.cafe)
        return Response(PaymentSerializer(PaymentTransaction.objects.get(pk=payment.pk)).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        payment = sub_services.reject_payment(pk, request.user, request.data.get("reason", ""))
        audit(request, "admin.payment_rejected", "payment", payment.pk, payment.rejection_reason, cafe=payment.cafe)
        return Response(PaymentSerializer(payment).data)


class AdminProofDownloadView(AdminMixin, APIView):
    def get(self, request, pk):
        from apps.subscriptions.views import proof_response

        proof = PaymentProof.objects.filter(pk=pk).first()
        if proof is None:
            raise NotFound()
        return proof_response(proof)


class AdminInvoiceViewSet(AdminMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Invoice.objects.select_related("cafe", "plan", "payment")
    serializer_class = InvoiceSerializer
    filterset_fields = ["cafe", "status"]
    search_fields = ["number", "cafe__name"]

    @action(detail=False, methods=["post"])
    def generate(self, request):
        """Manual invoice (e.g. Enterprise deals agreed offline)."""
        from django.utils.dateparse import parse_date

        cafe = Cafe.objects.filter(pk=request.data.get("cafe")).first()
        plan = SubscriptionPlan.objects.filter(pk=request.data.get("plan")).first()
        start, end = parse_date(request.data.get("period_start") or ""), parse_date(request.data.get("period_end") or "")
        if not (cafe and plan and start and end):
            raise BusinessError("Cafe, plan, period start and end are required.")
        with transaction.atomic():
            inv = sub_services.create_invoice(cafe, plan, None, start, end, Decimal(str(request.data.get("amount") or 0)))
        audit(request, "admin.invoice_generated", "invoice", inv.pk, inv.number, cafe=cafe)
        return Response(InvoiceSerializer(inv).data, status=201)


class AdminAnnouncementViewSet(AdminMixin, viewsets.ModelViewSet):
    queryset = Announcement.objects.all()
    serializer_class = AnnouncementSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class AdminSupportViewSet(AdminMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                          viewsets.GenericViewSet):
    queryset = SupportTicket.objects.select_related("cafe").prefetch_related("messages__author")
    serializer_class = SupportTicketSerializer
    filterset_fields = ["status", "priority", "cafe"]
    search_fields = ["subject", "cafe__name"]

    @action(detail=True, methods=["post"])
    def reply(self, request, pk=None):
        t = self.get_object()
        msg = (request.data.get("message") or "").strip()
        if not msg:
            raise BusinessError("Write a reply.")
        SupportMessage.objects.create(ticket=t, author=request.user, is_staff_reply=True, message=msg)
        t.status = request.data.get("status") or "in_progress"
        t.save(update_fields=["status", "updated_at"])
        notify_cafe_owners(t.cafe, "support", f"Support replied: {t.subject}", msg[:300], link="/app/support")
        return Response(SupportTicketSerializer(t).data)


class AdminNotifyView(AdminMixin, APIView):
    """Send an in-app/email notification to one cafe's owners or to all cafes."""

    def post(self, request):
        title = (request.data.get("title") or "").strip()
        body = (request.data.get("body") or "").strip()
        if not title:
            raise BusinessError("Title is required.")
        cafe_id = request.data.get("cafe")
        cafes = Cafe.objects.filter(pk=cafe_id) if cafe_id else Cafe.objects.filter(status="active")
        sent = sum(notify_cafe_owners(c, "announcement", title, body) for c in cafes)
        audit(request, "admin.notification_sent", "notification", "", title, data={"cafe": cafe_id, "sent": sent})
        return Response({"sent": sent})


class AdminSettingsView(AdminMixin, APIView):
    def get(self, request):
        return Response(PlatformSettingsSerializer(PlatformSettings.load()).data)

    def patch(self, request):
        s = PlatformSettingsSerializer(PlatformSettings.load(), data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        audit(request, "admin.settings_updated", "platform_settings", 1)
        return Response(s.data)


class AdminRunRemindersView(AdminMixin, APIView):
    def post(self, request):
        return Response(sub_services.run_renewal_reminders())


class AdminReportsView(AdminMixin, APIView):
    def get(self, request):
        from apps.orders.models import Order

        approved = PaymentTransaction.objects.filter(status="approved")
        return Response({
            "revenue_by_month": [{"month": r["m"].date().isoformat(), "total": r["total"], "count": r["c"]}
                                 for r in approved.annotate(m=TruncMonth("reviewed_at")).values("m")
                                 .annotate(total=Sum("amount"), c=Count("id")).order_by("m") if r["m"]],
            "revenue_by_plan": list(approved.values("plan__name").annotate(total=Sum("amount"), count=Count("id")).order_by("-total")),
            "revenue_by_method": list(approved.values("method").annotate(total=Sum("amount")).order_by("-total")),
            "registrations_by_month": [{"month": r["m"].date().isoformat(), "count": r["c"]}
                                       for r in Cafe.objects.annotate(m=TruncMonth("created_at")).values("m")
                                       .annotate(c=Count("id")).order_by("m") if r["m"]],
            "cafes_by_city": list(Cafe.objects.values("city").annotate(count=Count("id")).order_by("-count")[:15]),
            "platform_orders_30d": Order.objects.filter(created_at__gte=timezone.now() - timedelta(days=30)).count(),
            "mrr": mrr_value(),
        })


class AdminActivityView(AdminMixin, APIView):
    def get(self, request):
        qs = AuditLog.objects.select_related("cafe", "user")
        if request.query_params.get("cafe"):
            qs = qs.filter(cafe_id=request.query_params["cafe"])
        if request.query_params.get("action"):
            qs = qs.filter(action__icontains=request.query_params["action"])
        return Response([{"id": a.id, "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "message": a.message,
                          "cafe": a.cafe.name if a.cafe else None, "user": a.user.username if a.user else None,
                          "ip": a.ip_address, "at": a.created_at} for a in qs[:200]])


# ----------------------------------------------------------------- cafe side support + announcements

class CafeSupportViewSet(CafeContextMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                         viewsets.GenericViewSet):
    serializer_class = SupportTicketSerializer
    permission_map = {"read": "dashboard.view", "write": "dashboard.view"}
    allow_when_suspended = True

    def get_queryset(self):
        return SupportTicket.objects.filter(cafe=self.request.cafe).prefetch_related("messages__author")

    def perform_create(self, serializer):
        msg = serializer.validated_data.pop("message", "")
        if not msg:
            raise BusinessError("Describe your issue.")
        t = serializer.save(cafe=self.request.cafe, created_by=self.request.user)
        SupportMessage.objects.create(ticket=t, author=self.request.user, message=msg)
        from apps.notifications.services import notify_platform_admins

        notify_platform_admins("support", f"Support ticket: {t.subject}", f"{t.cafe.name}: {msg[:300]}", cafe=t.cafe,
                               link="/admin/support")

    @action(detail=True, methods=["post"])
    def reply(self, request, pk=None):
        t = self.get_object()
        msg = (request.data.get("message") or "").strip()
        if not msg:
            raise BusinessError("Write a message.")
        SupportMessage.objects.create(ticket=t, author=request.user, message=msg)
        if t.status == "resolved":
            t.status = "open"
        t.save(update_fields=["status", "updated_at"])
        return Response(SupportTicketSerializer(t).data)
