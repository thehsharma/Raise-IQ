# RaiseIQ résumé material

## The rule for this file

**A number goes on a résumé only after it has been measured.**

Not estimated. Not "it feels about right". Measured, with a record of how.

An interviewer's first question about "reduced quotation time by 75%" is
*"how did you measure that?"* — and there is no recovering from not having an
answer. An honest bullet with no percentage beats an impressive one you cannot
defend.

**Status key:** ✅ true today · 🔒 needs a measurement first

---

## Bullets that are true today

These describe work that exists in the repository and can be demonstrated.

✅ **Built a deterministic costing engine for a manufacturing quotation system,
using Python `Decimal` arithmetic to guarantee that every printed subtotal
reconciles exactly to the invoice total.**

✅ **Designed an AI/deterministic separation of concerns in which language
models handle only unstructured document understanding, while all commercial
calculations — weight, cost, margin, tax — run through unit-tested code with no
model involvement.**

✅ **Implemented engineering weight calculators for round, square, hexagonal and
flat bar sections, validated against shop-floor reference formulas to within
0.01%.**

✅ **Wrote 100 automated tests covering geometric formulas, margin/markup
mathematics, cost-sheet reconciliation and API error contracts.**

✅ **Built a FastAPI service with typed configuration, versioned REST endpoints,
auto-generated OpenAPI documentation, and a structured error contract that
never exposes stack traces to clients.**

✅ **Designed the system to run in an offline mock mode with no API key, so the
application and its full test suite remain usable when the AI provider is
unavailable.**

### One-line version for a résumé header

> **RaiseIQ** — AI-assisted RFQ-to-quotation system for bright bar
> manufacturing. Python, FastAPI, deterministic costing engine, 100 tests.
> *Designed for pilot at Raise Industries, Faridabad.*

Note the wording: **"designed for pilot"**, not "deployed at". Use that phrasing
until the day it is actually running there.

---

## Bullets blocked on measurement

Do **not** use these yet. Each says exactly what would unlock it.

🔒 *"Reduced quotation preparation time by [X]%"*
→ Needs: the current manual time per quotation (measured over ~20 real
quotations), and the RaiseIQ time for the same ones. See
`docs/FACTORY_DATA_REQUIRED.md` §6.3.

🔒 *"Achieved [Y]% specification extraction accuracy"*
→ Needs: the AI layer built, plus a labelled evaluation set of real anonymised
RFQs. Accuracy on synthetic data is **not** production accuracy and must never
be quoted as if it were. If synthetic figures are quoted at all, they must say
"on a synthetic evaluation set of N examples".

🔒 *"Processed [N] RFQs"*
→ Needs: the system running with a database, against real enquiries.

🔒 *"Used by [N] employees at a manufacturing company"*
→ Needs: an actual pilot with actual users.

🔒 *"Improved quotation accuracy / reduced pricing errors"*
→ Needs: a baseline error rate from the existing manual process. Without a
baseline, "improved" is meaningless.

---

## How to unlock a real metric

Take the extraction accuracy one as the worked example:

1. Collect 30–50 historical RFQs and anonymise the customer names.
2. Hand-label the correct specification for each. This is the slow part and
   there is no shortcut.
3. Run the extraction and score per field: grade, shape, dimensions, length,
   quantity, tolerance.
4. Report **four separate numbers**, not one:
   - field-level accuracy,
   - missing-field detection rate,
   - hallucination rate (fields invented that were not in the document),
   - schema-valid output rate.
5. State the sample size next to the number. "94% on 42 real RFQs" is a
   credible claim. "94% accuracy" alone is not.

That process is itself good interview material — describing how you would
measure something is often more impressive than the number.

---

## What to say in a résumé screen

> I built the deterministic core first — the weight and costing engines — because
> those have a right answer and can be tested. The AI layer sits in front of
> them for reading messy customer enquiries, and a human confirms the
> specification before any price is calculated. It is designed for a pilot at a
> bright bar manufacturer; it is not deployed yet, so I have not put any
> performance numbers on my résumé.

The last sentence is the one that earns trust.
