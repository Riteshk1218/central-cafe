"""Server-side bill calculation used by POS, website, QR and external orders.

Price resolution for one product (per unit, before variant/add-ons):
  dine-in (POS or QR) -> dining-area price if configured, else base price
  takeaway            -> 'takeaway' channel price, else base
  delivery (own)      -> 'delivery' channel price, else base
  delivery platforms  -> 'external' channel price, else 'delivery', else base
Online orders are never assumed to belong to an AC/Non-AC area.

Bill = subtotal - discounts (offers/coupon/manual) -> taxable
       + GST (per item rate, exclusive or inclusive pricing) + service charge (dine-in)
       + delivery fee, rounded to the nearest rupee if enabled.
"""
from dataclasses import dataclass, field
from decimal import Decimal

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.utils import money
from apps.menu.models import MenuProduct, ProductAddon, ProductVariant
from apps.offers.engine import EngineLine, OrderContext, channel_key, evaluate

ZERO = Decimal("0")


def resolve_unit_price(product, order_type, source, area_id):
    if order_type == "dine_in":
        if area_id:
            for p in product.area_prices.all():
                if p.area_id == area_id:
                    return p.price
        return product.base_price
    channels = {c.channel: c.price for c in product.channel_prices.all()}
    if source in ("swiggy", "zomato", "other_platform"):
        return channels.get("external", channels.get("delivery", product.base_price))
    if order_type == "takeaway":
        return channels.get("takeaway", product.base_price)
    if order_type == "delivery":
        return channels.get("delivery", product.base_price)
    return product.base_price


@dataclass
class ResolvedItem:
    product: MenuProduct
    variant: ProductVariant | None
    addons: list
    quantity: int
    notes: str
    unit_price: Decimal
    addons_total: Decimal
    tax_rate: Decimal


def resolve_items(cafe, raw_items, order_type, source, area_id, *, public=False):
    """Validate client item selections (ids only) and attach server prices.

    raw_items: [{"product": id, "variant": id|None, "addons": [ids], "quantity": n, "notes": ""}]
    Every id is looked up inside this cafe only.
    """
    if not raw_items:
        raise ValidationError({"items": "Add at least one item."})
    if len(raw_items) > 100:
        raise ValidationError({"items": "Too many items in one order."})
    product_ids = {int(i.get("product") or 0) for i in raw_items}
    products = {p.id: p for p in MenuProduct.objects.filter(cafe=cafe, id__in=product_ids)
                .select_related("category").prefetch_related("area_prices", "channel_prices", "variants", "addons")}
    default_tax = cafe.settings.tax_rate
    out = []
    for raw in raw_items:
        try:
            pid = int(raw.get("product") or 0)
            qty = int(raw.get("quantity") or 1)
        except (TypeError, ValueError):
            raise ValidationError({"items": "Invalid item."})
        product = products.get(pid)
        if product is None:
            raise ValidationError({"items": "One of the items is no longer on the menu."})
        if not product.is_available or not product.in_stock or not product.category.is_active:
            raise ValidationError({"items": f"{product.name} is currently unavailable."})
        if qty < 1 or qty > 99:
            raise ValidationError({"items": f"Quantity for {product.name} must be between 1 and 99."})
        variant = None
        variants = list(product.variants.all())
        if raw.get("variant"):
            variant = next((v for v in variants if v.id == int(raw["variant"])), None)
            if variant is None or not variant.is_available:
                raise ValidationError({"items": f"Selected option for {product.name} is not available."})
        elif variants:
            variant = next((v for v in variants if v.is_default and v.is_available), None) or next(
                (v for v in variants if v.is_available), None)
        addon_ids = [int(a) for a in (raw.get("addons") or [])]
        addon_map = {a.id: a for a in product.addons.all()}
        addons = []
        for aid in addon_ids:
            a = addon_map.get(aid)
            if a is None or not a.is_available:
                raise ValidationError({"items": f"An add-on for {product.name} is not available."})
            addons.append(a)
        unit = resolve_unit_price(product, order_type, source, area_id) + (variant.price_delta if variant else ZERO)
        if unit < 0:
            unit = ZERO
        out.append(ResolvedItem(product, variant, addons, qty, str(raw.get("notes") or "")[:200], money(unit),
                                money(sum((a.price for a in addons), ZERO)),
                                product.tax_rate if product.tax_rate is not None else default_tax))
    return out


@dataclass
class BillLine:
    key: int
    product_id: int | None
    category_id: int | None
    unit_price: Decimal
    addons_total: Decimal
    quantity: int
    tax_rate: Decimal
    discount: Decimal = ZERO
    tax: Decimal = ZERO

    @property
    def subtotal(self):
        return money((self.unit_price + self.addons_total) * self.quantity)


