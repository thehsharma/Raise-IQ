# RaiseIQ quick start

Getting the whole thing running, assuming nothing is installed. Two terminals.

You need **Python 3.11+** and **Node 20+**. Nothing else, and no API key.

---

## 1. Backend

```bash
cd backend

# A virtual environment keeps RaiseIQ's packages separate from your system's.
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

pip install -r requirements.txt

# Copy the example configuration. The defaults work offline.
cp .env.example .env

# Create the database tables.
alembic upgrade head

# Load demo accounts and placeholder master data.
python -m app.db.seed

# Start the API.
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000/docs** — that is the interactive API documentation,
generated from the code.

## 2. Frontend

In a **second terminal**, leaving the backend running:

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open **http://localhost:3000**.

---

## 3. Sign in

The seed script creates one account per role. The password for all of them is
`demo-password-123`.

| Email | Role | Can do |
|---|---|---|
| `admin@raiseiq.demo` | Admin | Everything, including user and capability management |
| `sales@raiseiq.demo` | Sales | Create enquiries and customers, review extractions |
| `costing@raiseiq.demo` | Costing | Costing and quotations |
| `management@raiseiq.demo` | Management | Approve quotations |
| `production@raiseiq.demo` | Production | Job cards and stock |
| `viewer@raiseiq.demo` | Viewer | Read only |

---

## 4. Walk the demo flow

Sign in as **costing@raiseiq.demo** — that role can do most of the journey.

1. **New enquiry** → *Use the example enquiry* → pick a customer → **Create**.
2. **Run AI extraction.** Watch it pull out EN8, Ø28 mm, 3000 mm, h9, 5 MT —
   each with a confidence score and the customer's own words beside it.
3. **Confirm all** → **Save and send to costing**. Nothing was written to the
   specification until you did this.
4. **Feasibility** tab → **Run check**. It compares the specification against
   the plant's configured limits and reports what it checked.
5. **Costing** tab → **Calculate**. Note the gross margin and the markup shown
   side by side — they are different numbers for the same job.
6. **Create quotation.** It will say management approval is needed.
7. Sign out, sign in as **management@raiseiq.demo**, open the quotation and
   **Approve**.
8. **View PDF** — a formatted quotation, stamped as a demonstration document
   because it was built from placeholder rates.
9. **Convert to order** with a PO number.
10. Sign in as **production@raiseiq.demo** and **create a job card** from the
    order, then open its PDF.

That is the full journey the product exists to support.

---

## 5. Run the tests

```bash
cd backend
pytest                     # 381 tests, about 20 seconds
pytest -v                  # see every test name
python -m evals.run        # AI extraction evaluation
```

```bash
cd frontend
npm run build              # production build
npx eslint .               # linting
```

---

## 6. Try the WhatsApp channel (optional)

Add to `backend/.env` and restart:

```
RAISEIQ_WHATSAPP_ENABLED=true
```

Open **WhatsApp** in the sidebar, then simulate a customer message:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/whatsapp/webhook \
  -H 'Content-Type: application/json' \
  -d '{"object":"whatsapp_business_account","entry":[{"id":"W","changes":[{"field":"messages","value":{
    "messaging_product":"whatsapp","metadata":{"display_phone_number":"1","phone_number_id":"2"},
    "contacts":[{"profile":{"name":"Test Buyer"},"wa_id":"919000000001"}],
    "messages":[{"from":"919000000001","id":"test-001","timestamp":"'"$(date +%s)"'",
      "type":"text","text":{"body":"Please quote EN8 round bar 28mm dia x 3 mtr, h9, 5 MT"}}]}}]}]}'
```

The conversation, the automatic reply and a new enquiry all appear at once.
Nothing is sent to real WhatsApp — see `docs/whatsapp-setup.md` to connect it
for real.

---

## Troubleshooting

**"Cannot reach the RaiseIQ server"** on the login page
The backend is not running, or is on a different address. Check the terminal
running `uvicorn`, and check `NEXT_PUBLIC_API_URL` in `frontend/.env.local`.

Note that `localhost` and `127.0.0.1` are *different origins* to a browser. Both
are allowed by default; if you serve the frontend from anywhere else, add that
origin to `RAISEIQ_CORS_ORIGINS` in `backend/.env`.

**`alembic: command not found`**
The virtual environment is not active. Run `source .venv/bin/activate` again.

**Port already in use**
Something is already running there. Use `uvicorn app.main:app --port 8001`
(and update `NEXT_PUBLIC_API_URL`), or stop the other process.

**Extraction returns nothing from a photo or scanned PDF**
Expected. A photograph has no text layer. Mock mode says so rather than
returning an empty result silently. Reading images needs `RAISEIQ_AI_MODE=live`
with an API key, or type the enquiry in by hand.

**Starting over**
Delete `backend/raiseiq.db`, then run `alembic upgrade head` and
`python -m app.db.seed` again.
