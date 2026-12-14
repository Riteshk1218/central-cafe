"""Offer & coupon engine. Runs only on the server; the browser never sends discount amounts.

Rules
-----
* An offer is *live* when active, inside its date range, time window (overnight windows
  like 22:00-02:00 supported) and allowed weekdays.
* It is *eligible* for an order when the channel, dining area, customer conditions
  (first order / birthday), usage limits and minimum bill are satisfied.
* Coupon offers (requires_coupon) only apply when their code is entered.
* Stacking: by default only the single best offer applies. When the cafe enables
  stacking, offers are applied by priority, and later offers are added only if
  every applied offer is marked ``stackable``. The total is capped by the cafe's
  ``max_total_discount_percent`` and never exceeds the bill.
* Plans without ``advanced_discounts`` only get bill-level percentage/fixed offers;
  advanced offers stay saved but are skipped (never deleted on downgrade).
"""
from dataclasses import dataclass, field
from decimal import Decimal

from django.utils import timezone

from apps.core.utils import money

from .models import Coupon, OfferRedemption, PromotionalOffer

ZERO = Decimal("0")


class CouponError(Exception):
    pass


def channel_key(order_type, source):
    if source == "qr":
        return "qr"
    if source == "website":
        return "website"
    if source in ("swiggy", "zomato", "other_platform"):
        return "external"
    return order_type  # dine_in | takeaway | delivery


@dataclass
class EngineLine:
    key: int
    product_id: int | None
    category_id: int | None
    unit_price: Decimal  # incl. variant
    addons_total: Decimal  # per unit
    quantity: int

    @property
    def subtotal(self):
        return money((self.unit_price + self.addons_total) * self.quantity)


@dataclass
class OrderContext:
    cafe: object
    channel: str
    area_id: int | None
    customer: object | None
    now: object = None
    exclude_order_id: int | None = None
    entitlements: dict = field(default_factory=dict)


@dataclass
class AppliedDiscount:
    source: str  # offer | coupon
    offer: PromotionalOffer
    coupon: Coupon | None
    label: str
    amount: Decimal
    allocation: dict  # line key -> amount
    stackable: bool
    priority: int


def is_live(offer, now):
    if not offer.is_active:
        return False
    local = timezone.localtime(now)
    today = local.date()
    if offer.start_date and today < offer.start_date:
        return False
    if offer.end_date and today > offer.end_date:
        return False
    if offer.days_of_week and local.weekday() not in [int(d) for d in offer.days_of_week]:
        return False
    if offer.start_time and offer.end_time:
        t = local.time()
        if offer.start_time <= offer.end_time:
            if not (offer.start_time <= t <= offer.end_time):
                return False
        elif not (t >= offer.start_time or t <= offer.end_time):  # overnight window
            return False
    return True


def _usage_counts(offer, coupon, ctx):
    qs = OfferRedemption.objects.filter(offer=offer)
    if ctx.exclude_order_id:
        qs = qs.exclude(order_id=ctx.exclude_order_id)
    total = qs.count()
    per_customer = qs.filter(customer=ctx.customer).count() if ctx.customer else 0
    coupon_total = coupon_customer = 0
    if coupon:
        cqs = qs.filter(coupon=coupon)
        coupon_total = cqs.count()
        coupon_customer = cqs.filter(customer=ctx.customer).count() if ctx.customer else 0
    return total, per_customer, coupon_total, coupon_customer


