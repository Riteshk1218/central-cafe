from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter
from rest_framework.views import APIView

from apps.crm.views import CustomerViewSet
from apps.expenses.views import ExpenseCategoryViewSet, ExpenseViewSet
from apps.floor.views import (DiningAreaViewSet, FloorObjectViewSet, LiveFloorView, ReservationViewSet, TableViewSet)
from apps.integrations.views import (ExternalOrderViewSet, IntegrationLogViewSet, IntegrationViewSet,
                                     ManualExternalOrderView, RazorpayWebhookView)
from apps.inventory.views import (IngredientViewSet, MovementViewSet, PurchaseViewSet, RecipeViewSet, SupplierViewSet)
from apps.menu.views import CategoryViewSet, ProductImageViewSet, ProductViewSet
from apps.notifications.views import NotificationViewSet
from apps.offers.views import CouponViewSet, OfferViewSet
from apps.orders.views import KitchenView, OrderViewSet
from apps.platform_admin import views as admin_views
from apps.reports.views import ReportView
from apps.storefront import views as public
from apps.subscriptions.views import (CafeProofDownloadView, InvoiceDetailView, PaymentRequestView,
                                      SubscriptionOverviewView)
from apps.tenants import views as cafe_views

# ---------------- cafe panel (tenant-scoped, X-Cafe header required)
cafe = DefaultRouter()
cafe.register("roles", cafe_views.RoleViewSet, basename="roles")
cafe.register("employees", cafe_views.EmployeeViewSet, basename="employees")
cafe.register("attendance", cafe_views.AttendanceViewSet, basename="attendance")
cafe.register("areas", DiningAreaViewSet, basename="areas")
cafe.register("tables", TableViewSet, basename="tables")
cafe.register("floor-objects", FloorObjectViewSet, basename="floor-objects")
cafe.register("reservations", ReservationViewSet, basename="reservations")
cafe.register("categories", CategoryViewSet, basename="categories")
cafe.register("products", ProductViewSet, basename="products")
cafe.register("product-images", ProductImageViewSet, basename="product-images")
cafe.register("offers", OfferViewSet, basename="offers")
cafe.register("coupons", CouponViewSet, basename="coupons")
cafe.register("orders", OrderViewSet, basename="orders")
cafe.register("customers", CustomerViewSet, basename="customers")
cafe.register("suppliers", SupplierViewSet, basename="suppliers")
cafe.register("ingredients", IngredientViewSet, basename="ingredients")
cafe.register("purchases", PurchaseViewSet, basename="purchases")
cafe.register("stock-movements", MovementViewSet, basename="stock-movements")
cafe.register("recipes", RecipeViewSet, basename="recipes")
cafe.register("expense-categories", ExpenseCategoryViewSet, basename="expense-categories")
cafe.register("expenses", ExpenseViewSet, basename="expenses")
cafe.register("integrations", IntegrationViewSet, basename="integrations")
cafe.register("external-orders", ExternalOrderViewSet, basename="external-orders")
cafe.register("integration-logs", IntegrationLogViewSet, basename="integration-logs")
cafe.register("support", admin_views.CafeSupportViewSet, basename="cafe-support")

cafe_urls = [
    path("context/", cafe_views.CafeContextView.as_view()),
    path("dashboard/", cafe_views.OwnerDashboardView.as_view()),
    path("profile/", cafe_views.CafeProfileView.as_view()),
    path("settings/", cafe_views.CafeSettingsView.as_view()),
    path("order-alerts/test/", cafe_views.OrderAlertTestView.as_view()),
    path("order-alerts/", cafe_views.OrderAlertLogView.as_view()),
    path("permissions/", cafe_views.PermissionCatalogView.as_view()),
    path("floor/live/", LiveFloorView.as_view()),
    path("kitchen/", KitchenView.as_view()),
    path("reports/<str:kind>/", ReportView.as_view()),
    path("subscription/", SubscriptionOverviewView.as_view()),
    path("subscription/payments/", PaymentRequestView.as_view()),
    path("subscription/invoices/<int:pk>/", InvoiceDetailView.as_view()),
    path("subscription/proofs/<int:pk>/", CafeProofDownloadView.as_view()),
    path("external-orders/manual/", ManualExternalOrderView.as_view()),
    path("", include(cafe.urls)),
]

