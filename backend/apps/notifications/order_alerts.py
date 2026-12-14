"""Alerts for new online orders (customer scanned the table QR code, or ordered on the cafe website).

1. Portal (always on, cannot be turned off): every staff member who can take payments (owners included) gets an
   in-app notification in the bell, and the order shows in Orders / Floor map as before.
2. Email (optional): sent to the addresses the cafe admin entered in Settings -> Order alerts.
3. WhatsApp (optional): sent to the numbers the cafe admin entered in Settings -> Order alerts.

Email and WhatsApp are sent in the background after the order is saved, so a slow provider never delays the customer.
Every attempt is recorded in OrderAlertLog so the admin can see what was sent and what failed.
"""
import logging
import threading

from django.conf import settings
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import close_old_connections, transaction

from .models import OrderAlertLog
from .whatsapp import WhatsAppError, normalize_number, send_whatsapp

log = logging.getLogger(__name__)

PORTAL_KIND = "new_online_order"
MAX_RECIPIENTS = 5


def split_list(raw):
    return [x.strip() for x in (raw or "").replace(";", ",").replace("\n", ",").split(",") if x.strip()]


def clean_emails(raw):
    """Validate and normalise a comma-separated email list. Raises ValueError with a readable message."""
    from django.core.exceptions import ValidationError

    out = []
    for e in split_list(raw):
        try:
            validate_email(e)
        except ValidationError:
            raise ValueError(f"'{e}' is not a valid email address.") from None
        if e.lower() not in [x.lower() for x in out]:
            out.append(e)
    if len(out) > MAX_RECIPIENTS:
        raise ValueError(f"Enter at most {MAX_RECIPIENTS} email addresses.")
    return out


def clean_numbers(raw):
    from .whatsapp import is_valid_number

    out = []
    for n in split_list(raw):
        num = normalize_number(n)
        if not is_valid_number(num):
            raise ValueError(f"'{n}' is not a valid WhatsApp number. Use the full number with country code, e.g. 919876543210.")
        if num not in out:
            out.append(num)
    if len(out) > MAX_RECIPIENTS:
        raise ValueError(f"Enter at most {MAX_RECIPIENTS} WhatsApp numbers.")
    return out


def build_message(order, ticket=None):
    """Title, items line, full text and WhatsApp template parameters for an order (or one added round)."""
    cafe = order.cafe
    where = f"Table {order.table.number}" if order.table_id else order.get_order_type_display()
    source = "QR" if order.source == "qr" else "website"
    if ticket is not None and ticket.round > 1:
        title = f"More items on {source} order #{order.number} - {where}"
        items_qs = ticket.items.filter(is_cancelled=False)
    else:
        title = f"New {source} order #{order.number} - {where}"
        items_qs = order.items.filter(is_cancelled=False)
    items = ", ".join(f"{i.quantity} x {i.product_name}" + (f" ({i.variant_name})" if i.variant_name else "")
                      for i in items_qs) or "-"
    total = f"Rs {order.grand_total}"
    link = f"{settings.FRONTEND_URL.rstrip('/')}/app/orders?open={order.id}"
    lines = [f"{cafe.name}: {title}", f"Items: {items}", f"Order total: {total}"]
    if order.customer_name or order.customer_phone:
        lines.append(f"Customer: {' '.join(x for x in [order.customer_name, order.customer_phone] if x)}")
    if order.order_type == "delivery" and order.delivery_address:
        lines.append(f"Deliver to: {order.delivery_address}")
    if order.notes:
        lines.append(f"Note: {order.notes}")
    lines.append(f"Open in portal: {link}")
    text = "\n".join(lines)
    # WhatsApp template variables may not contain new lines: {{1}} cafe, {{2}} title, {{3}} items, {{4}} total, {{5}} link
    params = [cafe.name, title, items[:900], total, link]
    return title, items, text, params


