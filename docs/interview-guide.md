# RaiseIQ interview guide

How to talk about this project in a technical interview. It covers only what is
actually built — claiming an unbuilt feature is the fastest way to fail an
interview, because the next question is always "show me".

---

## The 60-second project pitch

> RaiseIQ is an RFQ-to-quotation copilot for a bright bar manufacturer.
> Customer enquiries arrive as email, PDF, photos and WhatsApp screenshots, and
> someone has to turn each one into a costed quotation.
>
> The design rule is that **AI reads and deterministic code calculates**. A
> language model is good at pulling `EN8, 28 mm round, h9, 5 MT` out of a messy
> scan. It is the wrong tool for pricing, because it produces a confident,
> plausible, unauditable number.
>
> So far I have built the deterministic half: the weight engine, the costing
> engine and the pricing mathematics, behind a FastAPI service, with 100 tests.
> The AI extraction layer, the database and the frontend are the next phase.

Then stop talking. Let them pick where to dig.

---

## Feature 1 — The weight engine (Module G)

**What problem does it solve?**
Every commercial number depends on weight. Steel is bought and sold per
kilogram, so if the weight is wrong, the cost, the price, the margin and the
invoice are all wrong together, and none of them look wrong.

**Why designed this way?**
One conversion covers every shape:

```
kg per metre = section area (mm²) × density (g/cm³) ÷ 1000
```

because one metre of a bar with area A mm² is exactly A cm³ of metal. Only the
area formula changes per shape — round `πd²/4`, square `a²`, hex `(√3/2)·AF²`,
flat `w×t`. So there is one tested conversion and four small formulas, instead
of four independent calculators that can each be wrong separately.

**What alternative did you consider?**
Hard-coding the shop-floor rule of thumb `kg/m = d² × 0.006165`. Rejected
because that constant silently assumes mild steel at 7.85 g/cm³ — it gives the
wrong answer for stainless. Instead the exact formula takes density as an
input, and the rule of thumb is kept only as a **cross-check in the test
suite**: a test asserts the two agree to within 0.01% across seven diameters.
That test would catch a missing π/4 or a wrong constant.

**What could fail?**
It calculates *theoretical* weight from nominal dimensions. Real bars sit
somewhere inside their tolerance band, and there is cutting loss and end crop.
Those belong to the costing engine's yield input. Keeping them separate means
each number can be checked on its own.

**How did you test it?**
23 tests: hand-calculated values, the rule-of-thumb cross-check, geometric
sanity checks (a square bar must outweigh a round bar of the same size, because
the circle fits inside the square), density sensitivity, and rejection of zero,
negative, missing and `NaN` dimensions.

---

## Feature 2 — Margin vs markup

**This is the single best thing in the project to be asked about.**

**The trap:** cost ₹100, selling price ₹125.

- Markup = profit ÷ **cost** = 25 ÷ 100 = **25%**
- Margin = profit ÷ **selling price** = 25 ÷ 125 = **20%**

Same sale, two different numbers. A salesperson told to "keep 25%" who applies
it as a markup earns 20% margin. On a ₹50 lakh order that gap is real money.

**How RaiseIQ handles it:** no function is ever named just "percentage".
`price_from_margin()` and `price_from_markup()` are separate, and every costing
result reports **both** `gross_margin_percent` and `markup_on_cost_percent`, so
the two can never be silently swapped.

```
price = cost ÷ (1 − margin)        # to hit a target margin
price = cost × (1 + markup)        # to add a markup
markup = margin ÷ (1 − margin)     # converting between them
```

**The follow-up they will ask:** *"Why is a 100% margin impossible?"*
Because `price = cost ÷ (1 − 1.00)` divides by zero — you would need an
infinite price. A 100% *markup* is perfectly normal (it just means doubling the
price). The engine rejects margins ≥ 100% with that explanation in the error
message.

**Second follow-up:** *"A customer asks for a 2% discount. What happens?"*
Margin falls by more than 2 points, because the discount comes off the price
while the cost stays fixed. In the test case, an 18% target margin with a 2%
discount realises 16.33%. The engine computes margin on the **net** price and
raises a warning naming both numbers.

---

## Feature 3 — The costing engine (Module H)

**Why is there no AI in it?**
Three reasons, in order of importance:

1. **Auditability.** A customer asks why the price is ₹92.55/kg. The engine can
   show every line. A model can only produce a story.
2. **Determinism.** The same enquiry must produce the same price on Monday and
   Friday.
3. **Correctness.** It is arithmetic. Arithmetic has a right answer, and
   computers have been getting it right since before neural networks existed.

**Why `Decimal` instead of `float`?**
`0.1 + 0.2` is `0.30000000000000004` in binary floating point. Fine for
graphics; not fine when it accumulates across the line items of an invoice a
customer will pay. `Decimal` stores digits base-10, the way a person writes
them. Floats are still used for geometry (areas involve π anyway); the
conversion happens once at a marked boundary.

