from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TenantModel

ORDER_TYPES = [("dine_in", "Dine-in"), ("takeaway", "Takeaway"), ("delivery", "Delivery")]
SOURCES = [("pos", "POS"), ("website", "Website"), ("qr", "QR table"), ("swiggy", "Swiggy"),
           ("zomato", "Zomato"), ("other_platform", "Other platform")]
STATUSES = [("new", "New"), ("accepted", "Accepted"), ("preparing", "Preparing"), ("ready", "Ready"),
            ("served", "Served"), ("completed", "Completed"), ("cancelled", "Cancelled")]
OPEN_STATUSES = ("new", "accepted", "preparing", "ready", "served")
PAYMENT_STATUSES = [("unpaid", "Unpaid"), ("partial", "Partially paid"), ("paid", "Paid"),
                    ("refunded", "Refunded"), ("partially_refunded", "Partially refunded")]
PAYMENT_METHODS = [("cash", "Cash"), ("upi", "UPI"), ("card", "Card"), ("online", "Online"), ("platform", "Platform payout"),
                   ("other", "Other")]


class Order(TenantModel):
    number = models.PositiveIntegerField()
    order_type = models.CharField(max_length=10, choices=ORDER_TYPES, default="dine_in")
    source = models.CharField(max_length=16, choices=SOURCES, default="pos", db_index=True)
    status = models.CharField(max_length=12, choices=STATUSES, default="new", db_index=True)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUSES, default="unpaid", db_index=True)
    is_open = models.BooleanField(default=True, db_index=True,
                                  help_text="True until completed/cancelled. Max one open order per table.")
    table = models.ForeignKey("floor.RestaurantTable", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    area = models.ForeignKey("floor.DiningArea", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    customer = models.ForeignKey("crm.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    customer_name = models.CharField(max_length=100, blank=True)
    customer_phone = models.CharField(max_length=20, blank=True)
    delivery_address = models.CharField(max_length=255, blank=True)
    guests = models.PositiveIntegerField(null=True, blank=True)
    waiter = models.ForeignKey("tenants.CafeMembership", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    notes = models.CharField(max_length=255, blank=True)
    # totals (all calculated on the server)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    manual_discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    service_charge = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    round_off = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    refunded_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    coupon_code = models.CharField(max_length=30, blank=True)
    bill_requested_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True, db_index=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    public_token = models.CharField(max_length=32, blank=True, db_index=True, help_text="Lets a website customer track this order")
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)
    stock_deducted = models.BooleanField(default=False)

    class Meta:
        db_table = "orders"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["cafe", "number"], name="unique_order_number_per_cafe"),
            # Database-level guard: two staff can never open two orders on the same table.
            models.UniqueConstraint(fields=["table"], condition=Q(is_open=True) & Q(table__isnull=False),
                                    name="one_open_order_per_table"),
            models.UniqueConstraint(fields=["cafe", "idempotency_key"], condition=Q(idempotency_key__isnull=False),
                                    name="unique_order_idempotency_key"),
        ]
        indexes = [models.Index(fields=["cafe", "status"]), models.Index(fields=["cafe", "-created_at"])]

    def __str__(self):
        return f"#{self.number}"

    @property
    def balance_due(self):
        return self.grand_total - self.paid_amount + self.refunded_amount if self.payment_status != "paid" else 0


class KitchenTicket(TenantModel):
    STATUS = [("new", "New"), ("preparing", "Preparing"), ("ready", "Ready"), ("served", "Served"), ("cancelled", "Cancelled")]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="tickets")
    round = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=12, choices=STATUS, default="new", db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "kitchen_tickets"
        ordering = ["created_at"]


class OrderItem(TenantModel):
    """Price snapshot: names and prices are copied so old bills never change when the menu changes."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    ticket = models.ForeignKey(KitchenTicket, null=True, blank=True, on_delete=models.SET_NULL, related_name="items")
    product = models.ForeignKey("menu.MenuProduct", null=True, blank=True, on_delete=models.SET_NULL)
    variant = models.ForeignKey("menu.ProductVariant", null=True, blank=True, on_delete=models.SET_NULL)
    category_id_snapshot = models.IntegerField(null=True, blank=True)
    product_name = models.CharField(max_length=120)
    variant_name = models.CharField(max_length=60, blank=True)
    food_type = models.CharField(max_length=10, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Base/area/channel price + variant")
    addons_total = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Per unit")
    quantity = models.PositiveIntegerField(default=1)
    line_subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notes = models.CharField(max_length=200, blank=True)
    is_cancelled = models.BooleanField(default=False)

    class Meta:
        db_table = "order_items"
        ordering = ["id"]


class OrderItemAddon(models.Model):
    item = models.ForeignKey(OrderItem, on_delete=models.CASCADE, related_name="addons")
    addon = models.ForeignKey("menu.ProductAddon", null=True, blank=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=60)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "order_item_addons"


class OrderDiscount(TenantModel):
    SOURCES = [("offer", "Offer"), ("coupon", "Coupon"), ("manual", "Manual")]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="discounts")
    source = models.CharField(max_length=10, choices=SOURCES)
    offer = models.ForeignKey("offers.PromotionalOffer", null=True, blank=True, on_delete=models.SET_NULL)
    coupon = models.ForeignKey("offers.Coupon", null=True, blank=True, on_delete=models.SET_NULL)
    label = models.CharField(max_length=160)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    applied_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "order_discounts"


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(max_length=12, blank=True)
    to_status = models.CharField(max_length=12)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "order_status_history"
        ordering = ["created_at"]


class Payment(TenantModel):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=12, choices=PAYMENT_METHODS)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=64, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    idempotency_key = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "payments"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["cafe", "idempotency_key"], condition=Q(idempotency_key__isnull=False),
                                    name="unique_payment_idempotency_key"),
        ]


class Refund(TenantModel):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="refunds")
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=12, choices=PAYMENT_METHODS, default="cash")
    reason = models.CharField(max_length=255)
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "refunds"
