from rest_framework import serializers

from .models import (PAYMENT_METHODS, KitchenTicket, Order, OrderDiscount, OrderItem, OrderStatusHistory, Payment,
                     Refund)


class OrderItemSerializer(serializers.ModelSerializer):
    addons = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ["id", "product", "variant", "product_name", "variant_name", "food_type", "unit_price", "addons_total",
                  "quantity", "line_subtotal", "discount_amount", "tax_rate", "tax_amount", "line_total", "notes",
                  "is_cancelled", "ticket", "addons"]

    def get_addons(self, obj):
        return [{"name": a.name, "price": a.price} for a in obj.addons.all()]


class OrderListSerializer(serializers.ModelSerializer):
    table_number = serializers.CharField(source="table.number", read_only=True, default=None)
    area_name = serializers.CharField(source="area.name", read_only=True, default=None)
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["id", "number", "order_type", "source", "status", "payment_status", "table", "table_number", "area",
                  "area_name", "customer_name", "grand_total", "paid_amount", "created_at", "completed_at", "item_count",
                  "is_open"]

    def get_item_count(self, obj):
        return sum(i.quantity for i in obj.items.all() if not i.is_cancelled)


class OrderDetailSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    discounts = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()
    refunds = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    table_number = serializers.CharField(source="table.number", read_only=True, default=None)
    area_name = serializers.CharField(source="area.name", read_only=True, default=None)
    waiter_name = serializers.SerializerMethodField()
    balance_due = serializers.SerializerMethodField()
    cgst = serializers.SerializerMethodField()
    sgst = serializers.SerializerMethodField()

    class Meta:
        model = Order
        exclude = ["cafe", "idempotency_key", "public_token"]

    def get_discounts(self, obj):
        return [{"source": d.source, "label": d.label, "amount": d.amount} for d in obj.discounts.all()]

    def get_payments(self, obj):
        return [{"id": p.id, "method": p.method, "amount": p.amount, "reference": p.reference, "created_at": p.created_at}
                for p in obj.payments.all()]

    def get_refunds(self, obj):
        return [{"id": r.id, "method": r.method, "amount": r.amount, "reason": r.reason, "created_at": r.created_at}
                for r in obj.refunds.all()]

    def get_history(self, obj):
        return [{"from": h.from_status, "to": h.to_status, "note": h.note, "at": h.created_at,
                 "by": (h.changed_by.full_name or h.changed_by.username) if h.changed_by else None}
                for h in obj.status_history.all()]

    def get_waiter_name(self, obj):
        return (obj.waiter.user.full_name or obj.waiter.user.username) if obj.waiter else None

    def get_balance_due(self, obj):
        return max(obj.grand_total - obj.paid_amount, 0)

    def get_cgst(self, obj):
        from apps.core.utils import money

        return money(obj.tax_total / 2)

    def get_sgst(self, obj):
        return obj.tax_total - self.get_cgst(obj)


class ItemInputSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    variant = serializers.IntegerField(required=False, allow_null=True)
    addons = serializers.ListField(child=serializers.IntegerField(), required=False)
    quantity = serializers.IntegerField(min_value=1, max_value=99, default=1)
    notes = serializers.CharField(max_length=200, required=False, allow_blank=True)


class OrderCreateSerializer(serializers.Serializer):
    order_type = serializers.ChoiceField(choices=["dine_in", "takeaway", "delivery"], default="dine_in")
    table = serializers.IntegerField(required=False, allow_null=True)
    area = serializers.IntegerField(required=False, allow_null=True)
    items = ItemInputSerializer(many=True)
    customer_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    customer_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    delivery_address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=255, required=False, allow_blank=True)
    coupon_code = serializers.CharField(max_length=30, required=False, allow_blank=True)
    manual_discount_percent = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, min_value=0)
    guests = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    waiter = serializers.IntegerField(required=False, allow_null=True)


class PaymentInputSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=[m for m, _ in PAYMENT_METHODS])
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    reference = serializers.CharField(max_length=64, required=False, allow_blank=True)


class TicketSerializer(serializers.ModelSerializer):
    order_number = serializers.IntegerField(source="order.number")
    order_type = serializers.CharField(source="order.order_type")
    source = serializers.CharField(source="order.source")
    table_number = serializers.CharField(source="order.table.number", default=None)
    order_notes = serializers.CharField(source="order.notes")
    items = serializers.SerializerMethodField()

    class Meta:
        model = KitchenTicket
        fields = ["id", "order", "order_number", "order_type", "source", "table_number", "order_notes", "round", "status",
                  "created_at", "started_at", "ready_at", "items"]

    def get_items(self, obj):
        return [{"name": i.product_name, "variant": i.variant_name, "qty": i.quantity, "notes": i.notes,
                 "food_type": i.food_type, "addons": [a.name for a in i.addons.all()]}
                for i in obj.items.all() if not i.is_cancelled]
