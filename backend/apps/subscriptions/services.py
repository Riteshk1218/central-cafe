from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessError, UpgradeRequired
from apps.core.utils import add_months, money

from .features import FEATURE_TYPES, FEATURES, LIMIT, RESTRICTED_ENTITLEMENTS
from .models import (CafeSubscription, Invoice, PaymentTransaction, PlatformSettings, SubscriptionHistory,
                     SubscriptionPlan)


def today():
    return timezone.localdate()


@dataclass
class SubscriptionState:
    status: str  # trial | active | grace | expired | none
    plan: SubscriptionPlan | None
    end_date: date | None
    days_left: int | None
    grace_until: date | None


def subscription_state(cafe, on=None) -> SubscriptionState:
    on = on or today()
    sub = getattr(cafe, "subscription", None)
    try:
        sub = CafeSubscription.objects.select_related("plan").get(cafe=cafe)
    except CafeSubscription.DoesNotExist:
        return SubscriptionState("none", None, None, None, None)
    grace_days = PlatformSettings.load().grace_days
    grace_until = sub.end_date + timedelta(days=grace_days)
    days_left = (sub.end_date - on).days
    if sub.status == "cancelled":
        status = "expired"
    elif on <= sub.end_date:
        status = "trial" if sub.status == "trial" else "active"
    elif on <= grace_until and sub.status != "trial":
        status = "grace"
    else:
        status = "expired"
    return SubscriptionState(status, sub.plan, sub.end_date, days_left, grace_until)


def get_entitlements(cafe, on=None) -> dict:
    """Return the effective features/limits for a cafe right now.

    Active, trial and grace-period cafes get their plan's features.
    Expired cafes fall back to RESTRICTED_ENTITLEMENTS: they keep and can use
    all existing data, but cannot create new limited records or use premium modules.
    """
    state = subscription_state(cafe, on)
    if state.status in ("trial", "active", "grace") and state.plan:
        return state.plan.feature_map()
    return dict(RESTRICTED_ENTITLEMENTS)


FEATURE_LABELS = {k: label for k, label, _t, _d in FEATURES}


def require_feature(cafe, key, entitlements=None):
    ent = entitlements if entitlements is not None else get_entitlements(cafe)
    if not ent.get(key):
        raise UpgradeRequired(
            f"{FEATURE_LABELS.get(key, key)} is not included in your current plan. Upgrade to unlock it.",
            feature=key,
        )


def check_limit(cafe, key, current_count, adding=1, entitlements=None):
    assert FEATURE_TYPES[key] == LIMIT
    ent = entitlements if entitlements is not None else get_entitlements(cafe)
    limit = ent.get(key)
    if limit is None:
        return
    if current_count + adding > limit:
        label = FEATURE_LABELS[key].replace("Maximum ", "")
        raise UpgradeRequired(
            f"You have reached your plan limit of {limit} {label}. Upgrade your plan to add more. "
            "Your existing data is safe.",
            feature=key,
            limit=limit,
        )


# ------------------------------------------------------------------ lifecycle

def start_trial(cafe, user=None):
    ps = PlatformSettings.load()
    plan = SubscriptionPlan.objects.filter(code=ps.trial_plan_code).first() or SubscriptionPlan.objects.first()
    start = today()
    end = start + timedelta(days=ps.trial_days)
    sub = CafeSubscription.objects.create(cafe=cafe, plan=plan, status="trial", start_date=start, end_date=end)
    SubscriptionHistory.objects.create(cafe=cafe, plan=plan, event="trial_started", start_date=start, end_date=end,
                                       created_by=user, note=f"{ps.trial_days}-day free trial")
    return sub


