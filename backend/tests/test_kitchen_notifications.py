"""Kitchen gets notified of new orders; owner and the order's waiter hear when the kitchen starts and finishes."""
from django.core import mail
from django.test import TestCase

from apps.notifications.models import Notification
from apps.tenants.models import CafeMembership

from .helpers import add_staff, client_for, make_cafe, setup_menu


class KitchenNotificationTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("kn-cafe", "pro")
        self.m = setup_menu(self.cafe)
        self.cook = add_staff(self.cafe, "kn-cook", "kitchen")
        self.waiter = add_staff(self.cafe, "kn-waiter", "waiter")
        self.cashier = add_staff(self.cafe, "kn-cashier", "cashier")
        self.other_cafe, self.other_owner = make_cafe("kn-other", "pro")
        self.wc = client_for(self.waiter, self.cafe)
        self.kc = client_for(self.cook, self.cafe)

    def kinds(self, user):
        return list(Notification.objects.filter(user=user).values_list("kind", flat=True).order_by("id"))

    def test_full_flow(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.wc.post("/api/cafe/orders/", {"order_type": "dine_in", "table": self.m["t1"].id,
                                                   "items": [{"product": self.m["pizza"].id, "quantity": 2}]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        n = Notification.objects.get(user=self.cook, kind="kitchen_order")
        self.assertIn(f"#{r.data['number']}", n.title)
        self.assertIn("AC-01", n.title)
        self.assertIn("2 x Paneer Pizza", n.body)
        self.assertEqual(n.cafe_id, self.cafe.id)
        self.assertNotIn("kitchen_order", self.kinds(self.waiter))   # the waiter who placed it is not pinged
        self.assertEqual(self.kinds(self.cashier), [])               # cashier has no kitchen permission
        self.assertEqual(self.kinds(self.other_owner), [])           # other cafes never see it
        self.assertEqual(len(mail.outbox), 0)                        # kitchen events are in-app only by default

        ticket = self.kc.get("/api/cafe/kitchen/").data[0]["id"]
        with self.captureOnCommitCallbacks(execute=True):
            self.kc.post("/api/cafe/kitchen/", {"ticket": ticket, "status": "preparing"}, format="json")
        with self.captureOnCommitCallbacks(execute=True):
            self.kc.post("/api/cafe/kitchen/", {"ticket": ticket, "status": "ready"}, format="json")
            # pressing ready twice does not notify twice
            self.kc.post("/api/cafe/kitchen/", {"ticket": ticket, "status": "ready"}, format="json")
        self.assertEqual(self.kinds(self.owner).count("order_preparing"), 1)
        self.assertEqual(self.kinds(self.owner).count("order_ready"), 1)
        self.assertIn("ready to serve", Notification.objects.get(user=self.owner, kind="order_ready").title)
        self.assertIn("order_ready", self.kinds(self.waiter))        # waiter who placed the order
        self.assertNotIn("order_ready", self.kinds(self.cook))       # the cook who pressed it
        self.assertEqual(self.kinds(self.other_owner), [])

    def test_added_items_notify_kitchen_with_round(self):
        with self.captureOnCommitCallbacks(execute=True):
            o = self.wc.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json").data
            self.wc.post(f"/api/cafe/orders/{o['id']}/add-items/", {"items": [{"product": self.m["pizza"].id}]}, format="json")
        titles = list(Notification.objects.filter(user=self.cook, kind="kitchen_order").values_list("title", flat=True))
        self.assertEqual(len(titles), 2)
        self.assertTrue(any("round 2" in t for t in titles))

    def test_preferences_can_turn_off(self):
        self.kc.post("/api/me/notifications/preferences/", {"preferences": [{"kind": "kitchen_order", "in_app": False, "email": False}]}, format="json")
        with self.captureOnCommitCallbacks(execute=True):
            self.wc.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.m["coffee"].id}]}, format="json")
        self.assertEqual(self.kinds(self.cook), [])
        prefs = {p["kind"]: p for p in self.kc.get("/api/me/notifications/preferences/").data}
        self.assertFalse(prefs["order_ready"]["email"])  # in-app only by default

    def test_failed_order_sends_nothing(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.wc.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": 999999}]}, format="json")
        self.assertGreaterEqual(r.status_code, 400)
        self.assertEqual(self.kinds(self.cook), [])