# ---------------- super admin
adm = DefaultRouter()
adm.register("cafes", admin_views.AdminCafeViewSet, basename="admin-cafes")
adm.register("users", admin_views.AdminUserViewSet, basename="admin-users")
adm.register("plans", admin_views.AdminPlanViewSet, basename="admin-plans")
adm.register("payments", admin_views.AdminPaymentViewSet, basename="admin-payments")
adm.register("invoices", admin_views.AdminInvoiceViewSet, basename="admin-invoices")
adm.register("announcements", admin_views.AdminAnnouncementViewSet, basename="admin-announcements")
adm.register("support", admin_views.AdminSupportViewSet, basename="admin-support")

admin_urls = [
    path("dashboard/", admin_views.AdminDashboardView.as_view()),
    path("notify/", admin_views.AdminNotifyView.as_view()),
    path("settings/", admin_views.AdminSettingsView.as_view()),
    path("run-reminders/", admin_views.AdminRunRemindersView.as_view()),
    path("reports/", admin_views.AdminReportsView.as_view()),
    path("activity/", admin_views.AdminActivityView.as_view()),
    path("payment-proofs/<int:pk>/", admin_views.AdminProofDownloadView.as_view()),
    path("", include(adm.urls)),
]

me = DefaultRouter()
me.register("notifications", NotificationViewSet, basename="notifications")

public_urls = [
    path("resolve-host/", public.ResolveHostView.as_view()),
    path("<slug:slug>/", public.PublicCafeView.as_view()),
    path("<slug:slug>/menu/", public.PublicMenuView.as_view()),
    path("<slug:slug>/offers/", public.PublicOffersView.as_view()),
    path("<slug:slug>/table/<str:token>/", public.PublicTableView.as_view()),
    path("<slug:slug>/table/<str:token>/request/", public.PublicTableRequestView.as_view()),
    path("<slug:slug>/quote/", public.PublicQuoteView.as_view()),
    path("<slug:slug>/orders/", public.PublicOrderView.as_view()),
    path("<slug:slug>/orders/<str:token>/", public.PublicOrderStatusView.as_view()),
]


class PublicPlansView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        from apps.subscriptions.models import SubscriptionPlan
        from apps.subscriptions.serializers import PlanSerializer

        data = PlanSerializer(SubscriptionPlan.objects.filter(is_active=True, is_public=True).prefetch_related("features"), many=True).data
        for p in data:
            p.pop("cafe_count", None)
        return Response(data)


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/health/", health),
    path("api/plans/", PublicPlansView.as_view()),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/cafe/", include(cafe_urls)),
    path("api/admin/", include(admin_urls)),
    path("api/me/", include(me.urls)),
    path("api/public/", include(public_urls)),
    path("api/webhooks/razorpay/", RazorpayWebhookView.as_view()),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    # Small demo hosting (e.g. Render free plan) with no separate file storage: let Django serve uploads.
    from django.urls import re_path
    from django.views.static import serve

    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]


# One-server hosting (e.g. Render): when FRONTEND_DIST points at the built React app, Django also serves it.
# Asset files (/assets/..., favicon) come from WhiteNoise; every other page path returns index.html.
if settings.FRONTEND_DIST:
    from django.http import FileResponse, Http404
    from django.urls import re_path

    def spa_index(request, path=""):
        index = settings.FRONTEND_DIST / "index.html"
        if not index.exists():
            raise Http404("Frontend not built")
        return FileResponse(open(index, "rb"), content_type="text/html")

    urlpatterns += [re_path(r"^(?!api/|media/|static/|django-admin/)(?P<path>.*)$", spa_index)]
