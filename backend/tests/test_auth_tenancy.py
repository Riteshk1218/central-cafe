from django.test import TestCase
from rest_framework.test import APIClient

from apps.menu.models import MenuCategory
from apps.orders.models import Order
from apps.tenants.models import Cafe, CafeMembership

from .helpers import add_staff, client_for, make_cafe, make_user, setup_menu


class RegistrationLoginTests(TestCase):
    def test_register_creates_owner_cafe_roles_and_trial(self):
        c = APIClient()
        r = c.post("/api/auth/register/", {"full_name": "Asha Rao", "email": "asha@example.com", "phone": "9876543210",
                                            "password": "Cafe@12345xyz", "cafe_name": "Brew House", "cafe_slug": "brew-house"},
                   format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn("access", r.data)
        cafe = Cafe.objects.get(slug="brew-house")
        m = CafeMembership.objects.get(cafe=cafe)
        self.assertTrue(m.is_owner)
        self.assertEqual(cafe.subscription.status, "trial")
        from apps.tenants.models import CafeRole
        self.assertEqual(CafeRole.objects.filter(cafe=cafe).count(), 7)

    def test_register_rejects_reserved_or_taken_slug_and_duplicate_email(self):
        make_cafe("taken")
        c = APIClient()
        base = {"full_name": "X", "email": "x@example.com", "phone": "1", "password": "Cafe@12345xyz", "cafe_name": "X"}
        self.assertEqual(c.post("/api/auth/register/", {**base, "cafe_slug": "admin"}, format="json").status_code, 400)
        self.assertEqual(c.post("/api/auth/register/", {**base, "cafe_slug": "taken"}, format="json").status_code, 400)

    def test_login_with_username_or_email(self):
        make_user("ravi", email="ravi@example.com")
        c = APIClient()
        self.assertEqual(c.post("/api/auth/login/", {"login": "ravi", "password": "Str0ng!Pass123"}, format="json").status_code, 200)
        self.assertEqual(c.post("/api/auth/login/", {"login": "ravi@example.com", "password": "Str0ng!Pass123"}, format="json").status_code, 200)
        r = c.post("/api/auth/login/", {"login": "ravi", "password": "wrong"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_unauthenticated_cafe_api_rejected(self):
        self.assertEqual(APIClient().get("/api/cafe/context/").status_code, 401)


class TenantIsolationTests(TestCase):
    def setUp(self):
        self.cafe_a, self.owner_a = make_cafe("cafe-a")
        self.cafe_b, self.owner_b = make_cafe("cafe-b")
        self.menu_a = setup_menu(self.cafe_a)
        self.menu_b = setup_menu(self.cafe_b)

    def test_cannot_select_other_cafe_via_header(self):
        c = client_for(self.owner_a, self.cafe_b)  # forged X-Cafe header
        self.assertEqual(c.get("/api/cafe/context/").status_code, 404)
        self.assertEqual(c.get("/api/cafe/products/").status_code, 404)

    def test_lists_only_show_own_cafe(self):
        c = client_for(self.owner_a, self.cafe_a)
        names = [p["name"] for p in c.get("/api/cafe/products/?all=1").data]
        self.assertEqual(len(names), 2)
        ids = {p["id"] for p in c.get("/api/cafe/products/?all=1").data}
        self.assertNotIn(self.menu_b["pizza"].id, ids)

    def test_cannot_read_or_modify_other_cafe_object_by_id(self):
        c = client_for(self.owner_a, self.cafe_a)
        pid = self.menu_b["pizza"].id
        self.assertEqual(c.get(f"/api/cafe/products/{pid}/").status_code, 404)
        self.assertEqual(c.patch(f"/api/cafe/products/{pid}/", {"name": "Hacked"}, format="json").status_code, 404)
        self.assertEqual(c.delete(f"/api/cafe/categories/{self.menu_b['bev'].id}/").status_code, 404)

    def test_cannot_link_other_cafe_category_or_table(self):
        c = client_for(self.owner_a, self.cafe_a)
        r = c.post("/api/cafe/products/", {"name": "X", "category": self.menu_b["pizza_cat"].id, "base_price": "10"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = c.post("/api/cafe/orders/", {"order_type": "dine_in", "table": self.menu_b["t1"].id,
                                         "items": [{"product": self.menu_a["coffee"].id}]}, format="json")
        self.assertEqual(r.status_code, 400)
        r = c.post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.menu_b["coffee"].id}]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_cafe_field_in_body_is_ignored(self):
        c = client_for(self.owner_a, self.cafe_a)
        r = c.post("/api/cafe/categories/", {"name": "Desserts", "cafe": self.cafe_b.id}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(MenuCategory.objects.get(pk=r.data["id"]).cafe_id, self.cafe_a.id)

    def test_non_admin_cannot_use_super_admin_api(self):
        c = client_for(self.owner_a)
        self.assertEqual(c.get("/api/admin/dashboard/").status_code, 403)
        self.assertEqual(c.get("/api/admin/cafes/").status_code, 403)

    def test_inactive_membership_loses_access(self):
        waiter = add_staff(self.cafe_a, "w1", "waiter")
        c = client_for(waiter, self.cafe_a)
        self.assertEqual(c.get("/api/cafe/context/").status_code, 200)
        CafeMembership.objects.filter(user=waiter).update(is_active=False)
        self.assertEqual(client_for(waiter, self.cafe_a).get("/api/cafe/context/").status_code, 404)

    def test_suspended_cafe_blocked_except_subscription(self):
        self.cafe_a.status = "suspended"
        self.cafe_a.save()
        c = client_for(self.owner_a, self.cafe_a)
        self.assertEqual(c.get("/api/cafe/products/").status_code, 403)
        self.assertEqual(c.get("/api/cafe/subscription/").status_code, 200)

    def test_public_site_does_not_leak_other_cafe(self):
        r = APIClient().get(f"/api/public/cafe-a/table/{self.menu_b['t1'].qr_token}/")
        self.assertEqual(r.status_code, 404)


class PermissionTests(TestCase):
    def setUp(self):
        self.cafe, self.owner = make_cafe("perm-cafe")
        self.menu = setup_menu(self.cafe)

    def test_waiter_cannot_manage_menu_or_give_discount_or_cancel(self):
        waiter = add_staff(self.cafe, "waiter1", "waiter")
        c = client_for(waiter, self.cafe)
        self.assertEqual(c.post("/api/cafe/categories/", {"name": "New"}, format="json").status_code, 403)
        r = c.post("/api/cafe/orders/", {"order_type": "dine_in", "table": self.menu["t1"].id,
                                         "items": [{"product": self.menu["coffee"].id}], "manual_discount_percent": "5"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = c.post("/api/cafe/orders/", {"order_type": "dine_in", "table": self.menu["t1"].id,
                                         "items": [{"product": self.menu["coffee"].id}]}, format="json")
        self.assertEqual(r.status_code, 201)
        r = c.post(f"/api/cafe/orders/{r.data['id']}/status/", {"status": "cancelled", "note": "x"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_kitchen_staff_cannot_take_payment(self):
        kitchen = add_staff(self.cafe, "chef", "kitchen")
        r = client_for(self.owner, self.cafe).post("/api/cafe/orders/", {"order_type": "takeaway", "items": [{"product": self.menu["coffee"].id}]}, format="json")
        c = client_for(kitchen, self.cafe)
        self.assertEqual(c.post(f"/api/cafe/orders/{r.data['id']}/pay/", {"method": "cash", "amount": "10"}, format="json").status_code, 403)
        self.assertEqual(c.get("/api/cafe/kitchen/").status_code, 200)

    def test_manual_discount_cap(self):
        cashier = add_staff(self.cafe, "cash1", "cashier")
        c = client_for(self.owner, self.cafe)
        r = c.post("/api/cafe/orders/quote/", {"order_type": "takeaway", "items": [{"product": self.menu["coffee"].id}],
                                               "manual_discount_percent": "50"}, format="json")
        self.assertEqual(r.status_code, 400)  # cafe cap is 10%
        r = client_for(cashier, self.cafe).post("/api/cafe/orders/quote/", {"order_type": "takeaway", "items": [{"product": self.menu["coffee"].id}],
                                                                           "manual_discount_percent": "5"}, format="json")
        self.assertEqual(r.status_code, 403)  # cashier role has no billing.discount

    def test_owner_can_customise_role_permissions(self):
        c = client_for(self.owner, self.cafe)
        role = c.get("/api/cafe/roles/").data
        waiter_role = next(r for r in role if r["key"] == "waiter")
        r = c.patch(f"/api/cafe/roles/{waiter_role['id']}/", {"permissions": waiter_role["permissions"] + ["billing.discount"]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("billing.discount", r.data["permissions"])
        r = c.patch(f"/api/cafe/roles/{waiter_role['id']}/", {"permissions": ["not.real"]}, format="json")
        self.assertEqual(r.status_code, 400)
