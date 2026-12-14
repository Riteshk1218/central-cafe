from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone

from apps.floor.models import DiningArea, RestaurantTable
from apps.notifications.models import Notification
from apps.subscriptions.models import CafeSubscription, Invoice, PaymentTransaction, SubscriptionHistory, SubscriptionPlan
from apps.subscriptions.services import get_entitlements, run_renewal_reminders, subscription_state

from .helpers import client_for, make_cafe, make_user

def _png_bytes():
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, format="PNG")
    return buf.getvalue()


PNG = _png_bytes()


def png(name="proof.png"):
    return SimpleUploadedFile(name, PNG, content_type="image/png")


class PlanLimitTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("limit-cafe", plan="basic")  # basic: 2 areas, 10 tables, no inventory
        self.c = client_for(self.owner, self.cafe)

    def test_table_limit_shows_upgrade_message(self):
        area = self.c.post("/api/cafe/areas/", {"name": "Main", "code": "M"}, format="json").data
        r = self.c.post("/api/cafe/tables/bulk-create/", {"area": area["id"], "count": 10}, format="json")
        self.assertEqual(r.status_code, 201)
        r = self.c.post("/api/cafe/tables/", {"area": area["id"], "number": "M-99", "capacity": 2}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code"], "upgrade_required")
        self.assertIn("limit of 10", r.data["detail"])

    def test_area_limit(self):
        for i in range(2):
            self.assertEqual(self.c.post("/api/cafe/areas/", {"name": f"A{i}", "code": f"A{i}"}, format="json").status_code, 201)
        self.assertEqual(self.c.post("/api/cafe/areas/", {"name": "A3", "code": "A3"}, format="json").status_code, 403)

    def test_feature_not_in_plan(self):
        r = self.c.get("/api/cafe/ingredients/")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["feature"], "inventory")
        ctx = self.c.get("/api/cafe/context/").data
        inv = next(m for m in ctx["modules"] if m["key"] == "inventory")
        self.assertTrue(inv["locked"])

    def test_plan_edit_by_admin_changes_entitlements(self):
        basic = SubscriptionPlan.objects.get(code="basic")
        admin = make_user("boss", is_platform_admin=True)
        r = client_for(admin).patch(f"/api/admin/plans/{basic.id}/", {"features_input": {"inventory": True, "max_tables": None},
                                                                     "price_monthly": "599"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        ent = get_entitlements(self.cafe)
        self.assertTrue(ent["inventory"])
        self.assertIsNone(ent["max_tables"])
        self.assertEqual(self.c.get("/api/cafe/ingredients/").status_code, 200)


class ManualPaymentTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("pay-cafe", plan=None)  # trial
        self.admin = make_user("platform", is_platform_admin=True)
        self.c = client_for(self.owner, self.cafe)
        self.pro = SubscriptionPlan.objects.get(code="pro")

    def submit(self, utr="UTR123456", **extra):
        data = {"plan": self.pro.id, "months": 1, "amount": "1999", "method": "upi", "utr": utr,
                "payment_date": timezone.localdate().isoformat(), "proof": png(), **extra}
        return self.c.post("/api/cafe/subscription/payments/", data, format="multipart")

    def test_submission_does_not_activate_until_approved(self):
        r = self.submit()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["status"], "pending")
        self.assertEqual(subscription_state(self.cafe).status, "trial")
        self.assertTrue(Notification.objects.filter(user=self.admin, kind="payment_submitted").exists())

    def test_upi_requires_utr_and_proof(self):
        r = self.c.post("/api/cafe/subscription/payments/", {"plan": self.pro.id, "amount": "1999", "method": "upi",
                                                             "payment_date": "2026-01-01"}, format="multipart")
        self.assertEqual(r.status_code, 400)

    def test_duplicate_utr_rejected(self):
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.submit().status_code, 409)

    def test_bad_proof_file_rejected(self):
        bad = SimpleUploadedFile("proof.png", b"not an image", content_type="image/png")
        r = self.submit(utr="UTR999", proof=bad)
        self.assertEqual(r.status_code, 400)

    def test_approve_activates_plan_invoice_history_notification(self):
        pid = self.submit().data["id"]
        r = client_for(self.admin).post(f"/api/admin/payments/{pid}/approve/", {}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        sub = CafeSubscription.objects.get(cafe=self.cafe)
        self.assertEqual(sub.status, "active")
        self.assertEqual(sub.plan, self.pro)
        self.assertEqual(sub.start_date, timezone.localdate())
        self.assertGreater(sub.end_date, timezone.localdate() + timedelta(days=27))
        inv = Invoice.objects.get(payment_id=pid)
        self.assertEqual(inv.total, 1999)
        self.assertTrue(inv.number.startswith("CC-"))
        self.assertTrue(SubscriptionHistory.objects.filter(cafe=self.cafe, event="activated").exists())
        self.assertTrue(Notification.objects.filter(user=self.owner, kind="payment_approved").exists())
        # second approval is refused
        self.assertEqual(client_for(self.admin).post(f"/api/admin/payments/{pid}/approve/").status_code, 400)

    def test_renewal_extends_from_current_end(self):
        pid = self.submit().data["id"]
        client_for(self.admin).post(f"/api/admin/payments/{pid}/approve/")
        end1 = CafeSubscription.objects.get(cafe=self.cafe).end_date
        pid2 = self.submit(utr="UTR2").data["id"]
        client_for(self.admin).post(f"/api/admin/payments/{pid2}/approve/")
        sub = CafeSubscription.objects.get(cafe=self.cafe)
        self.assertGreater(sub.end_date, end1 + timedelta(days=27))
        self.assertTrue(SubscriptionHistory.objects.filter(cafe=self.cafe, event="renewed").exists())

    def test_reject_requires_reason_and_notifies(self):
        pid = self.submit().data["id"]
        a = client_for(self.admin)
        self.assertEqual(a.post(f"/api/admin/payments/{pid}/reject/", {}, format="json").status_code, 400)
        r = a.post(f"/api/admin/payments/{pid}/reject/", {"reason": "UTR not found in bank statement"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(PaymentTransaction.objects.get(pk=pid).status, "rejected")
        self.assertEqual(subscription_state(self.cafe).status, "trial")
        self.assertTrue(Notification.objects.filter(user=self.owner, kind="payment_rejected").exists())

    def test_other_cafe_cannot_download_proof(self):
        pid = self.submit().data["id"]
        proof_id = PaymentTransaction.objects.get(pk=pid).proofs.first().id
        self.assertEqual(self.c.get(f"/api/cafe/subscription/proofs/{proof_id}/").status_code, 200)
        other, other_owner = make_cafe("other-pay")
        self.assertEqual(client_for(other_owner, other).get(f"/api/cafe/subscription/proofs/{proof_id}/").status_code, 404)
        self.assertEqual(client_for(self.admin).get(f"/api/admin/payment-proofs/{proof_id}/").status_code, 200)


class ExpiryReminderTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("exp-cafe", plan="standard")
        self.admin = make_user("platform2", is_platform_admin=True)
        self.sub = CafeSubscription.objects.get(cafe=self.cafe)

    def set_end(self, days):
        self.sub.end_date = timezone.localdate() + timedelta(days=days)
        self.sub.status = "active"
        self.sub.save()

    def test_reminder_sent_once_to_owner_and_admin(self):
        self.set_end(7)
        run_renewal_reminders()
        run_renewal_reminders()  # running twice must not duplicate
        self.assertEqual(Notification.objects.filter(user=self.owner, kind="renewal_reminder").count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.admin, kind="renewal_reminder").count(), 1)

    def test_no_reminder_on_non_configured_day(self):
        self.set_end(5)
        run_renewal_reminders()
        self.assertFalse(Notification.objects.filter(kind="renewal_reminder").exists())

    def test_grace_then_expired_keeps_data(self):
        area = DiningArea.objects.create(cafe=self.cafe, name="AC", code="AC")
        RestaurantTable.objects.create(cafe=self.cafe, area=area, number="AC-01")
        self.set_end(-3)  # inside 7-day grace
        self.assertEqual(subscription_state(self.cafe).status, "grace")
        self.assertTrue(get_entitlements(self.cafe)["kitchen_display"])
        self.set_end(-8)  # grace over
        result = run_renewal_reminders()
        self.assertEqual(result["expired"], 1)
        self.assertEqual(subscription_state(self.cafe).status, "expired")
        ent = get_entitlements(self.cafe)
        self.assertFalse(ent["kitchen_display"])
        self.assertEqual(RestaurantTable.objects.filter(cafe=self.cafe).count(), 1)  # data preserved
        c = client_for(self.owner, self.cafe)
        self.assertEqual(c.get("/api/cafe/tables/").status_code, 200)  # still readable
        self.assertEqual(c.post("/api/cafe/tables/", {"area": area.id, "number": "AC-02"}, format="json").status_code, 403)
        self.assertEqual(c.get("/api/cafe/kitchen/").status_code, 403)

    def test_admin_dashboard_counts(self):
        r = client_for(self.admin).get("/api/admin/dashboard/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["total_cafes"], 1)
        self.assertEqual(r.data["active_subscriptions"], 1)
        self.assertGreater(r.data["mrr"], 0)
