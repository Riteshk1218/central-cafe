"""Razorpay readiness (not active). Implements the signature checks Razorpay documents so
that, once keys are configured and the order-creation call is added, payments can be
verified securely on the server. A payment is NEVER trusted from the browser alone.

- Checkout signature: HMAC_SHA256(order_id + "|" + payment_id, key_secret)
- Webhook signature:  HMAC_SHA256(raw_request_body, webhook_secret) in X-Razorpay-Signature
"""
import hashlib
import hmac

from django.conf import settings


def is_configured():
    return bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET)


def _hmac(secret, message: bytes):
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_payment_signature(order_id, payment_id, signature, secret=None):
    secret = secret or settings.RAZORPAY_KEY_SECRET
    if not secret or not signature:
        return False
    expected = _hmac(secret, f"{order_id}|{payment_id}".encode())
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(body: bytes, signature, secret=None):
    secret = secret or settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or not signature:
        return False
    return hmac.compare_digest(_hmac(secret, body), signature)
