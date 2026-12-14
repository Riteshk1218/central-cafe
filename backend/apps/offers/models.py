from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import TenantModel

ORDER_CHANNELS = ["dine_in", "takeaway", "delivery", "website", "qr", "external"]


class PromotionalOffer(TenantModel):
    TYPES = [
        ("percentage", "Percentage discount"),
        ("fixed", "Fixed amount discount"),
        ("tiered", "Minimum bill tiers (e.g. 500->10%, 1000->15%)"),
        ("buy_x_get_y", "Buy X get Y free (BOGO, Buy 2 Get 1)"),
    ]
    SCOPES = [("bill", "Whole bill"), ("products", "Selected products"), ("categories", "Selected categories")]
    TAGS = [("general", "General"), ("happy_hour", "Happy hour"), ("weekend", "Weekend"), ("festival", "Festival"),
            ("birthday", "Birthday"), ("first_order", "First order"), ("coupon", "Coupon")]
    BASIC_TYPES = ("percentage", "fixed")

    title = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    tag = models.CharField(max_length=20, choices=TAGS, default="general")
    offer_type = models.CharField(max_length=20, choices=TYPES, default="percentage")
    scope = models.CharField(max_length=12, choices=SCOPES, default="bill")
    value = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)],
                                help_text="Percent for percentage, rupees for fixed")
    buy_qty = models.PositiveIntegerField(default=1)
    get_qty = models.PositiveIntegerField(default=1)
    min_bill = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    products = models.ManyToManyField("menu.MenuProduct", blank=True, related_name="offers", db_table="offer_products")
    categories = models.ManyToManyField("menu.MenuCategory", blank=True, related_name="offers", db_table="offer_categories")
    dining_areas = models.ManyToManyField("floor.DiningArea", blank=True, related_name="offers", db_table="offer_dining_areas")
    channels = models.JSONField(default=list, blank=True, help_text="Empty = all channels")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    days_of_week = models.JSONField(default=list, blank=True, help_text="0=Mon..6=Sun; empty = every day")
    first_order_only = models.BooleanField(default=False)
    birthday_only = models.BooleanField(default=False)
    requires_coupon = models.BooleanField(default=False)
    usage_limit_total = models.PositiveIntegerField(null=True, blank=True)
    usage_limit_per_customer = models.PositiveIntegerField(null=True, blank=True)
    priority = models.IntegerField(default=0, help_text="Higher priority is applied first")
    stackable = models.BooleanField(default=False, help_text="Can combine with other stackable offers")
    is_active = models.BooleanField(default=True)
    show_on_website = models.BooleanField(default=True)

    class Meta:
        db_table = "promotional_offers"
        ordering = ["-priority", "-id"]

    def __str__(self):
        return self.title

    @property
    def is_advanced(self):
        return self.offer_type not in self.BASIC_TYPES or self.scope != "bill" or bool(
            self.start_time or self.days_of_week or self.first_order_only or self.birthday_only
        )


class OfferCondition(TenantModel):
    """Tier rows for 'tiered' offers: bill >= min_bill -> percent off."""

    offer = models.ForeignKey(PromotionalOffer, on_delete=models.CASCADE, related_name="tiers")
    min_bill = models.DecimalField(max_digits=10, decimal_places=2)
    percent = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        db_table = "offer_conditions"
        ordering = ["min_bill"]


class Coupon(TenantModel):
    offer = models.ForeignKey(PromotionalOffer, on_delete=models.CASCADE, related_name="coupons")
    code = models.CharField(max_length=30)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "coupons"
        constraints = [models.UniqueConstraint(fields=["cafe", "code"], name="unique_coupon_code_per_cafe")]

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class OfferRedemption(TenantModel):
    """One applied offer/coupon on one order. Used for usage limits (total and per customer)."""

    offer = models.ForeignKey(PromotionalOffer, on_delete=models.CASCADE, related_name="redemptions")
    coupon = models.ForeignKey(Coupon, null=True, blank=True, on_delete=models.SET_NULL, related_name="redemptions")
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="offer_redemptions")
    customer = models.ForeignKey("crm.Customer", null=True, blank=True, on_delete=models.SET_NULL)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "offer_redemptions"
        constraints = [models.UniqueConstraint(fields=["offer", "order"], name="one_redemption_per_offer_order")]
        indexes = [models.Index(fields=["offer", "customer"]), models.Index(fields=["coupon"], condition=Q(coupon__isnull=False), name="coupon_redemption_idx")]
