"""Reports. Revenue = completed orders' grand total (net of refunds shown separately).
Estimated profit = net revenue (excl. tax) - expenses - ingredient cost of recipes used.
These are estimates for decision-making, not accounting statements."""
import csv
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import ExtractHour, TruncDate, TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import CafeContextMixin
from apps.expenses.models import Expense
from apps.floor.models import RestaurantTable, TableSession
from apps.inventory.models import Ingredient, StockMovement
from apps.orders.models import Order, OrderItem, Payment, Refund

ZERO = Decimal("0")


def _range(request):
    today = timezone.localdate()
    start = parse_date(request.query_params.get("from") or "") or today - timedelta(days=29)
    end = parse_date(request.query_params.get("to") or "") or today
    if end < start:
        raise ValidationError({"to": "End date must be after start date."})
    if (end - start).days > 731:
        raise ValidationError({"from": "Choose a range of at most 2 years."})
    return start, end


def _num(v):
    return v if v is not None else ZERO


def build_report(cafe, kind, start, end):
    orders = Order.objects.filter(cafe=cafe, status="completed", completed_at__date__gte=start, completed_at__date__lte=end)
    items = OrderItem.objects.filter(order__in=orders, is_cancelled=False)
    if kind == "summary":
        agg = orders.aggregate(revenue=Sum("grand_total"), tax=Sum("tax_total"), discount=Sum("discount_total"),
                               count=Count("id"), avg=Avg("grand_total"))
        refunds = Refund.objects.filter(cafe=cafe, created_at__date__gte=start, created_at__date__lte=end).aggregate(s=Sum("amount"))["s"] or ZERO
        expenses = Expense.objects.filter(cafe=cafe, date__gte=start, date__lte=end).aggregate(s=Sum("amount"))["s"] or ZERO
        usage = StockMovement.objects.filter(cafe=cafe, kind="usage", created_at__date__gte=start, created_at__date__lte=end)
        cogs = sum((-m.quantity * m.ingredient.cost_per_unit for m in usage.select_related("ingredient")), ZERO)
        wastage = StockMovement.objects.filter(cafe=cafe, kind="wastage", created_at__date__gte=start, created_at__date__lte=end)
        wastage_cost = sum((-m.quantity * m.ingredient.cost_per_unit for m in wastage.select_related("ingredient")), ZERO)
        revenue = _num(agg["revenue"])
        tax = _num(agg["tax"])
        net_revenue = revenue - tax - refunds
        return {
            "revenue": {"gross_sales": revenue, "tax_collected": tax, "refunds": refunds, "net_revenue": net_revenue,
                        "discounts_given": _num(agg["discount"]), "orders": agg["count"], "average_bill": _num(agg["avg"])},
            "expenses": {"total": expenses},
            "costs": {"ingredient_cost_estimate": cogs.quantize(Decimal("0.01")),
                      "wastage_cost_estimate": wastage_cost.quantize(Decimal("0.01"))},
            "estimated_profit": (net_revenue - expenses - cogs).quantize(Decimal("0.01")),
            "note": "Estimated profit = net revenue (excluding GST and refunds) - expenses - ingredient cost of recipes. "
                    "Wastage cost is shown for information; record it as an expense if you want it deducted.",
        }
    if kind in ("daily", "monthly"):
        trunc = TruncDate("completed_at") if kind == "daily" else TruncMonth("completed_at")
        rows = (orders.annotate(period=trunc).values("period")
                .annotate(orders=Count("id"), sales=Sum("grand_total"), tax=Sum("tax_total"), discount=Sum("discount_total"))
                .order_by("period"))
        return [{**r, "period": r["period"].isoformat() if r["period"] else None} for r in rows]
    if kind == "products":
        return list(items.values("product_name").annotate(quantity=Sum("quantity"), sales=Sum("line_subtotal"),
                                                          discount=Sum("discount_amount")).order_by("-sales")[:200])
    if kind == "areas":
        return list(orders.filter(order_type="dine_in").values("area__name")
                    .annotate(orders=Count("id"), sales=Sum("grand_total")).order_by("-sales"))
    if kind == "channels":
        return list(orders.values("order_type", "source").annotate(orders=Count("id"), sales=Sum("grand_total"))
                    .order_by("-sales"))
    if kind == "payments":
        return list(Payment.objects.filter(cafe=cafe, created_at__date__gte=start, created_at__date__lte=end)
                    .values("method").annotate(count=Count("id"), amount=Sum("amount")).order_by("-amount"))
    if kind == "expenses":
        qs = Expense.objects.filter(cafe=cafe, date__gte=start, date__lte=end)
        return {"by_category": list(qs.values("category__name").annotate(amount=Sum("amount"), count=Count("id")).order_by("-amount")),
                "by_method": list(qs.values("payment_method").annotate(amount=Sum("amount")).order_by("-amount")),
                "total": qs.aggregate(s=Sum("amount"))["s"] or ZERO}
    if kind == "inventory":
        value = ExpressionWrapper(F("stock_quantity") * F("cost_per_unit"), output_field=DecimalField(max_digits=14, decimal_places=2))
        ings = Ingredient.objects.filter(cafe=cafe, is_active=True).annotate(value=value)
        mv = (StockMovement.objects.filter(cafe=cafe, created_at__date__gte=start, created_at__date__lte=end)
              .values("ingredient__name", "kind").annotate(qty=Sum("quantity")).order_by("ingredient__name"))
        return {"stock": list(ings.values("name", "unit", "stock_quantity", "low_stock_threshold", "cost_per_unit", "value")),
                "total_value": ings.aggregate(s=Sum("value"))["s"] or ZERO,
                "low_stock_count": ings.filter(stock_quantity__lte=F("low_stock_threshold")).count(),
                "movements": list(mv)}
    if kind == "floor":
        sessions = TableSession.objects.filter(cafe=cafe, started_at__date__gte=start, started_at__date__lte=end,
                                               ended_at__isnull=False)
        durations = [(s.ended_at - s.started_at).total_seconds() / 60 for s in sessions]
        days = (end - start).days + 1
        tables = RestaurantTable.objects.filter(cafe=cafe, is_active=True)
        by_table = list(orders.filter(table__isnull=False).values("table__number", "area__name")
                        .annotate(orders=Count("id"), sales=Sum("grand_total")).order_by("-sales"))
        peak = list(sessions.annotate(hour=ExtractHour("started_at", tzinfo=timezone.get_current_timezone()))
                    .values("hour").annotate(sessions=Count("id")).order_by("hour"))
        return {
            "current": {"occupied": tables.filter(status__in=["occupied", "order_placed", "bill_requested"]).count(),
                        "available": tables.filter(status="available").count(), "total": tables.count()},
            "average_occupancy_minutes": round(sum(durations) / len(durations), 1) if durations else 0,
            "table_turnover_per_day": round(len(durations) / max(1, tables.count()) / days, 2),
            "sessions": len(durations),
            "sales_by_area": list(orders.filter(order_type="dine_in").values("area__name")
                                  .annotate(orders=Count("id"), sales=Sum("grand_total")).order_by("-sales")),
            "sales_by_table": by_table,
            "peak_hours": peak,
        }
    raise ValidationError({"kind": "Unknown report."})


class ReportView(CafeContextMixin, APIView):
    permission_map = {"read": "reports.view"}
    required_feature = "reports"
    KINDS = ["summary", "daily", "monthly", "products", "areas", "channels", "payments", "expenses", "inventory", "floor"]

    def get(self, request, kind):
        if kind not in self.KINDS:
            raise ValidationError({"kind": "Unknown report."})
        start, end = _range(request)
        data = build_report(request.cafe, kind, start, end)
        if request.query_params.get("format_csv") == "1" and isinstance(data, list):
            resp = HttpResponse(content_type="text/csv")
            resp["Content-Disposition"] = f'attachment; filename="{kind}-{start}-{end}.csv"'
            if data:
                w = csv.DictWriter(resp, fieldnames=list(data[0].keys()))
                w.writeheader()
                w.writerows(data)
            return resp
        return Response({"from": start, "to": end, "kind": kind, "data": data})
