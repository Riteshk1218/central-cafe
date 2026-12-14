from django.db import transaction
from rest_framework import serializers

from apps.core.tenancy import TenantSerializer

from .models import ORDER_CHANNELS, Coupon, OfferCondition, PromotionalOffer


class TierSerializer(serializers.ModelSerializer):
    class Meta:
        model = OfferCondition
        fields = ["min_bill", "percent"]


class CouponSerializer(TenantSerializer):
    offer_title = serializers.CharField(source="offer.title", read_only=True)
    times_used = serializers.IntegerField(source="redemptions.count", read_only=True)

    class Meta:
        model = Coupon
        fields = ["id", "offer", "offer_title", "code", "usage_limit", "per_customer_limit", "is_active", "times_used"]

    def validate_code(self, value):
        value = value.strip().upper()
        if not value.replace("-", "").replace("_", "").isalnum():
            raise serializers.ValidationError("Use only letters, numbers, - and _.")
        qs = Coupon.objects.filter(cafe=self.context["cafe"], code=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("This coupon code already exists.")
        return value


class OfferSerializer(TenantSerializer):
    tiers = TierSerializer(many=True, required=False)
    coupon_codes = serializers.SerializerMethodField()
    times_used = serializers.IntegerField(source="redemptions.count", read_only=True)
    is_live = serializers.SerializerMethodField()
    is_advanced = serializers.BooleanField(read_only=True)
    # convenience: create/update a single coupon code together with the offer
    coupon_code = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = PromotionalOffer
        fields = ["id", "title", "description", "tag", "offer_type", "scope", "value", "buy_qty", "get_qty", "min_bill",
                  "max_discount", "products", "categories", "dining_areas", "channels", "start_date", "end_date",
                  "start_time", "end_time", "days_of_week", "first_order_only", "birthday_only", "requires_coupon",
                  "usage_limit_total", "usage_limit_per_customer", "priority", "stackable", "is_active",
                  "show_on_website", "tiers", "coupon_codes", "coupon_code", "times_used", "is_live", "is_advanced"]

    def get_coupon_codes(self, obj):
        return [c.code for c in obj.coupons.all()]

    def get_is_live(self, obj):
        from .engine import is_live
        from django.utils import timezone

        return is_live(obj, timezone.now())

    def validate_channels(self, value):
        bad = [c for c in value if c not in ORDER_CHANNELS]
        if bad:
            raise serializers.ValidationError(f"Unknown channels: {bad}")
        return value

    def validate_days_of_week(self, value):
        if any(int(d) not in range(7) for d in value):
            raise serializers.ValidationError("Days must be 0 (Mon) to 6 (Sun).")
        return [int(d) for d in value]

    def validate(self, attrs):
        get = lambda k: attrs.get(k, getattr(self.instance, k, None) if self.instance else None)  # noqa: E731
        otype = get("offer_type") or "percentage"
        if otype == "percentage" and (get("value") or 0) > 100:
            raise serializers.ValidationError({"value": "Percentage cannot be more than 100."})
        if otype == "tiered" and not attrs.get("tiers") and not (self.instance and self.instance.tiers.exists()):
            raise serializers.ValidationError({"tiers": "Add at least one bill tier."})
        for tier in attrs.get("tiers") or []:
            if tier["percent"] > 100:
                raise serializers.ValidationError({"tiers": "Tier percent cannot exceed 100."})
        scope = get("scope") or "bill"
        if scope == "products" and "products" in attrs and not attrs["products"]:
            raise serializers.ValidationError({"products": "Select at least one product."})
        if scope == "categories" and "categories" in attrs and not attrs["categories"]:
            raise serializers.ValidationError({"categories": "Select at least one category."})
        sd, ed = get("start_date"), get("end_date")
        if sd and ed and ed < sd:
            raise serializers.ValidationError({"end_date": "End date must be after start date."})
        if attrs.get("coupon_code"):
            attrs["requires_coupon"] = True
        return attrs

    @transaction.atomic
    def create(self, validated):
        tiers = validated.pop("tiers", None)
        code = validated.pop("coupon_code", "")
        offer = super().create(validated)
        self._save_tiers(offer, tiers)
        self._save_coupon(offer, code)
        return offer

    @transaction.atomic
    def update(self, instance, validated):
        tiers = validated.pop("tiers", None)
        code = validated.pop("coupon_code", None)
        offer = super().update(instance, validated)
        self._save_tiers(offer, tiers)
        if code:
            self._save_coupon(offer, code)
        return offer

    def _save_tiers(self, offer, tiers):
        if tiers is None:
            return
        offer.tiers.all().delete()
        for t in tiers:
            OfferCondition.objects.create(cafe=offer.cafe, offer=offer, **t)

    def _save_coupon(self, offer, code):
        code = (code or "").strip().upper()
        if not code or offer.coupons.filter(code=code).exists():
            return
        if Coupon.objects.filter(cafe=offer.cafe, code=code).exists():
            raise serializers.ValidationError({"coupon_code": "This coupon code already exists."})
        Coupon.objects.create(cafe=offer.cafe, offer=offer, code=code,
                              usage_limit=offer.usage_limit_total, per_customer_limit=offer.usage_limit_per_customer)
