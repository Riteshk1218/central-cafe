"""QR / website order alerts: portal alert always, email + WhatsApp only when the cafe admin turns them on."""
import json
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings

from apps.notifications.models import Notification, NotificationPreference, OrderAlertLog
from apps.tenants.models import CafeSettings

from .helpers import add_staff, client_for, make_cafe, setup_menu


class OrderAlertTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("oa-cafe", "pro")
        self.m = setup_menu(self.cafe)
        self.cashier = add_staff(self.cafe, "oa-cashier", "cashier")
        self.cook = add_staff(self.cafe, "oa-cook", "kitchen")
        self.oc = client_for(self.owner, self.cafe)
        self.base = f"/api/public/{self.cafe.slug}"

    def qr_order(self, table="t1", product="pizza", qty=1):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(f"{self.base}/orders/", {"order_type": "dine_in", "table_token": self.m[table].qr_token,
                                                         "items": [{"product": self.m[product].id, "quantity": qty}]},
                                 content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def configure(self, **fields):
        r = self.oc.patch("/api/cafe/settings/", fields, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_portal_alert_always_even_if_user_turned_it_off(self):
        NotificationPreference.objects.create(user=self.owner, kind="new_online_order", in_app=False, email=True)
        o = self.qr_order(qty=2)
        n = Notification.objects.get(user=self.owner, kind="new_online_order")
        self.assertFalse(n.is_read)
        self.assertEqual(n.channels, ["in_app"])
        self.assertIn(f"New QR order #{o['number']}", n.title)
        self.assertIn("Table AC-01", n.title)
        self.assertIn("2 x Paneer Pizza", n.body)
        self.assertTrue(Notification.objects.filter(user=self.cashier, kind="new_online_order").exists())
        self.assertFalse(Notification.objects.filter(user=self.cook, kind="new_online_order").exists())
        # email / WhatsApp are off by default: nothing goes out
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(OrderAlertLog.objects.count(), 0)

    def test_preferences_show_portal_alert_as_locked(self):
        prefs = self.oc.get("/api/me/notifications/preferences/").data
        row = next(p for p in prefs if p["kind"] == "new_online_order")
        self.assertEqual(row, {"kind": "new_online_order", "in_app": True, "email": False, "locked": True})
        self.oc.post("/api/me/notifications/preferences/",
                     {"preferences": [{"kind": "new_online_order", "in_app": False, "email": True}]}, format="json")
        self.assertFalse(NotificationPreference.objects.filter(user=self.owner, kind="new_online_order").exists())

    def test_email_alert_when_enabled(self):
        self.configure(order_alert_email_enabled=True, order_alert_emails="manager@cafe.in; Owner@Cafe.in, manager@cafe.in")
        self.assertEqual(CafeSettings.objects.get(cafe=self.cafe).order_alert_emails, "manager@cafe.in, Owner@Cafe.in")
        o = self.qr_order()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["manager@cafe.in", "Owner@Cafe.in"])
        self.assertIn(f"New QR order #{o['number']}", mail.outbox[0].subject)
        self.assertIn("1 x Paneer Pizza", mail.outbox[0].body)
        self.assertIn(f"/app/orders?open=", mail.outbox[0].body)
        self.assertEqual(OrderAlertLog.objects.filter(channel="email", status="sent").count(), 2)
        # staff do not get a separate per-user email for this event
        self.assertEqual(Notification.objects.get(user=self.owner, kind="new_online_order").channels, ["in_app"])

    def test_whatsapp_console_mode(self):
        self.configure(order_alert_whatsapp_enabled=True, order_alert_whatsapp_numbers="98765 43210, +44 7700 900123")
        self.assertEqual(CafeSettings.objects.get(cafe=self.cafe).order_alert_whatsapp_numbers, "919876543210, 447700900123")
        self.qr_order()
        logs = OrderAlertLog.objects.filter(channel="whatsapp").order_by("recipient")
        self.assertEqual([(lg.recipient, lg.status) for lg in logs], [("447700900123", "sent"), ("919876543210", "sent")])
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(WHATSAPP_PROVIDER="meta", WHATSAPP_ACCESS_TOKEN="tok", WHATSAPP_PHONE_NUMBER_ID="123",
                       WHATSAPP_TEMPLATE_NAME="new_order_alert", WHATSAPP_TEMPLATE_LANG="en")
    def test_whatsapp_meta_template_request(self):
        self.configure(order_alert_whatsapp_enabled=True, order_alert_whatsapp_numbers="919876543210")
        sent = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"{}"

        def fake_urlopen(req, timeout):
            sent.append((req.full_url, req.headers, json.loads(req.data)))
            return Resp()

        with mock.patch("apps.notifications.whatsapp.urllib.request.urlopen", fake_urlopen):
            o = self.qr_order()
        self.assertEqual(len(sent), 1)
        url, headers, body = sent[0]
        self.assertTrue(url.endswith("/123/messages"))
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertEqual(body["to"], "919876543210")
        self.assertEqual(body["template"]["name"], "new_order_alert")
        params = [p["text"] for p in body["template"]["components"][0]["parameters"]]
        self.assertEqual(len(params), 5)
        self.assertIn(f"#{o['number']}", params[1])
        self.assertTrue(all("\n" not in p for p in params))

    @override_settings(WHATSAPP_PROVIDER="meta", WHATSAPP_ACCESS_TOKEN="", WHATSAPP_PHONE_NUMBER_ID="")
    def test_whatsapp_failure_is_logged_and_order_still_succeeds(self):
        self.configure(order_alert_whatsapp_enabled=True, order_alert_whatsapp_numbers="919876543210")
        self.qr_order()
        log = OrderAlertLog.objects.get(channel="whatsapp")
        self.assertEqual(log.status, "failed")
        self.assertIn("not set up", log.error)
        self.assertTrue(Notification.objects.filter(user=self.owner, kind="new_online_order").exists())

    def test_added_items_alert_again_with_new_items_only(self):
        self.configure(order_alert_email_enabled=True, order_alert_emails="m@cafe.in")
        self.qr_order(product="pizza")
        self.qr_order(product="coffee")
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("More items on QR order", mail.outbox[1].subject)
        self.assertIn("1 x Cold Coffee", mail.outbox[1].body)
        self.assertNotIn("Paneer Pizza", mail.outbox[1].body.split("Order total")[0])

    def test_website_orders_follow_include_website_setting(self):
        self.configure(order_alert_email_enabled=True, order_alert_emails="m@cafe.in", order_alert_include_website=False)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(f"{self.base}/orders/", {"order_type": "takeaway", "customer_name": "Asha",
                                                         "customer_phone": "9876543210",
                                                         "items": [{"product": self.m["coffee"].id}]},
                                 content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(Notification.objects.filter(user=self.owner, kind="new_online_order",
                                                    title__contains="website order").exists())

    def test_validation(self):
        r = self.oc.patch("/api/cafe/settings/", {"order_alert_email_enabled": True}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.oc.patch("/api/cafe/settings/", {"order_alert_emails": "not-an-email"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.oc.patch("/api/cafe/settings/", {"order_alert_whatsapp_numbers": "12"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.oc.patch("/api/cafe/settings/", {"order_alert_emails": ",".join(f"a{i}@x.in" for i in range(6))}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_only_settings_managers_can_configure_and_test(self):
        cc = client_for(self.cashier, self.cafe)
        self.assertEqual(cc.patch("/api/cafe/settings/", {"order_alert_email_enabled": False}, format="json").status_code, 403)
        self.assertEqual(cc.post("/api/cafe/order-alerts/test/").status_code, 403)
        self.assertEqual(cc.get("/api/cafe/order-alerts/").status_code, 403)

    def test_send_test_alert_and_log(self):
        self.assertEqual(self.oc.post("/api/cafe/order-alerts/test/").status_code, 400)  # nothing switched on
        self.configure(order_alert_email_enabled=True, order_alert_emails="m@cafe.in",
                       order_alert_whatsapp_enabled=True, order_alert_whatsapp_numbers="919876543210")
        r = self.oc.post("/api/cafe/order-alerts/test/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual({x["channel"] for x in r.data["results"]}, {"email", "whatsapp"})
        self.assertEqual(len(mail.outbox), 1)
        log = self.oc.get("/api/cafe/order-alerts/").data
        self.assertEqual(len(log), 2)
        self.assertTrue(all(x["is_test"] for x in log))
        self.assertEqual(self.oc.get("/api/cafe/settings/").data["whatsapp_provider"], "console")

    def test_other_cafes_never_get_alerts(self):
        other, other_owner = make_cafe("oa-other", "pro")
        CafeSettings.objects.filter(cafe=other).update(order_alert_email_enabled=True, order_alert_emails="x@other.in")
        self.qr_order()
        self.assertFalse(Notification.objects.filter(user=other_owner).exists())
        self.assertEqual(len(mail.outbox), 0)
