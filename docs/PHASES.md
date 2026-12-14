# Central Cafe: phase-by-phase summary

All 10 phases are complete. For each phase this page lists what was built, the main files, how to test it and what to expect, and the known limitations.

**Commands used in every phase** (from the README):

```powershell
# terminal 1
cd backend; .\venv\Scripts\Activate.ps1; python manage.py runserver
# terminal 2
cd frontend; npm run dev
# tests
cd backend; python manage.py test tests
```

Unless noted, log in as the demo owner `owner@urbanbrew.local` / `Owner@12345` at http://localhost:5173/login.

**Status at hand-over:** 85 automated backend tests pass. `npm run build` succeeds and lint shows no errors. A headless-browser check opened all 37 screens with no errors and placed a takeaway order and a QR table order on the customer website.

---

## Phase 1: Foundation, login and tenant isolation

**Completed**
- Django project with environment-based settings (`.env`), PostgreSQL, JWT login (username or email), refresh rotation, logout blacklist, rate limits.
- Self-service registration: creates the user, the cafe (with a checked web-address name), default roles, default settings and a 14-day trial.
- Shared-database multi-tenancy: `TenantModel`, `CafePermission`, `TenantViewSet` and `TenantSerializer` filter every query by cafe and reject ids from other cafes.
- Standard error format (`detail`, `errors`, `code`), audit log, file validation.
- React app shell, design system, login, registration and landing page with live plan prices.

**Main files** `backend/config/settings.py`, `backend/apps/core/*`, `backend/apps/accounts/*`, `backend/apps/tenants/services.py`, `frontend/src/lib/*`, `frontend/src/components/ui.jsx`, `frontend/src/pages/auth/*`

**How to test**
1. Open http://localhost:5173/register and create a cafe. You land in the cafe panel with a trial banner.
2. Run `python manage.py test tests.test_auth_tenancy`.

**Expected result** Registration works; the web-address check says whether a name is free; the tests show that one cafe cannot list, open, change or link to another cafe's data (404 or validation error).

**Known limitations** Tokens are kept in browser localStorage (simple for local use; httpOnly cookies are recommended for production). No "forgot password" email flow yet; admins can reset passwords from Admin → Users.

---

## Phase 2: Super Admin panel and editable plans

**Completed**
- Admin dashboard (cafes by status, revenue, pending payments, expiring soon, recent sign-ups).
- Cafe management: create, view, edit profile, suspend / reactivate with reason, change plan and end date, see payments and history.
- User management with password reset.
- Plans and features fully editable (prices, limits, on/off features, trial days, public or hidden). Basic ₹499, Standard ₹999, Pro ₹1,999 and Enterprise (custom) are seeded.
- Announcements, support tickets with replies, activity log, platform reports, platform settings (UPI ID, bank details, GST on subscription, grace days, reminder days).

**Main files** `backend/apps/platform_admin/*`, `backend/apps/subscriptions/features.py`, `backend/apps/subscriptions/migrations/0100_seed_plans.py`, `frontend/src/pages/admin/*`

**How to test** Log in as `admin` / `Admin@12345`. Open Plans, change Basic's "Maximum tables" to 5 and save. Log in as `owner@chaipoint.local` (Basic plan) and try to add more tables than allowed.

**Expected result** The owner sees a clear "You have reached your plan limit of 5 tables. Upgrade your plan to add more. Your existing data is safe." message. Plan changes apply at once, with no code change.

**Known limitations** Custom domains are stored on the cafe but DNS / certificate setup is a deployment task, not automated.

---

## Phase 3: Manual payments, invoices and renewals

**Completed**
- Owner subscription page: current plan, days left, usage bars against limits, plan comparison, payment form (UPI / bank transfer / cash, UTR number, date, screenshot or PDF).
- Admin payment queue with proof viewer, approve or reject with reason.
- Approval in one database transaction: activates or extends the plan (renewals extend from the current end date), creates a GST invoice with its own number series, writes history and notifies the owner. Duplicate UTR numbers are refused.
- Printable invoices for owner and admin.
- Renewal reminders 7 / 3 / 1 / 0 days before and after expiry (configurable), grace period, then "expired" with data kept and creation blocked. Each reminder is sent once only.

**Main files** `backend/apps/subscriptions/services.py`, `.../views.py`, `.../management/commands/send_subscription_reminders.py`, `frontend/src/pages/cafe/Subscription.jsx`, `frontend/src/pages/admin/Payments.jsx`, `frontend/src/pages/cafe/InvoicePrint.jsx`, `backend/scripts/send_reminders.bat`

**How to test**
1. As Chai Corner's owner, open Subscription → Choose "Standard" → pay by UPI with any UTR and an image → submit.
2. As admin, open Payment Requests → view proof → Approve.
3. Back as the owner, refresh: plan shows Standard, an invoice appears, and the bell shows a notification.
4. `python manage.py test tests.test_subscriptions`.

**Expected result** As above. Submitting the same UTR again gives "already used". Rejecting asks for a reason and the owner sees it.