@dataclass
class Bill:
    lines: list
    subtotal: Decimal = ZERO
    discounts: list = field(default_factory=list)  # dicts
    discount_total: Decimal = ZERO
    taxable_amount: Decimal = ZERO
    tax_total: Decimal = ZERO
    cgst: Decimal = ZERO
    sgst: Decimal = ZERO
    service_charge: Decimal = ZERO
    delivery_fee: Decimal = ZERO
    round_off: Decimal = ZERO
    grand_total: Decimal = ZERO
    coupon_message: str | None = None
    applied: list = field(default_factory=list)

    def as_dict(self):
        return {
            "subtotal": self.subtotal, "discounts": self.discounts, "discount_total": self.discount_total,
            "taxable_amount": self.taxable_amount, "tax_total": self.tax_total, "cgst": self.cgst, "sgst": self.sgst,
            "service_charge": self.service_charge, "delivery_fee": self.delivery_fee, "round_off": self.round_off,
            "grand_total": self.grand_total, "coupon_message": self.coupon_message,
            "lines": [{"key": ln.key, "unit_price": ln.unit_price, "addons_total": ln.addons_total, "quantity": ln.quantity,
                       "subtotal": ln.subtotal, "discount": ln.discount, "tax_rate": ln.tax_rate, "tax": ln.tax}
                      for ln in self.lines],
        }


def calculate_bill(cafe, lines, *, order_type, source, area_id, customer=None, coupon_code="",
                   manual_discount_percent=ZERO, exclude_order_id=None, entitlements=None, now=None,
                   delivery_fee=ZERO):
    from apps.subscriptions.services import get_entitlements

    s = cafe.settings
    bill = Bill(lines=lines)
    bill.subtotal = sum((ln.subtotal for ln in lines), ZERO)
    ctx = OrderContext(cafe=cafe, channel=channel_key(order_type, source), area_id=area_id, customer=customer,
                       now=now or timezone.now(), exclude_order_id=exclude_order_id,
                       entitlements=entitlements if entitlements is not None else get_entitlements(cafe))
    engine_lines = [EngineLine(ln.key, ln.product_id, ln.category_id, ln.unit_price, ln.addons_total, ln.quantity)
                    for ln in lines]
    applied, bill.coupon_message = evaluate(engine_lines, ctx, coupon_code)
    bill.applied = applied
    by_key = {ln.key: ln for ln in lines}
    for a in applied:
        for k, v in a.allocation.items():
            by_key[k].discount += v
        bill.discounts.append({"source": a.source, "offer_id": a.offer.id, "coupon_id": a.coupon.id if a.coupon else None,
                               "label": a.label, "amount": money(a.amount)})
    offer_total = sum((a.amount for a in applied), ZERO)

    manual_pct = Decimal(manual_discount_percent or 0)
    if manual_pct > 0:
        remaining = bill.subtotal - offer_total
        manual_amount = money(remaining * manual_pct / 100)
        if manual_amount > 0:
            rem_lines = [ln for ln in lines if ln.subtotal - ln.discount > 0]
            base = sum((ln.subtotal - ln.discount for ln in rem_lines), ZERO)
            running = ZERO
            for i, ln in enumerate(rem_lines):
                share = manual_amount - running if i == len(rem_lines) - 1 else money(manual_amount * (ln.subtotal - ln.discount) / base)
                ln.discount += share
                running += share
            bill.discounts.append({"source": "manual", "offer_id": None, "coupon_id": None,
                                   "label": f"Manual discount {manual_pct}%", "amount": manual_amount})
    # keep line discounts consistent with total and never above the line
    for ln in lines:
        ln.discount = min(money(ln.discount), ln.subtotal)
    bill.discount_total = sum((ln.discount for ln in lines), ZERO)

    tax_total = ZERO
    for ln in lines:
        taxable = ln.subtotal - ln.discount
        if s.prices_include_tax:
            ln.tax = money(taxable * ln.tax_rate / (100 + ln.tax_rate))
        else:
            ln.tax = money(taxable * ln.tax_rate / 100)
        tax_total += ln.tax
    bill.tax_total = tax_total
    bill.cgst = money(tax_total / 2)
    bill.sgst = tax_total - bill.cgst
    net = bill.subtotal - bill.discount_total
    bill.taxable_amount = net - tax_total if s.prices_include_tax else net
    if order_type == "dine_in" and s.service_charge_percent:
        bill.service_charge = money(bill.taxable_amount * s.service_charge_percent / 100)
    bill.delivery_fee = money(delivery_fee)
    gross = net + (ZERO if s.prices_include_tax else tax_total) + bill.service_charge + bill.delivery_fee
    if s.round_off:
        rounded = gross.quantize(Decimal("1"), rounding="ROUND_HALF_UP")
        bill.round_off = money(rounded - gross)
        bill.grand_total = money(rounded)
    else:
        bill.grand_total = money(gross)
    return bill


def lines_from_resolved(items):
    return [BillLine(i, it.product.id, it.product.category_id, it.unit_price, it.addons_total, it.quantity, it.tax_rate)
            for i, it in enumerate(items)]


def lines_from_order(order):
    return [BillLine(item.id, item.product_id, item.category_id_snapshot, item.unit_price, item.addons_total,
                     item.quantity, item.tax_rate) for item in order.items.filter(is_cancelled=False)]
