"""Delivery platform adapters.

IMPORTANT: Central Cafe does NOT have official Swiggy or Zomato API access. These
adapters define the contract a real integration must implement once a cafe (or the
platform) obtains official partner API approval and credentials. Until then every
adapter reports "Integration Pending Approval" and staff use manual order entry.
"""
from .base import AdapterNotConfigured, BaseDeliveryAdapter, NormalizedOrder  # noqa: F401
from .other import OtherDeliveryAdapter
from .swiggy import SwiggyAdapter
from .zomato import ZomatoAdapter

ADAPTERS = {"swiggy": SwiggyAdapter, "zomato": ZomatoAdapter, "other": OtherDeliveryAdapter}


def get_adapter(integration):
    return ADAPTERS[integration.platform](integration)
