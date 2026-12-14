from django.conf import settings
from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import Cafe, CafeMembership, CafeRole, CafeSettings
from .permissions_catalog import DEFAULT_ROLES


def validate_slug(slug):
    slug = (slug or "").strip().lower()
    if slug in settings.RESERVED_SLUGS:
        raise ValidationError({"slug": "This web address is reserved. Please choose another."})
    if Cafe.objects.filter(slug=slug).exists():
        raise ValidationError({"slug": "This web address is already taken."})
    return slug


def create_default_roles(cafe):
    roles = {}
    for key, cfg in DEFAULT_ROLES.items():
        roles[key], _ = CafeRole.objects.get_or_create(
            cafe=cafe, key=key, defaults={"name": cfg["name"], "permissions": cfg["permissions"], "is_system": True}
        )
    return roles


@transaction.atomic
def create_cafe(*, name, slug, owner, email="", phone="", city="", address="", created_by=None, start_trial=True):
    from apps.subscriptions.services import start_trial as _start_trial

    slug = validate_slug(slug)
    cafe = Cafe(name=name, slug=slug, owner=owner, email=email or owner.email, phone=phone or owner.phone, city=city,
                address=address)
    cafe.full_clean()
    cafe.save()
    CafeSettings.objects.create(cafe=cafe, tagline=f"Welcome to {name}")
    roles = create_default_roles(cafe)
    CafeMembership.objects.create(cafe=cafe, user=owner, role=roles["owner"], is_owner=True, designation="Owner")
    from apps.expenses.models import ExpenseCategory

    for n in ("Rent", "Salaries", "Utilities", "Groceries", "Maintenance", "Marketing", "Other"):
        ExpenseCategory.objects.create(cafe=cafe, name=n)
    if start_trial:
        _start_trial(cafe, created_by or owner)
    return cafe


@transaction.atomic
def purge_cafe(cafe):
    """Permanently delete a cafe and all its records (used only for demo reset / data removal requests)."""
    from apps.floor.models import DiningArea, RestaurantTable
    from apps.inventory.models import Ingredient, PurchaseEntry, RecipeItem
    from apps.menu.models import MenuCategory, MenuProduct
    from apps.orders.models import Order, Payment, Refund

    Refund.objects.filter(cafe=cafe).delete()
    Payment.objects.filter(cafe=cafe).delete()
    Order.objects.filter(cafe=cafe).delete()
    RecipeItem.objects.filter(cafe=cafe).delete()
    PurchaseEntry.objects.filter(cafe=cafe).delete()
    Ingredient.objects.filter(cafe=cafe).delete()
    RestaurantTable.objects.filter(cafe=cafe).delete()
    DiningArea.objects.filter(cafe=cafe).delete()
    MenuProduct.objects.filter(cafe=cafe).delete()
    MenuCategory.objects.filter(cafe=cafe).delete()
    from apps.expenses.models import Expense

    Expense.objects.filter(cafe=cafe).delete()
    CafeMembership.objects.filter(cafe=cafe).delete()
    CafeRole.objects.filter(cafe=cafe).delete()
    cafe.delete()
