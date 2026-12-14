from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Announcement(TimeStampedModel):
    title = models.CharField(max_length=160)
    body = models.TextField()
    level = models.CharField(max_length=10, default="info", choices=[("info", "Info"), ("warning", "Warning"), ("success", "Success")])
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)

    class Meta:
        db_table = "announcements"
        ordering = ["-created_at"]


class SupportTicket(TimeStampedModel):
    STATUS = [("open", "Open"), ("in_progress", "In progress"), ("resolved", "Resolved"), ("closed", "Closed")]
    PRIORITY = [("low", "Low"), ("normal", "Normal"), ("high", "High")]
    cafe = models.ForeignKey("tenants.Cafe", on_delete=models.CASCADE, related_name="support_tickets")
    subject = models.CharField(max_length=160)
    status = models.CharField(max_length=12, choices=STATUS, default="open", db_index=True)
    priority = models.CharField(max_length=8, choices=PRIORITY, default="normal")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "support_tickets"
        ordering = ["-updated_at"]


class SupportMessage(models.Model):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    is_staff_reply = models.BooleanField(default=False)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "support_messages"
        ordering = ["created_at"]
