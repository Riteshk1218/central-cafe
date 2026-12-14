# Central Cafe: how it is built

This page explains the design in plain language. For setup steps see the [README](../README.md).

## 1. The big picture

```mermaid
flowchart LR
  subgraph Browser
    A[Super Admin panel /admin]
    B[Cafe panel /app]
    C[Customer website<br/>cafe.localhost or /site/cafe]
  end
  A -- JWT --> API
  B -- JWT + X-Cafe header --> API
  C -- public, no login --> API
  API[Django REST API /api] --> DB[(PostgreSQL)]
  API --> M[Media files<br/>logos, menu photos, proofs]
  API --> E[Email<br/>console or SMTP]
  CRON[Daily reminder job] --> API
```

- **One backend, one database, many cafes.** Every cafe-owned row has a `cafe` column. This is called *shared-database multi-tenancy*. It is simple to run and to back up, and it scales to thousands of cafes.
- **One React app** serves all three interfaces. It decides what to show from the address: `/admin`, `/app`, or a cafe subdomain / `/site/<slug>`.
- **The browser is never trusted.** The frontend hides buttons a user cannot use, but the backend checks everything again: who you are, which cafe, your permission, your plan, prices, discounts and payment status.

## 2. How cafes are kept apart (tenant isolation)

1. A user logs in and receives a JWT access token (30 minutes) and a refresh token (7 days, rotated, blacklisted on logout).
2. Cafe panel requests send the header `X-Cafe: <cafe-slug>`. The slug is only a *choice*.
3. `CafePermission` (in `apps/core/tenancy.py`) looks up an **active membership** of this user in that cafe. If there is none, the API answers **404 Not found**, so another cafe's existence is not even revealed.
4. `TenantViewSet` always filters `queryset.filter(cafe=request.cafe)` and sets `cafe=request.cafe` when creating. The `cafe` field can never be written by the client.
5. `TenantSerializer` limits every linked field (table, product, category, supplier, role...) to rows of the same cafe, so an id from another cafe is rejected as "invalid".
6. Each view lists the permission needed for each action (`permission_map`), for example `orders.create` or `billing.refund`. Owners have all permissions; other roles get the ones the owner ticks.
7. Plan features are checked on the server (`required_feature`, `limit_feature`). If a plan does not include something, the API returns **403** with `code: "upgrade_required"`, and the app shows a friendly upgrade message.
8. Public website endpoints find the cafe by slug, return only public data, and identify tables by a random QR token, never by database id.

Automated tests (`tests/test_auth_tenancy.py`) try to read, change and link another cafe's data and confirm all of it is blocked.

## 3. Plans and subscriptions

- Plans (Basic ₹499, Standard ₹999, Pro ₹1,999, Enterprise custom) and their features live in the database and are edited by the super admin. Nothing about plans is hard-coded in the screens.
- `get_entitlements(cafe)` returns the cafe's current features and limits. During **trial**, **active** and **grace** periods, the plan's features apply. After grace, the cafe becomes **expired**: all data stays, and viewing works, but creating new records and premium features are blocked until renewal.
- Manual payments: the owner submits UPI / bank / cash details with a screenshot. The super admin approves (plan activated or extended from the current end date, invoice generated, history written, owner notified) or rejects with a reason. A UTR number can only be used once.
- Reminders run daily and are de-duplicated with a unique key per cafe, period and day.

## 4. Orders, billing and the floor

- **Prices are calculated only on the server** (`apps/orders/pricing.py`): dining-area price, else channel price (takeaway / delivery / external), else base price, plus size and add-ons. Then offers, coupons and manual discount (capped by role permission and cafe settings), then GST (inclusive or exclusive, split into CGST and SGST), service charge, delivery fee and round-off.
- Each order line keeps a **snapshot** of the name and price at the time of ordering, so later menu changes never alter old bills.
- **Database safety:** order creation, payments, table moves, coupon use and stock changes run inside transactions with row locks. A database rule allows only **one open order per table**, and idempotency keys stop double-taps from creating duplicate orders or payments.
- **Kitchen tickets** are created per round of items, so the kitchen sees what was added later.
- **Live floor map** refreshes every 5 seconds and only re-draws when something changed (a version hash). WebSockets were not used to keep local setup simple.

## 5. Data model (main tables)

