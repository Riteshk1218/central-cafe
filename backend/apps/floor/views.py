from urllib.parse import urlparse
import base64
import io
from datetime import timedelta

import qrcode
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import BusinessError
from apps.core.tenancy import CafeContextMixin, TenantViewSet
from apps.core.utils import audit

from .models import DiningArea, FloorObject, RestaurantTable, TableReservation, qr_token
from .serializers import (DiningAreaSerializer, FloorObjectSerializer, LayoutItemSerializer, ObjectLayoutItemSerializer,
                          ReservationSerializer, TableSerializer)

MANUAL_STATUSES = {"available", "reserved", "cleaning", "out_of_service", "occupied"}


LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "::1")


def _is_local(host):
    host = (host or "").split(":")[0].lower()
    return host in LOCAL_HOSTS or host.endswith(".localhost")


def lan_ip():
    """This computer's address on the local network (no traffic is sent)."""
    import socket

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def table_qr_url(request, cafe, table):
    """Address printed in the table's QR code.

    Phones cannot open "localhost" links (that would mean the phone itself), so:
    1. QR_URL_TEMPLATE from .env wins if set;
    2. a real domain in STOREFRONT_URL_TEMPLATE (production) is used as is;
    3. otherwise, if the panel is opened by the computer's network address (e.g. http://192.168.1.5:5173),
       that address is used: http://192.168.1.5:5173/site/<slug>/?table=...;
    4. otherwise the localhost link is returned and the screen warns that phones can't open it.
    """
    from django.conf import settings

    if settings.QR_URL_TEMPLATE:
        base = settings.QR_URL_TEMPLATE.format(slug=cafe.slug).rstrip("/")
    elif not _is_local(urlparse(cafe.storefront_url).hostname):
        base = cafe.storefront_url.rstrip("/")
    elif not _is_local(request.get_host()):
        base = f"{request.scheme}://{request.get_host()}/site/{cafe.slug}"
    else:
        base = cafe.storefront_url.rstrip("/")
    return f"{base}/?table={table.qr_token}"


def qr_payload(request, cafe, table):
    url = table_qr_url(request, cafe, table)
    phone_ok = not _is_local(urlparse(url).hostname)
    ip = None if phone_ok else lan_ip()
    host = request.get_host()
    port = host.rsplit(":", 1)[1] if ":" in host else "5173"
    return {"table": table.number, "area": table.area.name, "url": url, "image": qr_data_uri(url),
            "phone_ready": phone_ok, "suggested_panel_url": f"http://{ip}:{port}/app/tables" if ip else None}


