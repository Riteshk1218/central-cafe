import json

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import BusinessError, Conflict
from apps.core.tenancy import CafeContextMixin, TenantSerializer, TenantViewSet
from apps.core.utils import audit
from apps.orders import services as order_services
from apps.orders.serializers import ItemInputSerializer

from .adapters import ADAPTERS, AdapterNotConfigured, get_adapter
from .models import PLATFORMS, DeliveryIntegration, ExternalOrder, IntegrationLog
from .payment_gateways import razorpay

SOURCE_FOR = {"swiggy": "swiggy", "zomato": "zomato", "other": "other_platform"}


class IntegrationSerializer(TenantSerializer):
    status_label = serializers.SerializerMethodField()
    officially_supported = serializers.SerializerMethodField()
    has_credentials = serializers.SerializerMethodField()
    credentials = serializers.DictField(write_only=True, required=False)

    class Meta:
        model = DeliveryIntegration
        fields = ["id", "platform", "status", "status_label", "officially_supported", "store_id", "credentials",
                  "has_credentials", "auto_accept", "last_sync_at"]
        read_only_fields = ["platform", "status", "last_sync_at"]

    def get_status_label(self, obj):
        return get_adapter(obj).status_label()

    def get_officially_supported(self, obj):
        return ADAPTERS[obj.platform].officially_supported

    def get_has_credentials(self, obj):
        return bool(obj.credentials)


class ExternalOrderSerializer(TenantSerializer):
    order_number = serializers.IntegerField(source="order.number", read_only=True, default=None)

    class Meta:
        model = ExternalOrder
        fields = ["id", "platform", "external_id", "order", "order_number", "status", "entered_manually", "error", "created_at"]


class LogSerializer(TenantSerializer):
    class Meta:
        model = IntegrationLog
        fields = ["id", "platform", "level", "operation", "message", "retry_count", "resolved", "created_at"]


class IntegrationBase:
    permission_map = {"read": "integrations.manage", "write": "integrations.manage"}
    required_feature = "delivery_integrations"


class IntegrationViewSet(IntegrationBase, TenantViewSet):
    queryset = DeliveryIntegration.objects.all()
    serializer_class = IntegrationSerializer
    pagination_class = None
    http_method_names = ["get", "patch", "post", "head", "options"]

    def list(self, request, *args, **kwargs):
        for key, _ in PLATFORMS:
            DeliveryIntegration.objects.get_or_create(cafe=request.cafe, platform=key)
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        raise BusinessError("Integrations are created automatically.")

    def perform_update(self, serializer):
        creds = serializer.validated_data.pop("credentials", None)
        obj = serializer.save()
        if creds is not None:
            obj.credentials = {k: str(v)[:500] for k, v in creds.items()}
            obj.save(update_fields=["credentials"])
        audit(self.request, "integration.updated", "integration", obj.pk, obj.platform)

    @action(detail=True, methods=["post"])
    def sync(self, request, pk=None):
        integ = self.get_object()
        adapter = get_adapter(integ)
        try:
            orders = adapter.fetch_new_orders()
        except AdapterNotConfigured as exc:
            IntegrationLog.objects.create(cafe=request.cafe, platform=integ.platform, level="error", operation="sync",
                                          message=str(exc)[:255])
            return Response({"detail": str(exc), "status": "pending_approval"}, status=409)
        integ.last_sync_at = timezone.now()
        integ.save(update_fields=["last_sync_at"])
        return Response({"imported": len(orders)})


class ManualExternalOrderView(IntegrationBase, CafeContextMixin, APIView):
    """Enter a Swiggy/Zomato/other order by hand. The platform order id prevents duplicates."""

    permission_map = {"write": "orders.create"}

    def post(self, request):
        platform = request.data.get("platform")
        if platform not in SOURCE_FOR:
            raise BusinessError("Choose a delivery platform.")
        external_id = (request.data.get("external_id") or "").strip()
        if not external_id:
            raise BusinessError("Enter the platform's order ID.")
        items = ItemInputSerializer(data=request.data.get("items", []), many=True)
        items.is_valid(raise_exception=True)
        if ExternalOrder.objects.filter(cafe=request.cafe, platform=platform, external_id=external_id).exists():
            raise Conflict(f"Order {external_id} from {platform} was already entered.")
        try:
            with transaction.atomic():
                ext = ExternalOrder.objects.create(cafe=request.cafe, platform=platform, external_id=external_id,
                                                   entered_manually=True, payload={"entered_by": request.user.username})
                order = order_services.create_order(
                    request.cafe, user=request.user, order_type="delivery", source=SOURCE_FOR[platform],
                    items=items.validated_data, customer_name=request.data.get("customer_name", ""),
                    customer_phone=request.data.get("customer_phone", ""), notes=f"{platform.title()} #{external_id}",
                    entitlements=self.get_entitlements(request), idempotency_key=f"ext:{platform}:{external_id}")
                ext.order = order
                ext.status = "imported"
                ext.save()
        except IntegrityError:
            raise Conflict(f"Order {external_id} from {platform} was already entered.")
        IntegrationLog.objects.create(cafe=request.cafe, platform=platform, operation="manual_entry",
                                      message=f"Order {external_id} entered manually as #{order.number}")
        return Response(ExternalOrderSerializer(ext).data, status=201)


class ExternalOrderViewSet(IntegrationBase, TenantViewSet):
    queryset = ExternalOrder.objects.select_related("order")
    serializer_class = ExternalOrderSerializer
    http_method_names = ["get", "head", "options"]
    filterset_fields = ["platform", "status"]
    search_fields = ["external_id"]


class IntegrationLogViewSet(IntegrationBase, TenantViewSet):
    queryset = IntegrationLog.objects.all()
    serializer_class = LogSerializer
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["platform", "level", "resolved"]

    def create(self, request, *args, **kwargs):
        raise BusinessError("Logs are written by the system.")

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        log = self.get_object()
        log.retry_count += 1
        integ = DeliveryIntegration.objects.filter(cafe=request.cafe, platform=log.platform).first()
        try:
            if integ is None:
                raise AdapterNotConfigured("Integration not set up.")
            get_adapter(integ).fetch_new_orders()
            log.resolved = True
            msg = "Retried successfully."
        except AdapterNotConfigured as exc:
            msg = str(exc)
        log.save(update_fields=["retry_count", "resolved"])
        return Response({"detail": msg, "resolved": log.resolved, "retry_count": log.retry_count})


class RazorpayWebhookView(APIView):
    """Future Razorpay webhook. Rejects everything unless a webhook secret is configured
    and the HMAC signature of the raw body matches."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        from django.conf import settings

        if not settings.RAZORPAY_WEBHOOK_SECRET:
            return Response({"detail": "Payment gateway not configured."}, status=503)
        signature = request.headers.get("X-Razorpay-Signature", "")
        body = request.body
        if not razorpay.verify_webhook_signature(body, signature):
            return Response({"detail": "Invalid signature."}, status=400)
        event = json.loads(body or b"{}")
        # Activation still goes through approve_payment() so the same audited flow is used.
        return Response({"received": event.get("event")})
