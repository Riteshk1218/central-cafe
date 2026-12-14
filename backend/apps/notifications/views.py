from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Notification, NotificationPreference


class NotificationSerializer(serializers.ModelSerializer):
    cafe_name = serializers.CharField(source="cafe.name", read_only=True, default=None)

    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "link", "is_read", "channels", "cafe", "cafe_name", "created_at"]


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """The logged-in user's own notifications (works for super admins and cafe staff)."""

    serializer_class = NotificationSerializer
    filterset_fields = ["is_read", "kind"]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).select_related("cafe")

    def list(self, request, *args, **kwargs):
        resp = super().list(request, *args, **kwargs)
        resp.data["unread"] = self.get_queryset().filter(is_read=False).count()
        return resp

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        self.get_queryset().filter(pk=pk).update(is_read=True)
        return Response({"detail": "ok"})

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"detail": "ok"})

    @action(detail=False, methods=["get", "post"])
    def preferences(self, request):
        from .services import COMPULSORY_IN_APP, default_email

        kinds = ["kitchen_order", "order_preparing", "order_ready", "table_request", "new_online_order", "low_stock",
                 "renewal_reminder", "payment_approved", "payment_rejected", "payment_submitted", "support",
                 "announcement", "cafe_registered"]
        if request.method == "POST":
            for item in request.data.get("preferences", []):
                if item.get("kind") in kinds and item["kind"] not in COMPULSORY_IN_APP:
                    NotificationPreference.objects.update_or_create(
                        user=request.user, kind=item["kind"],
                        defaults={"in_app": bool(item.get("in_app", True)), "email": bool(item.get("email", default_email(item["kind"])))})
        prefs = {p.kind: p for p in NotificationPreference.objects.filter(user=request.user)}
        out = []
        for k in kinds:
            if k in COMPULSORY_IN_APP:
                # Always in the portal; email/WhatsApp for these is set per cafe in Settings -> Order alerts.
                out.append({"kind": k, "in_app": True, "email": False, "locked": True})
            else:
                out.append({"kind": k, "in_app": prefs[k].in_app if k in prefs else True,
                            "email": prefs[k].email if k in prefs else default_email(k), "locked": False})
        return Response(out)
