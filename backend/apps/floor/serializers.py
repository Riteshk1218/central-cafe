from rest_framework import serializers

from apps.core.tenancy import TenantSerializer

from .models import DiningArea, FloorObject, RestaurantTable, TableReservation


class DiningAreaSerializer(TenantSerializer):
    table_count = serializers.IntegerField(read_only=True, default=0)
    seat_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = DiningArea
        fields = ["id", "name", "code", "description", "color", "is_active", "qr_ordering_enabled", "sort_order",
                  "canvas_width", "canvas_height", "floor_style", "floor_image", "table_count", "seat_count"]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        style = attrs.get("floor_style", getattr(self.instance, "floor_style", "white"))
        image = attrs["floor_image"] if "floor_image" in attrs else getattr(self.instance, "floor_image", None)
        if "floor_image" in attrs and attrs["floor_image"] is None:
            if style == "image":  # removing the photo goes back to a plain white floor
                attrs["floor_style"] = "white"
            return attrs
        if "floor_image" in attrs and attrs["floor_image"] and "floor_style" not in attrs:
            attrs["floor_style"] = "image"  # uploading a photo switches the floor to it
        elif style == "image" and not image:
            raise serializers.ValidationError({"floor_image": "Upload a floor image first."})
        return attrs

    def validate_name(self, value):
        cafe = self.context["cafe"]
        qs = DiningArea.objects.filter(cafe=cafe, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A dining area with this name already exists.")
        return value


class TableSerializer(TenantSerializer):
    area_name = serializers.CharField(source="area.name", read_only=True)
    waiter_name = serializers.SerializerMethodField()

    class Meta:
        model = RestaurantTable
        fields = ["id", "area", "area_name", "number", "capacity", "shape", "x", "y", "width", "height", "rotation",
                  "status", "status_changed_at", "assigned_waiter", "waiter_name", "is_active", "qr_token",
                  "assistance_requested_at"]
        read_only_fields = ["qr_token", "status_changed_at", "assistance_requested_at"]

    def get_waiter_name(self, obj):
        w = obj.assigned_waiter
        return (w.user.full_name or w.user.username) if w else None

    def validate_number(self, value):
        value = value.strip().upper()
        cafe = self.context["cafe"]
        qs = RestaurantTable.objects.filter(cafe=cafe, number__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f"Table number {value} is already used.")
        return value


class FloorObjectSerializer(TenantSerializer):
    class Meta:
        model = FloorObject
        fields = ["id", "area", "kind", "label", "x", "y", "width", "height", "rotation"]


class ReservationSerializer(TenantSerializer):
    table_number = serializers.CharField(source="table.number", read_only=True)

    class Meta:
        model = TableReservation
        fields = ["id", "table", "table_number", "customer_name", "phone", "party_size", "reserved_for",
                  "duration_minutes", "status", "notes", "created_at"]


class LayoutItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    x = serializers.IntegerField(min_value=0, max_value=4000)
    y = serializers.IntegerField(min_value=0, max_value=4000)
    width = serializers.IntegerField(min_value=40, max_value=400, required=False)
    height = serializers.IntegerField(min_value=40, max_value=400, required=False)
    rotation = serializers.IntegerField(min_value=0, max_value=359, required=False)
    shape = serializers.ChoiceField(choices=["round", "square", "rectangle"], required=False)
    capacity = serializers.IntegerField(min_value=1, max_value=50, required=False)


class ObjectLayoutItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False)
    kind = serializers.ChoiceField(choices=[k for k, _ in FloorObject.KINDS])
    label = serializers.CharField(max_length=40, allow_blank=True, required=False)
    x = serializers.IntegerField(min_value=0, max_value=4000)
    y = serializers.IntegerField(min_value=0, max_value=4000)
    width = serializers.IntegerField(min_value=10, max_value=2000)
    height = serializers.IntegerField(min_value=10, max_value=2000)
    rotation = serializers.IntegerField(min_value=0, max_value=359, required=False)
