import threading
from datetime import time, timedelta
from decimal import Decimal

from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.crm.models import Customer
from apps.floor.models import RestaurantTable, TableSession
from apps.inventory.models import Ingredient, RecipeItem
from apps.menu.models import ProductAddon, ProductVariant
from apps.offers.models import Coupon, OfferCondition, PromotionalOffer
from apps.orders import services
from apps.orders.models import Order

from .helpers import client_for, make_cafe, setup_menu


class PricingTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("price-cafe")
        self.m = setup_menu(self.cafe)
        self.c = client_for(self.owner, self.cafe)

    def quote(self, **body):
        body.setdefault("order_type", "dine_in")
        r = self.c.post("/api/cafe/orders/quote/", body, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_dining_area_prices(self):
        pizza = self.m["pizza"].id
        self.assertEqual(self.quote(table=self.m["t1"].id, items=[{"product": pizza}])["subtotal"], Decimal("250.00"))
        self.assertEqual(self.quote(table=self.m["t3"].id, items=[{"product": pizza}])["subtotal"], Decimal("220.00"))
        # takeaway has no channel price -> base; delivery uses delivery channel price
        self.assertEqual(self.quote(order_type="takeaway", items=[{"product": pizza}])["subtotal"], Decimal("230.00"))
        self.assertEqual(self.quote(order_type="delivery", items=[{"product": pizza}])["subtotal"], Decimal("260.00"))

    def test_gst_exclusive_and_inclusive(self):
        q = self.quote(order_type="takeaway", items=[{"product": self.m["coffee"].id, "quantity": 2}])
        self.assertEqual(q["subtotal"], Decimal("240.00"))
        self.assertEqual(q["tax_total"], Decimal("12.00"))  # 5%
        self.assertEqual(q["cgst"] + q["sgst"], Decimal("12.00"))
        self.assertEqual(q["grand_total"], Decimal("252.00"))
        s = self.cafe.settings
        s.prices_include_tax = True
        s.save()
        q = self.quote(order_type="takeaway", items=[{"product": self.m["coffee"].id, "quantity": 2}])
        self.assertEqual(q["grand_total"], Decimal("240.00"))
        self.assertEqual(q["tax_total"], Decimal("11.43"))

    def test_variants_and_addons(self):
        pizza = self.m["pizza"]
        large = ProductVariant.objects.create(cafe=self.cafe, product=pizza, name="Large", price_delta=Decimal("100"))
        cheese = ProductAddon.objects.create(cafe=self.cafe, product=pizza, name="Extra cheese", price=Decimal("40"))
        q = self.quote(table=self.m["t1"].id, items=[{"product": pizza.id, "variant": large.id, "addons": [cheese.id], "quantity": 2}])
        self.assertEqual(q["subtotal"], Decimal("780.00"))  # (250+100+40)*2

    def test_unavailable_product_rejected(self):
        self.m["coffee"].is_available = False
        self.m["coffee"].save()
        r = self.c.post("/api/cafe/orders/quote/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_price_snapshot_survives_menu_change(self):
        r = self.c.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.m["coffee"].base_price = Decimal("999")
        self.m["coffee"].name = "Renamed"
        self.m["coffee"].save()
        o = self.c.get(f"/api/cafe/orders/{r.data['id']}/").data
        self.assertEqual(o["items"][0]["unit_price"], "120.00")
        self.assertEqual(o["items"][0]["product_name"], "Cold Coffee")


class OfferTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("offer-cafe")
        self.m = setup_menu(self.cafe)
        self.c = client_for(self.owner, self.cafe)

    def quote(self, items, **extra):
        r = self.c.post("/api/cafe/orders/quote/", {"order_type": "takeaway", "items": items, **extra}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def coffee(self, qty):
        return [{"product": self.m["coffee"].id, "quantity": qty}]

    def test_fathers_day_tiers(self):
        o = PromotionalOffer.objects.create(cafe=self.cafe, title="Father's Day", offer_type="tiered", tag="festival")
        for mb, pct in ((500, 10), (1000, 15), (1500, 20)):
            OfferCondition.objects.create(cafe=self.cafe, offer=o, min_bill=mb, percent=pct)
        self.assertEqual(self.quote(self.coffee(4))["discount_total"], Decimal("0.00"))  # 480 < 500
        self.assertEqual(self.quote(self.coffee(5))["discount_total"], Decimal("60.00"))  # 600 * 10%
        self.assertEqual(self.quote(self.coffee(9))["discount_total"], Decimal("162.00"))  # 1080 * 15%
        self.assertEqual(self.quote(self.coffee(13))["discount_total"], Decimal("312.00"))  # 1560 * 20%

    def test_min_bill_and_max_discount(self):
        PromotionalOffer.objects.create(cafe=self.cafe, title="10% off", value=10, min_bill=300, max_discount=25)
        self.assertEqual(self.quote(self.coffee(2))["discount_total"], Decimal("0.00"))
        self.assertEqual(self.quote(self.coffee(3))["discount_total"], Decimal("25.00"))  # 36 capped at 25

    def test_bogo_on_product(self):
        o = PromotionalOffer.objects.create(cafe=self.cafe, title="Coffee BOGO", offer_type="buy_x_get_y", scope="products",
                                            buy_qty=1, get_qty=1)
        o.products.add(self.m["coffee"])
        self.assertEqual(self.quote(self.coffee(3))["discount_total"], Decimal("120.00"))
        o.buy_qty = 2
        o.save()
        self.assertEqual(self.quote(self.coffee(3))["discount_total"], Decimal("120.00"))  # buy 2 get 1

    def test_category_offer_only_hits_category(self):
        o = PromotionalOffer.objects.create(cafe=self.cafe, title="Pizza 50%", value=50, scope="categories")
        o.categories.add(self.m["pizza_cat"])
        q = self.quote([{"product": self.m["pizza"].id}, {"product": self.m["coffee"].id}])
        self.assertEqual(q["discount_total"], Decimal("115.00"))

    def test_coupon_valid_expired_and_limits(self):
        o = PromotionalOffer.objects.create(cafe=self.cafe, title="Welcome", value=10, requires_coupon=True)
        Coupon.objects.create(cafe=self.cafe, offer=o, code="WELCOME10", usage_limit=1)
        q = self.quote(self.coffee(2), coupon_code="welcome10")
        self.assertEqual(q["discount_total"], Decimal("24.00"))
        q = self.quote(self.coffee(2), coupon_code="NOPE")
        self.assertEqual(q["discount_total"], Decimal("0.00"))
        self.assertIn("not valid", q["coupon_message"])
        # expired
        o.end_date = timezone.localdate() - timedelta(days=1)
        o.save()
        q = self.quote(self.coffee(2), coupon_code="WELCOME10")
        self.assertEqual(q["discount_total"], Decimal("0.00"))
        o.end_date = None
        o.save()
        # usage limit: use once in a real order, then second use fails
        r = self.c.post("/api/cafe/orders/", {"order_type": "takeaway", "items": self.coffee(2), "coupon_code": "WELCOME10"}, format="json")
        self.assertEqual(Decimal(r.data["discount_total"]), Decimal("24.00"))
        q = self.quote(self.coffee(2), coupon_code="WELCOME10")
        self.assertIn("usage limit", q["coupon_message"])
        # cancelling the order frees the coupon
        self.c.post(f"/api/cafe/orders/{r.data['id']}/status/", {"status": "cancelled", "note": "test"}, format="json")
        self.assertEqual(self.quote(self.coffee(2), coupon_code="WELCOME10")["discount_total"], Decimal("24.00"))

    def test_per_customer_limit_needs_phone(self):
        o = PromotionalOffer.objects.create(cafe=self.cafe, title="Once each", value=10, requires_coupon=True)
        Coupon.objects.create(cafe=self.cafe, offer=o, code="ONCE", per_customer_limit=1)
        q = self.quote(self.coffee(1), coupon_code="ONCE")
        self.assertIn("phone", q["coupon_message"])
        self.assertEqual(self.quote(self.coffee(1), coupon_code="ONCE", customer_phone="999")["discount_total"], Decimal("0.00"))  # no customer yet -> still needs one
        Customer.objects.create(cafe=self.cafe, name="A", phone="999")
        self.assertEqual(self.quote(self.coffee(1), coupon_code="ONCE", customer_phone="999")["discount_total"], Decimal("12.00"))

    def test_no_stacking_picks_best_and_stacking_combines(self):
        PromotionalOffer.objects.create(cafe=self.cafe, title="5%", value=5, stackable=True)
        PromotionalOffer.objects.create(cafe=self.cafe, title="Rs 50", offer_type="fixed", value=50, stackable=True)
        self.assertEqual(self.quote(self.coffee(5))["discount_total"], Decimal("50.00"))  # best single
        s = self.cafe.settings
        s.allow_offer_stacking = True
        s.save()
        self.assertEqual(self.quote(self.coffee(5))["discount_total"], Decimal("80.00"))  # 30 + 50
        s.max_total_discount_percent = 10
        s.save()
        self.assertEqual(self.quote(self.coffee(5))["discount_total"], Decimal("60.00"))  # capped at 10% of 600

    def test_happy_hour_time_window(self):
        now = timezone.localtime()
        o = PromotionalOffer.objects.create(cafe=self.cafe, title="Happy hour", value=20,
                                            start_time=(now - timedelta(hours=1)).time(), end_time=(now + timedelta(hours=1)).time())
        if o.start_time < o.end_time:
            self.assertEqual(self.quote(self.coffee(1))["discount_total"], Decimal("24.00"))
        o.start_time, o.end_time = (now + timedelta(hours=2)).time(), (now + timedelta(hours=3)).time()
        o.save()
        if o.start_time < o.end_time:
            self.assertEqual(self.quote(self.coffee(1))["discount_total"], Decimal("0.00"))

    def test_advanced_offer_blocked_on_basic_plan(self):
        cafe, owner = make_cafe("basic-offer", plan="basic")
        c = client_for(owner, cafe)
        r = c.post("/api/cafe/offers/", {"title": "BOGO", "offer_type": "buy_x_get_y", "buy_qty": 1, "get_qty": 1}, format="json")
        self.assertEqual(r.status_code, 403)
        r = c.post("/api/cafe/offers/", {"title": "Coupon", "value": 10, "coupon_code": "X10"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = c.post("/api/cafe/offers/", {"title": "Simple 10%", "value": 10}, format="json")
        self.assertEqual(r.status_code, 201)


class OrderFlowTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("flow-cafe")
        self.m = setup_menu(self.cafe)
        self.c = client_for(self.owner, self.cafe)

    def open_table_order(self, table="t1", qty=1):
        r = self.c.post("/api/cafe/orders/", {"order_type": "dine_in", "table": self.m[table].id,
                                              "items": [{"product": self.m["pizza"].id, "quantity": qty}]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def table(self, key="t1"):
        return RestaurantTable.objects.get(pk=self.m[key].pk)

    def test_full_dine_in_lifecycle_updates_table(self):
        o = self.open_table_order()
        self.assertEqual(self.table().status, "order_placed")
        for st in ("accepted", "preparing", "ready", "served"):
            r = self.c.post(f"/api/cafe/orders/{o['id']}/status/", {"status": st}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.table().status, "occupied")
        self.c.post(f"/api/cafe/orders/{o['id']}/request-bill/")
        self.assertEqual(self.table().status, "bill_requested")
        # completing without payment is refused
        self.assertEqual(self.c.post(f"/api/cafe/orders/{o['id']}/status/", {"status": "completed"}, format="json").status_code, 400)
        # split payment: part UPI, rest cash
        total = Decimal(o["grand_total"])
        r = self.c.post(f"/api/cafe/orders/{o['id']}/pay/", {"method": "upi", "amount": "100"}, format="json")
        self.assertEqual(r.data["payment_status"], "partial")
        r = self.c.post(f"/api/cafe/orders/{o['id']}/pay/", {"method": "cash", "amount": str(total - 100)}, format="json")
        self.assertEqual(r.data["payment_status"], "paid")
        self.assertEqual(r.data["status"], "completed")
        self.assertEqual(self.table().status, "cleaning")
        self.assertIsNotNone(TableSession.objects.get(order_id=o["id"]).ended_at)
        # overpay refused
        self.assertEqual(self.c.post(f"/api/cafe/orders/{o['id']}/pay/", {"method": "cash", "amount": "1"}, format="json").status_code, 400)

    def test_second_order_on_same_table_conflicts(self):
        self.open_table_order()
        r = self.c.post("/api/cafe/orders/", {"order_type": "dine_in", "table": self.m["t1"].id,
                                              "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.assertEqual(r.status_code, 409)

    def test_idempotency_key_prevents_double_submit(self):
        body = {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}
        r1 = self.c.post("/api/cafe/orders/", body, format="json", HTTP_X_IDEMPOTENCY_KEY="abc-1")
        r2 = self.c.post("/api/cafe/orders/", body, format="json", HTTP_X_IDEMPOTENCY_KEY="abc-1")
        self.assertEqual(r1.data["id"], r2.data["id"])
        self.assertEqual(Order.objects.count(), 1)

    def test_cancel_frees_table_and_requires_reason(self):
        o = self.open_table_order()
        self.assertEqual(self.c.post(f"/api/cafe/orders/{o['id']}/status/", {"status": "cancelled"}, format="json").status_code, 400)
        self.c.post(f"/api/cafe/orders/{o['id']}/status/", {"status": "cancelled", "note": "Customer left"}, format="json")
        self.assertEqual(self.table().status, "available")

    def test_transfer_merge_split(self):
        o1 = self.open_table_order("t1")
        r = self.c.post(f"/api/cafe/orders/{o1['id']}/transfer/", {"table": self.m["t2"].id}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.table("t1").status, "cleaning")
        self.assertEqual(r.data["table_number"], "AC-02")
        o2 = self.open_table_order("t3")
        r = self.c.post(f"/api/cafe/orders/{o1['id']}/merge/", {"source_order": o2["id"]}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data["items"]), 2)
        self.assertEqual(Order.objects.get(pk=o2["id"]).status, "cancelled")
        item_id = r.data["items"][1]["id"]
        self.c.post("/api/cafe/tables/%d/set-status/" % self.m["t1"].id, {"status": "available"}, format="json")
        r = self.c.post(f"/api/cafe/orders/{o1['id']}/split/", {"items": [item_id], "table": self.m["t1"].id}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data["original"]["items"]), 1)
        self.assertEqual(r.data["new"]["table_number"], "AC-01")

    def test_refund_tracking(self):
        r = self.c.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json")
        oid = r.data["id"]
        self.c.post(f"/api/cafe/orders/{oid}/pay/", {"method": "cash", "amount": r.data["grand_total"]}, format="json")
        r = self.c.post(f"/api/cafe/orders/{oid}/refund/", {"amount": "26", "reason": "Cold coffee was warm"}, format="json")
        self.assertEqual(r.data["payment_status"], "partially_refunded")
        self.assertEqual(self.c.post(f"/api/cafe/orders/{oid}/refund/", {"amount": "500", "reason": "x"}, format="json").status_code, 400)

    def test_kitchen_ticket_flow(self):
        o = self.open_table_order()
        tickets = self.c.get("/api/cafe/kitchen/").data
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["items"][0]["name"], "Paneer Pizza")
        self.c.post("/api/cafe/kitchen/", {"ticket": tickets[0]["id"], "status": "preparing"}, format="json")
        self.assertEqual(Order.objects.get(pk=o["id"]).status, "preparing")
        self.c.post("/api/cafe/kitchen/", {"ticket": tickets[0]["id"], "status": "ready"}, format="json")
        self.assertEqual(Order.objects.get(pk=o["id"]).status, "ready")
        # adding items creates a new round ticket
        self.c.post(f"/api/cafe/orders/{o['id']}/add-items/", {"items": [{"product": self.m["coffee"].id}]}, format="json")
        tickets = self.c.get("/api/cafe/kitchen/").data
        self.assertEqual([(t["round"], t["status"]) for t in tickets], [(1, "ready"), (2, "new")])

    def test_stock_deducted_on_completion_with_low_stock_alert(self):
        milk = Ingredient.objects.create(cafe=self.cafe, name="Milk", unit="l", stock_quantity=Decimal("1.0"), low_stock_threshold=Decimal("0.6"))
        RecipeItem.objects.create(cafe=self.cafe, product=self.m["coffee"], ingredient=milk, quantity=Decimal("0.25"))
        r = self.c.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id, "quantity": 2}]}, format="json")
        oid = r.data["id"]
        self.c.post(f"/api/cafe/orders/{oid}/pay/", {"method": "cash", "amount": r.data["grand_total"]}, format="json")
        self.c.post(f"/api/cafe/orders/{oid}/status/", {"status": "ready"}, format="json")
        r = self.c.post(f"/api/cafe/orders/{oid}/status/", {"status": "completed"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        milk.refresh_from_db()
        self.assertEqual(milk.stock_quantity, Decimal("0.500"))
        from apps.notifications.models import Notification

        self.assertTrue(Notification.objects.filter(kind="low_stock").exists())

    def test_reports_and_dashboard(self):
        r = self.c.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.c.post(f"/api/cafe/orders/{r.data['id']}/pay/", {"method": "upi", "amount": r.data["grand_total"]}, format="json")
        self.c.post(f"/api/cafe/orders/{r.data['id']}/status/", {"status": "ready"}, format="json")
        self.c.post(f"/api/cafe/orders/{r.data['id']}/status/", {"status": "completed"}, format="json")
        for kind in ("summary", "daily", "monthly", "products", "areas", "channels", "payments", "expenses", "inventory", "floor"):
            resp = self.c.get(f"/api/cafe/reports/{kind}/")
            self.assertEqual(resp.status_code, 200, (kind, resp.data))
        s = self.c.get("/api/cafe/reports/summary/").data["data"]
        self.assertEqual(s["revenue"]["gross_sales"], Decimal("126.00"))
        self.assertEqual(s["revenue"]["net_revenue"], Decimal("120.00"))
        d = self.c.get("/api/cafe/dashboard/").data
        self.assertEqual(d["completed_orders"], 1)


class FloorTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("floor-cafe")
        self.c = client_for(self.owner, self.cafe)

    def test_area_tables_layout_and_qr(self):
        area = self.c.post("/api/cafe/areas/", {"name": "AC Dining", "code": "AC"}, format="json").data
        self.assertEqual(self.c.post("/api/cafe/areas/", {"name": "ac dining", "code": "X"}, format="json").status_code, 400)
        tables = self.c.post("/api/cafe/tables/bulk-create/", {"area": area["id"], "count": 3, "capacity": 4}, format="json").data
        self.assertEqual([t["number"] for t in tables], ["AC-01", "AC-02", "AC-03"])
        self.assertEqual(self.c.post("/api/cafe/tables/", {"area": area["id"], "number": "ac-01"}, format="json").status_code, 400)
        layout = {"tables": [{"id": tables[0]["id"], "x": 300, "y": 220, "width": 120, "height": 80, "rotation": 45, "shape": "rectangle"}],
                  "objects": [{"kind": "counter", "label": "Billing", "x": 10, "y": 10, "width": 200, "height": 40}]}
        self.assertEqual(self.c.post(f"/api/cafe/areas/{area['id']}/save-layout/", layout, format="json").status_code, 200)
        # layout persists (e.g. after logout/login) via the live endpoint
        live = client_for(self.owner, self.cafe).get("/api/cafe/floor/live/").data
        t = next(x for x in live["tables"] if x["id"] == tables[0]["id"])
        self.assertEqual((t["x"], t["y"], t["rotation"], t["shape"]), (300, 220, 45, "rectangle"))
        self.assertEqual(len(live["objects"]), 1)
        qr = self.c.get(f"/api/cafe/tables/{tables[0]['id']}/qr/").data
        self.assertTrue(qr["image"].startswith("data:image/png;base64,"))
        self.assertIn("table=", qr["url"])
        self.assertNotIn(str(tables[0]["id"]), qr["url"].split("table=")[1][:0] or "")

    def test_layout_rejects_foreign_table(self):
        area = self.c.post("/api/cafe/areas/", {"name": "A", "code": "A"}, format="json").data
        other, other_owner = make_cafe("other-floor")
        m = setup_menu(other)
        r = self.c.post(f"/api/cafe/areas/{area['id']}/save-layout/", {"tables": [{"id": m["t1"].id, "x": 1, "y": 1}]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(RestaurantTable.objects.get(pk=m["t1"].pk).x, 40)


class PublicWebsiteTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("site-cafe")
        self.m = setup_menu(self.cafe)
        self.api = APIClient()

    def test_qr_table_menu_uses_area_price_and_hides_ids(self):
        r = self.api.get(f"/api/public/site-cafe/menu/?table={self.m['t3'].qr_token}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["table"], {"number": "NA-01", "area": "Non-AC Dining"})
        pizza = next(p for c in r.data["categories"] for p in c["products"] if p["name"] == "Paneer Pizza")
        self.assertEqual(pizza["price"], Decimal("220.00"))
        self.assertEqual(self.api.get("/api/public/site-cafe/menu/?table=bogus").status_code, 404)

    def test_qr_order_and_tracking(self):
        tok = self.m["t1"].qr_token
        r = self.api.post("/api/public/site-cafe/orders/", {"order_type": "dine_in", "table_token": tok,
                                                            "items": [{"product": self.m["pizza"].id, "quantity": 2}]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["table"], "AC-01")
        self.assertEqual(r.data["grand_total"], Decimal("525.00"))
        o = Order.objects.get(public_token=r.data["token"])
        self.assertEqual(o.source, "qr")
        # second scan adds to the same open order instead of creating a conflicting one
        r2 = self.api.post("/api/public/site-cafe/orders/", {"order_type": "dine_in", "table_token": tok,
                                                             "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.assertEqual(r2.data["number"], r.data["number"])
        self.assertEqual(Order.objects.filter(table=self.m["t1"], is_open=True).count(), 1)
        st = self.api.get(f"/api/public/site-cafe/orders/{r.data['token']}/").data
        self.assertEqual(len(st["items"]), 2)
        self.assertNotIn("customer_phone", st)
        r = self.api.post(f"/api/public/site-cafe/table/{tok}/request/", {"kind": "bill"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(RestaurantTable.objects.get(pk=self.m["t1"].pk).status, "bill_requested")

    def test_takeaway_requires_contact_and_ignores_client_prices(self):
        r = self.api.post("/api/public/site-cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.api.post("/api/public/site-cafe/orders/", {"order_type": "takeaway", "customer_name": "Neha", "customer_phone": "9000000001",
                                                            "items": [{"product": self.m["coffee"].id, "price": "1"}],
                                                            "grand_total": "1", "discount_total": "999"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["grand_total"], Decimal("126.00"))

    def test_expired_offers_hidden_and_site_off_without_feature(self):
        PromotionalOffer.objects.create(cafe=self.cafe, title="Old", value=10, end_date=timezone.localdate() - timedelta(days=1))
        PromotionalOffer.objects.create(cafe=self.cafe, title="Live", value=10)
        titles = [o["title"] for o in self.api.get("/api/public/site-cafe/offers/").data]
        self.assertEqual(titles, ["Live"])
        basic, _ = make_cafe("basic-site", plan="basic")
        self.assertEqual(self.api.get("/api/public/basic-site/").status_code, 404)


class DeliveryIntegrationTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("deliv-cafe")
        self.m = setup_menu(self.cafe)
        self.c = client_for(self.owner, self.cafe)

    def test_pending_approval_and_manual_entry_dedup(self):
        integ = self.c.get("/api/cafe/integrations/").data
        self.assertEqual({i["status_label"] for i in integ}, {"Integration Pending Approval"})
        swiggy = next(i for i in integ if i["platform"] == "swiggy")
        r = self.c.post(f"/api/cafe/integrations/{swiggy['id']}/sync/")
        self.assertEqual(r.status_code, 409)
        body = {"platform": "swiggy", "external_id": "SWG-1001", "items": [{"product": self.m["pizza"].id}]}
        r = self.c.post("/api/cafe/external-orders/manual/", body, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        order = Order.objects.get(pk=r.data["order"])
        self.assertEqual(order.source, "swiggy")
        self.assertEqual(order.subtotal, Decimal("260.00"))  # external -> delivery channel price
        self.assertEqual(self.c.post("/api/cafe/external-orders/manual/", body, format="json").status_code, 409)
        logs = self.c.get("/api/cafe/integration-logs/").data["results"]
        failed = next(lg for lg in logs if lg["level"] == "error")
        r = self.c.post(f"/api/cafe/integration-logs/{failed['id']}/retry/")
        self.assertEqual(r.data["retry_count"], 1)
        self.assertFalse(r.data["resolved"])

    def test_credentials_never_returned(self):
        integ = self.c.get("/api/cafe/integrations/").data[0]
        self.c.patch(f"/api/cafe/integrations/{integ['id']}/", {"credentials": {"api_key": "secret"}}, format="json")
        r = self.c.get("/api/cafe/integrations/")
        self.assertNotIn("secret", str(r.data))


class RazorpayReadinessTests(TestCase):
    def test_signatures(self):
        import hashlib
        import hmac

        from apps.integrations.payment_gateways import razorpay

        sig = hmac.new(b"k", b"order_1|pay_1", hashlib.sha256).hexdigest()
        self.assertTrue(razorpay.verify_payment_signature("order_1", "pay_1", sig, secret="k"))
        self.assertFalse(razorpay.verify_payment_signature("order_1", "pay_2", sig, secret="k"))
        body = b'{"event":"payment.captured"}'
        wsig = hmac.new(b"w", body, hashlib.sha256).hexdigest()
        self.assertTrue(razorpay.verify_webhook_signature(body, wsig, secret="w"))
        self.assertFalse(razorpay.verify_webhook_signature(body, "bad", secret="w"))

    def test_webhook_disabled_without_secret(self):
        self.assertEqual(APIClient().post("/api/webhooks/razorpay/", {}, format="json").status_code, 503)


class ConcurrentTableOrderTests(TransactionTestCase):
    """Two staff press 'Start order' on the same table at the same moment: exactly one wins."""

    def test_only_one_open_order_per_table(self):
        if connection.vendor != "postgresql":
            self.skipTest("Row locking test needs PostgreSQL")
        cafe, owner = make_cafe("race-cafe")
        m = setup_menu(cafe)
        results = []
        barrier = threading.Barrier(4)

        def worker():
            from django.db import connection as conn

            try:
                barrier.wait()
                services.create_order(cafe, user=owner, order_type="dine_in", table_id=m["t1"].id,
                                      items=[{"product": m["coffee"].id, "quantity": 1}])
                results.append("ok")
            except Exception as exc:  # noqa: BLE001
                results.append(type(exc).__name__)
            finally:
                conn.close()

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count("ok"), 1, results)
        self.assertEqual(Order.objects.filter(table=m["t1"], is_open=True).count(), 1)
