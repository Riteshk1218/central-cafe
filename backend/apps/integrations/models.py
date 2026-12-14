from django.db import models

from apps.core.models import TenantModel

PLATFORMS = [("swiggy", "Swiggy"), ("zomato", "Zomato"), ("other", "Other delivery platform")]


class DeliveryIntegration(TenantModel):
    STATUS = [("not_configured", "Not configured"), ("pending_approval", "Integration pending approval"),
              ("active", "Active"), ("disabled", "Disabled")]
    platform = models.CharField(max_length=12, choices=PLATFORMS)
    status = models.CharField(max_length=20, choices=STATUS, default="pending_approval")
    store_id = models.CharField(max_length=64, blank=True, help_text="Your outlet/restaurant id on the platform")
    # Credentials are write-only through the API and never returned to the browser.
    credentials = models.JSONField(default=dict, blank=True)
    auto_accept = models.BooleanField(default=False)
    last_sync_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "delivery_integrations"
        unique_together = [("cafe", "platform")]


class ExternalOrder(TenantModel):
    STATUS = [("received", "Received"), ("imported", "Imported"), ("failed", "Failed"), ("duplicate", "Duplicate")]
    platform = models.CharField(max_length=12, choices=PLATFORMS)
    external_id = models.CharField(max_length=64)
    order = models.OneToOneField("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="external")
    status = models.CharField(max_length=12, choices=STATUS, default="received")
    payload = models.JSONField(default=dict, blank=True)
    entered_manually = models.BooleanField(default=False)
    error = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "external_orders"
        constraints = [models.UniqueConstraint(fields=["cafe", "platform", "external_id"], name="unique_external_order")]
        ordering = ["-created_at"]


class IntegrationLog(TenantModel):
    LEVELS = [("info", "Info"), ("error", "Error")]
    platform = models.CharField(max_length=12, choices=PLATFORMS)
    level = models.CharField(max_length=8, choices=LEVELS, default="info")
    operation = models.CharField(max_length=40)
    message = models.CharField(max_length=255)
    payload = models.JSONField(default=dict, blank=True)
    retry_count = models.PositiveIntegerField(default=0)
    resolved = models.BooleanField(default=False)

    class Meta:
        db_table = "integration_logs"
        ordering = ["-created_at"]
