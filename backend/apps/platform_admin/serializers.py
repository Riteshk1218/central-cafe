from rest_framework import serializers

from apps.tenants.models import Cafe

from .models import Announcement, SupportMessage, SupportTicket


class AdminCafeSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.full_name", read_only=True, default=None)
    owner_email = serializers.CharField(source="owner.email", read_only=True, default=None)
    plan_name = serializers.CharField(source="subscription.plan.name", read_only=True, default=None)
    subscription_status = serializers.CharField(source="subscription.status", read_only=True, default=None)
    subscription_end = serializers.DateField(source="subscription.end_date", read_only=True, default=None)
    storefront_url = serializers.CharField(read_only=True)

    class Meta:
        model = Cafe
        fields = ["id", "name", "slug", "email", "phone", "address", "city", "state", "pincode", "gstin", "status",
                  "suspended_reason", "custom_domain", "parent", "owner", "owner_name", "owner_email", "plan_name",
                  "subscription_status", "subscription_end", "storefront_url", "created_at"]
        read_only_fields = ["slug", "status", "suspended_reason", "owner", "created_at"]


class AdminCafeCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    slug = serializers.SlugField(max_length=40)
    owner_full_name = serializers.CharField(max_length=150)
    owner_email = serializers.EmailField()
    owner_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    owner_password = serializers.CharField(min_length=8)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)
    plan = serializers.IntegerField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)


class AnnouncementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "level", "is_active", "starts_at", "ends_at", "created_at"]


class SupportMessageSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = SupportMessage
        fields = ["id", "message", "is_staff_reply", "author_name", "created_at"]

    def get_author_name(self, obj):
        return (obj.author.full_name or obj.author.username) if obj.author else None


class SupportTicketSerializer(serializers.ModelSerializer):
    cafe_name = serializers.CharField(source="cafe.name", read_only=True)
    messages = SupportMessageSerializer(many=True, read_only=True)
    message = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = SupportTicket
        fields = ["id", "cafe", "cafe_name", "subject", "status", "priority", "messages", "message", "created_at",
                  "updated_at"]
        read_only_fields = ["cafe", "created_at", "updated_at"]
