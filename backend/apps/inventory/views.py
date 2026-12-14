from decimal import Decimal

from django.db import transaction
from django.db.models import F
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.exceptions import BusinessError
from apps.core.tenancy import TenantSerializer, TenantViewSet

from .models import Ingredient, PurchaseEntry, RecipeItem, StockMovement, Supplier
from .services import move_stock

PERMS = {"read": "inventory.manage", "write": "inventory.manage"}


class SupplierSerializer(TenantSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "contact_person", "phone", "email", "address", "gstin", "is_active"]


class IngredientSerializer(TenantSerializer):
    is_low = serializers.BooleanField(read_only=True)
    supplier_name = serializers.CharField(source="default_supplier.name", read_only=True, default=None)
    stock_value = serializers.SerializerMethodField()

    class Meta:
        model = Ingredient
        fields = ["id", "name", "unit", "stock_quantity", "low_stock_threshold", "cost_per_unit", "default_supplier",
                  "supplier_name", "is_active", "is_low", "stock_value"]
        read_only_fields = ["stock_quantity"]

    def get_stock_value(self, obj):
        return (obj.stock_quantity * obj.cost_per_unit).quantize(Decimal("0.01"))


class PurchaseSerializer(TenantSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)

    class Meta:
        model = PurchaseEntry
        fields = ["id", "supplier", "supplier_name", "ingredient", "ingredient_name", "quantity", "unit_cost", "total_cost",
                  "purchase_date", "invoice_number", "notes", "created_at"]
        read_only_fields = ["total_cost"]


class MovementSerializer(TenantSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    unit = serializers.CharField(source="ingredient.unit", read_only=True)

    class Meta:
        model = StockMovement
        fields = ["id", "ingredient", "ingredient_name", "unit", "kind", "quantity", "balance_after", "reason", "order",
                  "created_at"]
        read_only_fields = ["balance_after", "order"]


class RecipeSerializer(TenantSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    unit = serializers.CharField(source="ingredient.unit", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True, default=None)

    class Meta:
        model = RecipeItem
        fields = ["id", "product", "product_name", "variant", "variant_name", "ingredient", "ingredient_name", "unit",
                  "quantity"]

    def validate(self, attrs):
        v, p = attrs.get("variant"), attrs.get("product") or getattr(self.instance, "product", None)
        if v and p and v.product_id != p.id:
            raise serializers.ValidationError({"variant": "This variant belongs to another product."})
        return attrs


class InventoryBase(TenantViewSet):
    permission_map = PERMS
    required_feature = "inventory"


class SupplierViewSet(InventoryBase):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    search_fields = ["name", "phone", "contact_person"]


class IngredientViewSet(InventoryBase):
    queryset = Ingredient.objects.select_related("default_supplier")
    serializer_class = IngredientSerializer
    search_fields = ["name"]
    filterset_fields = ["is_active"]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("low") == "1":
            qs = qs.filter(stock_quantity__lte=F("low_stock_threshold"))
        return qs

    def perform_destroy(self, instance):
        if instance.recipe_items.exists() or instance.purchases.exists():
            instance.is_active = False
            instance.save(update_fields=["is_active", "updated_at"])
            return
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def adjust(self, request, pk=None):
        """Stock adjustment or wastage. quantity: positive adds, negative removes."""
        ing = self.get_object()
        kind = request.data.get("kind", "adjustment")
        if kind not in ("adjustment", "wastage"):
            raise BusinessError("Kind must be adjustment or wastage.")
        try:
            qty = Decimal(str(request.data.get("quantity")))
        except Exception:  # noqa: BLE001
            raise BusinessError("Enter a valid quantity.")
        if kind == "wastage":
            qty = -abs(qty)
        if qty == 0:
            raise BusinessError("Quantity cannot be zero.")
        reason = request.data.get("reason", "")
        if not reason:
            raise BusinessError("Please enter a reason.")
        m = move_stock(ing, qty, kind, request.user, reason)
        return Response(MovementSerializer(m).data, status=201)


class PurchaseViewSet(InventoryBase):
    queryset = PurchaseEntry.objects.select_related("ingredient", "supplier")
    serializer_class = PurchaseSerializer
    filterset_fields = ["supplier", "ingredient"]
    http_method_names = ["get", "post", "head", "options"]  # purchases are ledger entries; correct with adjustments

    def perform_create(self, serializer):
        with transaction.atomic():
            d = serializer.validated_data
            entry = serializer.save(cafe=self.request.cafe, created_by=self.request.user,
                                    total_cost=(d["quantity"] * d["unit_cost"]).quantize(Decimal("0.01")))
            move_stock(entry.ingredient, entry.quantity, "purchase", self.request.user,
                       f"Purchase {entry.invoice_number}".strip(), purchase=entry)
            Ingredient.objects.filter(pk=entry.ingredient_id).update(cost_per_unit=entry.unit_cost)
        return entry


class MovementViewSet(InventoryBase):
    queryset = StockMovement.objects.select_related("ingredient")
    serializer_class = MovementSerializer
    filterset_fields = ["ingredient", "kind"]
    http_method_names = ["get", "head", "options"]


class RecipeViewSet(InventoryBase):
    queryset = RecipeItem.objects.select_related("ingredient", "product", "variant")
    serializer_class = RecipeSerializer
    filterset_fields = ["product"]
    pagination_class = None