def expected_amount(plan, billing_cycle, months):
    if billing_cycle == "yearly" and plan.price_yearly:
        return money(plan.price_yearly * max(1, months // 12 or 1))
    return money(plan.price_monthly * months)


def next_invoice_number(prefix):
    year = today().year
    base = f"{prefix}-{year}-"
    last = Invoice.objects.select_for_update().filter(number__startswith=base).order_by("-number").first()
    seq = int(last.number.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{base}{seq:05d}"


def create_invoice(cafe, plan, payment, period_start, period_end, amount):
    ps = PlatformSettings.load()
    amount = money(amount)
    rate = Decimal(ps.subscription_tax_rate)
    if ps.prices_include_tax:
        subtotal = money(amount * 100 / (100 + rate))
        tax = amount - subtotal
        total = amount
    else:
        subtotal = amount
        tax = money(amount * rate / 100)
        total = subtotal + tax
    return Invoice.objects.create(
        number=next_invoice_number(ps.invoice_prefix), cafe=cafe, payment=payment, plan=plan,
        period_start=period_start, period_end=period_end, subtotal=subtotal, tax_rate=rate, tax_amount=tax,
        total=total,
        billed_to={"name": cafe.name, "address": cafe.address, "city": cafe.city, "gstin": cafe.gstin,
                   "email": cafe.email, "phone": cafe.phone},
        seller={"name": ps.platform_name, "email": ps.support_email, **(ps.seller_details or {})},
    )


@transaction.atomic
def approve_payment(payment_id, admin_user, note=""):
    """Verify a manual payment and activate the subscription. All-or-nothing."""
    from apps.notifications.services import notify_cafe_owners

    payment = PaymentTransaction.objects.select_for_update().select_related("cafe", "plan").get(pk=payment_id)
    if payment.status != "pending":
        raise BusinessError(f"This payment is already {payment.status}.")
    cafe = payment.cafe
    sub = CafeSubscription.objects.select_for_update().select_related("plan").filter(cafe=cafe).first()
    plan = payment.plan
    months = payment.months if payment.billing_cycle == "monthly" else 12 * max(1, payment.months // 12 or 1)
    on = today()

    if sub and sub.status == "active" and sub.plan_id == plan.id and sub.end_date >= on:
        start = sub.start_date
        new_start_for_period = sub.end_date + timedelta(days=1)
        end = add_months(sub.end_date, months)
        event = "renewed"
    else:
        start = on
        new_start_for_period = on
        end = add_months(on, months) - timedelta(days=1)
        if sub and sub.plan_id != plan.id and sub.status == "active":
            event = "upgraded" if plan.price_monthly >= sub.plan.price_monthly else "downgraded"
        else:
            event = "activated"

    if sub is None:
        sub = CafeSubscription(cafe=cafe)
    sub.plan = plan
    sub.status = "active"
    sub.start_date = start
    sub.end_date = end
    sub.billing_cycle = payment.billing_cycle
    sub.save()

    payment.status = "approved"
    payment.reviewed_by = admin_user
    payment.reviewed_at = timezone.now()
    if note:
        payment.note = note[:255]
    payment.save()

    invoice = create_invoice(cafe, plan, payment, new_start_for_period, end, payment.amount)
    SubscriptionHistory.objects.create(cafe=cafe, plan=plan, event=event, start_date=new_start_for_period,
                                       end_date=end, amount=payment.amount, payment=payment, created_by=admin_user,
                                       note=note[:255])
    notify_cafe_owners(
        cafe, kind="payment_approved", title="Payment approved - subscription active",
        body=f"Your payment of Rs {payment.amount} was verified. {plan.name} plan is active until {end:%d %b %Y}. "
             f"Invoice {invoice.number} is ready.",
        link="/app/subscription",
    )
    return payment, sub, invoice


@transaction.atomic
def reject_payment(payment_id, admin_user, reason):
    from apps.notifications.services import notify_cafe_owners

    if not reason:
        raise BusinessError("Please give a reason so the cafe owner knows what to fix.")
    payment = PaymentTransaction.objects.select_for_update().get(pk=payment_id)
    if payment.status != "pending":
        raise BusinessError(f"This payment is already {payment.status}.")
    payment.status = "rejected"
    payment.reviewed_by = admin_user
    payment.reviewed_at = timezone.now()
    payment.rejection_reason = reason[:255]
    payment.save()
    notify_cafe_owners(payment.cafe, kind="payment_rejected", title="Payment could not be verified",
                       body=f"Your payment request of Rs {payment.amount} was rejected: {reason}", link="/app/subscription")
    return payment


@transaction.atomic
def admin_change_plan(cafe, plan, end_date, admin_user, status="active", note=""):
    sub = CafeSubscription.objects.select_for_update().filter(cafe=cafe).first()
    if sub is None:
        sub = CafeSubscription(cafe=cafe, start_date=today())
    sub.plan = plan
    sub.end_date = end_date
    sub.status = status
    sub.save()
    SubscriptionHistory.objects.create(cafe=cafe, plan=plan, event="admin_change", start_date=sub.start_date,
                                       end_date=end_date, created_by=admin_user, note=note or "Changed by super admin")
    return sub


# ------------------------------------------------------------------ reminders

def run_renewal_reminders(on=None):
    """Send expiry reminders (once per offset per subscription period) and mark expired subscriptions.

    Safe to run many times a day: every reminder has a dedup key.
    Returns a dict with counts for logging.
    """
    from apps.notifications.services import notify_cafe_owners, notify_platform_admins

    on = on or today()
    ps = PlatformSettings.load()
    offsets = sorted({int(x) for x in (ps.reminder_days or [])}, reverse=True)
    sent = 0
    expired = 0
    for sub in CafeSubscription.objects.select_related("cafe", "plan").exclude(status="cancelled"):
        days_left = (sub.end_date - on).days
        if days_left in offsets:
            if days_left > 0:
                title = f"Subscription expires in {days_left} day{'s' if days_left != 1 else ''}"
            elif days_left == 0:
                title = "Subscription expires today"
            else:
                title = f"Subscription expired {-days_left} day{'s' if days_left != -1 else ''} ago"
            grace_until = sub.end_date + timedelta(days=ps.grace_days)
            body = (f"{sub.cafe.name}: {sub.plan.name} plan ({sub.get_status_display()}) ends on {sub.end_date:%d %b %Y}. "
                    f"Renew to keep all features. Grace period until {grace_until:%d %b %Y}; your data is always kept.")
            key = f"renewal:{sub.cafe_id}:{sub.end_date.isoformat()}:{days_left}"
            sent += notify_cafe_owners(sub.cafe, "renewal_reminder", title, body, dedup_key=key, link="/app/subscription")
            sent += notify_platform_admins("renewal_reminder", title, body, dedup_key=key, cafe=sub.cafe,
                                           link=f"/admin/cafes/{sub.cafe_id}")
        if days_left < 0 and sub.status in ("active", "trial"):
            grace_over = on > sub.end_date + timedelta(days=ps.grace_days if sub.status == "active" else 0)
            if grace_over:
                sub.status = "expired"
                sub.save(update_fields=["status", "updated_at"])
                SubscriptionHistory.objects.create(cafe=sub.cafe, plan=sub.plan, event="expired",
                                                   start_date=sub.start_date, end_date=sub.end_date,
                                                   note="Expired after grace period. Data preserved.")
                expired += 1
    return {"reminders_sent": sent, "expired": expired}
