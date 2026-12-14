from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers

from apps.core.tenancy import TenantSerializer

from .models import Attendance, Cafe, CafeMembership, CafeRole, CafeSettings
from .permissions_catalog import ALL

User = get_user_model()


class CafeProfileSerializer(serializers.ModelSerializer):
    storefront_url = serializers.CharField(read_only=True)

    class Meta:
        model = Cafe
        fields = ["id", "name", "slug", "email", "phone", "address", "city", "state", "pincode", "gstin", "fssai",
                  "status", "storefront_url", "custom_domain"]
        read_only_fields = ["id", "slug", "status", "storefront_url", "custom_domain"]


class CafeSettingsSerializer(serializers.ModelSerializer):
    whatsapp_provider = serializers.SerializerMethodField()

    class Meta:
        model = CafeSettings
        exclude = ["id", "cafe", "next_order_number"]

    def get_whatsapp_provider(self, obj):
        from apps.notifications.whatsapp import provider_status

        return provider_status()

    def validate_order_alert_emails(self, value):
        from apps.notifications.order_alerts import clean_emails

        try:
            return ", ".join(clean_emails(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate_order_alert_whatsapp_numbers(self, value):
        from apps.notifications.order_alerts import clean_numbers

        try:
            return ", ".join(clean_numbers(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from None

    def validate(self, attrs):
        def current(name):
            return attrs[name] if name in attrs else getattr(self.instance, name, None)

        errors = {}
        if current("order_alert_email_enabled") and not current("order_alert_emails"):
            errors["order_alert_emails"] = "Add at least one email address, or switch email alerts off."
        if current("order_alert_whatsapp_enabled") and not current("order_alert_whatsapp_numbers"):
            errors["order_alert_whatsapp_numbers"] = "Add at least one WhatsApp number, or switch WhatsApp alerts off."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class RoleSerializer(TenantSerializer):
    member_count = serializers.IntegerField(source="members.count", read_only=True)

    class Meta:
        model = CafeRole
        fields = ["id", "key", "name", "permissions", "is_system", "member_count"]
        read_only_fields = ["id", "is_system", "member_count"]

    def validate_permissions(self, value):
        bad = [p for p in value if p not in ALL]
        if bad:
            raise serializers.ValidationError(f"Unknown permissions: {', '.join(bad)}")
        return sorted(set(value))

    def validate_key(self, value):
        if value == "owner":
            raise serializers.ValidationError("This role key is reserved.")
        return value


class EmployeeSerializer(TenantSerializer):
    """Employee = user + membership. Owner creates logins for staff here."""

    username = serializers.CharField(source="user.username", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    last_login = serializers.DateTimeField(source="user.last_login", read_only=True)
    # write-only fields for creation
    new_username = serializers.CharField(write_only=True, required=False)
    new_full_name = serializers.CharField(write_only=True, required=False)
    new_email = serializers.EmailField(write_only=True, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = CafeMembership
        fields = ["id", "username", "full_name", "email", "role", "role_name", "is_owner", "is_active", "designation",
                  "phone", "joined_on", "monthly_salary", "last_login", "new_username", "new_full_name", "new_email",
                  "password"]
        read_only_fields = ["id", "is_owner"]

    def validate(self, attrs):
        if self.instance is None:
            for f in ("new_username", "new_full_name", "password"):
                if not attrs.get(f):
                    raise serializers.ValidationError({f: "This field is required."})
            if User.objects.filter(username=attrs["new_username"]).exists():
                raise serializers.ValidationError({"new_username": "This username is taken. Try another."})
            validate_password(attrs["password"])
        if attrs.get("role") and attrs["role"].key == "owner" and not (self.instance and self.instance.is_owner):
            raise serializers.ValidationError({"role": "Only the cafe owner has the owner role."})
        return attrs

    @transaction.atomic
    def create(self, validated):
        user = User.objects.create_user(username=validated.pop("new_username"), password=validated.pop("password"),
                                        full_name=validated.pop("new_full_name"), email=validated.pop("new_email", "") or "",
                                        phone=validated.get("phone", ""))
        return CafeMembership.objects.create(user=user, **validated)

    def update(self, instance, validated):
        password = validated.pop("password", None)
        for f in ("new_username", "new_full_name", "new_email"):
            validated.pop(f, None)
        if instance.is_owner:
            validated.pop("role", None)
            validated.pop("is_active", None)
        if password:
            validate_password(password)
            instance.user.set_password(password)
            instance.user.save()
        return super().update(instance, validated)


class AttendanceSerializer(TenantSerializer):
    employee_name = serializers.CharField(source="membership.user.full_name", read_only=True)

    class Meta:
        model = Attendance
        fields = ["id", "membership", "employee_name", "date", "check_in", "check_out", "status", "note"]
