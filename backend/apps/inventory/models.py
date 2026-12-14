from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel

UNITS = [("kg", "Kilogram"), ("g", "Gram"), ("l", "Litre"), ("ml", "Millilitre"), ("pcs", "Pieces"), ("pack", "Pack"),
         ("dozen", "Dozen")]


class Supplier(TenantModel):
    name = models.CharField(max_length=120)
    contact_person = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    gstin = models.CharField(max_length=15, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "suppliers"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Ingredient(TenantModel):
    """Ingredient master + current stock (the 'inventory' quantity lives here, the ledger in StockMovement)."""

    name = models.CharField(max_length=100)
    unit = models.CharField(max_length=8, choices=UNITS, default="kg")
    stock_quantity = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    low_stock_threshold = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    cost_per_unit = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    default_supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "ingredients"
        ordering = ["name"]
        unique_together = [("cafe", "name")]

    def __str__(self):
        return self.name

    @property
    def is_low(self):
        return self.stock_quantity <= self.low_stock_threshold


class PurchaseEntry(TenantModel):
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL, related_name="purchases")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="purchases")
    quantity = models.DecimalField(max_digits=12, decimal_places=3, validators=[MinValueValidator(0.001)])
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    total_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    purchase_date = models.DateField()
    invoice_number = models.CharField(max_length=40, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "purchase_entries"
        ordering = ["-purchase_date", "-id"]


class StockMovement(TenantModel):
    """Stock ledger. kind=wastage rows are the wastage records."""

    KINDS = [("purchase", "Purchase"), ("usage", "Used in orders"), ("wastage", "Wastage"), ("adjustment", "Adjustment")]
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="movements")
    kind = models.CharField(max_length=12, choices=KINDS, db_index=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=3, help_text="Positive adds stock, negative removes")
    balance_after = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    reason = models.CharField(max_length=255, blank=True)
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL)
    purchase = models.ForeignKey(PurchaseEntry, null=True, blank=True, on_delete=models.SET_NULL)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "stock_movements"
        ordering = ["-created_at"]


class RecipeItem(TenantModel):
    product = models.ForeignKey("menu.MenuProduct", on_delete=models.CASCADE, related_name="recipe_items")
    variant = models.ForeignKey("menu.ProductVariant", null=True, blank=True, on_delete=models.CASCADE,
                                help_text="Empty = applies to every variant")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="recipe_items")
    quantity = models.DecimalField(max_digits=10, decimal_places=3, validators=[MinValueValidator(0.001)],
                                   help_text="Ingredient quantity used per 1 product")

    class Meta:
        db_table = "recipes"
        unique_together = [("product", "variant", "ingredient")]
