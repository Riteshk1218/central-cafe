from django.db import models

from apps.core.models import TenantModel


class Customer(TenantModel):
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    birthday = models.DateField(null=True, blank=True)
    address = models.CharField(max_length=255, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    marketing_opt_in = models.BooleanField(default=False)

    class Meta:
        db_table = "customers"
        unique_together = [("cafe", "phone")]
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.phone})"
