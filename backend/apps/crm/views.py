from django.db.models import Count, Max, Q, Sum
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.tenancy import TenantSerializer, TenantViewSet

from .models import Customer


class CustomerSerializer(TenantSerializer):
    total_orders = serializers.IntegerField(read_only=True, default=0)
    total_spent = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True, default=0)
    last_order_at = serializers.DateTimeField(read_only=True, default=None)

    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "email", "birthday", "address", "notes", "marketing_opt_in", "total_orders",
                  "total_spent", "last_order_at", "created_at"]

    def validate_phone(self, value):
        value = value.strip()
        qs = Customer.objects.filter(cafe=self.context["cafe"], phone=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A customer with this phone number already exists.")
        return value


class CustomerViewSet(TenantViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_map = {"read": "customers.view", "write": "customers.manage", "lookup": "orders.create"}
    search_fields = ["name", "phone", "email"]
    ordering_fields = ["name", "total_spent", "total_orders", "last_order_at", "created_at"]
    audit_entity = "customer"

    def get_queryset(self):
        done = Q(orders__status="completed")
        return super().get_queryset().annotate(
            total_orders=Count("orders", filter=done), total_spent=Sum("orders__grand_total", filter=done),
            last_order_at=Max("orders__created_at"))

    @action(detail=False, methods=["get"])
    def lookup(self, request):
        phone = (request.query_params.get("phone") or "").strip()
        c = self.get_queryset().filter(phone=phone).first() if phone else None
        return Response(CustomerSerializer(c, context=self.get_serializer_context()).data if c else None)

    @action(detail=True, methods=["get"])
    def orders(self, request, pk=None):
        from apps.orders.serializers import OrderListSerializer

        c = self.get_object()
        qs = c.orders.prefetch_related("items").select_related("table", "area")[:50]
        return Response(OrderListSerializer(qs, many=True).data)
