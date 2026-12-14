from django.db.models import Count
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.core.exceptions import BusinessError
from apps.core.tenancy import TenantViewSet

from .models import MenuCategory, MenuProduct, ProductImage
from .serializers import CategorySerializer, ImageSerializer, ProductSerializer


class CategoryViewSet(TenantViewSet):
    queryset = MenuCategory.objects.annotate(product_count=Count("products"))
    serializer_class = CategorySerializer
    permission_map = {"read": "menu.view", "write": "menu.manage"}
    pagination_class = None
    audit_entity = "category"

    def perform_destroy(self, instance):
        if instance.products.exists():
            raise BusinessError("This category has products. Move or delete them first, or hide the category.")
        super().perform_destroy(instance)


class ProductViewSet(TenantViewSet):
    queryset = MenuProduct.objects.select_related("category").prefetch_related(
        "variants", "addons", "area_prices__area", "channel_prices", "images")
    serializer_class = ProductSerializer
    permission_map = {"read": "menu.view", "write": "menu.manage", "toggle": "menu.manage"}
    limit_feature = "max_products"
    filterset_fields = ["category", "food_type", "is_available", "is_featured"]
    search_fields = ["name", "description", "sku"]
    ordering_fields = ["name", "base_price", "sort_order"]
    audit_entity = "product"

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("all") == "1":
            self.pagination_class = None
        return qs

    def paginate_queryset(self, queryset):
        if self.request.query_params.get("all") == "1":
            return None
        return super().paginate_queryset(queryset)

    def perform_destroy(self, instance):
        # Order items keep a snapshot, so deleting a product never changes old bills.
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def toggle(self, request, pk=None):
        p = self.get_object()
        field = request.data.get("field", "is_available")
        if field not in ("is_available", "in_stock", "is_featured", "is_popular"):
            raise BusinessError("Invalid field.")
        setattr(p, field, not getattr(p, field))
        p.save(update_fields=[field, "updated_at"])
        return Response(ProductSerializer(p, context=self.get_serializer_context()).data)


class ProductImageViewSet(TenantViewSet):
    queryset = ProductImage.objects.all()
    serializer_class = ImageSerializer
    permission_map = {"read": "menu.view", "write": "menu.manage"}
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["product"]
    pagination_class = None

    def perform_create(self, serializer):
        product = serializer.validated_data["product"]
        if product.images.count() >= 8:
            raise BusinessError("A product can have at most 8 images.")
        img = super().perform_create(serializer)
        if img.is_primary or product.images.count() == 1:
            product.images.exclude(pk=img.pk).update(is_primary=False)
            if not img.is_primary:
                img.is_primary = True
                img.save(update_fields=["is_primary"])
        return img

    @action(detail=True, methods=["post"], url_path="make-primary")
    def make_primary(self, request, pk=None):
        img = self.get_object()
        img.product.images.update(is_primary=False)
        img.is_primary = True
        img.save(update_fields=["is_primary"])
        return Response({"detail": "Primary image updated."})
