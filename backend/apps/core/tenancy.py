"""Tenant isolation building blocks.

How a cafe request is authorised (every cafe API goes through ``CafePermission``):

1. The user must be authenticated with a valid JWT.
2. The browser sends the cafe *slug* in the ``X-Cafe`` header. This value is NOT
   trusted: we look up an ACTIVE ``CafeMembership`` for (request.user, slug).
   No membership -> 404-style "not found" (we do not reveal that the cafe exists).
3. Suspended cafes are blocked (except subscription/support endpoints so they can pay).
4. The view's required permission for the action is checked against the role.
5. The view's required plan feature is checked against backend entitlements.
6. ``request.cafe`` is set and every queryset is filtered by it; ``cafe`` is
   always written from ``request.cafe`` on create - it is read-only in serializers.
7. Related objects in request bodies (e.g. category, table) are validated to
   belong to the same cafe by ``TenantSerializer``.
"""
from django.core.exceptions import FieldDoesNotExist
from rest_framework import permissions, serializers, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.utils import audit


def resolve_membership(request):
    from apps.tenants.models import CafeMembership

    if hasattr(request, "_cafe_membership"):
        return request._cafe_membership
    slug = (request.headers.get("X-Cafe") or request.query_params.get("cafe") or "").strip().lower()
    if not slug:
        raise PermissionDenied("Select a cafe first (missing X-Cafe header).")
    membership = (
        CafeMembership.objects.select_related("cafe", "role", "user", "cafe__settings")
        .filter(user=request.user, cafe__slug=slug, is_active=True)
        .first()
    )
    if membership is None:
        raise NotFound("Cafe not found or you do not have access to it.")
    request._cafe_membership = membership
    request.cafe = membership.cafe
    request.membership = membership
    return membership


class CafePermission(permissions.BasePermission):
    """Checks membership, cafe status, role permission and plan feature for a view."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        membership = resolve_membership(request)
        cafe = membership.cafe
        if cafe.status == "suspended" and not getattr(view, "allow_when_suspended", False):
            raise PermissionDenied(
                "This cafe is suspended. Please contact Central Cafe support or renew your subscription."
            )
        perm = view.get_required_permission(request) if hasattr(view, "get_required_permission") else None
        if perm and not membership.has_perm(perm):
            raise PermissionDenied("You do not have permission to do this. Ask your cafe owner for access.")
        feature = getattr(view, "required_feature", None)
        if feature:
            from apps.subscriptions.services import require_feature

            require_feature(cafe, feature, view.get_entitlements(request))
        return True


class CafeContextMixin:
    """Mixin for any cafe-scoped APIView/ViewSet."""

    permission_classes = [CafePermission]
    # Map action/method -> permission code. Keys can be DRF actions ("list", "create", custom)
    # or "read"/"write" fallbacks.
    permission_map: dict = {}
    required_feature: str | None = None
    allow_when_suspended = False

    def get_required_permission(self, request):
        action = getattr(self, "action", None)
        if action and action in self.permission_map:
            return self.permission_map[action]
        method_key = request.method.lower()
        if method_key in self.permission_map:
            return self.permission_map[method_key]
        if request.method in permissions.SAFE_METHODS:
            return self.permission_map.get("read")
        return self.permission_map.get("write")

    def get_entitlements(self, request):
        if not hasattr(request, "_entitlements"):
            from apps.subscriptions.services import get_entitlements

            request._entitlements = get_entitlements(request.cafe)
        return request._entitlements

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["cafe"] = getattr(self.request, "cafe", None)
        return ctx


class TenantViewSet(CafeContextMixin, viewsets.ModelViewSet):
    """ModelViewSet that only ever sees the current cafe's rows."""

    limit_feature: str | None = None  # e.g. "max_tables" -> checked on create
    audit_entity: str | None = None

    def get_queryset(self):
        return super().get_queryset().filter(cafe=self.request.cafe)

    def limit_count(self):
        return self.get_queryset().count()

    def perform_create(self, serializer):
        if self.limit_feature:
            from apps.subscriptions.services import check_limit

            check_limit(self.request.cafe, self.limit_feature, self.limit_count(),
                        entitlements=self.get_entitlements(self.request))
        instance = serializer.save(cafe=self.request.cafe)
        if self.audit_entity:
            audit(self.request, f"{self.audit_entity}.created", self.audit_entity, instance.pk, str(instance)[:200])
        return instance

    def perform_update(self, serializer):
        instance = serializer.save()
        if self.audit_entity:
            audit(self.request, f"{self.audit_entity}.updated", self.audit_entity, instance.pk, str(instance)[:200])

    def perform_destroy(self, instance):
        if self.audit_entity:
            audit(self.request, f"{self.audit_entity}.deleted", self.audit_entity, instance.pk, str(instance)[:200])
        instance.delete()


class TenantSerializer(serializers.ModelSerializer):
    """ModelSerializer that restricts every related field to the current cafe.

    Any PrimaryKeyRelatedField / ManyRelatedField pointing at a model with a
    ``cafe`` field is re-scoped so ids belonging to another cafe are rejected
    as "invalid pk" - the client can never link to another tenant's records.
    """

    def get_fields(self):
        fields = super().get_fields()
        cafe = self.context.get("cafe")
        for name, field in fields.items():
            target = field.child_relation if isinstance(field, serializers.ManyRelatedField) else field
            if isinstance(target, serializers.PrimaryKeyRelatedField) and target.queryset is not None:
                model = target.queryset.model
                if _has_field(model, "cafe"):
                    target.queryset = target.queryset.filter(cafe=cafe) if cafe else target.queryset.none()
        if "cafe" in fields:
            fields["cafe"] = serializers.PrimaryKeyRelatedField(read_only=True)
        return fields


def _has_field(model, name):
    try:
        model._meta.get_field(name)
        return True
    except FieldDoesNotExist:
        return False


class PlatformAdminPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_platform_admin)
