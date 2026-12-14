from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel
from apps.core.validators import upload_to_tenant, validate_proof_file

from .features import FEATURE_KEYS


class SubscriptionPlan(TimeStampedModel):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=60)
    description = models.CharField(max_length=255, blank=True)
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    price_yearly = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_custom_pricing = models.BooleanField(default=False, help_text="Enterprise style plans priced per customer")
    is_active = models.BooleanField(default=True)
    is_public = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    trial_days = models.PositiveIntegerField(default=14)

    class Meta:
        db_table = "subscription_plans"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name

    def feature_map(self):
        values = {f.key: f.value for f in self.features.all()}
        return {key: values.get(key) for key in FEATURE_KEYS}


class PlanFeature(models.Model):
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.CASCADE, related_name="features")
    key = models.CharField(max_length=40, choices=[(k, k) for k in FEATURE_KEYS])
    enabled = models.BooleanField(default=False)
    limit_value = models.PositiveIntegerField(null=True, blank=True, help_text="Empty = unlimited")

    class Meta:
        db_table = "plan_features"
        unique_together = [("plan", "key")]

    @property
    def value(self):
        from .features import FEATURE_TYPES, LIMIT

        if FEATURE_TYPES.get(self.key) == LIMIT:
            return self.limit_value
        return self.enabled


class CafeSubscription(TimeStampedModel):
    STATUS = [("trial", "Trial"), ("active", "Active"), ("expired", "Expired"), ("cancelled", "Cancelled")]
    cafe = models.OneToOneField("tenants.Cafe", on_delete=models.CASCADE, related_name="subscription")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=20, choices=STATUS, default="trial", db_index=True)
    start_date = models.DateField()
    end_date = models.DateField(db_index=True)
    billing_cycle = models.CharField(max_length=10, default="monthly", choices=[("monthly", "Monthly"), ("yearly", "Yearly")])
    custom_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "cafe_subscriptions"

    def __str__(self):
        return f"{self.cafe} - {self.plan} ({self.status})"


class SubscriptionHistory(models.Model):
    EVENTS = [
        ("trial_started", "Trial started"), ("activated", "Activated"), ("renewed", "Renewed"),
        ("upgraded", "Upgraded"), ("downgraded", "Downgraded"), ("expired", "Expired"),
        ("admin_change", "Changed by admin"), ("cancelled", "Cancelled"),
    ]
    cafe = models.ForeignKey("tenants.Cafe", on_delete=models.CASCADE, related_name="subscription_history")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    event = models.CharField(max_length=20, choices=EVENTS)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment = models.ForeignKey("PaymentTransaction", null=True, blank=True, on_delete=models.SET_NULL)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "subscription_history"
        ordering = ["-created_at"]


class PaymentTransaction(TimeStampedModel):
    """A manual payment request from a cafe owner (UPI / bank transfer / cash).

    It never activates anything by itself; a super admin must verify and approve it.
    """

    METHODS = [("upi", "UPI"), ("bank_transfer", "Bank transfer"), ("cash", "Cash"), ("razorpay", "Razorpay")]
    STATUS = [("pending", "Pending verification"), ("approved", "Approved"), ("rejected", "Rejected")]

    cafe = models.ForeignKey("tenants.Cafe", on_delete=models.CASCADE, related_name="payment_transactions")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    billing_cycle = models.CharField(max_length=10, default="monthly", choices=[("monthly", "Monthly"), ("yearly", "Yearly")])
    months = models.PositiveIntegerField(default=1)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    expected_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    method = models.CharField(max_length=20, choices=METHODS)
    utr = models.CharField("Transaction / UTR number", max_length=64, blank=True)
    payment_date = models.DateField()
    note = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="pending", db_index=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.CharField(max_length=255, blank=True)
    gateway_order_id = models.CharField(max_length=64, blank=True)
    gateway_payment_id = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "payment_transactions"
        ordering = ["-created_at"]
        constraints = [
            # The same UTR cannot be submitted twice unless the earlier one was rejected.
            models.UniqueConstraint(fields=["method", "utr"], condition=~Q(utr="") & ~Q(status="rejected"),
                                    name="unique_live_payment_utr"),
        ]


class PaymentProof(models.Model):
    payment = models.ForeignKey(PaymentTransaction, on_delete=models.CASCADE, related_name="proofs")
    file = models.FileField(upload_to=upload_to_tenant("payment_proofs"), validators=[validate_proof_file])
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payment_proofs"

    @property
    def cafe_id(self):
        return self.payment.cafe_id


class Invoice(TimeStampedModel):
    number = models.CharField(max_length=40, unique=True)
    cafe = models.ForeignKey("tenants.Cafe", on_delete=models.CASCADE, related_name="invoices")
    payment = models.OneToOneField(PaymentTransaction, null=True, blank=True, on_delete=models.SET_NULL, related_name="invoice")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    period_start = models.DateField()
    period_end = models.DateField()
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, default="paid", choices=[("paid", "Paid"), ("void", "Void")])
    billed_to = models.JSONField(default=dict, blank=True)
    seller = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "invoices"
        ordering = ["-created_at"]


class PlatformSettings(models.Model):
    """Singleton with platform-wide configuration (reminders, grace period, invoice details)."""

    platform_name = models.CharField(max_length=80, default="Central Cafe")
    support_email = models.EmailField(default="support@centralcafe.local")
    reminder_days = models.JSONField(default=list, help_text="Days before (+) / after (-) expiry, e.g. [7,3,1,0,-1,-3]")
    grace_days = models.PositiveIntegerField(default=7)
    invoice_prefix = models.CharField(max_length=10, default="CC")
    subscription_tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    prices_include_tax = models.BooleanField(default=True)
    seller_details = models.JSONField(default=dict, blank=True)
    upi_id = models.CharField(max_length=80, blank=True, default="centralcafe@upi")
    bank_details = models.TextField(blank=True, default="Bank: Example Bank\nA/C: 000000000000\nIFSC: EXMP0000001")
    trial_plan_code = models.CharField(max_length=40, default="standard")
    trial_days = models.PositiveIntegerField(default=14)

    class Meta:
        db_table = "platform_settings"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={"reminder_days": [7, 3, 1, 0, -1, -3]})
        return obj
