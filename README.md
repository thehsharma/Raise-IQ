# RaiseIQ

**AI-assisted RFQ-to-quotation copilot for bright bar manufacturing.**

> **Project status: early development.** The deterministic calculation core and
> its API are built and tested. The AI extraction layer, database, frontend and
> quotation PDF are **not built yet**. The roadmap below marks exactly what
> exists and what does not. Nothing in this repository has been used in
> production at any company.

---

## Problem

A bright bar manufacturer receives customer enquiries (RFQs) in whatever form
the customer feels like sending: a typed email, a scanned PDF, a photo of a
handwritten note, a WhatsApp screenshot, an Excel sheet.

Turning one of those into a quotation means a person must:

1. read the enquiry and work out the grade, shape, size, tolerance and quantity;
2. check whether the plant can actually make it;
3. calculate the theoretical weight;
4. cost it — raw material, process loss, conversion, freight, overhead;
5. apply a margin, get it approved, and produce a formatted quotation.

Steps 1 is unstructured reading, which is what language models are good at.
Steps 3–5 are arithmetic, where a language model is exactly the wrong tool.

## Why it matters

A misread dimension or a confused margin does not produce an obvious error — it
produces a *plausible wrong number* that gets sent to a customer. RaiseIQ is
built around keeping those two kinds of work strictly apart.

---

## Core design rule

> **AI reads. Deterministic code calculates. A human approves.**

| Job | Handled by | Why |
|---|---|---|
| Understanding an unstructured enquiry | AI *(not built yet)* | Language is genuinely hard to parse with rules |
| Deciding a grade or dimension is missing | AI + validation *(not built yet)* | Must return `null`, never a guess |
| Weight, cost, margin, tax, totals | **Deterministic Python** ✅ built | Must be identical every time and explainable to a customer |
| Approving a price | **A human being** *(not built yet)* | Commercial accountability cannot be delegated to software |

No language model is ever asked to invent a price.

---

## What is built today

| Module | Status | Where |
|---|---|---|
| G — Weight calculation engine (round / square / hex / flat) | ✅ Built, 23 tests | `backend/app/domain/weights.py` |
| H — Commercial costing engine | ✅ Built, 34 tests | `backend/app/domain/costing.py` |
| Margin vs markup mathematics | ✅ Built, 13 tests | `backend/app/domain/pricing.py` |
| Decimal money handling | ✅ Built, 12 tests | `backend/app/domain/money.py` |
| Reference material densities | ✅ Built | `backend/app/domain/materials.py` |
| REST API + OpenAPI docs | ✅ Built, 18 tests | `backend/app/api/` |
| Structured error handling | ✅ Built | `backend/app/core/errors.py` |
| Typed configuration, mock/live AI switch | ✅ Built | `backend/app/core/config.py` |

**Total: 100 passing tests.**

## What is *not* built yet

Authentication · database and migrations · customer management · RFQ intake ·
AI specification extraction · normalisation · feasibility engine · margin
approval workflow · quotation PDF · order conversion · production job card ·
inventory · knowledge base / RAG · dashboard · audit log · AI evaluation
harness · frontend.

These are described in the roadmap and are deliberately *not* claimed as
working.

---

## Architecture

See [`docs/architecture.md`](docs/architecture.md) for the diagram and the
reasoning behind the layering.

```
backend/
  app/
    core/       configuration, error handling      (no business logic)
    domain/     pure business logic                (no framework, no database)
    schemas/    API request/response shapes        (Pydantic)
    api/v1/     HTTP endpoints                     (thin - they only translate)
  tests/        100 tests
docs/           architecture, interview prep, data still needed from the factory
```

The `domain/` layer imports nothing from FastAPI. That is what makes the
engines testable in milliseconds and reusable from a CLI, a worker or a
different framework later.

## Technology stack

| Layer | Choice | Status |
|---|---|---|
| Backend | Python 3.11, FastAPI, Pydantic v2 | in use |
| Money arithmetic | `decimal.Decimal` | in use |
| Testing | pytest | in use, 100 tests |
| Database | SQLite (dev) → PostgreSQL (prod), SQLAlchemy + Alembic | planned |
| Frontend | Next.js, TypeScript, Tailwind CSS | planned |
| AI | Provider-agnostic service layer, `mock` / `live` modes | interface planned |

---

## Setup

Requires Python 3.11 or newer.

