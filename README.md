# Central Cafe

Central Cafe is a multi-cafe management platform (SaaS). One installation serves many cafes, and each cafe's data is kept separate.

It has three parts:

| Part | Who uses it | Address in local development |
|---|---|---|
| **Super Admin panel** | You, the platform owner | http://localhost:5173/admin |
| **Cafe panel** | Cafe owners and their staff | http://localhost:5173/app |
| **Customer website** | The cafe's customers (menu, ordering, QR table ordering) | http://urban-brew.localhost:5173 or http://localhost:5173/site/urban-brew |

Technology: Python 3.12+, Django 5.2, Django REST Framework, PostgreSQL, JWT login, React 19, Vite, Tailwind CSS 4.
No Docker and no paid services are needed.

- How it is built: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- What was built in each phase, how to test it, and known limitations: [docs/PHASES.md](docs/PHASES.md)

---

## 1. Install the tools (one time, Windows 10/11)

1. **Python 3.12 or newer**: https://www.python.org/downloads/ . During setup tick **"Add python.exe to PATH"**.
2. **Node.js 20 LTS or newer**: https://nodejs.org/ (the LTS installer).
3. **PostgreSQL 16 or newer**: https://www.postgresql.org/download/windows/ . Remember the password you set for the `postgres` user. Keep the default port 5432.
4. **VS Code**: https://code.visualstudio.com/ (recommended extensions: Python, ESLint, Tailwind CSS IntelliSense).

Check in a new **PowerShell** window:

```powershell
python --version
node --version
npm --version
```

## 2. Create the database (one time)

Open **SQL Shell (psql)** from the Start menu, press Enter for the defaults, type the `postgres` password, then run:

```sql
CREATE USER central_cafe WITH PASSWORD 'central_cafe';
CREATE DATABASE central_cafe OWNER central_cafe;
ALTER USER central_cafe CREATEDB;   -- lets the automated tests create a test database
\q
```

## 3. Start the backend (API)

Open the project folder in VS Code, then open a terminal (**Terminal → New Terminal**, PowerShell):

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
copy .env.example .env               # then open .env and check the DB_ values
python manage.py migrate
python manage.py seed_demo           # optional: demo cafes, menu, tables, orders
python manage.py runserver
```

The API now runs at http://127.0.0.1:8000 (health check: http://127.0.0.1:8000/api/health/).
Leave this terminal open.

To create your own super admin instead of the demo one:

```powershell
python manage.py createsuperuser
python manage.py shell -c "from apps.accounts.models import User; User.objects.filter(username='YOUR_NAME').update(is_platform_admin=True)"
```

## 4. Start the frontend (web app)

Open a **second** terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 in Chrome or Edge.

### Demo logins (after `seed_demo`)

| Role | Login | Password |
|---|---|---|
| Super admin | `admin` | `Admin@12345` |
| Cafe owner, Urban Brew (Pro plan) | `owner@urbanbrew.local` | `Owner@12345` |
| Cashier / Waiter / Kitchen at Urban Brew | `ub-cashier` / `ub-waiter` / `ub-kitchen` | `Staff@12345` |
| Cafe owner, Chai Corner (Basic plan, to see plan limits) | `owner@chaipoint.local` | `Owner@12345` |

Demo coupon codes: `WELCOME10`, `CAFE100`, `WEEKEND15`, `PIZZA50`.

Change these passwords before using the system for real. Reset demo data any time with `python manage.py seed_demo --reset`.

### Cafe websites on subdomains

Chrome and Edge open `anything.localhost` without any setup, so http://urban-brew.localhost:5173 shows Urban Brew's website.
If your browser does not, use http://localhost:5173/site/urban-brew . Table QR codes point to the subdomain address.

### Testing table QR codes with a phone

A phone cannot open `localhost` links (on a phone, "localhost" means the phone itself). To scan table QR codes on your Wi-Fi:

1. Find your computer's network address: run `ipconfig` and look for **IPv4 Address**, e.g. `192.168.1.5`.
2. On the computer, open **http://192.168.1.5:5173** (not localhost) and log in again. The Tables page also shows this address when needed.
3. Go to **Table Management** and open or print the QR codes. They now point to `http://192.168.1.5:5173/site/<your-cafe>/?table=...`.
4. Keep the phone on the same Wi-Fi and scan. The first time, Windows may ask to allow **Node.js** through the firewall: allow it on **private networks**.

