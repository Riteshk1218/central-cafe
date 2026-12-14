from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.floor.models import DiningArea, RestaurantTable
from apps.menu.models import MenuCategory, MenuProduct
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.services import admin_change_plan
from apps.tenants.models import CafeMembership, CafeRole
from apps.tenants.services import create_cafe

User = get_user_model()


def make_user(username, password="Str0ng!Pass123", **extra):
    return User.objects.create_user(username=username, password=password, email=extra.pop("email", f"{username}@example.com"), **extra)


def make_cafe(slug="cafe-a", plan="pro", owner=None):
    owner = owner or make_user(f"owner-{slug}")
    cafe = create_cafe(name=slug.replace("-", " ").title(), slug=slug, owner=owner)
    if plan:
        from django.utils import timezone
        from datetime import timedelta

        admin_change_plan(cafe, SubscriptionPlan.objects.get(code=plan), timezone.localdate() + timedelta(days=30), None)
    cafe.refresh_from_db()
    return cafe, owner


def client_for(user, cafe=None):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}",
                  **({"HTTP_X_CAFE": cafe.slug} if cafe else {}))
    return c


def add_staff(cafe, username, role_key):
    user = make_user(username)
    CafeMembership.objects.create(cafe=cafe, user=user, role=CafeRole.objects.get(cafe=cafe, key=role_key))
    return user


def setup_menu(cafe):
    """AC + Non-AC areas, 2 tables each, Pizza category with Paneer Pizza (area prices) and Cold Coffee."""
    ac = DiningArea.objects.create(cafe=cafe, name="AC Dining", code="AC")
    na = DiningArea.objects.create(cafe=cafe, name="Non-AC Dining", code="NA")
    t1 = RestaurantTable.objects.create(cafe=cafe, area=ac, number="AC-01", capacity=4)
    t2 = RestaurantTable.objects.create(cafe=cafe, area=ac, number="AC-02", capacity=2)
    t3 = RestaurantTable.objects.create(cafe=cafe, area=na, number="NA-01", capacity=4)
    pizza_cat = MenuCategory.objects.create(cafe=cafe, name="Pizza")
    bev = MenuCategory.objects.create(cafe=cafe, name="Beverages")
    pizza = MenuProduct.objects.create(cafe=cafe, category=pizza_cat, name="Paneer Pizza", base_price=Decimal("230"))
    pizza.area_prices.create(cafe=cafe, area=ac, price=Decimal("250"))
    pizza.area_prices.create(cafe=cafe, area=na, price=Decimal("220"))
    pizza.channel_prices.create(cafe=cafe, channel="delivery", price=Decimal("260"))
    coffee = MenuProduct.objects.create(cafe=cafe, category=bev, name="Cold Coffee", base_price=Decimal("120"))
    return {"ac": ac, "na": na, "t1": t1, "t2": t2, "t3": t3, "pizza_cat": pizza_cat, "bev": bev, "pizza": pizza,
            "coffee": coffee}
