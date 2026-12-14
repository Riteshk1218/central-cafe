from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel
from apps.core.validators import upload_to_tenant, validate_image_file

FOOD_TYPES = [("veg", "Veg"), ("non_veg", "Non-Veg"), ("egg", "Egg")]
PRICE_CHANNELS = [("takeaway", "Takeaway"), ("delivery", "Delivery (own)"), ("external", "Delivery platforms")]


class MenuCategory(TenantModel):
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=255, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "menu_categories"
        ordering = ["sort_order", "name"]
        unique_together = [("cafe", "name")]

    def __str__(self):
        return self.name


class MenuProduct(TenantModel):
    category = models.ForeignKey(MenuCategory, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    food_type = models.CharField(max_length=10, choices=FOOD_TYPES, default="veg")
    base_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True,
                                   help_text="Leave empty to use the cafe's default GST rate")
    prep_time_minutes = models.PositiveIntegerField(default=10)
    is_available = models.BooleanField(default=True)
    in_stock = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_popular = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    sku = models.CharField(max_length=40, blank=True)

    class Meta:
        db_table = "menu_products"
        ordering = ["category__sort_order", "sort_order", "name"]
        indexes = [models.Index(fields=["cafe", "is_available"])]

    def __str__(self):
        return self.name


class ProductImage(TenantModel):
    product = models.ForeignKey(MenuProduct, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=upload_to_tenant("products"), validators=[validate_image_file])
    is_primary = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "product_images"
        ordering = ["-is_primary", "sort_order", "id"]


class ProductVariant(TenantModel):
    product = models.ForeignKey(MenuProduct, on_delete=models.CASCADE, related_name="variants")
    name = models.CharField(max_length=60)
    price_delta = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                      help_text="Added to the product price (can be negative for smaller sizes)")
    is_default = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "product_variants"
        ordering = ["sort_order", "id"]


class ProductAddon(TenantModel):
    product = models.ForeignKey(MenuProduct, on_delete=models.CASCADE, related_name="addons")
    name = models.CharField(max_length=60)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    is_available = models.BooleanField(default=True)

    class Meta:
        db_table = "product_addons"
        ordering = ["id"]


class DiningAreaPrice(TenantModel):
    product = models.ForeignKey(MenuProduct, on_delete=models.CASCADE, related_name="area_prices")
    area = models.ForeignKey("floor.DiningArea", on_delete=models.CASCADE, related_name="product_prices")
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        db_table = "dining_area_prices"
        unique_together = [("product", "area")]


class ChannelPrice(TenantModel):
    product = models.ForeignKey(MenuProduct, on_delete=models.CASCADE, related_name="channel_prices")
    channel = models.CharField(max_length=12, choices=PRICE_CHANNELS)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        db_table = "channel_prices"
        unique_together = [("product", "channel")]
