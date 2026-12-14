from decimal import Decimal

from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.tenancy import TenantViewSet
from apps.subscriptions.services import check_limit, require_feature

from .models import Coupon, PromotionalOffer
from .serializers import CouponSerializer, OfferSerializer


class OfferViewSet(TenantViewSet):
    queryset = PromotionalOffer.objects.prefetch_related("tiers", "coupons", "products", "categories", "dining_areas")
    serializer_class = OfferSerializer
    permission_map = {"read": "offers.manage", "write": "offers.manage"}
    filterset_fields = ["is_active", "tag", "offer_type", "requires_coupon"]
    search_fields = ["title", "coupons__code"]
    audit_entity = "offer"

    def _check_plan(self, serializer, creating):
        ent = self.get_entitlements(self.request)
        data = serializer.validated_data
        probe = PromotionalOffer(**{k: v for k, v in data.items() if k not in ("tiers", "products", "categories",
                                                                              "dining_areas", "coupon_code")})
        if serializer.instance is not None:
            for f in ("offer_type", "scope", "start_time", "days_of_week", "first_order_only", "birthday_only"):
                if f not in data:
                    setattr(probe, f, getattr(serializer.instance, f))
        if probe.is_advanced:
            require_feature(self.request.cafe, "advanced_discounts", ent)
        if data.get("coupon_code") or data.get("requires_coupon"):
            require_feature(self.request.cafe, "coupons", ent)
        becoming_active = data.get("is_active", True if creating else serializer.instance.is_active)
        if becoming_active and (creating or not serializer.instance.is_active):
            check_limit(self.request.cafe, "max_offers", self.get_queryset().filter(is_active=True).count(), entitlements=ent)

    def perform_create(self, serializer):
        self._check_plan(serializer, True)
        instance = serializer.save(cafe=self.request.cafe)
        return instance

    def perform_update(self, serializer):
        self._check_plan(serializer, False)
        super().perform_update(serializer)

    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Show what an offer would give on a sample bill amount (for the offer editor)."""
        from apps.offers.engine import EngineLine, compute_offer_amount

        s = OfferSerializer(data=request.data, context=self.get_serializer_context())
        s.is_valid(raise_exception=True)
        bill = Decimal(str(request.data.get("sample_bill") or "1000"))
        data = {k: v for k, v in s.validated_data.items() if k not in ("tiers", "products", "categories", "dining_areas", "coupon_code")}
        offer = PromotionalOffer(cafe=request.cafe, **data)
        offer.scope = "bill"

        tiers = s.validated_data.get("tiers") or []
        lines = [EngineLine(1, None, None, bill, Decimal("0"), 1)]
        if offer.offer_type == "tiered":
            pct = max([t["percent"] for t in tiers if bill >= t["min_bill"]] or [Decimal("0")])
            amount = (bill * pct / 100).quantize(Decimal("0.01"))
            if offer.max_discount is not None:
                amount = min(amount, offer.max_discount)
        else:
            amount, _ = compute_offer_amount(offer, lines, bill) if bill >= offer.min_bill else (Decimal("0"), {})
        return Response({"sample_bill": bill, "discount": amount, "payable": bill - amount})


class CouponViewSet(TenantViewSet):
    queryset = Coupon.objects.select_related("offer")
    serializer_class = CouponSerializer
    permission_map = {"read": "offers.manage", "write": "offers.manage"}
    required_feature = None
    filterset_fields = ["offer", "is_active"]
    search_fields = ["code"]
    audit_entity = "coupon"

    def perform_create(self, serializer):
        require_feature(self.request.cafe, "coupons", self.get_entitlements(self.request))
        offer = serializer.validated_data["offer"]
        if not offer.requires_coupon:
            offer.requires_coupon = True
            offer.save(update_fields=["requires_coupon", "updated_at"])
        return super().perform_create(serializer)