**Why round each line before the next step?**
So the printed sheet reconciles. A manager who re-keys the printed numbers into
a calculator must land on the printed total. Carrying hidden extra digits is
marginally more accurate and makes the sheet look broken — which destroys trust
faster than a rounding error costs money. A test class (`TestSheetReconciles`)
enforces that every subtotal equals the sum of the lines above it, exactly.

**What could fail?**
The engine assumes the process rate is charged per *finished* kg, not per input
kg. That is an assumption, not a fact — so every result carries an
`assumptions` list stating it in plain language. A reviewer can disagree with a
stated assumption; they cannot disagree with arithmetic they have to
reverse-engineer.

**How would it scale?**
It is pure functions over small inputs — microseconds per call, no I/O. It will
never be the bottleneck. The database and the AI calls will be.

---

## Feature 4 — Error handling contract

**What problem does it solve?**
Two things users should never see: a stack trace, and a different error format
from each endpoint.

**Design:** the domain layer raises plain Python exceptions and imports nothing
from FastAPI. The API layer translates them into one JSON shape:

```json
{"error": {"code": "invalid_input", "message": "...", "details": []}}
```

Unexpected exceptions get a generic message plus a random incident id; the real
exception is logged server-side against that id. The user can quote the id to
support without the server leaking its internals to the internet.

**Tested by:** a test that asserts `"Traceback"` never appears in a response
body, and a parametrised test that every error, from any cause, has exactly the
keys `code`, `message`, `details`.

---

## Feature 5 — Mock mode as a first-class citizen

**Why does `RAISEIQ_AI_MODE=mock` exist?**

1. Tests must not depend on a network or an API key.
2. A demo in an interview must not fail because of hotel wifi.
3. It forces the AI layer to sit behind an interface, which is what makes the
   provider swappable.

**The principle:** the product must remain usable with the model switched off.
If it cannot, the AI is not an assistant — it is a single point of failure.

---

## Questions to expect, by topic

**Python**
- Why `Decimal` over `float` for money? *(above)*
- What does `@dataclass(frozen=True)` give you? *(immutability — a costing
  result cannot be edited after it is calculated)*
- What is `@lru_cache` doing on `get_settings()`? *(parse `.env` once, not per
  request)*
- Why `from __future__ import annotations`? *(type hints evaluated lazily, so
  `str | None` works and circular imports are easier)*

**FastAPI / REST**
- Why version the URL as `/api/v1`? *(a breaking change ships as v2 without
  breaking existing clients)*
- Why an app factory instead of a module-level `app`? *(tests build isolated
  instances with their own settings)*
- What does Pydantic actually do here? *(validate and document — the OpenAPI
  schema is generated from the same models)*
- Which status code for a business-rule violation, and why? *(422 — the request
  was well-formed JSON, but the values are not processable)*

**Testing**
- What is a golden test? *(one fully hand-checked case; if it changes, the
  engine changed — deliberately or by accident)*
- Why `pytest.approx`? *(floating-point comparison needs a tolerance)*
- What does `@pytest.mark.parametrize` save you? *(six near-identical tests
  become one)*

**LLMs and reliability** *(theory for now — layer not yet built)*
- How do you stop a model hallucinating a dimension? *(structured output with a
  schema; `null` is a valid answer; every field carries confidence and the
  source snippet; a human confirms before it reaches a price)*
- How would you evaluate extraction? *(a labelled set of RFQs; measure
  per-field accuracy, missing-field detection, hallucination rate and
  schema-valid rate separately — a single "accuracy" number hides which of them
  is broken)*
- Why is RAG the right shape for company documents? *(policy changes without
  retraining, and answers can cite the document they came from)*

**System design**
- Why a monolith? *(tens of enquiries a day; distributed infrastructure would
  add failure modes and solve nothing)*
- Where does this break at 100× scale? *(AI extraction latency and cost first —
  it would move to a background queue with the UI polling for status)*
- How would you deploy it? *(container, managed PostgreSQL, object storage for
  uploads, secrets from the platform's secret manager)*

---

## How to handle the hard question

**"Is this actually used at the factory?"**

> No. It is designed for a shadow-mode pilot there — the system would process
> the same RFQs alongside the existing manual process so the outputs can be
> compared, without anything going to a customer automatically. It has not been
> deployed, and the factory's real rates and capabilities are not in it yet.
> Everything in the repo is placeholder data, and there is a document listing
> exactly which values I still need.

That answer is stronger than a fake yes. It shows you know the difference
between a working prototype and a production system — which is most of what
separates a junior engineer from a mid-level one.

---

## Lessons learned (updated as the project goes)

1. **Separating "reads" from "calculates" is a design decision, not a technical
   one.** Deciding what the AI is *not allowed* to do shaped the whole folder
   structure.
2. **Validation belongs in exactly one place.** Duplicating a rule in the API
   schema and the domain engine means they will eventually disagree, and
   nobody will notice which is right.
3. **Rounding is a product decision.** The most accurate answer is not always
   the right one to print.
4. **Deprecation warnings are worth fixing immediately.** Starlette had renamed
   a status constant; hard-coding the plain integer removed the coupling in
   five minutes. Left alone, it would have become a version pin later.
