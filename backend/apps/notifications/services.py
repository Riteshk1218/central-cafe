"""Notification delivery to staff: in-app + email per user preference.

New online (QR / website) order alerts live in order_alerts.py: the portal alert is compulsory, and email/WhatsApp
go to the recipients the cafe admin configures (not to each user's own email).
"""
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Notification, NotificationPreference

log = logging.getLogger(__name__)


class EmailChannel:
    name = "email"

    def send(self, user, title, body):
        if not user.email:
            return False
        try:
            send_mail(title, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False)
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("Email to %s failed: %s", user.email, exc)
            return False


EXTRA_CHANNELS = [EmailChannel()]

# Kinds that always show in the portal and cannot be switched off by a user. Their email/WhatsApp copies are
# configured once per cafe (Settings -> Order alerts), so per-user email is off for them.
COMPULSORY_IN_APP = {"new_online_order"}


# Frequent, real-time kitchen events: in-app only by default (no email flood). Users can turn email on.
IN_APP_ONLY_BY_DEFAULT = {"kitchen_order", "order_preparing", "order_ready", "table_request"}


def default_email(kind):
    return kind not in IN_APP_ONLY_BY_DEFAULT and kind not in COMPULSORY_IN_APP


def notify_user(user, kind, title, body="", cafe=None, dedup_key="", link=""):
    """Create one notification. Returns 1 if created, 0 if it was a duplicate or disabled."""
    if kind in COMPULSORY_IN_APP:
        in_app, email = True, False
    else:
        pref = NotificationPreference.objects.filter(user=user, kind=kind).first()
        in_app = pref.in_app if pref else True
        email = pref.email if pref else default_email(kind)
    if not in_app and not email:
        return 0
    try:
        with transaction.atomic():
            n = Notification.objects.create(user=user, cafe=cafe, kind=kind, title=title[:160], body=body, link=link,
                                            dedup_key=dedup_key or "", is_read=not in_app, channels=["in_app"] if in_app else [])
    except IntegrityError:
        return 0  # already sent (dedup)
    if email:
        for ch in EXTRA_CHANNELS:
            if ch.send(user, title, body):
                n.channels = n.channels + [ch.name]
                n.email_sent_at = timezone.now()
        n.save(update_fields=["channels", "email_sent_at"])
    return 1


def notify_cafe_owners(cafe, kind, title, body="", dedup_key="", link=""):
    from apps.tenants.models import CafeMembership

    count = 0
    for m in CafeMembership.objects.filter(cafe=cafe, is_owner=True, is_active=True).select_related("user"):
        count += notify_user(m.user, kind, title, body, cafe=cafe, dedup_key=dedup_key, link=link)
    return count


def notify_cafe_permission(cafe, permission, kind, title, body="", link="", exclude_user=None, dedup_key=""):
    from apps.tenants.models import CafeMembership

    count = 0
    for m in CafeMembership.objects.filter(cafe=cafe, is_active=True, user__is_active=True).select_related("user", "role"):
        if exclude_user is not None and m.user_id == exclude_user.pk:
            continue
        if m.has_perm(permission):
            count += notify_user(m.user, kind, title, body, cafe=cafe, link=link, dedup_key=dedup_key)
    return count


def notify_platform_admins(kind, title, body="", dedup_key="", cafe=None, link=""):
    count = 0
    for user in get_user_model().objects.filter(is_platform_admin=True, is_active=True):
        count += notify_user(user, kind, title, body, cafe=cafe, dedup_key=dedup_key, link=link)
    return count