def check_eligibility(offer, ctx, subtotal, coupon=None):
    """Return None if eligible, otherwise a customer-friendly reason."""
    now = ctx.now or timezone.now()
    if not is_live(offer, now):
        return "This offer is not valid right now."
    if offer.is_advanced and not ctx.entitlements.get("advanced_discounts"):
        return "This offer needs a plan with advanced discounts."
    if offer.channels and ctx.channel not in offer.channels:
        return "This offer is not valid for this order type."
    area_ids = [a.id for a in offer.dining_areas.all()]
    if area_ids and ctx.area_id not in area_ids:
        return "This offer is not valid in this dining area."
    if offer.first_order_only:
        if not ctx.customer:
            return "Enter the customer's phone number to use the first-order offer."
        from apps.orders.models import Order

        prev = Order.objects.filter(customer=ctx.customer, status="completed")
        if ctx.exclude_order_id:
            prev = prev.exclude(pk=ctx.exclude_order_id)
        if prev.exists():
            return "This offer is only for the first order."
    if offer.birthday_only:
        b = getattr(ctx.customer, "birthday", None)
        today = timezone.localdate(now)
        if not b or (b.month, b.day) != (today.month, today.day):
            return "This offer is valid only on the customer's birthday."
    total, per_customer, coupon_total, coupon_customer = _usage_counts(offer, coupon, ctx)
    if offer.usage_limit_total is not None and total >= offer.usage_limit_total:
        return "This offer has reached its usage limit."
    if offer.usage_limit_per_customer is not None:
        if not ctx.customer:
            return "Enter the customer's phone number to use this offer."
        if per_customer >= offer.usage_limit_per_customer:
            return "You have already used this offer the maximum number of times."
    if coupon:
        if coupon.usage_limit is not None and coupon_total >= coupon.usage_limit:
            return "This coupon has reached its usage limit."
        if coupon.per_customer_limit is not None:
            if not ctx.customer:
                return "Enter the customer's phone number to use this coupon."
            if coupon_customer >= coupon.per_customer_limit:
                return "This coupon was already used by this customer."
    if subtotal < offer.min_bill:
        return f"Add Rs {money(offer.min_bill - subtotal)} more to use this offer (minimum bill Rs {money(offer.min_bill)})."
    return None


def _qualifying(offer, lines):
    if offer.scope == "products":
        ids = {p.id for p in offer.products.all()}
        return [ln for ln in lines if ln.product_id in ids]
    if offer.scope == "categories":
        ids = {c.id for c in offer.categories.all()}
        return [ln for ln in lines if ln.category_id in ids]
    return list(lines)


def _proportional(lines, amount):
    total = sum((ln.subtotal for ln in lines), ZERO)
    alloc = {}
    if total <= 0 or amount <= 0:
        return alloc
    remaining = amount
    for i, ln in enumerate(lines):
        share = remaining if i == len(lines) - 1 else money(amount * ln.subtotal / total)
        share = min(share, ln.subtotal)
        alloc[ln.key] = alloc.get(ln.key, ZERO) + share
        remaining -= share
    return alloc


def compute_offer_amount(offer, lines, bill_subtotal):
    """Return (amount, allocation) for one offer on the given lines."""
    qual = _qualifying(offer, lines)
    qual_sub = sum((ln.subtotal for ln in qual), ZERO)
    if not qual or qual_sub <= 0:
        return ZERO, {}
    amount = ZERO
    alloc = None
    if offer.offer_type == "percentage":
        amount = money(qual_sub * offer.value / 100)
    elif offer.offer_type == "fixed":
        amount = min(money(offer.value), qual_sub)
    elif offer.offer_type == "tiered":
        pct = ZERO
        for tier in offer.tiers.all():
            if bill_subtotal >= tier.min_bill:
                pct = max(pct, tier.percent)
        amount = money(qual_sub * pct / 100)
    elif offer.offer_type == "buy_x_get_y":
        x, y = max(1, offer.buy_qty), max(1, offer.get_qty)
        units = []
        for ln in qual:
            units += [(ln.unit_price + ln.addons_total, ln.key)] * ln.quantity
        units.sort(key=lambda u: u[0], reverse=True)
        alloc = {}
        group = x + y
        for start in range(0, len(units) - group + 1, group):
            for price, key in units[start + x:start + group]:  # cheapest y in each group are free
                amount += price
                alloc[key] = alloc.get(key, ZERO) + price
        amount = money(amount)
    if offer.max_discount is not None and amount > offer.max_discount:
        amount = money(offer.max_discount)
        alloc = None
    amount = min(amount, qual_sub)
    if alloc is None:
        alloc = _proportional(qual, amount)
    return amount, alloc


