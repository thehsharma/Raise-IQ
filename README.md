# RaiseIQ

**AI-assisted RFQ-to-quotation copilot for bright bar manufacturing.**

> **Status: working prototype.** The complete enquiry-to-job-card flow runs end
> to end, with 381 backend tests and a production frontend build. It has **not**
> been deployed or used at any company, and it contains **no real Raise
> Industries data** — every rate, capability and customer in it is a clearly
> labelled placeholder. See [Known limitations](#known-limitations).

---

## The problem

A bright bar manufacturer receives enquiries in whatever form the customer
feels like sending: a typed email, a scanned PDF, a photo of a handwritten
note, a WhatsApp screenshot, an Excel sheet.

Turning one into a quotation means a person must read the enquiry, work out the
grade and dimensions, check the plant can make it, calculate the weight, cost
it, apply a margin, get it approved, and produce a formatted document.

Reading a messy enquiry is what language models are good at. Pricing is
arithmetic, where a language model is exactly the wrong tool — it produces a
*confident, plausible, unauditable* number, and a misread dimension does not
look like an error. It looks like a quotation.

## The design rule

> **AI reads. Deterministic code calculates. A human approves.**

| Job | Handled by | Why |
|---|---|---|
| Understanding an unstructured enquiry | AI (`mock` or `live`) | Language is genuinely hard to parse with rules |
| Deciding a field is missing | AI + deterministic validation | Must return `null`, never a guess |
| Weight, cost, margin, tax, totals | **Deterministic Python** | Must be identical every time and explainable to a customer |
| Can the plant make it | **Deterministic rule engine** | A question about machines, not language |
| Approving a price | **A human being** | Commercial accountability cannot be delegated to software |

No language model is ever asked to invent a price, and no quotation can reach a
customer without a named person approving it.

---

## The workflow

```
Enquiry (email / PDF / image / WhatsApp / Excel)
   ↓  AI extraction — every field with confidence + the customer's own words
   ↓  HUMAN REVIEW — confirm or correct each value  ← nothing proceeds without this
   ↓  Feasibility engine — checks configured plant capability
   ↓  Costing engine — deterministic, Decimal arithmetic
   ↓  MANAGEMENT APPROVAL — when margin, discount or value breaches policy
   ↓  Quotation PDF
   ↓  Order → Production job card
```

Every step writes to an append-only audit log.

### The WhatsApp channel

A customer can send the enquiry straight to the business WhatsApp number.
RaiseIQ logs it, reads it, and replies with what it understood:

> Thank you. Your enquiry is logged as **RFQ-2026-0001**.
>
> This is what we understood:
> • Material: EN8 · Shape: Round · Size: 28 mm dia
> • Length: 3000 mm · Tolerance: h9 · Quantity: 5 mt
>
> Please confirm or correct anything above. Our team will review this and send
> you a formal quotation.

Note what the reply does **not** contain: a price, a rate, or a delivery
commitment. Reflecting the specification back lets the customer catch a
misreading at the cheapest possible moment; everything commercial still goes out
as an approved quotation PDF signed off by a named person.

Built on Meta's **official WhatsApp Business Cloud API**. Libraries that
automate a personal account through WhatsApp Web breach the terms of service and
get numbers banned, so they are not used. Works fully offline in mock mode with
no Meta account — see [`docs/whatsapp-setup.md`](docs/whatsapp-setup.md).

## What is built

| Module | Status |
|---|---|
| A — Authentication, 6 roles, RBAC | ✅ |
| B — Customer management with history | ✅ |
| C — RFQ intake: text, PDF, image, CSV, Excel | ✅ |
| D — AI extraction with confidence + provenance | ✅ |
| E — Unit and grade normalisation | ✅ |
| F — Manufacturing feasibility engine | ✅ |
| G — Weight calculators (round/square/hex/flat) | ✅ |
| H — Commercial costing engine | ✅ |
| I — Configurable margin approval policy | ✅ |
| J — Quotation generation + PDF | ✅ |
| K — Order conversion | ✅ |
| L — Production job card + PDF | ✅ |
| M — Inventory availability and reservation | ✅ |
| N — Knowledge base with citations | ✅ |
| O — Dashboard | ✅ |
| P — Global search + lifecycle view | ✅ |
| Q — Append-only audit log | ✅ |
| R — AI evaluation harness | ✅ |
| S — Error handling | ✅ |
| T — Security safeguards | ✅ (see [Security](#security)) |
| U — WhatsApp channel (official Cloud API) | ✅ |

**381 backend tests. 54 API endpoints. 17 frontend routes.**

---

## Quick start

Full instructions in [`QUICKSTART.md`](QUICKSTART.md). The short version:

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
python -m app.db.seed                 # demo accounts + placeholder master data
uvicorn app.main:app --reload         # http://127.0.0.1:8000/docs

# Frontend (second terminal)
cd frontend
npm install
cp .env.local.example .env.local
npm run dev                           # http://localhost:3000
```

Sign in as `sales@raiseiq.demo` / `demo-password-123`, create an enquiry with
the example text, and walk the flow.

**No API key is needed.** `RAISEIQ_AI_MODE=mock` is the default and the whole
product works offline.

## Architecture

```
backend/
  app/
    core/       config, security, error handling   (no business logic)
    domain/     pure business logic                (no framework, no database)
    models/     SQLAlchemy tables
    schemas/    API request/response shapes
    services/   orchestration, AI providers, PDF, audit
    api/v1/     HTTP endpoints                     (thin - they only translate)
  alembic/      migrations
  tests/        381 tests
  evals/        AI evaluation harness (Module R)
frontend/
  app/          Next.js routes
  components/   shared UI + charts
  lib/          typed API client, auth, formatting
docs/           architecture, interview prep, factory data still needed
```

`domain/` imports nothing from FastAPI and nothing from the database. That is
what makes the engines testable in milliseconds and reusable from a worker, a
CLI or a different framework. See [`docs/architecture.md`](docs/architecture.md).

## Technology

| Layer | Choice |
|---|---|
| Backend | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic |
| Money | `decimal.Decimal` — never `float` |
| Database | SQLite (dev) → PostgreSQL (prod); same code, one URL change |
| Auth | JWT (PyJWT) + bcrypt |
| Documents | ReportLab (PDF), pypdf, openpyxl |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind 4 |
| AI | Provider-agnostic service layer; `mock` and `live` modes |
| Testing | pytest (381), Playwright-verified UI flow |

## AI reliability strategy

1. **Structured output only** — extraction fills a schema; a reply that does not
   fit is a failure, not something to regex out of prose.
2. **`null` beats a guess** — a field the enquiry does not state comes back
   empty and is flagged. A gap gets reviewed; a plausible wrong value does not.
3. **Provenance on every field** — each value carries a confidence score and the
   exact snippet of the customer's document it came from, so a reviewer can
   check one number without re-reading the whole document.
4. **No commercial authority** — the model never sees a rate and never sets a
   price.
5. **Normalisation is deterministic** — the model is told *not* to convert
   units. `5 MT → 5000 kg` is done by tested code, identically every time.
6. **Unknown grades are never mapped** — "close enough" steel is the wrong
   steel, so an unrecognised grade goes to human review rather than being
   silently treated as a similar one.
7. **Mock mode is first-class** — the product must work with the model switched
   off. If it cannot, the AI is not an assistant, it is a single point of
   failure.

## Evaluation

```bash
cd backend && python -m evals.run
```

Four metrics, deliberately never averaged into one:

| Metric | On the synthetic set |
|---|---|
| Field accuracy | 99.01% |
| Missing-field detection | 100% |
| **Hallucination rate** | **0%** |
| Schema-valid output | 100% |

> **These are NOT the product's accuracy.** The dataset is 19 synthetic
> enquiries written for this project. Real enquiries are messier than anything
> written by the person who built the extractor. Any figure from this harness
> must be quoted as *"on a synthetic set of 19 examples"*.

The harness earned its place immediately: it found six real bugs, each of which
produced a *plausible wrong number* — the dangerous kind. See
[`docs/interview-guide.md`](docs/interview-guide.md#bugs-the-evaluation-harness-found).

## Testing

```bash
cd backend && pytest              # 381 tests
cd frontend && npm run build      # production build
cd frontend && npx eslint .       # clean
```

## Security

Implemented:

- Passwords hashed with bcrypt; the plain password is never stored. Passwords
  over bcrypt's 72-byte limit are **refused**, not silently truncated.
- Login failures return one vague message whether or not the account exists, so
  the endpoint cannot be used to enumerate staff email addresses.
- JWT tokens carry only an id and a role — never anything private.
- Role-based authorisation on every mutating endpoint.
- Upload validation: size checked against bytes actually read (not the
  `Content-Length` header a client can lie about), extension allow-list,
  filename sanitising that defeats path traversal, and content sniffing so a
  renamed executable cannot pose as a PDF.
- Uploads stored under generated names, outside the repository, git-ignored.
- The AI API key is backend-only and never reaches the browser.
- CORS restricted to configured origins.
- API docs disabled automatically in production.
- Settings **refuse to start** in production with the development secret key, a
  key under 32 characters, or a CORS wildcard.
- Unhandled errors return a generic message plus an incident id; the stack trace
  is logged server-side, never sent to the browser.
- Append-only audit log with no update or delete path anywhere in the codebase.
- WhatsApp webhooks verified by HMAC-SHA256 signature over the raw request
  body, compared in constant time; unsigned requests are rejected, and a
  missing app secret fails closed rather than open.

Known gaps, honestly:

- The JWT is held in `localStorage`. Acceptable for an internal tool behind a
  login; an httpOnly cookie plus CSRF protection is the right answer before any
  public deployment.
- No rate limiting on the login endpoint yet.
- No secrets manager integration — configuration comes from `.env`.

## Known limitations

- **No real factory data.** Plant capabilities, material rates, stock and
  approval thresholds are all placeholders, marked `is_demo_data` in the
  database and labelled in the UI and on generated PDFs. See
  [`docs/FACTORY_DATA_REQUIRED.md`](docs/FACTORY_DATA_REQUIRED.md).
- **Not deployed anywhere.** No pilot has run.
- **Live AI mode is untested against a real key** in this environment. The code
  path, prompts and error handling are written and reviewed; the mock path is
  what the tests exercise.
- Image and scanned-PDF reading requires live mode — mock mode explains this
  rather than silently returning nothing.
- Single-currency (INR), single-plant, no multi-tenancy.

## Business pilot

RaiseIQ is **designed for a shadow-mode pilot** at Raise Industries (bright bar
manufacturer, Faridabad). It has **not** been deployed or used there. A pilot
would run it alongside the existing manual process and compare outputs, with
nothing sent to a customer automatically. The method and the tracking sheet are
in [`docs/pilot-template.md`](docs/pilot-template.md).

## Documentation

| Document | What it covers |
|---|---|
| [`QUICKSTART.md`](QUICKSTART.md) | Getting it running, step by step |
| [`docs/SETUP-ON-A-NEW-LAPTOP.md`](docs/SETUP-ON-A-NEW-LAPTOP.md) | Full setup from a machine with nothing installed |
| [`docs/RaiseIQ-Setup-Guide.pdf`](docs/RaiseIQ-Setup-Guide.pdf) | The same setup walkthrough as a printable PDF |
| [`docs/architecture.md`](docs/architecture.md) | The design decisions and why |
| [`docs/FACTORY_DATA_REQUIRED.md`](docs/FACTORY_DATA_REQUIRED.md) | Every business value still needed |
| [`docs/interview-guide.md`](docs/interview-guide.md) | How to explain and defend this project |
| [`docs/resume-material.md`](docs/resume-material.md) | Bullets that are true vs. blocked on measurement |
| [`docs/pilot-template.md`](docs/pilot-template.md) | How to run the shadow-mode pilot |
| [`docs/whatsapp-setup.md`](docs/whatsapp-setup.md) | Connecting the WhatsApp channel |
| [`docs/deployment.md`](docs/deployment.md) | Taking it to production |

---

## Author

Sanchit Juneja — B.Tech Information Technology.
