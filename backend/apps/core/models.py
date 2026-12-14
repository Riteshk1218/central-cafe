from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class TenantQuerySet(models.QuerySet):
    def for_cafe(self, cafe):
        return self.filter(cafe=cafe)


class TenantModel(TimeStampedModel):
    """Base class for every record owned by one cafe (tenant).

    Every tenant table carries a non-null, indexed ``cafe`` foreign key. API views
    never accept this field from the browser: it is always set from the
    membership that was validated for the logged-in user (see core.tenancy).
    """

    cafe = models.ForeignKey(
        "tenants.Cafe", on_delete=models.CASCADE, related_name="%(app_label)s_%(class)s_set", db_index=True
    )

    objects = TenantQuerySet.as_manager()

    class Meta:
        abstract = True


class AuditLog(models.Model):
    cafe = models.ForeignKey("tenants.Cafe", null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80, db_index=True)
    entity = models.CharField(max_length=80, blank=True)
    entity_id = models.CharField(max_length=64, blank=True)
    message = models.CharField(max_length=255, blank=True)
    data = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["cafe", "-created_at"])]

    def __str__(self):
        return f"{self.action} {self.entity}#{self.entity_id}"
