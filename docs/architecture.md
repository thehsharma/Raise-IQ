# RaiseIQ architecture

## The one rule everything follows

**AI reads. Deterministic code calculates. A human approves.**

A language model is excellent at reading a badly scanned enquiry that says
`"EN-8 dia 28mm x 3mtr, 5 MT, h9, del 15 days"` and turning it into structured
fields. It is a poor choice for deciding what that job should cost, because it
will produce a *confident, plausible, slightly wrong* number and there is no way
to audit how it got there.

So the system is split down that line, and the split is visible in the folder
structure.

## Target system diagram

Boxes marked ✅ exist today. Everything else is planned.

```
                            ┌───────────────┐
                            │     User      │
                            │ (Sales, Costing,
                            │  Management)  │
                            └───────┬───────┘
                                    │ HTTPS
                            ┌───────▼───────┐
                            │ Next.js       │   planned
                            │ frontend      │
                            └───────┬───────┘
                                    │ REST /api/v1
                            ┌───────▼───────┐
                            │ FastAPI       │ ✅
                            │ API layer     │   thin: translate only
                            └───────┬───────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              │                     │                     │
    ┌─────────▼─────────┐ ┌─────────▼─────────┐ ┌─────────▼─────────┐
    │ RFQ processing    │ │ DETERMINISTIC     │ │ Knowledge         │
    │ service   planned │ │ ENGINES           │ │ retrieval (RAG)   │
    │                   │ │                   │ │          planned  │
    │  ┌─────────────┐  │ │  Weight      ✅   │ │  cites sources,   │
    │  │ AI extract  │  │ │  Pricing     ✅   │ │  refuses to       │
    │  │   planned   │  │ │  Costing     ✅   │ │  invent policy    │
    │  └──────┬──────┘  │ │  Feasibility      │ └───────────────────┘
    │         │         │ │          planned  │
    │  ┌──────▼──────┐  │ └─────────┬─────────┘
    │  │ Validation  │  │           │
    │  │ + confidence│  │           │
    │  └──────┬──────┘  │           │
    │         │         │           │
    │  ┌──────▼──────┐  │           │
    │  │ HUMAN       │  │           │
    │  │ REVIEW      │  │           │
    │  │  (mandatory)│  │           │
    │  └──────┬──────┘  │           │
    └─────────┼─────────┘           │
              └──────────┬──────────┘
                         │
                ┌────────▼────────┐        ┌──────────────────┐
                │ PostgreSQL      │        │ Document storage │
                │ (SQLite in dev) │        │ local → S3/      │
                │      planned    │        │ Supabase planned │
                └────────┬────────┘        └──────────────────┘
                         │
      ┌──────────────────┼──────────────────┐
      │                  │                  │
┌─────▼──────┐  ┌────────▼───────┐  ┌───────▼────────┐
│ Quotation  │  │ Production job │  │ Analytics /    │
│ PDF        │  │ card           │  │ dashboard      │
│   planned  │  │      planned   │  │      planned   │
└────────────┘  └────────────────┘  └────────────────┘

Cross-cutting (planned): audit log on every state change; role-based access.
```

## Layering, and why

```
app/api/      HTTP.        Knows about requests. Knows nothing about steel.
app/schemas/  Message shapes. Types only - no business rules.
app/domain/   Business logic. Knows about steel. Knows nothing about HTTP.
app/core/     Configuration and error plumbing.
```

The important arrow is that **`domain/` never imports FastAPI**. Consequences:

- The engines are testable without starting a web server — the whole suite runs
  in about 0.2 seconds.
- The same costing code can later be called from a background worker, a CLI, or
  a spreadsheet import, without touching the web layer.
- A bug in an endpoint can never be a bug in the arithmetic, and vice versa.
  That halves the search space when something is wrong.

## Where validation lives

Business rules live in **exactly one place**: the domain layer.

Pydantic schemas at the API edge check only that the message is *well-formed*
(the field exists, it is a number). They deliberately do **not** re-declare
rules like "yield must be ≤ 100%".

Why: duplicated rules drift. If the schema said `le=100` and the engine said
`<= 100`, then a later change to one would silently disagree with the other,
and the API and the engine would accept different things. One source of truth
means the rule can only be wrong in one place.

## Rounding order on a cost sheet

Each line of a cost sheet is rounded to two decimals *before* it feeds the next
step, rather than carrying full precision to the end.

That is technically slightly less accurate — and it is the right call. A
manager who re-keys the printed numbers into a calculator must arrive at the
printed total. A sheet that is off by ₹0.03 with no visible reason destroys
trust in the whole system faster than any rounding error costs.

The test `TestSheetReconciles` enforces this: every subtotal must equal the sum
of the lines above it, exactly.

## Money is `Decimal`, never `float`

`0.1 + 0.2 == 0.30000000000000004` in binary floating point. Harmless in
graphics, unacceptable across the line items of an invoice. `Decimal` stores
digits the way a person writes them.

Floats are still used for *geometry* (areas involve π and are inherently
approximate). The conversion from geometry to money happens once, at a clearly
marked boundary.

## Why a modular monolith

No Kubernetes, no Kafka, no microservices. One FastAPI application with clean
internal module boundaries.

A bright bar plant produces on the order of tens of enquiries a day, not
millions of requests a second. Distributed infrastructure at this scale adds
deployment complexity and failure modes while solving no problem that exists.
The module boundaries above are what would make a future split possible if load
ever justified it.
