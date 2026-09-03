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

## System diagram

Everything below is built.

```
   ┌──────────────────┐        ┌─────────────────────────┐
   │ Customer on      │        │          User           │
   │ WhatsApp         │        │  Sales · Costing        │
   └────────┬─────────┘        │  Management · Production│
            │ Meta Cloud API   └────────────┬────────────┘
            │ (signed webhook)              │ HTTPS
                        ┌────────────▼────────────┐
                        │   Next.js frontend      │
                        │   16 routes, 6 roles    │
                        └────────────┬────────────┘
                                     │ REST /api/v1  (JWT bearer)
            └──────────────┐   ┌───────────┘
                        ┌────────────▼────────────┐
                        │   FastAPI API layer     │
                        │   54 endpoints          │  thin: translate only
                        └────────────┬────────────┘
                                     │
        ┌────────────────────────────┼────────────────────────────┐
        │                            │                            │
┌───────▼────────┐        ┌──────────▼──────────┐      ┌──────────▼─────────┐
│ RFQ processing │        │ DETERMINISTIC       │      │ Knowledge          │
│ service        │        │ ENGINES             │      │ retrieval          │
│                │        │  (no AI, ever)      │      │  BM25 + citations  │
│ ┌────────────┐ │        │                     │      │  refuses when not  │
│ │ AI extract │ │        │  Weights            │      │  covered           │
│ │ mock│live  │ │        │  Pricing            │      └────────────────────┘
│ └─────┬──────┘ │        │  Costing            │
│       │        │        │  Feasibility        │
│ ┌─────▼──────┐ │        │  Approval policy    │
│ │Normalise + │ │        │  Inventory          │
│ │ confidence │ │        └──────────┬──────────┘
│ └─────┬──────┘ │                   │
│       │        │                   │
│ ┌─────▼──────┐ │                   │
│ │   HUMAN    │ │                   │
│ │   REVIEW   │ │                   │
│ │ (mandatory)│ │                   │
│ └─────┬──────┘ │                   │
└───────┼────────┘                   │
        └───────────┬────────────────┘
                    │
         ┌──────────▼──────────┐      ┌──────────────────────┐
         │ PostgreSQL (prod)   │      │ Document storage     │
         │ SQLite (dev)        │      │ validated uploads,   │
         │ 18 tables, Alembic  │      │ outside the repo     │
         └──────────┬──────────┘      └──────────────────────┘
                    │
   ┌────────────────┼────────────────┬──────────────────┐
   │                │                │                  │
┌──▼───────┐ ┌──────▼──────┐ ┌───────▼──────┐ ┌─────────▼────────┐
│Quotation │ │ Production  │ │  Dashboard   │ │ Evaluation       │
│   PDF    │ │  job card   │ │  & search    │ │ harness          │
└──────────┘ └─────────────┘ └──────────────┘ └──────────────────┘

Cross-cutting: append-only audit log on every state change;
               role-based access on every mutating endpoint.
```

## The WhatsApp channel obeys the same rules

An enquiry arriving by WhatsApp takes exactly the same path as one typed into
the web form: it becomes an RFQ, extraction proposes a specification, and a
person confirms it before anything is priced. The channel adds an inbox; it does
not add a shortcut.

The automatic reply reflects the *extraction* back to the customer, not the
stored specification — because the stored specification is deliberately still
empty at that point, awaiting human review. Echoing the AI's reading to the one
person who knows whether it is right is the best available use of it, and it
commits the company to nothing.

## The two hard boundaries

**1. The AI never crosses into commerce.** `app/domain/` — where every price is
computed — imports nothing from `app/services/ai/`. That is not a convention,
it is a fact you can check with `grep`. The AI layer produces a proposed
specification; a human confirms it; only then do the engines see it.

**2. Nothing approves itself.** The path from "costed" to "approved" runs
through an endpoint gated on the management role, and writes the approver's name
and the timestamp. There is no code path that sets a quotation to approved
without a person.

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

A bright bar plant produces on the order of tens of enquiries a day, not millions
of requests a second. Distributed infrastructure at this scale adds deployment
complexity and failure modes while solving no problem that exists. The module
boundaries above are what would make a future split possible if load ever
justified it.

The same reasoning produced the decision **not** to use a vector database for the
knowledge base. With tens of company documents, BM25 keyword scoring finds the
right passage every time, runs in microseconds, costs nothing per query, and can
explain why a passage matched. An embedding index would add a service to operate
and a model to pay for in exchange for nothing measurable at this scale.
`app/domain/retrieval.py` names the single place that would change if the corpus
grew into the thousands.

## Where the rules live, and why that matters most

The feasibility engine contains **no limits of its own**. Minimum and maximum bar
sizes, achievable tolerances, available processes and lead times are rows in
`process_capabilities`, loaded and passed in.

This is the decision that determines whether the system is usable by a factory
or only by its developer. When Raise Industries supplies real limits, an
administrator types them into a screen and the engine starts giving real
answers — no code change, no deployment, no developer.

The same applies to material rates, approval thresholds and company letterhead
details. Every one of them is configuration, and every one is currently marked
`is_demo_data` so that no placeholder can be mistaken for a verified figure.