def _deliver(cafe, order, title, text, params, emails, numbers, is_test=False):
    """Send email + WhatsApp and record each attempt. Returns a list of result dicts."""
    results = []
    if emails:
        try:
            send_mail(f"[{cafe.name}] {title}", text, settings.DEFAULT_FROM_EMAIL, emails, fail_silently=False)
            for e in emails:
                results.append({"channel": "email", "recipient": e, "status": "sent", "error": ""})
        except Exception as exc:  # noqa: BLE001
            log.warning("Order alert email for cafe %s failed: %s", cafe.pk, exc)
            for e in emails:
                results.append({"channel": "email", "recipient": e, "status": "failed", "error": str(exc)[:255]})
    for n in numbers:
        try:
            send_whatsapp(n, text, params)
            results.append({"channel": "whatsapp", "recipient": n, "status": "sent", "error": ""})
        except WhatsAppError as exc:
            log.warning("Order alert WhatsApp for cafe %s failed: %s", cafe.pk, exc)
            results.append({"channel": "whatsapp", "recipient": n, "status": "failed", "error": str(exc)[:255]})
    OrderAlertLog.objects.bulk_create([
        OrderAlertLog(cafe=cafe, order=order, title=title[:160], is_test=is_test, **r) for r in results])
    return results


def external_recipients(cafe_settings):
    emails = clean_emails(cafe_settings.order_alert_emails) if cafe_settings.order_alert_email_enabled else []
    numbers = clean_numbers(cafe_settings.order_alert_whatsapp_numbers) if cafe_settings.order_alert_whatsapp_enabled else []
    return emails, numbers


def _run(fn):
    if settings.ORDER_ALERTS_ASYNC:
        def target():
            close_old_connections()
            try:
                fn()
            except Exception:  # noqa: BLE001
                log.exception("Order alert failed")
            finally:
                close_old_connections()
        threading.Thread(target=target, daemon=True).start()
    else:
        fn()


def alert_new_online_order(order):
    """Call after an online (QR / website) order is created or gets more items. Runs once the transaction commits."""
    from .services import notify_cafe_permission

    order_id = order.pk

    def send():
        from apps.orders.models import Order

        o = Order.objects.select_related("cafe", "cafe__settings", "table").get(pk=order_id)
        ticket = o.tickets.order_by("-round", "-id").first()
        title, items, text, params = build_message(o, ticket)
        dedup = f"online:{ticket.pk}" if ticket else f"online:o{o.pk}"

        # 1. Portal: always, for everyone who handles payments. User preferences cannot switch this off.
        created = notify_cafe_permission(o.cafe, "billing.payment", PORTAL_KIND, title,
                                         f"{items} - Rs {o.grand_total}", link=f"/app/orders?open={o.id}", dedup_key=dedup)
        if not created:
            return  # same round already alerted (duplicate submit / retry)

        # 2/3. Email and WhatsApp: only what the cafe admin switched on.
        s = o.cafe.settings
        if o.source != "qr" and not s.order_alert_include_website:
            return
        try:
            emails, numbers = external_recipients(s)
        except ValueError as exc:
            log.warning("Order alert recipients for cafe %s are invalid: %s", o.cafe_id, exc)
            return
        if not emails and not numbers:
            return
        if OrderAlertLog.objects.filter(order=o, title=title[:160], is_test=False).exists():
            return  # same round already alerted (duplicate submit)
        cafe_id = o.cafe_id

        def deliver():
            from apps.tenants.models import Cafe

            _deliver(Cafe.objects.get(pk=cafe_id), Order.objects.get(pk=order_id), title, text, params, emails, numbers)

        _run(deliver)

    transaction.on_commit(send)


def send_test_alert(cafe):
    """Send a sample alert to the configured email/WhatsApp recipients right now. Returns results."""
    emails, numbers = external_recipients(cafe.settings)
    link = f"{settings.FRONTEND_URL.rstrip('/')}/app/orders"
    title = "Test alert - New QR order #0 - Table T-1"
    items = "2 x Cold Coffee, 1 x Paneer Pizza"
    text = (f"{cafe.name}: {title}\nItems: {items}\nOrder total: Rs 0.00\n"
            f"This is a test. Real alerts are sent when a customer orders by QR code.\nOpen in portal: {link}")
    params = [cafe.name, title, items, "Rs 0.00", link]
    return _deliver(cafe, None, title, text, params, emails, numbers, is_test=True)
