# WhatsApp channel setup

RaiseIQ can receive customer enquiries over WhatsApp. A customer messages the
business number, RaiseIQ logs the enquiry, reads it, and replies with what it
understood — then a person takes over.

**You do not need any of this to try the feature.** In the default offline mode
the whole flow works with no Meta account and no internet.

---

## First, the thing that matters most

**RaiseIQ never quotes a price over WhatsApp.**

The automatic reply acknowledges the enquiry, reflects the specification back
for the customer to correct, and says a person will follow up. It does not name
a rate, a total or a delivery date.

That is deliberate and should not be "improved" later. A number sent over
WhatsApp reads as a commitment from the company, it arrives with no terms
around it, and it cannot be withdrawn. Commercial figures leave the business as
an approved quotation PDF that a named person signed off — the same rule as
everywhere else in RaiseIQ, applied to the channel where it matters most.

There is a test that fails if the automatic reply ever contains a price:
`test_the_reply_never_contains_a_price`.

## Second: why not the "easy" way

There are popular libraries — **whatsapp-web.js**, **Baileys** and similar —
that drive WhatsApp Web in a hidden browser and can automate an ordinary
personal WhatsApp account. They are much easier to set up. RaiseIQ does not use
them, on purpose:

- they **breach the WhatsApp Business Terms of Service**;
- Meta **bans numbers** caught using them — and the banned number would be the
  one every customer already has saved;
- they break whenever WhatsApp Web changes, which is often;
- a factory's commercial channel cannot depend on an unsupported hack.

RaiseIQ uses Meta's official **WhatsApp Business Cloud API**. It takes longer to
set up once, and then it keeps working.

---

## Offline mode (start here)

```bash
# backend/.env
RAISEIQ_WHATSAPP_ENABLED=true
RAISEIQ_WHATSAPP_MODE=mock
```

Restart the backend and open **WhatsApp** in the sidebar.

Simulate a customer message by posting a webhook body exactly like Meta's:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/whatsapp/webhook \
  -H 'Content-Type: application/json' \
  -d '{
    "object": "whatsapp_business_account",
    "entry": [{"id": "W", "changes": [{"field": "messages", "value": {
      "messaging_product": "whatsapp",
      "metadata": {"display_phone_number": "1", "phone_number_id": "2"},
      "contacts": [{"profile": {"name": "Test Buyer"}, "wa_id": "919000000001"}],
      "messages": [{
        "from": "919000000001", "id": "test-001",
        "timestamp": "'"$(date +%s)"'", "type": "text",
        "text": {"body": "Please quote EN8 round bar 28mm dia x 3 mtr, h9, 5 MT"}
      }]}}]}]
  }'
```

The conversation, the automatic reply and a new enquiry all appear immediately.

> Use a **current** timestamp. WhatsApp only permits a free-form reply within 24
> hours of the customer's last message, and RaiseIQ enforces that rule — an old
> timestamp means no reply is sent.

---

## Going live

### 1. Meta account

At [developers.facebook.com](https://developers.facebook.com):

1. Create an app of type **Business**.
2. Add the **WhatsApp** product.
3. Under *API Setup*, note the **Phone number ID** and the **temporary access
   token** (24 hours — fine for testing).
4. Add a recipient number to test against, or use the test number Meta provides.
5. From *App settings → Basic*, copy the **App secret**.

For production you need a **permanent** token: create a System User in Meta
Business Settings, give it the `whatsapp_business_messaging` permission, and
generate a token that does not expire.

### 2. Configure RaiseIQ

```bash
# backend/.env
RAISEIQ_WHATSAPP_ENABLED=true
RAISEIQ_WHATSAPP_MODE=live
RAISEIQ_WHATSAPP_PHONE_NUMBER_ID=<from API Setup>
RAISEIQ_WHATSAPP_ACCESS_TOKEN=<system user token>
RAISEIQ_WHATSAPP_APP_SECRET=<from App settings → Basic>
RAISEIQ_WHATSAPP_VERIFY_TOKEN=<any random string you invent>
```

The verify token is not issued by Meta — you make it up, and type the same value
into both places.

### 3. Expose the webhook

Meta must reach your server over **HTTPS**. In development, tunnel it:

```bash
ngrok http 8000
```

Your callback URL is then:

```
https://<your-tunnel>.ngrok-free.app/api/v1/whatsapp/webhook
```

### 4. Subscribe

In the Meta app dashboard, under **WhatsApp → Configuration**:

1. Paste the callback URL.
2. Paste the same verify token.
3. Click **Verify and save** — Meta calls the URL and expects its challenge
   echoed back. RaiseIQ handles that; if the token does not match it returns 403
   and Meta refuses to save, which is the correct outcome.
4. Subscribe to the **messages** field.

Message the business number from your phone. The enquiry appears in RaiseIQ.

---

## How security works here

The webhook URL is public — it has to be, Meta calls it. Two things protect it:

**Signature verification.** Every POST carries `X-Hub-Signature-256`, an
HMAC-SHA256 of the raw body using your app secret. RaiseIQ recomputes it and
compares in constant time. Without this, anyone who found the URL could post
fabricated enquiries with any phone number they liked.

The hash is computed over the **raw bytes**, before JSON parsing — re-serialising
the parsed JSON changes whitespace and key order and the signature would never
match.

**Fail closed.** No app secret configured means every request is rejected, not
accepted. And the settings validator refuses to start in production with live
mode enabled and credentials missing.

## Behaviour worth knowing

| Situation | What RaiseIQ does |
|---|---|
| Meta retries a webhook | Deduplicated on the WhatsApp message id — one enquiry, not five |
| Customer sends "hi" | Replies with a prompt; does **not** create an empty enquiry |
| Message under 15 characters | Asks for grade, shape, size, length, quantity |
| Photo or PDF | Downloads it, extracts text, creates the enquiry |
| Photo with no readable text | Logs it and says a person will open it manually |
| Voice note | Explains which formats are supported |
| Reply after 24 hours | Refused with an explanation, not a raw Meta error code |
| Blocked number | Message still stored, but no enquiry and no reply |
| WhatsApp is down | The enquiry is already saved; only the reply fails |

## Costs

Meta charges per conversation, not per message, and pricing varies by country
and category. A customer-initiated conversation is currently free for the first
24 hours in many markets. Check Meta's current pricing before switching on — the
figures change, and this document deliberately does not quote a number that
would go stale.

## Troubleshooting

**Meta will not save the callback URL** — the verify token differs between
`.env` and the dashboard, or the tunnel is down. `ngrok` gives a new URL each
restart on the free tier.

**Messages arrive but nothing happens** — check `RAISEIQ_WHATSAPP_ENABLED=true`.
When disabled the endpoint returns 200 and ignores the payload, so Meta does not
retry a channel you switched off.

**403 on every webhook** — the app secret is wrong. It is the *App secret* from
App settings → Basic, not the access token.

**"Outside the 24-hour window"** — correct behaviour, not a bug. Free-form
replies are only allowed within 24 hours of the customer's last message;
anything later needs an approved message template.

**Token expired** — the test token lasts 24 hours. Create a System User token
for anything beyond trying it out.
