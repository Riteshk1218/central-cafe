"""Order lifecycle. Every state-changing operation runs in a database transaction and
locks the rows it changes (SELECT ... FOR UPDATE) so concurrent staff actions are safe."""
import secrets
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.exceptions import BusinessError, Conflict
from apps.core.utils import money
from apps.crm.models import Customer
from apps.floor.models import DiningArea, RestaurantTable, TableSession
from apps.offers.models import Coupon, OfferRedemption, PromotionalOffer
from apps.tenants.models import CafeSettings

from .models import (OPEN_STATUSES, KitchenTicket, Order, OrderDiscount, OrderItem, OrderItemAddon,
                     OrderStatusHistory, Payment, Refund)
from .pricing import calculate_bill, lines_from_order, resolve_items

ZERO = Decimal("0")

TRANSITIONS = {
    "new": {"accepted", "preparing", "ready", "cancelled"},
    "accepted": {"preparing", "ready", "cancelled"},
    "preparing": {"ready", "cancelled"},
    "ready": {"served", "completed", "cancelled"},
    "served": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def set_table_status(table, status):
    if table.status != status:
        table.status = status
        table.status_changed_at = timezone.now()
        table.save(update_fields=["status", "status_changed_at", "updated_at"])


def next_order_number(cafe):
    s = CafeSettings.objects.select_for_update().get(cafe=cafe)
    number = s.next_order_number
    last = Order.objects.filter(cafe=cafe).aggregate(m=Max("number"))["m"] or 0
    number = max(number, last + 1)
    s.next_order_number = number + 1
    s.save(update_fields=["next_order_number"])
    return number


def get_or_create_customer(cafe, name, phone, email=""):
    phone = (phone or "").strip()
    if not phone:
        return None
    customer, created = Customer.objects.get_or_create(cafe=cafe, phone=phone, defaults={"name": name or "Guest", "email": email or ""})
    if not created and name and customer.name in ("", "Guest"):
        customer.name = name
        customer.save(update_fields=["name", "updated_at"])
    return customer


def log_status(order, from_status, to_status, user=None, note=""):
    OrderStatusHistory.objects.create(order=order, from_status=from_status, to_status=to_status, changed_by=user,
                                      note=note[:255])


def _create_items(order, resolved, ticket):
    for it in resolved:
        item = OrderItem.objects.create(
            cafe=order.cafe, order=order, ticket=ticket, product=it.product, variant=it.variant,
            category_id_snapshot=it.product.category_id, product_name=it.product.name,
            variant_name=it.variant.name if it.variant else "", food_type=it.product.food_type,
            unit_price=it.unit_price, addons_total=it.addons_total, quantity=it.quantity, tax_rate=it.tax_rate,
            notes=it.notes,
        )
        for a in it.addons:
            OrderItemAddon.objects.create(item=item, addon=a, name=a.name, price=a.price)


def recalculate(order, entitlements=None):
    """Recompute all totals from item snapshots, re-evaluate offers and sync redemptions."""
    lines = lines_from_order(order)
    if not lines:
        Order.objects.filter(pk=order.pk).update(subtotal=0, discount_total=0, taxable_amount=0, tax_total=0,
                                                 service_charge=0, round_off=0, grand_total=0)
        order.discounts.all().delete()
        order.offer_redemptions.all().delete()
        order.refresh_from_db()
        return None
    bill = calculate_bill(order.cafe, lines, order_type=order.order_type, source=order.source, area_id=order.area_id,
                          customer=order.customer, coupon_code=order.coupon_code,
                          manual_discount_percent=order.manual_discount_percent, exclude_order_id=order.pk,
                          entitlements=entitlements, delivery_fee=order.delivery_fee)
    if order.coupon_code and bill.coupon_message:
        # coupon no longer valid -> drop it rather than silently keeping a stale discount
        order.coupon_code = ""
    by_id = {ln.key: ln for ln in bill.lines}
    for item in order.items.filter(is_cancelled=False):
        ln = by_id[item.id]
        item.line_subtotal = ln.subtotal
        item.discount_amount = ln.discount
        item.tax_amount = ln.tax
        item.line_total = ln.subtotal - ln.discount + (ZERO if order.cafe.settings.prices_include_tax else ln.tax)
        item.save(update_fields=["line_subtotal", "discount_amount", "tax_amount", "line_total", "updated_at"])
    order.items.filter(is_cancelled=True).update(line_subtotal=0, discount_amount=0, tax_amount=0, line_total=0)

    # discounts + redemptions (usage limits). Lock offers/coupons with limits to avoid over-redemption.
    order.discounts.exclude(source="manual").delete()
    order.discounts.filter(source="manual").delete()
    order.offer_redemptions.all().delete()
    for d in bill.discounts:
        OrderDiscount.objects.create(cafe=order.cafe, order=order, source=d["source"], offer_id=d["offer_id"],
                                     coupon_id=d["coupon_id"], label=d["label"][:160], amount=d["amount"])
        if d["offer_id"]:
            offer = PromotionalOffer.objects.select_for_update().get(pk=d["offer_id"])
            coupon = Coupon.objects.select_for_update().get(pk=d["coupon_id"]) if d["coupon_id"] else None
            if offer.usage_limit_total is not None and offer.redemptions.exclude(order=order).count() >= offer.usage_limit_total:
                raise Conflict(f"Offer '{offer.title}' just reached its usage limit. Please refresh the bill.")
            if coupon and coupon.usage_limit is not None and coupon.redemptions.exclude(order=order).count() >= coupon.usage_limit:
                raise Conflict(f"Coupon {coupon.code} just reached its usage limit.")
            OfferRedemption.objects.create(cafe=order.cafe, offer=offer, coupon=coupon, order=order,
                                           customer=order.customer, amount=d["amount"])
    order.subtotal = bill.subtotal
    order.discount_total = bill.discount_total
    order.taxable_amount = bill.taxable_amount
    order.tax_total = bill.tax_total
    order.service_charge = bill.service_charge
    order.round_off = bill.round_off
    order.grand_total = bill.grand_total
    order.save(update_fields=["subtotal", "discount_total", "taxable_amount", "tax_total", "service_charge", "round_off",
                              "grand_total", "coupon_code", "updated_at"])
    _refresh_payment_status(order)
    return bill


def _refresh_payment_status(order):
    net_paid = order.paid_amount - order.refunded_amount
    if order.refunded_amount > 0 and net_paid <= 0:
        status = "refunded"
    elif order.refunded_amount > 0:
        status = "partially_refunded"
    elif order.grand_total > 0 and order.paid_amount >= order.grand_total:
        status = "paid"
    elif order.paid_amount > 0:
        status = "partial"
    elif order.grand_total == 0 and order.items.filter(is_cancelled=False).exists():
        status = "paid"
    else:
        status = "unpaid"
    if status != order.payment_status:
        order.payment_status = status
        order.save(update_fields=["payment_status", "updated_at"])


@transaction.atomic
def create_order(cafe, *, user=None, order_type="dine_in", source="pos", table_id=None, area_id=None, items=None,
                 customer_name="", customer_phone="", customer_email="", delivery_address="", notes="", coupon_code="",
                 manual_discount_percent=ZERO, waiter=None, guests=None, idempotency_key=None, entitlements=None,
                 delivery_fee=ZERO):
    if idempotency_key:
        existing = Order.objects.filter(cafe=cafe, idempotency_key=idempotency_key).first()
        if existing:
            return existing  # duplicate submission (double click / retry) -> same order
    table = None
    area = None
    if order_type == "dine_in":
        if table_id:
            table = (RestaurantTable.objects.select_for_update().select_related("area")
                     .filter(cafe=cafe, pk=table_id).first())
            if table is None:
                raise ValidationError({"table": "Table not found."})
            if not table.is_active or table.status == "out_of_service":
                raise BusinessError(f"Table {table.number} is out of service.")
            if not table.area.is_active:
                raise BusinessError(f"{table.area.name} is not available right now.")
            open_order = Order.objects.filter(table=table, is_open=True).first()
            if open_order:
                raise Conflict(f"Table {table.number} already has an open order #{open_order.number}. "
                               "Add items to that order instead.")
            area = table.area
        elif area_id:
            area = DiningArea.objects.filter(cafe=cafe, pk=area_id).first()
            if area is None:
                raise ValidationError({"area": "Dining area not found."})
    resolved = resolve_items(cafe, items or [], order_type, source, area.id if area else None)
    customer = get_or_create_customer(cafe, customer_name, customer_phone, customer_email)
    order = Order(
        cafe=cafe, number=next_order_number(cafe), order_type=order_type, source=source, table=table, area=area,
        customer=customer, customer_name=customer_name or (customer.name if customer else ""),
        customer_phone=customer_phone, delivery_address=delivery_address, notes=notes[:255], waiter=waiter or (table.assigned_waiter if table else None),
        created_by=user, coupon_code=(coupon_code or "").strip().upper(), manual_discount_percent=manual_discount_percent,
        guests=guests, idempotency_key=idempotency_key, public_token=secrets.token_urlsafe(12), delivery_fee=delivery_fee,
    )
    try:
        with transaction.atomic():
            order.save()
    except IntegrityError:
        # The partial unique index caught a concurrent order on the same table.
        raise Conflict("Another order was just opened on this table. Refresh the floor map.")
    ticket = KitchenTicket.objects.create(cafe=cafe, order=order, round=1)
    _create_items(order, resolved, ticket)
    notify_kitchen_new_ticket(ticket, user)
    log_status(order, "", "new", user)
    recalculate(order, entitlements)
    if table:
        set_table_status(table, "order_placed")
        TableSession.objects.create(cafe=cafe, table=table, order=order, started_at=timezone.now(), guests=guests)
    return order


def lock_order(cafe, order_id):
    order = Order.objects.select_for_update().filter(cafe=cafe, pk=order_id).first()
    if order is None:
        raise ValidationError({"order": "Order not found."})
    return order


@transaction.atomic
def add_items(order, items, user=None, entitlements=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise BusinessError("This order is closed. Start a new order.")
    if order.payment_status == "paid" and order.grand_total > 0:
        raise BusinessError("This order is fully paid. Start a new order for more items.")
    resolved = resolve_items(order.cafe, items, order.order_type, order.source, order.area_id)
    rnd = (order.tickets.aggregate(m=Max("round"))["m"] or 0) + 1
    ticket = KitchenTicket.objects.create(cafe=order.cafe, order=order, round=rnd)
    _create_items(order, resolved, ticket)
    notify_kitchen_new_ticket(ticket, user)
    if order.status in ("ready", "served"):
        log_status(order, order.status, "accepted", user, "More items added")
        order.status = "accepted"
        order.save(update_fields=["status", "updated_at"])
    recalculate(order, entitlements)
    if order.table_id:
        set_table_status(order.table, "order_placed")
    return order


@transaction.atomic
def cancel_item(order, item_id, user=None, entitlements=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise BusinessError("This order is closed.")
    item = order.items.filter(pk=item_id, is_cancelled=False).first()
    if item is None:
        raise ValidationError({"item": "Item not found."})
    item.is_cancelled = True
    item.save(update_fields=["is_cancelled", "updated_at"])
    recalculate(order, entitlements)
    if order.paid_amount > order.grand_total:
        raise BusinessError("Cannot remove this item: the amount already paid would exceed the bill. Record a refund instead.")
    return order


@transaction.atomic
def update_bill_options(order, *, coupon_code=None, manual_discount_percent=None, customer_phone=None, customer_name=None,
                        entitlements=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise BusinessError("This order is closed.")
    if customer_phone is not None:
        order.customer = get_or_create_customer(order.cafe, customer_name or order.customer_name, customer_phone)
        order.customer_phone = customer_phone
        if customer_name:
            order.customer_name = customer_name
    if manual_discount_percent is not None:
        order.manual_discount_percent = manual_discount_percent
    message = None
    if coupon_code is not None:
        order.coupon_code = coupon_code.strip().upper()
    order.save()
    requested = order.coupon_code
    bill = recalculate(order, entitlements)
    if requested and bill is not None and bill.coupon_message:
        message = bill.coupon_message
    return order, message


def _close_table(order, final_status):
    if not order.table_id:
        return
    table = RestaurantTable.objects.select_for_update().get(pk=order.table_id)
    TableSession.objects.filter(table=table, order=order, ended_at__isnull=True).update(ended_at=timezone.now())
    set_table_status(table, final_status)


def _finalize_completed(order, user):
    from apps.inventory.services import deduct_stock_for_order

    order.is_open = False
    order.completed_at = timezone.now()
    order.save(update_fields=["is_open", "completed_at", "updated_at"])
    order.tickets.exclude(status="cancelled").update(status="served")
    after = order.cafe.settings.table_after_payment
    _close_table(order, "cleaning" if after == "cleaning" else "available")
    if order.cafe.settings.auto_deduct_stock and not order.stock_deducted:
        deduct_stock_for_order(order, user)


@transaction.atomic
def change_status(order, to_status, user=None, note=""):
    order = Order.objects.select_for_update().get(pk=order.pk)
    current = order.status
    if to_status == current:
        return order
    if to_status not in TRANSITIONS.get(current, set()):
        raise BusinessError(f"Cannot change order from {order.get_status_display()} to {to_status}.")
    if to_status == "completed" and order.payment_status not in ("paid",):
        raise BusinessError("Collect full payment before completing this order.")
    if to_status == "cancelled":
        if not note:
            raise ValidationError({"note": "Please give a reason for cancelling."})
        if order.paid_amount - order.refunded_amount > 0:
            raise BusinessError("This order has payments. Record a refund before cancelling.")
    order.status = to_status
    order.save(update_fields=["status", "updated_at"])
    log_status(order, current, to_status, user, note)
    if to_status == "cancelled":
        order.is_open = False
        order.cancelled_at = timezone.now()
        order.cancel_reason = note[:255]
        order.save(update_fields=["is_open", "cancelled_at", "cancel_reason", "updated_at"])
        order.offer_redemptions.all().delete()  # free coupon/offer usage
        order.tickets.update(status="cancelled")
        _close_table(order, "available")
    elif to_status == "completed":
        _finalize_completed(order, user)
    else:
        ticket_status = {"preparing": "preparing", "ready": "ready", "served": "served"}.get(to_status)
        if ticket_status:
            order.tickets.exclude(status__in=["cancelled", "served"]).update(status=ticket_status)
        if order.table_id and to_status == "served":
            table = RestaurantTable.objects.select_for_update().get(pk=order.table_id)
            if table.status != "bill_requested":
                set_table_status(table, "occupied")
    return order


@transaction.atomic
def request_bill(order, user=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise BusinessError("This order is closed.")
    order.bill_requested_at = timezone.now()
    order.save(update_fields=["bill_requested_at", "updated_at"])
    if order.table_id:
        set_table_status(RestaurantTable.objects.select_for_update().get(pk=order.table_id), "bill_requested")
    return order


@transaction.atomic
def record_payment(order, method, amount, reference="", user=None, idempotency_key=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if idempotency_key:
        existing = Payment.objects.filter(cafe=order.cafe, idempotency_key=idempotency_key).first()
        if existing:
            return order, existing
    if order.status == "cancelled":
        raise BusinessError("This order is cancelled.")
    amount = money(amount)
    balance = order.grand_total - order.paid_amount
    if amount <= 0:
        raise ValidationError({"amount": "Enter an amount greater than zero."})
    if amount > balance:
        raise ValidationError({"amount": f"Amount is more than the balance due (Rs {balance}). Give change for cash."})
    payment = Payment.objects.create(cafe=order.cafe, order=order, method=method, amount=amount,
                                     reference=reference[:64], received_by=user, idempotency_key=idempotency_key)
    order.paid_amount += amount
    order.save(update_fields=["paid_amount", "updated_at"])
    _refresh_payment_status(order)
    if order.payment_status == "paid" and order.is_open:
        # Food already served (or no kitchen step left): payment completes the order and frees the table.
        if order.status in ("served", "ready"):
            log_status(order, order.status, "completed", user, "Paid")
            order.status = "completed"
            order.save(update_fields=["status", "updated_at"])
            _finalize_completed(order, user)
    return order, payment


@transaction.atomic
def record_refund(order, amount, reason, method="cash", user=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    amount = money(amount)
    refundable = order.paid_amount - order.refunded_amount
    if amount <= 0 or amount > refundable:
        raise ValidationError({"amount": f"Refund must be between 0 and Rs {refundable}."})
    if not reason:
        raise ValidationError({"reason": "Reason is required."})
    refund = Refund.objects.create(cafe=order.cafe, order=order, amount=amount, reason=reason[:255], method=method,
                                   processed_by=user)
    order.refunded_amount += amount
    order.save(update_fields=["refunded_amount", "updated_at"])
    _refresh_payment_status(order)
    return order, refund


# ------------------------------------------------------------------ table operations

def _lock_table(cafe, table_id):
    table = RestaurantTable.objects.select_for_update().filter(cafe=cafe, pk=table_id).first()
    if table is None:
        raise ValidationError({"table": "Table not found."})
    return table


@transaction.atomic
def transfer_table(order, to_table_id, user=None):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open or not order.table_id:
        raise BusinessError("Only open dine-in orders can be transferred.")
    src = _lock_table(order.cafe, order.table_id)
    dst = _lock_table(order.cafe, to_table_id)
    if dst.pk == src.pk:
        raise BusinessError("Choose a different table.")
    if not dst.is_active or dst.status == "out_of_service":
        raise BusinessError(f"Table {dst.number} is out of service.")
    if Order.objects.filter(table=dst, is_open=True).exists():
        raise Conflict(f"Table {dst.number} already has an open order. Use Merge instead.")
    old_status = src.status
    order.table = dst
    area_changed = order.area_id != dst.area_id
    order.area = dst.area
    order.save(update_fields=["table", "area", "updated_at"])
    TableSession.objects.filter(table=src, order=order, ended_at__isnull=True).update(ended_at=timezone.now())
    TableSession.objects.create(cafe=order.cafe, table=dst, order=order, started_at=timezone.now(), guests=order.guests)
    set_table_status(src, "cleaning")
    set_table_status(dst, old_status if old_status not in ("available", "cleaning") else "occupied")
    log_status(order, order.status, order.status, user, f"Transferred from {src.number} to {dst.number}")
    if area_changed:
        # Prices already on the bill are kept (snapshot); new items use the new area's prices.
        pass
    return order


@transaction.atomic
def merge_tables(target_order, source_order_id, user=None, entitlements=None):
    target = Order.objects.select_for_update().get(pk=target_order.pk)
    source = Order.objects.select_for_update().filter(cafe=target.cafe, pk=source_order_id).first()
    if source is None or source.pk == target.pk:
        raise ValidationError({"source_order": "Choose another open order to merge."})
    if not (target.is_open and source.is_open):
        raise BusinessError("Both orders must be open.")
    if source.paid_amount > 0:
        raise BusinessError("The order being merged already has payments. Settle it separately.")
    source.items.update(order=target)
    source.tickets.update(order=target)
    target.notes = (target.notes + f" | merged #{source.number}")[:255]
    target.save(update_fields=["notes", "updated_at"])
    source.status = "cancelled"
    source.is_open = False
    source.cancelled_at = timezone.now()
    source.cancel_reason = f"Merged into order #{target.number}"
    source.save()
    source.offer_redemptions.all().delete()
    log_status(source, "", "cancelled", user, f"Merged into #{target.number}")
    log_status(target, target.status, target.status, user, f"Merged order #{source.number}")
    _close_table(source, "cleaning")
    recalculate(source, entitlements)
    recalculate(target, entitlements)
    return target


@transaction.atomic
def split_table(order, item_ids, to_table_id=None, user=None, entitlements=None):
    """Move selected items to a new order (optionally on another free table)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise BusinessError("This order is closed.")
    items = list(order.items.filter(pk__in=item_ids or [], is_cancelled=False))
    if not items:
        raise ValidationError({"items": "Select items to move."})
    if len(items) == order.items.filter(is_cancelled=False).count():
        raise BusinessError("Leave at least one item on the original order (or use Transfer).")
    if order.paid_amount > 0:
        raise BusinessError("This order already has payments; split before taking payment.")
    table = None
    if to_table_id:
        table = _lock_table(order.cafe, to_table_id)
        if Order.objects.filter(table=table, is_open=True).exists():
            raise Conflict(f"Table {table.number} already has an open order.")
    new = Order.objects.create(
        cafe=order.cafe, number=next_order_number(order.cafe), order_type=order.order_type, source=order.source,
        table=table, area=table.area if table else order.area, customer=None, waiter=order.waiter, created_by=user,
        notes=f"Split from #{order.number}", public_token=secrets.token_urlsafe(12), status=order.status,
    )
    ticket = KitchenTicket.objects.create(cafe=order.cafe, order=new, round=1, status="preparing")
    for it in items:
        it.order = new
        it.ticket = ticket
        it.save(update_fields=["order", "ticket", "updated_at"])
    log_status(new, "", new.status, user, f"Split from #{order.number}")
    recalculate(order, entitlements)
    recalculate(new, entitlements)
    if table:
        set_table_status(table, "occupied")
        TableSession.objects.create(cafe=order.cafe, table=table, order=new, started_at=timezone.now())
    return order, new


def kitchen_ticket_update(ticket, status, user=None):
    with transaction.atomic():
        ticket = KitchenTicket.objects.select_for_update().get(pk=ticket.pk)
        now = timezone.now()
        previous = ticket.status
        ticket.status = status
        if status == "preparing" and not ticket.started_at:
            ticket.started_at = now
        if status == "ready":
            ticket.ready_at = now
        ticket.save()
        if status != previous:
            notify_ticket_progress(ticket, status, user)
        order = Order.objects.select_for_update().get(pk=ticket.order_id)
        if not order.is_open:
            return ticket
        statuses = set(order.tickets.exclude(status="cancelled").values_list("status", flat=True))
        target = None
        if statuses <= {"ready", "served"} and "ready" in statuses and order.status in ("new", "accepted", "preparing"):
            target = "ready"
        elif status == "preparing" and order.status in ("new", "accepted"):
            target = "preparing"
        if target:
            log_status(order, order.status, target, user, f"Kitchen ticket round {ticket.round}")
            order.status = target
            order.save(update_fields=["status", "updated_at"])
    return ticket


# ---------------------------------------------------------------- kitchen notifications
def _ticket_summary(ticket):
    order = ticket.order
    where = f"Table {order.table.number}" if order.table_id else order.get_order_type_display()
    items = ", ".join(f"{i.quantity} x {i.product_name}" + (f" ({i.variant_name})" if i.variant_name else "")
                      for i in ticket.items.filter(is_cancelled=False))
    return where, items


def notify_kitchen_new_ticket(ticket, user=None):
    """Tell kitchen staff (kitchen.view permission) that new items arrived. Sent after the transaction commits."""
    from apps.notifications.services import notify_cafe_permission

    def send():
        where, items = _ticket_summary(ticket)
        extra = f" (round {ticket.round})" if ticket.round > 1 else ""
        notify_cafe_permission(ticket.cafe, "kitchen.view", "kitchen_order",
                               f"New order #{ticket.order.number}{extra} - {where}", items, link="/app/kitchen",
                               exclude_user=user, dedup_key=f"kt:{ticket.pk}:new")

    transaction.on_commit(send)


def notify_ticket_progress(ticket, status, user=None):
    """Kitchen started (preparing) or finished (ready) a ticket: tell owners and the order's waiter."""
    from apps.notifications.services import notify_user
    from apps.tenants.models import CafeMembership

    if status not in ("preparing", "ready"):
        return

    def send():
        order = ticket.order
        where, items = _ticket_summary(ticket)
        kind = "order_ready" if status == "ready" else "order_preparing"
        title = (f"Order #{order.number} is ready to serve - {where}" if status == "ready"
                 else f"Kitchen is preparing order #{order.number} - {where}")
        recipients = {m.user_id: m.user for m in CafeMembership.objects.filter(
            cafe=ticket.cafe, is_owner=True, is_active=True).select_related("user")}
        for m in (order.waiter, order.table.assigned_waiter if order.table_id else None):
            if m and m.is_active and m.cafe_id == ticket.cafe_id:
                recipients[m.user_id] = m.user
        if user is not None:
            recipients.pop(user.pk, None)
        for u in recipients.values():
            if u.is_active:
                notify_user(u, kind, title, items, cafe=ticket.cafe, link=f"/app/orders?open={order.id}",
                            dedup_key=f"kt:{ticket.pk}:{status}")

    transaction.on_commit(send)


__all__ = [
    "create_order", "add_items", "cancel_item", "update_bill_options", "change_status", "request_bill", "record_payment",
    "record_refund", "transfer_table", "merge_tables", "split_table", "kitchen_ticket_update", "recalculate",
    "OPEN_STATUSES",
]