def qr_data_uri(text):
    img = qrcode.make(text, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


class DiningAreaViewSet(TenantViewSet):
    queryset = DiningArea.objects.all()
    serializer_class = DiningAreaSerializer
    permission_map = {"read": "floor.view", "write": "floor.manage_layout"}
    limit_feature = "max_dining_areas"
    pagination_class = None
    audit_entity = "dining_area"

    def get_queryset(self):
        return super().get_queryset().annotate(
            table_count=Count("tables", filter=Q(tables__is_active=True)),
            seat_count=Sum("tables__capacity", filter=Q(tables__is_active=True)))

    def perform_destroy(self, instance):
        if instance.tables.exists():
            raise BusinessError("Move or delete the tables in this area first. Tip: mark the area unavailable instead.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"], url_path="save-layout")
    def save_layout(self, request, pk=None):
        """Save positions/sizes for all tables (and decor objects) of an area in one transaction."""
        area = self.get_object()
        tables = LayoutItemSerializer(data=request.data.get("tables", []), many=True)
        tables.is_valid(raise_exception=True)
        objects = ObjectLayoutItemSerializer(data=request.data.get("objects", []), many=True)
        objects.is_valid(raise_exception=True)
        with transaction.atomic():
            by_id = {t.id: t for t in RestaurantTable.objects.select_for_update().filter(cafe=request.cafe, area=area)}
            for item in tables.validated_data:
                t = by_id.get(item["id"])
                if t is None:
                    raise BusinessError("A table in the layout does not belong to this area.")
                for f in ("x", "y", "width", "height", "rotation", "shape", "capacity"):
                    if f in item:
                        setattr(t, f, item[f])
                t.save()
            keep = []
            existing = {o.id: o for o in FloorObject.objects.filter(cafe=request.cafe, area=area)}
            for item in objects.validated_data:
                obj = existing.get(item.get("id")) if item.get("id") else None
                if obj is None:
                    obj = FloorObject(cafe=request.cafe, area=area)
                for f in ("kind", "label", "x", "y", "width", "height", "rotation"):
                    if f in item:
                        setattr(obj, f, item[f])
                obj.save()
                keep.append(obj.id)
            FloorObject.objects.filter(cafe=request.cafe, area=area).exclude(id__in=keep).delete()
            for f in ("canvas_width", "canvas_height"):
                if request.data.get(f):
                    setattr(area, f, max(400, min(4000, int(request.data[f]))))
            area.save()
        audit(request, "floor.layout_saved", "dining_area", area.pk, area.name)
        return Response({"detail": "Layout saved."})

    @action(detail=True, methods=["post"], url_path="auto-arrange")
    def auto_arrange(self, request, pk=None):
        """Reset/rearrange: place tables in a neat grid."""
        area = self.get_object()
        tables = list(RestaurantTable.objects.filter(cafe=request.cafe, area=area).order_by("number"))
        cols = max(1, (area.canvas_width - 40) // 150)
        for i, t in enumerate(tables):
            t.x = 40 + (i % cols) * 150
            t.y = 40 + (i // cols) * 150
            t.rotation = 0
            t.save(update_fields=["x", "y", "rotation", "updated_at"])
        return Response({"detail": "Tables rearranged."})


class TableViewSet(TenantViewSet):
    queryset = RestaurantTable.objects.select_related("area", "assigned_waiter__user")
    serializer_class = TableSerializer
    permission_map = {"read": "floor.view", "write": "floor.manage_layout", "set_status": "floor.operate",
                      "assign_waiter": "floor.operate", "qr": "floor.view", "regenerate_qr": "floor.manage_layout",
                      "bulk_create": "floor.manage_layout", "clear_assistance": "floor.operate"}
    limit_feature = "max_tables"
    pagination_class = None
    filterset_fields = ["area", "status", "is_active"]
    search_fields = ["number"]
    audit_entity = "table"

    def perform_destroy(self, instance):
        if instance.orders.filter(is_open=True).exists():
            raise BusinessError("This table has an open order.")
        if instance.orders.exists():
            instance.is_active = False
            instance.save(update_fields=["is_active", "updated_at"])
            return
        super().perform_destroy(instance)

    @action(detail=False, methods=["post"], url_path="bulk-create")
    def bulk_create(self, request):
        """Quickly add N tables to an area with numbers PREFIX-01..N."""
        from apps.subscriptions.services import check_limit

        area = DiningArea.objects.filter(cafe=request.cafe, pk=request.data.get("area")).first()
        if area is None:
            raise BusinessError("Choose a dining area.")
        count = int(request.data.get("count") or 0)
        capacity = int(request.data.get("capacity") or 4)
        if not 1 <= count <= 50:
            raise BusinessError("Add between 1 and 50 tables at a time.")
        check_limit(request.cafe, "max_tables", self.limit_count(), adding=count, entitlements=self.get_entitlements(request))
        prefix = (request.data.get("prefix") or area.code or "T").upper()
        existing = set(RestaurantTable.objects.filter(cafe=request.cafe).values_list("number", flat=True))
        created = []
        n = 1
        cols = max(1, (area.canvas_width - 40) // 150)
        start_index = RestaurantTable.objects.filter(cafe=request.cafe, area=area).count()
        with transaction.atomic():
            while len(created) < count:
                number = f"{prefix}-{n:02d}"
                n += 1
                if number in existing:
                    continue
                i = start_index + len(created)
                created.append(RestaurantTable.objects.create(
                    cafe=request.cafe, area=area, number=number, capacity=capacity,
                    x=40 + (i % cols) * 150, y=40 + (i // cols) * 150))
        return Response(TableSerializer(created, many=True, context=self.get_serializer_context()).data, status=201)

    @action(detail=True, methods=["post"], url_path="set-status")
    def set_status(self, request, pk=None):
        table = self.get_object()
        status = request.data.get("status")
        if status not in MANUAL_STATUSES:
            raise BusinessError("Choose a valid status.")
        from apps.orders.models import Order

        has_open = Order.objects.filter(table=table, is_open=True).exists()
        if status in ("available", "cleaning", "out_of_service", "reserved") and has_open:
            raise BusinessError(f"Table {table.number} has an open order. Complete or transfer it first.")
        from apps.orders.services import set_table_status

        set_table_status(table, status)
        audit(request, "table.status", "table", table.pk, f"{table.number} -> {status}")
        return Response(TableSerializer(table, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], url_path="assign-waiter")
    def assign_waiter(self, request, pk=None):
        from apps.tenants.models import CafeMembership

        table = self.get_object()
        wid = request.data.get("waiter")
        waiter = None
        if wid:
            waiter = CafeMembership.objects.filter(cafe=request.cafe, pk=wid, is_active=True).first()
            if waiter is None:
                raise BusinessError("Employee not found.")
        table.assigned_waiter = waiter
        table.save(update_fields=["assigned_waiter", "updated_at"])
        open_order = table.orders.filter(is_open=True).first()
        if open_order:
            open_order.waiter = waiter
            open_order.save(update_fields=["waiter", "updated_at"])
        return Response(TableSerializer(table, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], url_path="clear-assistance")
    def clear_assistance(self, request, pk=None):
        table = self.get_object()
        table.assistance_requested_at = None
        table.save(update_fields=["assistance_requested_at", "updated_at"])
        return Response({"detail": "Done"})

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        table = self.get_object()
        return Response(qr_payload(request, request.cafe, table))

    @action(detail=True, methods=["post"], url_path="regenerate-qr")
    def regenerate_qr(self, request, pk=None):
        table = self.get_object()
        table.qr_token = qr_token()
        table.save(update_fields=["qr_token", "updated_at"])
        audit(request, "table.qr_regenerated", "table", table.pk, table.number)
        return Response(qr_payload(request, request.cafe, table))


class FloorObjectViewSet(TenantViewSet):
    queryset = FloorObject.objects.all()
    serializer_class = FloorObjectSerializer
    permission_map = {"read": "floor.view", "write": "floor.manage_layout"}
    pagination_class = None
    filterset_fields = ["area"]


class ReservationViewSet(TenantViewSet):
    queryset = TableReservation.objects.select_related("table")
    serializer_class = ReservationSerializer
    permission_map = {"read": "floor.view", "write": "floor.operate"}
    filterset_fields = ["table", "status"]

    def perform_create(self, serializer):
        res = super().perform_create(serializer)
        if res.table.status == "available" and res.reserved_for - timezone.now() < timedelta(hours=2):
            from apps.orders.services import set_table_status

            set_table_status(res.table, "reserved")
        return res


class LiveFloorView(CafeContextMixin, APIView):
    """Snapshot of every table with its open order. Polled every few seconds by the floor map.

    ``version`` changes whenever any table/order changes, so clients can skip re-rendering.
    """

    permission_map = {"read": "floor.view"}

    def get(self, request):
        from apps.orders.models import Order

        cafe = request.cafe
        areas = list(DiningArea.objects.filter(cafe=cafe).order_by("sort_order", "id"))
        tables = list(RestaurantTable.objects.filter(cafe=cafe, is_active=True).select_related("assigned_waiter__user"))
        objects = list(FloorObject.objects.filter(cafe=cafe))
        open_orders = {o.table_id: o for o in Order.objects.filter(cafe=cafe, is_open=True, table__isnull=False)
                       .prefetch_related("items").select_related("waiter__user", "customer")}
        now = timezone.now()
        upcoming = {}
        for r in TableReservation.objects.filter(cafe=cafe, status="booked", reserved_for__gte=now - timedelta(hours=1),
                                                 reserved_for__lte=now + timedelta(hours=12)).order_by("reserved_for"):
            upcoming.setdefault(r.table_id, {"id": r.id, "name": r.customer_name, "phone": r.phone,
                                             "party_size": r.party_size, "time": r.reserved_for})
        data_tables = []
        version_parts = []
        for t in tables:
            o = open_orders.get(t.id)
            order = None
            if o:
                order = {
                    "id": o.id, "number": o.number, "status": o.status, "payment_status": o.payment_status,
                    "grand_total": o.grand_total, "paid_amount": o.paid_amount, "created_at": o.created_at,
                    "customer_name": o.customer_name, "customer_phone": o.customer_phone if request.membership.has_perm("customers.view") else "",
                    "waiter": (o.waiter.user.full_name or o.waiter.user.username) if o.waiter else None,
                    "items": [{"name": i.product_name, "variant": i.variant_name, "qty": i.quantity} for i in o.items.all() if not i.is_cancelled],
                    "guests": o.guests,
                }
                version_parts.append(f"{o.id}:{o.updated_at.timestamp()}")
            version_parts.append(f"{t.id}:{t.updated_at.timestamp()}")
            data_tables.append({
                "id": t.id, "area": t.area_id, "number": t.number, "capacity": t.capacity, "shape": t.shape,
                "x": t.x, "y": t.y, "width": t.width, "height": t.height, "rotation": t.rotation, "status": t.status,
                "status_changed_at": t.status_changed_at,
                "waiter_id": t.assigned_waiter_id,
                "waiter": (t.assigned_waiter.user.full_name or t.assigned_waiter.user.username) if t.assigned_waiter else None,
                "assistance_requested_at": t.assistance_requested_at, "order": order, "reservation": upcoming.get(t.id),
            })
        import hashlib

        version_parts += [f"a{a.id}:{a.updated_at.timestamp()}" for a in areas]
        version = hashlib.md5("|".join(sorted(version_parts)).encode()).hexdigest()[:12]
        counts = {}
        for t in data_tables:
            counts[t["status"]] = counts.get(t["status"], 0) + 1
        return Response({
            "version": version,
            "areas": DiningAreaSerializer(areas, many=True, context={"cafe": cafe}).data,
            "tables": data_tables,
            "objects": FloorObjectSerializer(objects, many=True, context={"cafe": cafe}).data,
            "counts": counts,
            "server_time": now,
        })
