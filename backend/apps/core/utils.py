import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

TWO = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(value or 0).quantize(TWO, rounding=ROUND_HALF_UP)


def add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def audit(request, action, entity="", entity_id="", message="", data=None, cafe=None, user=None):
    from .models import AuditLog

    user = user or (request.user if request is not None and request.user.is_authenticated else None)
    cafe = cafe or getattr(request, "cafe", None)
    return AuditLog.objects.create(
        cafe=cafe,
        user=user,
        action=action,
        entity=entity,
        entity_id=str(entity_id or ""),
        message=message[:255],
        data=data or {},
        ip_address=client_ip(request),
    )