**Known limitations** Payment is verified by a person. Razorpay signature helpers are included and tested, but online payment stays switched off until you add your own Razorpay keys.

---

## Phase 4: Cafe dashboard, roles, permissions and employees

**Completed**
- Owner dashboard: today's sales, net sales, GST, discounts, expenses, orders by status, table occupancy, popular items, low stock, live offers, 7-day chart, subscription card, announcements.
- Sidebar built from the backend: each user sees only modules their role allows; modules not in the plan show a lock and an upgrade message.
- Roles: owner, manager, cashier, waiter, kitchen, inventory manager, accountant, plus custom roles with a tick-box permission editor.
- Employees: create staff logins, set role, salary and joining date, deactivate. Attendance with self check-in / check-out.
- Cafe settings: profile, GST rate (inclusive or exclusive), service charge, round-off, discount caps, offer stacking, bill footer, stock deduction, notification preferences, password change.

**Main files** `backend/apps/tenants/*`, `frontend/src/layouts/CafeLayout.jsx`, `frontend/src/pages/cafe/Dashboard.jsx`, `Employees.jsx`, `Settings.jsx`

**How to test** Log in as `ub-waiter` / `Staff@12345`. The sidebar shows only floor, orders and POS screens. Open http://localhost:5173/app/settings directly.

**Expected result** The waiter sees "You do not have access to this page. Ask your cafe owner."; the API also refuses with 403.

**Known limitations** Permission changes apply on the staff member's next page load, not instantly.

---

## Phase 5: Interactive floor map and tables

**Completed**
- Dining areas (AC, non-AC, outdoor, rooftop...) with colour, table prefix, size and QR on/off.
- Tables drawn top-down with chairs around them (the number of chairs follows the seats), with quick sizes for 2, 4, 4-round, 6, 8 and 10 seats.
- Floor look per dining area: plain white, wood, tiles, marble, carpet, or an uploaded photo of your own floor (saved per area, private to the cafe).
- Tables: bulk create, shapes (square, round, rectangle), capacity, waiter, QR code per table (print one or all), regenerate QR.
- **Manage Layout mode:** drag tables and objects (counter, entrance, kitchen, plants, walls), resize, rotate, snap to grid, auto-arrange, save.
- **Live mode:** colour-coded status with icons and a legend (available, occupied, reserved, order placed, bill requested, cleaning, out of service), running bill, time seated, waiter, "needs assistance" alert, refresh every 5 seconds.
- Table actions: start order, view order, add items, transfer, merge, split, assign waiter, reserve, request bill, take payment, mark cleaning / available / out of service.
- Reservations and table sessions for occupancy reports.

**Main files** `backend/apps/floor/*`, `backend/apps/orders/services.py` (transfer / merge / split), `frontend/src/pages/cafe/FloorMap.jsx`, `Areas.jsx`, `Tables.jsx`

**How to test** Open Cafe Floor Map → Manage Layout → drag a table → Save. Switch to Live Operations, click an available table → Start order.

**Expected result** The new position is kept after refresh. After starting an order the table turns blue ("order placed"), then orange when the bill is requested, then grey ("cleaning") after payment.

**Known limitations** Live updates use 5-second polling instead of WebSockets. The layout editor works best with a mouse or tablet; on small phones Live mode is the intended use.

---

## Phase 6: Menu and pricing

**Completed**
- Categories, products (veg / non-veg / egg, prep time, featured, popular, in stock), sizes with price difference, add-ons, up to 8 photos.
- Different prices per dining area (e.g. AC ₹250, non-AC ₹220) and per channel (takeaway, delivery, delivery apps).
- One server-side pricing engine used by POS, QR, website and delivery entry.

**Main files** `backend/apps/menu/*`, `backend/apps/orders/pricing.py`, `frontend/src/pages/cafe/Menu.jsx`

**How to test** Open Menu → Paneer Pizza → Prices. Then in POS, choose an AC table and a non-AC table and add the pizza to each.

**Expected result** The bill uses each area's own price. Changing the price later does not change old bills (prices are saved on each order line).

---

## Phase 7: Offers and coupons

