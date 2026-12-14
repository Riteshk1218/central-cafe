"""WhatsApp sending. Two providers, chosen with WHATSAPP_PROVIDER in .env:

- "console" (default): the message is only printed in the backend terminal / log. Good for local testing, costs nothing.
- "meta": WhatsApp Business Cloud API (Meta). Needs WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID.

WhatsApp only lets a business start a conversation with an approved *template*. Set WHATSAPP_TEMPLATE_NAME to your
approved template (see docs/ORDER_ALERTS.md for the template text). Without a template, a plain text message is sent,
which WhatsApp delivers only if that number messaged your business number in the last 24 hours.
"""
import json
import logging
import re
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)

PHONE_RE = re.compile(r"^[1-9][0-9]{9,14}$")


class WhatsAppError(Exception):
    pass


def normalize_number(raw):
    """'+91 98765-43210' -> '919876543210'. A 10-digit number gets the default country code (WHATSAPP_DEFAULT_COUNTRY_CODE)."""
    digits = re.sub(r"[^0-9]", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = settings.WHATSAPP_DEFAULT_COUNTRY_CODE + digits
    return digits


def is_valid_number(number):
    return bool(PHONE_RE.match(number or ""))


def is_configured():
    """True when real WhatsApp messages will go out (not just printed)."""
    return settings.WHATSAPP_PROVIDER == "meta" and bool(settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)


def provider_status():
    if settings.WHATSAPP_PROVIDER == "meta":
        if is_configured():
            return "meta"
        return "meta_missing_credentials"
    return "console"


def send_whatsapp(to, text, template_params=None):
    """Send one message. `text` is the full message; `template_params` fill the template's {{1}}, {{2}}... body
    variables when a template is configured. Raises WhatsAppError on failure."""
    number = normalize_number(to)
    if not is_valid_number(number):
        raise WhatsAppError(f"Invalid WhatsApp number: {to}")
    provider = settings.WHATSAPP_PROVIDER
    if provider == "console":
        log.info("WhatsApp (console mode) to %s:\n%s", number, text)
        print(f"\n----- WhatsApp to +{number} (console mode, not really sent) -----\n{text}\n-----\n", flush=True)
        return
    if provider != "meta":
        raise WhatsAppError(f"Unknown WHATSAPP_PROVIDER: {provider}")
    if not is_configured():
        raise WhatsAppError("WhatsApp is not set up on the server (WHATSAPP_ACCESS_TOKEN / WHATSAPP_PHONE_NUMBER_ID missing).")

    if settings.WHATSAPP_TEMPLATE_NAME:
        params = [{"type": "text", "text": str(p)[:1000] or "-"} for p in (template_params or [text])]
        payload = {"messaging_product": "whatsapp", "to": number, "type": "template",
                   "template": {"name": settings.WHATSAPP_TEMPLATE_NAME,
                                "language": {"code": settings.WHATSAPP_TEMPLATE_LANG},
                                "components": [{"type": "body", "parameters": params}]}}
    else:
        payload = {"messaging_product": "whatsapp", "to": number, "type": "text",
                   "text": {"preview_url": False, "body": text[:4000]}}

    url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=settings.WHATSAPP_TIMEOUT) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode()).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            pass
        raise WhatsAppError(f"WhatsApp API error {exc.code}: {detail or exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise WhatsAppError(f"Could not reach WhatsApp: {exc}") from exc