If your router gives the computer a new address later, print the QR codes again, or set a fixed address in `backend/.env` with `QR_URL_TEMPLATE=http://192.168.1.5:5173/site/{slug}`.
When the system runs on a real domain, QR codes work everywhere with no extra step.

## 5. Run the automated tests

```powershell
cd backend
.\venv\Scripts\Activate.ps1
python manage.py test tests
```

Expected: `Ran 97 tests ... OK`. The tests cover login, tenant isolation, plan limits, payment approval, renewals,
pricing, GST, offers, orders, table transfer/merge/split, concurrency, the public website, QR order alerts and delivery integrations.

Frontend checks:

```powershell
cd frontend
npm run lint
npm run build
```

## 6. Daily renewal reminders

Reminders (7, 3, 1 and 0 days before expiry, and after expiry) are sent by one command:

```powershell
python manage.py send_subscription_reminders
```

The super admin can also press **Run reminders now** in Admin → Settings.
To run it automatically every morning on Windows:

1. Open **Task Scheduler** → **Create Basic Task** → name it "Central Cafe reminders".
2. Trigger: **Daily**, 8:00 AM.
3. Action: **Start a program** → Program: `C:\path\to\central-cafe\backend\scripts\send_reminders.bat`.

The same reminder is never sent twice for the same day and plan period.

## 7. QR order alerts (portal, email, WhatsApp)

Every QR order always shows in the cafe portal (Orders, Floor map and the bell). The cafe admin can also turn on
**email** and **WhatsApp** alerts and choose who receives them in **Settings → Order alerts**, then press
**Send test alert**. WhatsApp works in test mode (printed in the backend terminal) until the WhatsApp Business API
is set up in `backend/.env`. Full setup: [docs/ORDER_ALERTS.md](docs/ORDER_ALERTS.md).

## 8. Project layout

```
central-cafe/
  backend/                Django project
    config/               settings and URL routes
    apps/                 one folder per business area (tenants, orders, menu, ...)
    tests/                automated tests
    scripts/              reminder scripts for Task Scheduler / cron
  frontend/               React app (admin panel, cafe panel, customer website)
    src/components/       shared UI (buttons, tables, dialogs, order panel)
    src/pages/admin/      Super Admin screens
    src/pages/cafe/       Cafe owner and staff screens
    src/pages/store/      Customer website
  docs/                   architecture and phase summaries
```

## 9. Going live later (cloud)

The code is ready for a normal cloud setup; nothing in it depends on a local machine:

- Set `DJANGO_DEBUG=False`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS=.yourdomain.com`, and the managed PostgreSQL values in the environment.
- Run the API with `gunicorn config.wsgi` (Linux) or `waitress-serve config.wsgi:application` (Windows) behind HTTPS.
- Build the frontend with `npm run build` and serve `frontend/dist` from any static host or CDN. Route `/api` and `/media` to the backend.
- Point a wildcard DNS record `*.yourdomain.com` to the frontend so every cafe gets `cafename.yourdomain.com`, and set `STOREFRONT_URL_TEMPLATE=https://{slug}.yourdomain.com` and `VITE_STOREFRONT_URL` to match.
- Store uploaded files (`MEDIA_ROOT`) on persistent disk or object storage, and send email through SMTP.
- Schedule `send_subscription_reminders` daily with cron (`backend/scripts/send_reminders.sh`).

### Live demo on Render

The live demo runs on Render's free plan as one Docker web service (see `Dockerfile`) plus a free PostgreSQL database.
The container builds the React app and Django serves it together with the API (`FRONTEND_DIST`), so there is one
address. On start, `backend/scripts/render_start.sh` applies migrations and, when `SEED_DEMO=True`, loads the demo data
(skipped if it already exists). On `*.onrender.com` the customer websites open at `/site/<slug>`.
Free services sleep after 15 minutes without visits (the first page then takes about a minute), uploaded images are
lost on each redeploy, and a free Render database is removed after 30 days.
