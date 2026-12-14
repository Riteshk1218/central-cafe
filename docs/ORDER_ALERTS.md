# QR order alerts (portal, email, WhatsApp)

When a customer scans a table QR code and places an order (or adds more items to their table's order):

| Channel | On/off | Who gets it |
|---|---|---|
| **Portal** | Always on, cannot be turned off | The order appears in **Orders** and the **Floor map**. Owners and everyone with the *Take payments* permission (cashiers) get a bell notification. |
| **Email** | Cafe admin chooses | Up to 5 email addresses entered in **Settings → Order alerts**. |
| **WhatsApp** | Cafe admin chooses | Up to 5 WhatsApp numbers entered in **Settings → Order alerts**. |

The cafe admin (anyone with the *Settings* permission, owners included) can also choose whether website takeaway and
delivery orders send email/WhatsApp too, press **Send test alert**, and see the last 30 alerts with Sent / Failed.

Email and WhatsApp go out in the background after the order is saved, so a slow or failing provider never delays or
breaks the customer's order. Failures are shown in the alert list and written to the backend log.

Each alert contains: cafe name, "New QR order #12 - Table AC-01" (or "More items on QR order #12"), the items,
the order total, customer name/phone and notes if given, and a link that opens the order in the portal.

## Email setup (server)

Email alerts use the same email settings as the rest of the system. In `backend/.env`:

```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=you@example.com
EMAIL_HOST_PASSWORD=app-password
DEFAULT_FROM_EMAIL=Central Cafe <you@example.com>
```

With the default console backend, emails are printed in the backend terminal instead of being sent.

## WhatsApp setup (server, once for the whole platform)

Out of the box `WHATSAPP_PROVIDER=console`: WhatsApp messages are printed in the backend terminal so you can test
everything for free. The cafe panel shows "Test mode" next to the WhatsApp setting.

To send real WhatsApp messages, use the WhatsApp Business Cloud API from Meta:

1. Create a Meta developer app with the **WhatsApp** product and add a business phone number
   (https://developers.facebook.com/docs/whatsapp/cloud-api/get-started).
2. Create a permanent access token (System User token with `whatsapp_business_messaging` permission).
3. Create and get approved a **Utility** message template, for example named `new_order_alert`, language English,
   with this body (exactly 5 variables, in this order):

   ```
   {{1}}: {{2}}
   Items: {{3}}
   Total: {{4}}
   Open: {{5}}
   ```

   {{1}} cafe name, {{2}} "New QR order #12 - Table AC-01", {{3}} items, {{4}} total, {{5}} portal link.
4. Put the values in `backend/.env` and restart the backend:

   ```
   WHATSAPP_PROVIDER=meta
   WHATSAPP_ACCESS_TOKEN=EAAG...
   WHATSAPP_PHONE_NUMBER_ID=123456789012345
   WHATSAPP_TEMPLATE_NAME=new_order_alert
   WHATSAPP_TEMPLATE_LANG=en
   ```

WhatsApp only lets a business start a chat with an approved template. If `WHATSAPP_TEMPLATE_NAME` is empty, a plain
text message is sent instead, and WhatsApp delivers it only to numbers that messaged your business number in the
last 24 hours. Meta charges per template message; check current WhatsApp pricing for your country.

## API (for reference)

- `GET/PATCH /api/cafe/settings/`: fields `order_alert_email_enabled`, `order_alert_emails`,
  `order_alert_whatsapp_enabled`, `order_alert_whatsapp_numbers`, `order_alert_include_website`,
  and read-only `whatsapp_provider` (`console`, `meta`, `meta_missing_credentials`).
- `POST /api/cafe/order-alerts/test/`: sends a sample alert to the saved recipients.
- `GET /api/cafe/order-alerts/`: last 30 email/WhatsApp alerts.

## Tests

`backend/tests/test_order_alerts.py` covers: portal alert always on (even if a user tries to switch it off),
email and WhatsApp only when enabled, the Meta API request format, failures logged without breaking the order,
added items, website orders, validation, permissions and tenant isolation.
