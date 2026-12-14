"""Permission codes used by cafe roles. Enforced on the backend for every cafe API."""

PERMISSIONS = {
    "dashboard.view": "View dashboard",
    "floor.view": "View cafe floor map",
    "floor.operate": "Operate tables (status, waiter, reservations, transfer/merge)",
    "floor.manage_layout": "Edit dining areas and floor layout",
    "orders.view": "View orders",
    "orders.create": "Create orders and add items",
    "orders.update_status": "Update order status",
    "orders.cancel": "Cancel orders",
    "kitchen.view": "Use kitchen display",
    "billing.payment": "Generate bills and accept payments",
    "billing.discount": "Apply manual discounts",
    "billing.refund": "Record refunds",
    "menu.view": "View menu",
    "menu.manage": "Manage menu, prices, variants and add-ons",
    "offers.manage": "Manage offers and coupons",
    "customers.view": "View customers",
    "customers.manage": "Manage customers",
    "employees.manage": "Manage employees, roles and attendance",
    "inventory.manage": "Manage inventory, suppliers and recipes",
    "expenses.manage": "Manage expenses",
    "reports.view": "View reports",
    "website.manage": "Manage customer website and branding",
    "subscription.manage": "Manage subscription and payments",
    "settings.manage": "Manage cafe settings",
    "integrations.manage": "Manage delivery platform integrations",
}

ALL = list(PERMISSIONS.keys())

DEFAULT_ROLES = {
    "owner": {"name": "Cafe Owner", "permissions": ALL},
    "manager": {
        "name": "Manager",
        "permissions": [p for p in ALL if p not in ("subscription.manage", "employees.manage", "settings.manage")],
    },
    "cashier": {
        "name": "Cashier",
        "permissions": [
            "dashboard.view", "floor.view", "floor.operate", "orders.view", "orders.create",
            "orders.update_status", "billing.payment", "menu.view", "customers.view", "customers.manage",
        ],
    },
    "waiter": {
        "name": "Waiter",
        "permissions": ["floor.view", "floor.operate", "orders.view", "orders.create", "orders.update_status", "menu.view"],
    },
    "kitchen": {"name": "Kitchen Staff", "permissions": ["kitchen.view", "orders.view", "orders.update_status", "menu.view"]},
    "inventory_manager": {"name": "Inventory Manager", "permissions": ["inventory.manage", "menu.view", "reports.view"]},
    "accountant": {
        "name": "Accountant",
        "permissions": ["dashboard.view", "orders.view", "expenses.manage", "reports.view", "customers.view"],
    },
}
