from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel
from apps.core.validators import upload_to_tenant, validate_proof_file


class ExpenseCategory(TenantModel):
    name = models.CharField(max_length=60)

    class Meta:
        db_table = "expense_categories"
        unique_together = [("cafe", "name")]
        ordering = ["name"]

    def __str__(self):
        return self.name


class Expense(TenantModel):
    METHODS = [("cash", "Cash"), ("upi", "UPI"), ("bank_transfer", "Bank transfer"), ("card", "Card"), ("other", "Other")]
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    date = models.DateField(db_index=True)
    description = models.CharField(max_length=255, blank=True)
    payment_method = models.CharField(max_length=16, choices=METHODS, default="cash")
    receipt = models.FileField(upload_to=upload_to_tenant("receipts"), null=True, blank=True, validators=[validate_proof_file])
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "expenses"
        ordering = ["-date", "-id"]