**Completed**
- Offer types: percentage, fixed amount, tiered bill discount (e.g. Father's Day 10% / 15% / 20%), buy X get Y.
- Apply to the whole bill, products or categories; date range, time window (also overnight), days of week, channels, dining areas, first order, birthday, minimum bill, maximum discount, total and per-customer limits, priority, stackable or not.
- Coupons with their own limits; global discount cap; manual discount limited by role and settings.
- Offer preview with a sample bill; offers can show on the customer website.

**Main files** `backend/apps/offers/*`, `frontend/src/pages/cafe/Offers.jsx`

**How to test** In POS, add items worth more than ₹1,000 and apply `WELCOME10`, then `CAFE100`. Run `python manage.py test tests.test_orders_offers`.

**Expected result** The best eligible offers apply according to stacking rules; an invalid or used-up coupon shows a clear message; the total discount never exceeds the cafe's cap.

---

## Phase 8: POS, orders and kitchen display

**Completed**
- POS for dine-in, takeaway and delivery: category tabs, search, sizes and add-ons, notes, customer name and phone (linked to the customer list), coupon and manual discount, live server quote, send to kitchen.
- Payments: cash, UPI, card, split and partial payments, change due, split equally; refunds with reason and permission; printable receipt with CGST / SGST.
- Orders list with filters and an order panel with status changes, item cancel, payments, refunds and cancel with reason.
- Kitchen display: tickets per round, new → preparing → ready, timers, auto refresh.
- Kitchen alerts: when items are sent to the kitchen, kitchen staff get a bell notification and the Kitchen Display shows a big "New order" banner with a sound (on by default, can be muted). When the kitchen presses "Start preparing" and "Mark ready", the owner and the order's waiter get a pop-up and a bell notification. These alerts are in-app only by default; each person can switch them on or off, or add email, in Settings → Notifications.
- Safety: one open order per table, duplicate-tap protection, completed only when paid, cancel only without payments.

**Main files** `backend/apps/orders/*`, `frontend/src/pages/cafe/POS.jsx`, `Orders.jsx`, `Kitchen.jsx`, `Receipt.jsx`, `frontend/src/components/OrderPanel.jsx`

**How to test** Take a takeaway order in POS → Pay → split ₹200 cash + the rest UPI → print the receipt. Open Kitchen Display in another tab (`ub-kitchen`) and mark items ready.

**Expected result** Order completes when fully paid and served/ready; the receipt shows the tax split; the kitchen sees new items within a few seconds.

**Known limitations** Receipts print through the browser's print dialog (works with thermal printers installed in Windows); direct ESC/POS printing is not included.

---

## Phase 9: Customers, inventory, expenses and reports

**Completed**
- Customers with total orders, total spent, last visit and history; birthday for birthday offers.
- Suppliers, ingredients with low-stock alerts, purchases (adds stock and updates cost), wastage and stock corrections with reasons, full stock history, recipes per product and size, automatic deduction when orders complete.
- Expenses with categories, payment method and receipt upload.
- Reports with date ranges: profit summary (revenue, GST, refunds and costs shown separately; profit clearly labelled as an estimate), daily and monthly sales, items, channels, dining areas, tables and occupancy (average time at table, turnover, busiest hours), payments, expenses, inventory. CSV export and print.

**Main files** `backend/apps/crm`, `inventory`, `expenses`, `reports`, `frontend/src/pages/cafe/Customers.jsx`, `Inventory.jsx`, `Suppliers.jsx`, `Expenses.jsx`, `Reports.jsx`

**How to test** Record a purchase of 5 kg coffee powder, complete an order with a coffee, then open Inventory → Stock history and Reports → Profit summary.

**Expected result** Stock rises by 5 kg, then falls by the recipe amount; reports show the sale and the ingredient cost estimate.

**Known limitations** Profit is an estimate for decisions, not an accounting statement.

---

## Phase 10: Customer website, QR ordering, delivery platforms and notifications

**Completed**
- Customer website per cafe at `slug.localhost:5173` (or `/site/slug`): logo, banner, colours, tagline, about, opening hours, map, social links, offers, menu with photos, veg filter, search, sizes and add-ons, cart, coupon, live server-calculated total, takeaway or delivery checkout, order tracking that updates by itself.
- QR table ordering: scan → menu with that area's prices → order goes to the floor map and kitchen; more items join the same open table order; "Call waiter" and "Request bill" buttons.
- Website settings page for the owner (branding, ordering on/off, delivery fee, minimum order).
- Delivery platforms: Swiggy, Zomato and Other adapters show **Integration Pending Approval**; orders from those apps can be entered by hand with the platform order ID (duplicates blocked); logs with retry.
- In-app notifications (bell) and email (console in development) with per-user preferences.

**Main files** `backend/apps/storefront/views.py`, `backend/apps/integrations/*`, `backend/apps/notifications/*`, `frontend/src/pages/store/Store.jsx`, `frontend/src/pages/cafe/Website.jsx`, `Integrations.jsx`

**How to test**
1. Open http://urban-brew.localhost:5173 , add a pizza, check out as takeaway.
2. In the cafe panel, Tables → print a QR code, open its link, order, then tap "Call waiter".
3. Delivery Platforms → Enter order manually with ID `SW123`; enter `SW123` again.

**Expected result** Website order appears in Orders and Kitchen with a notification. The QR table turns blue on the floor map and shows a "needs assistance" alert. The second `SW123` entry is refused as a duplicate.

**Known limitations**
- Swiggy and Zomato do not offer public APIs; automatic sync needs their partner approval, so it is honestly shown as pending. No fake integration was built.
- Online payment on the website is off; customers pay at the counter or on delivery.
- Customer accounts / login on the website are not included; orders are tracked with a private link stored in the browser.

---

## What could come next

- WebSockets (Django Channels) for instant floor and kitchen updates.
- Online payments with Razorpay once you have keys.
- Customer login, loyalty points and SMS / WhatsApp notifications.
- Frontend automated tests (e.g. Playwright) in addition to the backend tests and the browser smoke check.
