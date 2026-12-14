"""Feature catalogue for the backend-driven entitlement system.

Plans store values for these keys in ``plan_features``. The frontend never decides
what a cafe can use: it reads ``/api/cafe/context/`` which is computed here.
"""

LIMIT = "limit"
BOOL = "bool"

FEATURES = [
    # key, label, type, description
    ("max_dining_areas", "Maximum dining areas", LIMIT, "Number of dining areas/sections"),
    ("max_tables", "Maximum tables", LIMIT, "Number of tables across all areas"),
    ("max_products", "Maximum menu products", LIMIT, "Number of menu products"),
    ("max_employees", "Maximum employees", LIMIT, "Staff logins (owner excluded)"),
    ("max_offers", "Maximum offers", LIMIT, "Active promotional offers"),
    ("coupons", "Coupon codes", BOOL, "Create coupon-code offers"),
    ("advanced_discounts", "Advanced discounts", BOOL, "BOGO, tiered, happy hour, category/product offers"),
    ("inventory", "Inventory management", BOOL, "Ingredients, suppliers, purchases, recipes"),
    ("reports", "Reports and analytics", BOOL, "Detailed sales, product, area and profit reports"),
    ("customer_website", "Customer website", BOOL, "Branded public website with online ordering"),
    ("qr_ordering", "QR table ordering", BOOL, "Customers order by scanning the table QR code"),
    ("kitchen_display", "Kitchen display", BOOL, "Kitchen display system (KDS)"),
    ("multi_branch", "Multi-branch support", BOOL, "Link several branches to one business"),
    ("delivery_integrations", "Delivery platform integrations", BOOL, "Swiggy/Zomato adapters and manual entry"),
]

FEATURE_KEYS = [f[0] for f in FEATURES]
FEATURE_TYPES = {f[0]: f[2] for f in FEATURES}

# What a cafe keeps when its subscription has expired past the grace period.
# Data is never deleted; only creation of new records and premium modules are restricted.
RESTRICTED_ENTITLEMENTS = {
    "max_dining_areas": 0,
    "max_tables": 0,
    "max_products": 0,
    "max_employees": 0,
    "max_offers": 0,
    "coupons": False,
    "advanced_discounts": False,
    "inventory": False,
    "reports": False,
    "customer_website": False,
    "qr_ordering": False,
    "kitchen_display": False,
    "multi_branch": False,
    "delivery_integrations": False,
}

DEFAULT_PLANS = [
    {
        "code": "basic", "name": "Basic", "price": 499, "sort": 1,
        "description": "For small cafes getting started with billing and tables.",
        "features": {"max_dining_areas": 2, "max_tables": 10, "max_products": 50, "max_employees": 3, "max_offers": 2,
                     "coupons": False, "advanced_discounts": False, "inventory": False, "reports": False,
                     "customer_website": False, "qr_ordering": False, "kitchen_display": False, "multi_branch": False,
                     "delivery_integrations": False},
    },
    {
        "code": "standard", "name": "Standard", "price": 999, "sort": 2,
        "description": "Floor map, kitchen display, coupons and your own website.",
        "features": {"max_dining_areas": 4, "max_tables": 30, "max_products": 200, "max_employees": 10, "max_offers": 10,
                     "coupons": True, "advanced_discounts": False, "inventory": True, "reports": True,
                     "customer_website": True, "qr_ordering": True, "kitchen_display": True, "multi_branch": False,
                     "delivery_integrations": False},
    },
    {
        "code": "pro", "name": "Pro", "price": 1999, "sort": 3,
        "description": "Everything for busy cafes, including advanced offers and delivery platforms.",
        "features": {"max_dining_areas": 10, "max_tables": 100, "max_products": 1000, "max_employees": 40, "max_offers": 50,
                     "coupons": True, "advanced_discounts": True, "inventory": True, "reports": True,
                     "customer_website": True, "qr_ordering": True, "kitchen_display": True, "multi_branch": False,
                     "delivery_integrations": True},
    },
    {
        "code": "enterprise", "name": "Enterprise", "price": 0, "sort": 4, "custom": True,
        "description": "Custom pricing for chains and multi-branch businesses.",
        "features": {"max_dining_areas": None, "max_tables": None, "max_products": None, "max_employees": None,
                     "max_offers": None, "coupons": True, "advanced_discounts": True, "inventory": True, "reports": True,
                     "customer_website": True, "qr_ordering": True, "kitchen_display": True, "multi_branch": True,
                     "delivery_integrations": True},
    },
]
