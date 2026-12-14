from django.conf import settings
from django.db import models
from django.db.models import Q


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    cafe = models.ForeignKey("tenants.Cafe", null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=40, db_index=True)
    title = models.CharField(max_length=160)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=200, blank=True)
    dedup_key = models.CharField(max_length=160, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    channels = models.JSONField(default=list, blank=True, help_text="Channels used: in_app, email (sms/whatsapp later)")
    email_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "dedup_key"], condition=~Q(dedup_key=""),
                                    name="unique_notification_dedup_per_user"),
        ]


class NotificationPreference(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences")
    kind = models.CharField(max_length=40)
    in_app = models.BooleanField(default=True)
    email = models.BooleanField(default=True)

    class Meta:
        db_table = "notification_preferences"
        unique_together = [("user", "kind")]


class OrderAlertLog(models.Model):
    """One email or WhatsApp alert sent (or attempted) for a new online order. Shown to the cafe admin."""

    CHANNELS = [("email", "Email"), ("whatsapp", "WhatsApp")]
    STATUSES = [("sent", "Sent"), ("failed", "Failed")]
    cafe = models.ForeignKey("tenants.Cafe", on_delete=models.CASCADE, related_name="order_alerts")
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    channel = models.CharField(max_length=10, choices=CHANNELS)
    recipient = models.CharField(max_length=190)
    title = models.CharField(max_length=160)
    status = models.CharField(max_length=10, choices=STATUSES)
    error = models.CharField(max_length=255, blank=True)
    is_test = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "order_alert_logs"
        ordering = ["-created_at"]
