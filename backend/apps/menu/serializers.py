from django.db import transaction
from rest_framework import serializers

from apps.core.tenancy import TenantSerializer

from .models import (ChannelPrice, DiningAreaPrice, MenuCategory, MenuProduct, ProductAddon, ProductImage,
                     ProductVariant)


class CategorySerializer(TenantSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = MenuCategory
        fields = ["id", "name", "description", "sort_order", "is_active", "product_count"]

    def validate_name(self, value):
        qs = MenuCategory.objects.filter(cafe=self.context["cafe"], name__iexact=value.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A category with this name already exists.")
        return value.strip()


class VariantSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = ProductVariant
        fields = ["id", "name", "price_delta", "is_default", "is_available", "sort_order"]


class AddonSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = ProductAddon
        fields = ["id", "name", "price", "is_available"]


class AreaPriceSerializer(serializers.Serializer):
    area = serializers.IntegerField()
    area_name = serializers.CharField(read_only=True)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)


class ChannelPriceSerializer(serializers.Serializer):
    channel = serializers.ChoiceField(choices=["takeaway", "delivery", "external"])
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)


class ImageSerializer(TenantSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "product", "image", "is_primary", "sort_order"]


class ProductSerializer(TenantSerializer):
    """Product with nested variants, add-ons, area prices and channel prices saved in one request."""

    category_name = serializers.CharField(source="category.name", read_only=True)
    variants = VariantSerializer(many=True, required=False)
    addons = AddonSerializer(many=True, required=False)
    area_prices = serializers.SerializerMethodField()
    channel_prices = serializers.SerializerMethodField()
    area_prices_input = AreaPriceSerializer(many=True, write_only=True, required=False)
    channel_prices_input = ChannelPriceSerializer(many=True, write_only=True, required=False)
    images = ImageSerializer(many=True, read_only=True)

    class Meta:
        model = MenuProduct
        fields = ["id", "category", "category_name", "name", "description", "food_type", "base_price", "tax_rate",
                  "prep_time_minutes", "is_available", "in_stock", "is_featured", "is_popular", "sort_order", "sku",
                  "variants", "addons", "area_prices", "channel_prices", "area_prices_input", "channel_prices_input",
                  "images"]

    def get_area_prices(self, obj):
        return [{"area": p.area_id, "area_name": p.area.name, "price": p.price} for p in obj.area_prices.all()]

    def get_channel_prices(self, obj):
        return [{"channel": p.channel, "price": p.price} for p in obj.channel_prices.all()]

    def validate_area_prices_input(self, value):
        from apps.floor.models import DiningArea

        ids = {v["area"] for v in value}
        valid = set(DiningArea.objects.filter(cafe=self.context["cafe"], id__in=ids).values_list("id", flat=True))
        if ids - valid:
            raise serializers.ValidationError("Unknown dining area.")
        return value

    def _save_nested(self, product, variants, addons, area_prices, channel_prices):
        cafe = product.cafe
        if variants is not None:
            keep = []
            for v in variants:
                vid = v.pop("id", None)
                obj = ProductVariant.objects.filter(product=product, pk=vid).first() if vid else None
                if obj:
                    for k, val in v.items():
                        setattr(obj, k, val)
                    obj.save()
                else:
                    obj = ProductVariant.objects.create(cafe=cafe, product=product, **v)
                keep.append(obj.id)
            product.variants.exclude(id__in=keep).delete()
        if addons is not None:
            keep = []
            for a in addons:
                aid = a.pop("id", None)
                obj = ProductAddon.objects.filter(product=product, pk=aid).first() if aid else None
                if obj:
                    for k, val in a.items():
                        setattr(obj, k, val)
                    obj.save()
                else:
                    obj = ProductAddon.objects.create(cafe=cafe, product=product, **a)
                keep.append(obj.id)
            product.addons.exclude(id__in=keep).delete()
        if area_prices is not None:
            product.area_prices.all().delete()
            for p in area_prices:
                DiningAreaPrice.objects.create(cafe=cafe, product=product, area_id=p["area"], price=p["price"])
        if channel_prices is not None:
            product.channel_prices.all().delete()
            for p in channel_prices:
                ChannelPrice.objects.create(cafe=cafe, product=product, channel=p["channel"], price=p["price"])

    @transaction.atomic
    def create(self, validated):
        nested = [validated.pop(k, None) for k in ("variants", "addons", "area_prices_input", "channel_prices_input")]
        product = MenuProduct.objects.create(**validated)
        self._save_nested(product, *nested)
        return product

    @transaction.atomic
    def update(self, instance, validated):
        nested = [validated.pop(k, None) for k in ("variants", "addons", "area_prices_input", "channel_prices_input")]
        instance = super().update(instance, validated)
        self._save_nested(instance, *nested)
        return instance