def find_coupon(cafe, code):
    code = (code or "").strip().upper()
    if not code:
        return None
    coupon = (Coupon.objects.select_related("offer").prefetch_related("offer__products", "offer__categories",
                                                                      "offer__dining_areas", "offer__tiers")
              .filter(cafe=cafe, code=code).first())
    if not coupon or not coupon.is_active or not coupon.offer.is_active:
        raise CouponError("This coupon code is not valid.")
    return coupon


def evaluate(lines, ctx, coupon_code=""):
    """Return (applied: list[AppliedDiscount], coupon_message: str|None)."""
    cafe = ctx.cafe
    settings = cafe.settings
    subtotal = sum((ln.subtotal for ln in lines), ZERO)
    candidates = []
    coupon_message = None

    auto_offers = (PromotionalOffer.objects.filter(cafe=cafe, is_active=True, requires_coupon=False)
                   .prefetch_related("products", "categories", "dining_areas", "tiers"))
    for offer in auto_offers:
        if check_eligibility(offer, ctx, subtotal) is None:
            amount, alloc = compute_offer_amount(offer, lines, subtotal)
            if amount > 0:
                candidates.append(AppliedDiscount("offer", offer, None, offer.title, amount, alloc, offer.stackable, offer.priority))

    coupon_candidate = None
    if coupon_code:
        try:
            if not ctx.entitlements.get("coupons"):
                raise CouponError("Coupons are not available on this cafe's current plan.")
            coupon = find_coupon(cafe, coupon_code)
            reason = check_eligibility(coupon.offer, ctx, subtotal, coupon=coupon)
            if reason:
                raise CouponError(reason)
            amount, alloc = compute_offer_amount(coupon.offer, lines, subtotal)
            if amount <= 0:
                raise CouponError("This coupon does not apply to the items in the cart.")
            coupon_candidate = AppliedDiscount("coupon", coupon.offer, coupon, f"Coupon {coupon.code}: {coupon.offer.title}",
                                               amount, alloc, coupon.offer.stackable, coupon.offer.priority)
            candidates.append(coupon_candidate)
        except CouponError as exc:
            coupon_message = str(exc)

    candidates.sort(key=lambda c: (c.priority, c.amount), reverse=True)
    applied = []
    if candidates:
        if not settings.allow_offer_stacking:
            best = max(candidates, key=lambda c: c.amount)
            applied = [best]
        else:
            for c in candidates:
                if not applied or (c.stackable and all(a.stackable for a in applied)):
                    applied.append(c)
    if coupon_candidate and coupon_candidate not in applied:
        coupon_message = "Coupon not applied: a better offer is already applied and offers cannot be combined."

    # Global cap
    cap = money(subtotal * settings.max_total_discount_percent / 100)
    total = sum((a.amount for a in applied), ZERO)
    if total > cap:
        scale = cap / total if total else ZERO
        running = ZERO
        for i, a in enumerate(applied):
            new_amount = cap - running if i == len(applied) - 1 else money(a.amount * scale)
            a.allocation = {k: money(v * scale) for k, v in a.allocation.items()}
            a.amount = new_amount
            running += new_amount
    return applied, coupon_message


def public_offer_queryset(cafe, now=None):
    """Offers that may be shown on the customer website (live and visible only; expired are hidden)."""
    now = now or timezone.now()
    offers = (PromotionalOffer.objects.filter(cafe=cafe, is_active=True, show_on_website=True)
              .prefetch_related("coupons", "tiers"))
    return [o for o in offers if is_live(o, now)]
