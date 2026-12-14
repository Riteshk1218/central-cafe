from django.db import transaction
from rest_framework import serializers

from .features import FEATURE_TYPES, FEATURES, LIMIT
from .models import (CafeSubscription, Invoice, PaymentProof, PaymentTransaction, PlanFeature, PlatformSettings,
                     SubscriptionHistory, SubscriptionPlan)


class PlanSerializer(serializers.ModelSerializer):
    features = serializers.SerializerMethodField()
    features_input = serializers.DictField(write_only=True, required=False,
                                           help_text='{"max_tables": 20, "coupons": true, ...}; null limit = unlimited')
    cafe_count = serializers.SerializerMethodField()

    class Meta:
        model = SubscriptionPlan
        fields = ["id", "code", "name", "description", "price_monthly", "price_yearly", "is_custom_pricing", "is_active",
                  "is_public", "sort_order", "trial_days", "features", "features_input", "cafe_count"]

    def get_features(self, obj):
        return obj.feature_map()

    def get_cafe_count(self, obj):
        return obj.subscriptions.count()

    def validate_features_input(self, value):
        out = {}
        for k, v in value.items():
            if k not in FEATURE_TYPES:
                raise serializers.ValidationError(f"Unknown feature {k}")
            if FEATURE_TYPES[k] == LIMIT:
                if v in (None, "", "unlimited"):
                    out[k] = None
                else:
                    try:
                        out[k] = int(v)
                    except (TypeError, ValueError):
                        raise serializers.ValidationError(f"{k} must be a number or empty for unlimited")
                    if out[k] < 0:
                        raise serializers.ValidationError(f"{k} cannot be negative")
            else:
                out[k] = bool(v)
        return out

    @transaction.atomic
    def create(self, validated):
        feats = validated.pop("features_input", {})
        plan = super().create(validated)
        self._save(plan, feats)
        return plan

    @transaction.atomic
    def update(self, instance, validated):
        feats = validated.pop("features_input", None)
        plan = super().update(instance, validated)
        if feats is not None:
            self._save(plan, feats)
        return plan

    def _save(self, plan, feats):
        for key, _l, ftype, _d in FEATURES:
            if key not in feats:
                continue
            v = feats[key]
            PlanFeature.objects.update_or_create(plan=plan, key=key, defaults=(
                {"enabled": True, "limit_value": v} if ftype == LIMIT else {"enabled": v, "limit_value": None}))


class ProofSerializer(serializers.ModelSerializer):
    """Proof files are never exposed as public media URLs; they are downloaded through an
    authenticated endpoint (cafe owner of that cafe, or a platform admin)."""

    name = serializers.SerializerMethodField()

    class Meta:
        model = PaymentProof
        fields = ["id", "name", "uploaded_at"]

    def get_name(self, obj):
        import os

        return os.path.basename(obj.file.name)


class PaymentSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    cafe_name = serializers.CharField(source="cafe.name", read_only=True)
    cafe_slug = serializers.CharField(source="cafe.slug", read_only=True)
    proofs = ProofSerializer(many=True, read_only=True)
    invoice_number = serializers.CharField(source="invoice.number", read_only=True, default=None)
    invoice_id = serializers.IntegerField(source="invoice.id", read_only=True, default=None)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True, default=None)

    class Meta:
        model = PaymentTransaction
        fields = ["id", "cafe", "cafe_name", "cafe_slug", "plan", "plan_name", "billing_cycle", "months", "amount",
                  "expected_amount", "method", "utr", "payment_date", "note", "status", "rejection_reason",
                  "reviewed_at", "reviewed_by_name", "created_at", "proofs", "invoice_number", "invoice_id"]
        read_only_fields = ["cafe", "expected_amount", "status", "rejection_reason", "reviewed_at", "created_at"]


class PaymentRequestSerializer(serializers.Serializer):
    plan = serializers.PrimaryKeyRelatedField(queryset=SubscriptionPlan.objects.filter(is_active=True))
    billing_cycle = serializers.ChoiceField(choices=["monthly", "yearly"], default="monthly")
    months = serializers.IntegerField(min_value=1, max_value=36, default=1)
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=1)
    method = serializers.ChoiceField(choices=["upi", "bank_transfer", "cash"])
    utr = serializers.CharField(max_length=64, required=False, allow_blank=True)
    payment_date = serializers.DateField()
    note = serializers.CharField(max_length=255, required=False, allow_blank=True)
    proof = serializers.FileField(required=False)

    def validate(self, attrs):
        if attrs["method"] in ("upi", "bank_transfer") and not attrs.get("utr"):
            raise serializers.ValidationError({"utr": "Enter the UPI / bank transaction (UTR) number."})
        if attrs["method"] in ("upi", "bank_transfer") and not attrs.get("proof"):
            raise serializers.ValidationError({"proof": "Upload a screenshot or receipt of the payment."})
        if attrs["plan"].is_custom_pricing:
            pass  # amount agreed with the platform team
        if attrs.get("utr"):
            attrs["utr"] = attrs["utr"].strip().upper()
        return attrs


class InvoiceSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    cafe_name = serializers.CharField(source="cafe.name", read_only=True)
    payment_method = serializers.CharField(source="payment.method", read_only=True, default=None)
    payment_utr = serializers.CharField(source="payment.utr", read_only=True, default=None)

    class Meta:
        model = Invoice
        fields = ["id", "number", "cafe", "cafe_name", "plan", "plan_name", "period_start", "period_end", "subtotal",
                  "tax_rate", "tax_amount", "total", "status", "billed_to", "seller", "created_at", "payment_method",
                  "payment_utr"]


class HistorySerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)

    class Meta:
        model = SubscriptionHistory
        fields = ["id", "plan", "plan_name", "event", "start_date", "end_date", "amount", "note", "created_at"]


class SubscriptionSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)

    class Meta:
        model = CafeSubscription
        fields = ["plan", "plan_name", "status", "start_date", "end_date", "billing_cycle", "custom_price"]


class PlatformSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlatformSettings
        exclude = ["id"]

    def validate_reminder_days(self, value):
        try:
            days = sorted({int(v) for v in value}, reverse=True)
        except (TypeError, ValueError):
            raise serializers.ValidationError("Use whole numbers, e.g. [7, 3, 1, 0, -1].")
        if any(d > 60 or d < -60 for d in days):
            raise serializers.ValidationError("Reminders must be within 60 days of expiry.")
        return days
