from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken

from apps.tenants.models import CafeMembership

User = get_user_model()


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


class MembershipSummarySerializer(serializers.ModelSerializer):
    cafe_id = serializers.IntegerField(source="cafe.id")
    cafe_name = serializers.CharField(source="cafe.name")
    cafe_slug = serializers.CharField(source="cafe.slug")
    cafe_status = serializers.CharField(source="cafe.status")
    role = serializers.CharField(source="role.name")
    role_key = serializers.CharField(source="role.key")

    class Meta:
        model = CafeMembership
        fields = ["id", "cafe_id", "cafe_name", "cafe_slug", "cafe_status", "role", "role_key", "is_owner"]


class UserSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "full_name", "phone", "is_platform_admin", "memberships", "date_joined",
                  "last_login"]
        read_only_fields = ["id", "username", "is_platform_admin", "memberships", "date_joined", "last_login"]

    def get_memberships(self, user):
        qs = user.memberships.filter(is_active=True).select_related("cafe", "role")
        return MembershipSummarySerializer(qs, many=True).data


class LoginSerializer(serializers.Serializer):
    login = serializers.CharField(help_text="Username or email")
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        login = attrs["login"].strip()
        username = login
        if "@" in login:
            user = User.objects.filter(email__iexact=login).first()
            username = user.username if user else login
        user = authenticate(self.context.get("request"), username=username, password=attrs["password"])
        if not user:
            raise serializers.ValidationError({"detail": "Incorrect username/email or password."})
        if not user.is_active:
            raise serializers.ValidationError({"detail": "This account is disabled."})
        attrs["user"] = user
        return attrs


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=20)
    password = serializers.CharField(write_only=True, min_length=8)
    cafe_name = serializers.CharField(max_length=120)
    cafe_slug = serializers.SlugField(max_length=40)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists. Please log in.")
        return value.lower()

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_cafe_slug(self, value):
        from apps.tenants.services import validate_slug

        return validate_slug(value)

    @transaction.atomic
    def create(self, data):
        from apps.tenants.services import create_cafe

        base = data["email"].split("@")[0][:20] or "owner"
        username = base
        i = 1
        while User.objects.filter(username=username).exists():
            i += 1
            username = f"{base}{i}"
        user = User.objects.create_user(username=username, email=data["email"], password=data["password"],
                                        full_name=data["full_name"], phone=data["phone"])
        cafe = create_cafe(name=data["cafe_name"], slug=data["cafe_slug"], owner=user, email=data["email"],
                           phone=data["phone"], city=data.get("city", ""))
        return user, cafe


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField(min_length=8)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Current password is incorrect."})
        validate_password(attrs["new_password"], user)
        return attrs
