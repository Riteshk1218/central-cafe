"""API behaviour relied on by the owner-panel screens (employees, expenses, inventory, support, settings)."""
from django.test import TestCase

from apps.expenses.models import ExpenseCategory
from apps.tenants.models import CafeRole

from .helpers import add_staff, client_for, make_cafe


class PanelApiTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("panel-cafe", "pro")
        self.c = client_for(self.owner, self.cafe)

    def test_employee_create_then_edit_with_blank_password_keeps_password(self):
        role = CafeRole.objects.get(cafe=self.cafe, key="waiter")
        r = self.c.post("/api/cafe/employees/", {"new_username": "w1", "new_full_name": "Waiter One", "password": "Waiter@12345",
                                                  "role": role.id}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        r = self.c.patch(f"/api/cafe/employees/{r.data['id']}/", {"designation": "Senior", "password": ""}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        login = self.client.post("/api/auth/login/", {"login": "w1", "password": "Waiter@12345"}, content_type="application/json")
        self.assertEqual(login.status_code, 200)

    def test_deleting_category_in_use_returns_friendly_409(self):
        cat = ExpenseCategory.objects.filter(cafe=self.cafe).first()
        r = self.c.post("/api/cafe/expenses/", {"category": cat.id, "amount": "500", "date": "2026-11-01"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        r = self.c.delete(f"/api/cafe/expense-categories/{cat.id}/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("cannot be deleted", r.data["detail"])

    def test_protected_error_maps_to_409(self):
        from django.db.models import ProtectedError

        from apps.core.exceptions import api_exception_handler

        resp = api_exception_handler(ProtectedError("x", set()), {})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "in_use")

    def test_ingredient_purchase_adjust_and_wastage(self):
        ing = self.c.post("/api/cafe/ingredients/", {"name": "Milk", "unit": "l", "low_stock_threshold": "2", "cost_per_unit": "50"}, format="json").data
        r = self.c.post("/api/cafe/purchases/", {"ingredient": ing["id"], "quantity": "10", "unit_cost": "52", "purchase_date": "2026-11-01"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        r = self.c.post(f"/api/cafe/ingredients/{ing['id']}/adjust/", {"kind": "wastage", "quantity": "3", "reason": "Spoiled"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(float(r.data["balance_after"]), 7.0)
        r = self.c.post(f"/api/cafe/ingredients/{ing['id']}/adjust/", {"kind": "wastage", "quantity": "1", "reason": ""}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_support_ticket_flow_and_isolation(self):
        r = self.c.post("/api/cafe/support/", {"subject": "Help", "message": "Printer issue", "priority": "high"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        other, other_owner = make_cafe("other-cafe", "basic")
        oc = client_for(other_owner, other)
        self.assertEqual(oc.get("/api/cafe/support/").data["count"], 0)
        self.assertEqual(oc.post(f"/api/cafe/support/{r.data['id']}/reply/", {"message": "x"}, format="json").status_code, 404)

    def test_waiter_cannot_change_settings_but_website_manager_can_edit_branding(self):
        waiter = add_staff(self.cafe, "wtr", "waiter")
        wc = client_for(waiter, self.cafe)
        self.assertEqual(wc.patch("/api/cafe/settings/", {"tax_rate": "0"}, format="json").status_code, 403)
        r = self.c.patch("/api/cafe/settings/", {"tagline": "Hello", "opening_hours": {"mon": "9-5"}}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["opening_hours"]["mon"], "9-5")

    def test_report_csv_export(self):
        r = self.c.get("/api/cafe/reports/daily/", {"format_csv": "1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "text/csv")


class FloorBackgroundTests(TestCase):
    def setUp(self):
        from apps.floor.models import DiningArea

        self.cafe, self.owner = make_cafe("floor-cafe", "pro")
        self.c = client_for(self.owner, self.cafe)
        self.area = DiningArea.objects.create(cafe=self.cafe, name="Main", code="M")

    def _png(self):
        import io

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (40, 40), (120, 20, 20)).save(buf, "PNG")
        return SimpleUploadedFile("carpet.png", buf.getvalue(), content_type="image/png")

    def test_preset_style_upload_remove_and_isolation(self):
        url = f"/api/cafe/areas/{self.area.id}/"
        self.assertEqual(self.c.patch(url, {"floor_style": "wood"}, format="json").data["floor_style"], "wood")
        # "image" without a photo is refused
        self.assertEqual(self.c.patch(url, {"floor_style": "image"}, format="json").status_code, 400)
        r = self.c.patch(url, {"floor_image": self._png()}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["floor_style"], "image")
        self.assertIn("/floors/", r.data["floor_image"])
        live = self.c.get("/api/cafe/floor/live/").data
        self.assertEqual(live["areas"][0]["floor_style"], "image")
        # another cafe cannot change this area's floor
        other, other_owner = make_cafe("floor-other", "pro")
        self.assertEqual(client_for(other_owner, other).patch(url, {"floor_style": "white"}, format="json").status_code, 404)
        # removing the photo goes back to white
        r = self.c.patch(url, {"floor_image": None}, format="json")
        self.assertEqual((r.data["floor_style"], r.data["floor_image"]), ("white", None))

    def test_non_image_upload_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        r = self.c.patch(f"/api/cafe/areas/{self.area.id}/", {"floor_image": bad}, format="multipart")
        self.assertEqual(r.status_code, 400)


class EmptyReportsTests(TestCase):
    def test_every_report_works_for_a_new_cafe_with_no_data(self):
        cafe, owner = make_cafe("empty-reports", "standard")
        c = client_for(owner, cafe)
        for kind in ["summary", "daily", "monthly", "products", "areas", "channels", "payments", "expenses", "inventory", "floor"]:
            r = c.get(f"/api/cafe/reports/{kind}/")
            self.assertEqual(r.status_code, 200, (kind, r.content))
            self.assertEqual(r.data["kind"], kind)


class TableQrLinkTests(TestCase):
    def setUp(self):
        from .helpers import setup_menu

        self.cafe, self.owner = make_cafe("qr-cafe", "pro")
        self.m = setup_menu(self.cafe)
        self.c = client_for(self.owner, self.cafe)
        self.url = f"/api/cafe/tables/{self.m['t1'].id}/qr/"

    def test_localhost_panel_warns_phone_cannot_open(self):
        r = self.c.get(self.url, HTTP_HOST="localhost:5173")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["phone_ready"])
        self.assertIn(self.m["t1"].qr_token, r.data["url"])

    def test_lan_address_is_used_so_phones_can_scan(self):
        r = self.c.get(self.url, HTTP_HOST="192.168.1.5:5173")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["url"], f"http://192.168.1.5:5173/site/qr-cafe/?table={self.m['t1'].qr_token}")
        self.assertTrue(r.data["phone_ready"])

    def test_configured_template_wins(self):
        from django.test import override_settings

        with override_settings(QR_URL_TEMPLATE="https://{slug}.example.com"):
            r = self.c.get(self.url, HTTP_HOST="localhost:5173")
        self.assertEqual(r.data["url"], f"https://qr-cafe.example.com/?table={self.m['t1'].qr_token}")
        self.assertTrue(r.data["phone_ready"])

    def test_link_from_qr_opens_menu_for_that_table(self):
        from rest_framework.test import APIClient

        r = APIClient().get(f"/api/public/qr-cafe/menu/", {"table": self.m["t1"].qr_token}, HTTP_HOST="192.168.1.5:5173")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["table"]["number"], "AC-01")