```bash
git clone https://github.com/thehsharma/Raise-IQ.git
cd Raise-IQ/backend

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # defaults work offline, no API key needed

uvicorn app.main:app --reload
```

Then open **http://127.0.0.1:8000/docs** for interactive API documentation.

## Environment variables

Every setting is prefixed `RAISEIQ_` and documented in
[`backend/.env.example`](backend/.env.example). `.env` is git-ignored and must
never be committed.

The most important one is `RAISEIQ_AI_MODE`:

- `mock` *(default)* — no API key, no network. The whole application must stay
  usable in this mode, which is what keeps tests fast and demos reliable.
- `live` — calls a real model provider. The key is read by the backend only and
  is never sent to the browser.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Service status and current AI mode |
| `GET` | `/api/v1/engineering/materials` | Reference density table |
| `POST` | `/api/v1/engineering/weight` | Theoretical bar weight |
| `POST` | `/api/v1/costing/calculate` | Costing, price, margin and tax |

Full request/response schemas are generated at `/docs`.

### Example

```bash
curl -X POST http://127.0.0.1:8000/api/v1/engineering/weight \
  -H 'Content-Type: application/json' \
  -d '{"shape":"round","material_grade":"EN8","diameter_mm":28,
       "length_mm":3000,"quantity_pieces":100}'
```

```json
{
  "kg_per_metre": 4.8337,
  "weight_per_piece_kg": 14.501,
  "total_weight_kg": 1450.096,
  "density_source": "reference table (EN8)"
}
```

## Testing

```bash
cd backend
python3 -m pytest          # 100 tests
python3 -m pytest -v       # see every test name
```

Tests cover the weight formulas against hand-calculated values, the
margin-vs-markup distinction, costing reconciliation (every printed subtotal
adds up to the printed total), invalid-input rejection, and the API error
contract.

---

## AI reliability strategy

The AI layer is not built yet. When it is, it will follow these rules, which
are already reflected in the configuration and architecture:

1. **Structured output only** — extraction returns a schema-validated object,
   never free text.
2. **`null` beats a guess** — a field that is not in the enquiry comes back
   empty and is flagged for review.
3. **Confidence and provenance per field** — each extracted value carries a
   confidence score and the snippet of the source document it came from.
4. **No commercial authority** — the model never sees a price and never sets one.
5. **Mock mode is a first-class citizen** — the product must work with the model
   switched off, so failures are graceful and tests never depend on a network.

## Security

- Secrets live in environment variables; `.env` is git-ignored.
- The AI API key is backend-only and is never exposed to the frontend.
- CORS is restricted to configured origins — never a wildcard.
- API docs are disabled automatically when `RAISEIQ_ENVIRONMENT=production`.
- Unhandled errors return a generic message plus an incident id; stack traces
  are logged server-side, never sent to the browser.
- Upload validation, authentication and audit logging are **planned, not built**.

## Known limitations

- No database yet: the API calculates but stores nothing.
- No authentication yet: every endpoint is currently open.
- No frontend yet.
- The material table contains **published densities only**. It contains no
  prices, no capacities and no Raise Industries data of any kind.
- Every number used in examples and tests is a **placeholder**, not a real
  factory figure. See [`docs/FACTORY_DATA_REQUIRED.md`](docs/FACTORY_DATA_REQUIRED.md).

## Business pilot

RaiseIQ is **designed for a future shadow-mode pilot** at Raise Industries
(bright bar manufacturer, Faridabad). It has **not** been deployed or used
there. A pilot would run the system alongside the existing manual process and
compare outputs — it would not send anything to a customer automatically.

## Roadmap

| Phase | Contents | Status |
|---|---|---|
| 1 | Deterministic calculation core, API, tests, docs | ✅ done |
| 2 | Database, RFQ intake, AI extraction, human review, feasibility, quotation PDF | next |
| 3 | Authentication and roles, customers, approvals, audit log | planned |
| 4 | Order conversion, inventory, production job card | planned |
| 5 | PDF/image extraction, knowledge retrieval, evaluation harness | planned |
| 6 | Deployment, screenshots, pilot metrics | planned |

## Lessons learned

Recorded as they happen in [`docs/interview-guide.md`](docs/interview-guide.md)
— including the reasoning behind the Decimal-vs-float choice, the
margin-vs-markup trap, and why the rounding order on a cost sheet matters.

---

## Author

Sanchit Juneja — B.Tech Information Technology.
