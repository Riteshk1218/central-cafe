from .base import BaseDeliveryAdapter


class SwiggyAdapter(BaseDeliveryAdapter):
    platform = "swiggy"
    display_name = "Swiggy"
    # No official API access has been granted. Keep False until a real, authorised
    # partner integration is implemented in fetch_new_orders/push_status/verify_webhook.
    officially_supported = False
