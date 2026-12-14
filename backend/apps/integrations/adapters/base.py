from dataclasses import dataclass, field
from decimal import Decimal


class AdapterNotConfigured(Exception):
    """Raised when an adapter is used without approved, configured credentials."""


@dataclass
class NormalizedItem:
    name: str
    quantity: int
    unit_price: Decimal
    product_id: int | None = None  # mapped Central Cafe product, if known
    notes: str = ""


@dataclass
class NormalizedOrder:
    external_id: str
    customer_name: str = ""
    customer_phone: str = ""
    delivery_address: str = ""
    items: list = field(default_factory=list)
    total: Decimal = Decimal("0")
    notes: str = ""
    raw: dict = field(default_factory=dict)


class BaseDeliveryAdapter:
    platform = "base"
    display_name = "Delivery platform"
    #: Set True only after official API access is granted and implemented.
    officially_supported = False

    def __init__(self, integration):
        self.integration = integration

    def is_configured(self):
        return self.officially_supported and self.integration.status == "active" and bool(self.integration.credentials)

    def status_label(self):
        if not self.officially_supported:
            return "Integration Pending Approval"
        return self.integration.get_status_display()

    def _require(self):
        if not self.is_configured():
            raise AdapterNotConfigured(f"{self.display_name}: Integration Pending Approval. Use manual order entry.")

    # ---- contract a real integration must implement
    def fetch_new_orders(self) -> list[NormalizedOrder]:
        self._require()
        raise NotImplementedError

    def acknowledge_order(self, external_id: str, accepted: bool):
        self._require()
        raise NotImplementedError

    def push_status(self, external_id: str, status: str):
        self._require()
        raise NotImplementedError

    def verify_webhook(self, headers: dict, body: bytes) -> bool:
        """Real adapters must verify the platform's signature before trusting a webhook."""
        return False

    def parse_webhook(self, payload: dict) -> NormalizedOrder:
        raise NotImplementedError
