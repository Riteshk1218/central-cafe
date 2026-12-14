"""Create demo data for local development.

    python manage.py seed_demo            # super admin + 2 demo cafes
    python manage.py seed_demo --reset    # delete the demo cafes first

Logins (change them after first login):
    Super admin : admin / Admin@12345
    Cafe owner  : owner@urbanbrew.local / Owner@12345   (cafe: urban-brew, Pro plan)
    Cashier     : ub-cashier / Staff@12345
    Waiter      : ub-waiter / Staff@12345
    Kitchen     : ub-kitchen / Staff@12345
    Cafe owner 2: owner@chaipoint.local / Owner@12345  (cafe: chai-corner, Basic plan)
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.floor.models import DiningArea, FloorObject, RestaurantTable
from apps.inventory.models import Ingredient, RecipeItem, Supplier
from apps.menu.models import ChannelPrice, DiningAreaPrice, MenuCategory, MenuProduct, ProductAddon, ProductVariant
from apps.offers.models import Coupon, OfferCondition, PromotionalOffer
from apps.orders import services as order_services
from apps.subscriptions.models import SubscriptionPlan
from apps.subscriptions.services import admin_change_plan
from apps.tenants.models import Cafe, CafeMembership, CafeRole
from apps.tenants.services import create_cafe

User = get_user_model()

MENU = {
    "Pizza": [("Paneer Pizza", "veg", 230, "Cottage cheese, capsicum, onion"), ("Margherita", "veg", 199, "Classic cheese and basil"),
              ("Chicken Tikka Pizza", "non_veg", 289, "Smoky chicken tikka")],
    "Burger": [("Veg Burger", "veg", 129, "Crispy veg patty"), ("Chicken Burger", "non_veg", 169, "Grilled chicken")],
    "Sandwich": [("Grilled Cheese Sandwich", "veg", 119, "Three cheese"), ("Club Sandwich", "egg", 159, "Egg, veggies, mayo")],
    "Chinese": [("Veg Hakka Noodles", "veg", 149, "Wok tossed"), ("Chilli Paneer", "veg", 189, "Dry or gravy")],
    "South Indian": [("Masala Dosa", "veg", 99, "With sambar and chutney"), ("Idli Vada", "veg", 79, "2 idli, 1 vada")],
    "Beverages": [("Cold Coffee", "veg", 120, "Thick and creamy"), ("Masala Chai", "veg", 40, "Freshly brewed"),
                  ("Fresh Lime Soda", "veg", 70, "Sweet or salted")],
    "Desserts": [("Chocolate Brownie", "egg", 110, "Served warm"), ("Gulab Jamun", "veg", 60, "2 pieces")],
}


class Command(BaseCommand):
    help = "Seed demo data (super admin + demo cafes)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            from apps.tenants.services import purge_cafe

            for c in Cafe.objects.filter(slug__in=["urban-brew", "chai-corner"]):
                purge_cafe(c)
        admin, created = User.objects.get_or_create(username="admin", defaults={
            "email": "admin@centralcafe.local", "full_name": "Platform Admin", "is_platform_admin": True,
            "is_staff": True, "is_superuser": True})
        if created:
            admin.set_password("Admin@12345")
            admin.save()
        if Cafe.objects.filter(slug="urban-brew").exists():
            self.stdout.write(self.style.WARNING("Demo cafes already exist. Use --reset to recreate."))
            return
        self.build_cafe("urban-brew", "Urban Brew Cafe", "owner@urbanbrew.local", "Rohan Mehta", "pro", full=True)
        self.build_cafe("chai-corner", "Chai Corner", "owner@chaipoint.local", "Priya Singh", "basic", full=False)
        self.stdout.write(self.style.SUCCESS("Demo data ready. See the docstring of seed_demo.py for logins."))

    def user(self, username, email, name, password):
        u = User.objects.filter(username=username).first()
        if not u:
            u = User.objects.create_user(username=username, email=email, password=password, full_name=name)
        return u

    def build_cafe(self, slug, name, email, owner_name, plan_code, full):
        owner = self.user(email.split("@")[0] + "-" + slug[:4], email, owner_name, "Owner@12345")
        cafe = create_cafe(name=name, slug=slug, owner=owner, email=email, phone="9876500000", city="Pune",
                           address="12 FC Road")
        admin_change_plan(cafe, SubscriptionPlan.objects.get(code=plan_code), timezone.localdate() + timedelta(days=24), None,
                          note="Demo")
        s = cafe.settings
        s.tagline = "Fresh coffee, wood-fired pizza, good company"
        s.about = "A friendly neighbourhood cafe. Open every day."
        s.opening_hours = {"Mon-Fri": "8:00 AM - 11:00 PM", "Sat-Sun": "9:00 AM - 11:30 PM"}
        s.social_links = {"instagram": "https://instagram.com/", "facebook": "https://facebook.com/"}
        s.accepts_delivery = True
        s.delivery_fee = Decimal("30")
        s.save()

        areas = [("AC Dining", "AC", "#dbeafe"), ("Non-AC Dining", "NA", "#dcfce7"), ("Outdoor", "OT", "#fef3c7")]
        if not full:
            areas = areas[:2]
        area_objs = []
        for i, (an, code, color) in enumerate(areas):
            a = DiningArea.objects.create(cafe=cafe, name=an, code=code, color=color, sort_order=i)
            area_objs.append(a)
            n = 6 if full else 4
            for t in range(n):
                shape = ["square", "round", "rectangle"][t % 3]
                RestaurantTable.objects.create(cafe=cafe, area=a, number=f"{code}-{t + 1:02d}", capacity=[4, 2, 6][t % 3],
                                               shape=shape, x=60 + (t % 3) * 220, y=90 + (t // 3) * 200,
                                               width=140 if shape == "rectangle" else 100, height=90 if shape == "rectangle" else 100)
            FloorObject.objects.create(cafe=cafe, area=a, kind="entrance", label="Entrance", x=20, y=560, width=140, height=40)
            if i == 0:
                FloorObject.objects.create(cafe=cafe, area=a, kind="counter", label="Billing counter", x=700, y=20, width=220, height=50)

        products = {}
        for ci, (cat, items) in enumerate(MENU.items()):
            c = MenuCategory.objects.create(cafe=cafe, name=cat, sort_order=ci)
            for name, ft, price, desc in items:
                p = MenuProduct.objects.create(cafe=cafe, category=c, name=name, food_type=ft, base_price=price, description=desc,
                                               is_popular=name in ("Paneer Pizza", "Cold Coffee", "Masala Dosa"),
                                               is_featured=name in ("Paneer Pizza", "Chocolate Brownie"))
                products[name] = p
        pz = products["Paneer Pizza"]
        DiningAreaPrice.objects.create(cafe=cafe, product=pz, area=area_objs[0], price=250)
        DiningAreaPrice.objects.create(cafe=cafe, product=pz, area=area_objs[1], price=220)
        if full:
            DiningAreaPrice.objects.create(cafe=cafe, product=pz, area=area_objs[2], price=230)
        ChannelPrice.objects.create(cafe=cafe, product=pz, channel="external", price=269)
        for pname in ("Paneer Pizza", "Margherita", "Chicken Tikka Pizza"):
            ProductVariant.objects.create(cafe=cafe, product=products[pname], name="Regular", price_delta=0, is_default=True)
            ProductVariant.objects.create(cafe=cafe, product=products[pname], name="Large", price_delta=120)
            ProductAddon.objects.create(cafe=cafe, product=products[pname], name="Extra cheese", price=40)
            ProductAddon.objects.create(cafe=cafe, product=products[pname], name="Jalapenos", price=25)
        ProductAddon.objects.create(cafe=cafe, product=products["Cold Coffee"], name="Ice cream scoop", price=30)

        roles = {r.key: r for r in CafeRole.objects.filter(cafe=cafe)}
        if full:
            for key, label in (("cashier", "Cashier"), ("waiter", "Waiter"), ("kitchen", "Kitchen")):
                u = self.user(f"ub-{key}", "", f"Demo {label}", "Staff@12345")
                CafeMembership.objects.create(cafe=cafe, user=u, role=roles[key], designation=label)

            father = PromotionalOffer.objects.create(cafe=cafe, title="Father's Day Special", tag="festival", offer_type="tiered",
                                                     description="10% off on Rs 500+, 15% on Rs 1000+, 20% on Rs 1500+",
                                                     priority=5)
            for mb, pct in ((500, 10), (1000, 15), (1500, 20)):
                OfferCondition.objects.create(cafe=cafe, offer=father, min_bill=mb, percent=pct)
            for code, title, kind, val, minb in (("WELCOME10", "Welcome 10% off", "percentage", 10, 0),
                                                ("CAFE100", "Rs 100 off on Rs 799+", "fixed", 100, 799),
                                                ("WEEKEND15", "Weekend 15% off", "percentage", 15, 300)):
                o = PromotionalOffer.objects.create(cafe=cafe, title=title, tag="coupon", offer_type=kind, value=val,
                                                    min_bill=minb, requires_coupon=True, max_discount=200,
                                                    days_of_week=[5, 6] if code == "WEEKEND15" else [])
                Coupon.objects.create(cafe=cafe, offer=o, code=code, per_customer_limit=1 if code == "WELCOME10" else None)
            pizza50 = PromotionalOffer.objects.create(cafe=cafe, title="Pizza 50 off", tag="coupon", offer_type="fixed", value=50,
                                                      scope="categories", requires_coupon=True)
            pizza50.categories.add(MenuCategory.objects.get(cafe=cafe, name="Pizza"))
            Coupon.objects.create(cafe=cafe, offer=pizza50, code="PIZZA50")
            bogo = PromotionalOffer.objects.create(cafe=cafe, title="Chai: Buy 2 Get 1", offer_type="buy_x_get_y", scope="products",
                                                   buy_qty=2, get_qty=1, tag="happy_hour")
            bogo.products.add(products["Masala Chai"])

            sup = Supplier.objects.create(cafe=cafe, name="Fresh Dairy Co", phone="9800000001")
            milk = Ingredient.objects.create(cafe=cafe, name="Milk", unit="l", stock_quantity=20, low_stock_threshold=5, cost_per_unit=56, default_supplier=sup)
            coffee = Ingredient.objects.create(cafe=cafe, name="Coffee powder", unit="kg", stock_quantity=Decimal("1.2"), low_stock_threshold=1, cost_per_unit=900)
            paneer = Ingredient.objects.create(cafe=cafe, name="Paneer", unit="kg", stock_quantity=3, low_stock_threshold=1, cost_per_unit=380, default_supplier=sup)
            RecipeItem.objects.create(cafe=cafe, product=products["Cold Coffee"], ingredient=milk, quantity=Decimal("0.25"))
            RecipeItem.objects.create(cafe=cafe, product=products["Cold Coffee"], ingredient=coffee, quantity=Decimal("0.015"))
            RecipeItem.objects.create(cafe=cafe, product=pz, ingredient=paneer, quantity=Decimal("0.1"))

            # a few completed orders for reports + some live tables
            tables = list(RestaurantTable.objects.filter(cafe=cafe).order_by("id"))
            for i in range(8):
                o = order_services.create_order(cafe, user=owner, order_type="takeaway" if i % 3 else "dine_in",
                                                table_id=tables[i].id if i % 3 == 0 else None,
                                                items=[{"product": pz.id, "quantity": 1 + i % 2},
                                                       {"product": products["Cold Coffee"].id, "quantity": 2}])
                order_services.change_status(o, "ready", owner)
                order_services.record_payment(o, ["cash", "upi", "card"][i % 3], o.grand_total, user=owner)
                if o.status != "completed":
                    order_services.change_status(o, "completed", owner)
            for t in tables:
                if t.status == "cleaning":
                    order_services.set_table_status(t, "available")
            live = order_services.create_order(cafe, user=owner, table_id=tables[1].id, guests=2,
                                               items=[{"product": products["Masala Dosa"].id, "quantity": 2},
                                                      {"product": products["Masala Chai"].id, "quantity": 3}])
            order_services.change_status(live, "preparing", owner)
            o2 = order_services.create_order(cafe, user=owner, table_id=tables[2].id,
                                             items=[{"product": products["Veg Burger"].id, "quantity": 2}])
            for st in ("ready", "served"):
                order_services.change_status(o2, st, owner)
            order_services.request_bill(o2)
            order_services.set_table_status(tables[3], "reserved")
            order_services.set_table_status(tables[4], "cleaning")
        else:
            PromotionalOffer.objects.create(cafe=cafe, title="Flat 5% on all orders", value=5)
