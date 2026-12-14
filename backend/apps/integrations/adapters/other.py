from .base import BaseDeliveryAdapter


class OtherDeliveryAdapter(BaseDeliveryAdapter):
    platform = "other"
    display_name = "Other delivery platform"
    # No official API access has been granted. Keep False until a real, authorised
    # partner integration is implemented in fetch_new_orders/push_status/verify_webhook.
    officially_supported = False