```mermaid
erDiagram
  USER ||--o{ CAFE_MEMBERSHIP : "works at"
  CAFE ||--o{ CAFE_MEMBERSHIP : has
  CAFE_ROLE ||--o{ CAFE_MEMBERSHIP : grants
  CAFE ||--|| CAFE_SETTINGS : has
  CAFE ||--o{ CAFE_ROLE : defines
  CAFE ||--|| CAFE_SUBSCRIPTION : has
  SUBSCRIPTION_PLAN ||--o{ PLAN_FEATURE : includes
  SUBSCRIPTION_PLAN ||--o{ CAFE_SUBSCRIPTION : "used by"
  CAFE ||--o{ PAYMENT_TRANSACTION : pays
  PAYMENT_TRANSACTION ||--o{ PAYMENT_PROOF : "has proof"
  PAYMENT_TRANSACTION ||--o| INVOICE : "billed in"
  CAFE ||--o{ SUBSCRIPTION_HISTORY : logs

  CAFE ||--o{ DINING_AREA : has
  DINING_AREA ||--o{ RESTAURANT_TABLE : contains
  DINING_AREA ||--o{ FLOOR_OBJECT : "decorated with"
  RESTAURANT_TABLE ||--o{ TABLE_RESERVATION : booked
  RESTAURANT_TABLE ||--o{ TABLE_SESSION : "occupied in"

  CAFE ||--o{ MENU_CATEGORY : has
  MENU_CATEGORY ||--o{ MENU_PRODUCT : contains
  MENU_PRODUCT ||--o{ PRODUCT_VARIANT : "sizes"
  MENU_PRODUCT ||--o{ PRODUCT_ADDON : "extras"
  MENU_PRODUCT ||--o{ PRODUCT_IMAGE : photos
  MENU_PRODUCT ||--o{ DINING_AREA_PRICE : "area price"
  MENU_PRODUCT ||--o{ CHANNEL_PRICE : "channel price"

  CAFE ||--o{ PROMOTIONAL_OFFER : runs
  PROMOTIONAL_OFFER ||--o{ OFFER_CONDITION : tiers
  PROMOTIONAL_OFFER ||--o{ COUPON : codes
  PROMOTIONAL_OFFER ||--o{ OFFER_REDEMPTION : used

  CAFE ||--o{ CUSTOMER : knows
  CAFE ||--o{ ORDER : receives
  CUSTOMER ||--o{ ORDER : places
  RESTAURANT_TABLE ||--o{ ORDER : "served at"
  ORDER ||--o{ KITCHEN_TICKET : "rounds"
  ORDER ||--o{ ORDER_ITEM : contains
  ORDER_ITEM ||--o{ ORDER_ITEM_ADDON : with
  ORDER ||--o{ ORDER_DISCOUNT : discounted
  ORDER ||--o{ PAYMENT : paid
  PAYMENT ||--o{ REFUND : refunded
  ORDER ||--o{ ORDER_STATUS_HISTORY : tracks

  CAFE ||--o{ INGREDIENT : stocks
  SUPPLIER ||--o{ PURCHASE_ENTRY : supplies
  INGREDIENT ||--o{ PURCHASE_ENTRY : bought
  INGREDIENT ||--o{ STOCK_MOVEMENT : moves
  MENU_PRODUCT ||--o{ RECIPE_ITEM : "made of"
  INGREDIENT ||--o{ RECIPE_ITEM : "used in"
  CAFE ||--o{ EXPENSE : spends
  EXPENSE_CATEGORY ||--o{ EXPENSE : groups

  CAFE ||--o{ DELIVERY_INTEGRATION : connects
  CAFE ||--o{ EXTERNAL_ORDER : imports
  CAFE ||--o{ SUPPORT_TICKET : raises
  USER ||--o{ NOTIFICATION : receives
  CAFE ||--o{ AUDIT_LOG : "audited in"
```

Every table under a cafe (areas, tables, products, orders, ingredients, expenses...) carries the `cafe_id` column and an index on it.

## 6. Backend folders (`backend/apps`)

| App | What it does |
|---|---|
| `core` | Base models, tenant checks, permission checks, error format, file validation, audit log, demo data command |
| `accounts` | Users, login, registration (creates cafe + 14-day trial), password change |
| `tenants` | Cafes, settings, roles and permissions, employees, attendance, cafe context, owner dashboard |
| `subscriptions` | Plans, features, entitlements, payments, proofs, invoices, renewals, reminders |
| `platform_admin` | Super admin API, announcements, support tickets |
| `floor` | Dining areas, tables, floor objects, reservations, live floor, QR codes |
| `menu` | Categories, products, sizes, add-ons, photos, area and channel prices |
| `offers` | Offers, tiers, coupons, redemption limits and the offer engine |
| `orders` | Orders, pricing engine, kitchen tickets, payments, refunds, table transfer / merge / split |
| `crm` | Customers and their history |
| `inventory` | Suppliers, ingredients, purchases, stock movements, recipes, auto stock deduction |
| `expenses` | Expense categories and expenses with receipts |
| `reports` | Sales, items, channels, areas, floor, payments, expenses, inventory, profit estimate, CSV |
| `storefront` | Public customer website API (menu, offers, quote, order, tracking, call waiter) |
| `integrations` | Swiggy / Zomato / other adapters (pending approval), manual entry, logs, Razorpay helpers |
| `notifications` | In-app and email notifications with per-user preferences |

## 7. Frontend folders (`frontend/src`)

| Folder | What it holds |
|---|---|
| `lib/` | API client (tokens, refresh, X-Cafe header, friendly errors), login state, cafe context, formatting |
| `components/ui.jsx` | Shared design system: buttons, cards, forms, tables, dialogs, drawers, toasts, badges |
| `components/CrudPage.jsx` | Reusable list + form screen used by many simple pages |
| `components/OrderPanel.jsx` | Order details, payments, discounts, refunds, receipt |
| `layouts/` | Sidebar shells for the admin and cafe panels |
| `pages/admin/` | Super admin screens |
| `pages/cafe/` | Cafe screens: dashboard, floor map, POS, orders, kitchen, menu, offers, reports... |
| `pages/store/` | Customer website |

## 8. Security checklist

- Passwords hashed by Django (PBKDF2) and checked against weak-password rules.
- JWT with short access tokens, refresh rotation and blacklist on logout.
- Login, registration and public ordering are rate-limited.
- Every query is filtered by cafe; every write checks permission and plan on the server.
- Uploads are checked by content (Pillow for images, PDF header for proofs) and size; payment proofs are only downloadable through an authenticated endpoint.
- Online payment webhooks are verified with an HMAC signature and stay disabled until secrets are configured.
- Important actions (payments, plan changes, refunds, settings, roles) are written to an audit log.
- For production: serve over HTTPS, set `DJANGO_DEBUG=False`, and consider moving tokens to httpOnly cookies.
