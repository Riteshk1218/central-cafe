from decimal import Decimal

from django.db import transaction
from django.db.models import F

from .models import Ingredient, RecipeItem, StockMovement


def move_stock(ingredient, quantity, kind, user=None, reason="", order=None, purchase=None):
    """Change stock atomically and write a ledger row. quantity is signed."""
    with transaction.atomic():
        ing = Ingredient.objects.select_for_update().get(pk=ingredient.pk)
        Ingredient.objects.filter(pk=ing.pk).update(stock_quantity=F("stock_quantity") + Decimal(quantity))
        ing.refresh_from_db()
        return StockMovement.objects.create(cafe=ing.cafe, ingredient=ing, kind=kind, quantity=quantity,
                                            balance_after=ing.stock_quantity, reason=reason[:255], order=order,
                                            purchase=purchase, created_by=user)


def deduct_stock_for_order(order, user=None):
    """Deduct recipe ingredients for a completed order (only for products that have a recipe)."""
    from apps.notifications.services import notify_cafe_permission

    items = list(order.items.filter(is_cancelled=False))
    product_ids = {i.product_id for i in items if i.product_id}
    recipes = list(RecipeItem.objects.filter(cafe=order.cafe, product_id__in=product_ids).select_related("ingredient"))
    if not recipes:
        order.stock_deducted = True
        order.save(update_fields=["stock_deducted"])
        return
    usage = {}
    for item in items:
        for r in recipes:
            if r.product_id != item.product_id:
                continue
            if r.variant_id and r.variant_id != item.variant_id:
                continue
            usage[r.ingredient_id] = usage.get(r.ingredient_id, Decimal("0")) + r.quantity * item.quantity
    for ing_id, qty in usage.items():
        ing = Ingredient.objects.get(pk=ing_id)
        was_low = ing.is_low
        move_stock(ing, -qty, "usage", user, f"Order #{order.number}", order=order)
        ing.refresh_from_db()
        if ing.is_low and not was_low:
            notify_cafe_permission(order.cafe, "inventory.manage", "low_stock", f"Low stock: {ing.name}",
                                   f"{ing.name} is down to {ing.stock_quantity} {ing.unit}.", link="/app/inventory")
    order.stock_deducted = True
    order.save(update_fields=["stock_deducted"])
