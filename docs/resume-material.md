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

These describe work in the repository that can be demonstrated on request.

✅ **Built an AI-assisted RFQ-to-quotation system for bright bar manufacturing,
covering the full workflow from unstructured enquiry intake through extraction,
human review, manufacturing feasibility, costing, management approval, quotation
PDF, order conversion and production job card.**

✅ **Designed an AI/deterministic separation of concerns in which language models
handle only unstructured document understanding, while every commercial figure —
weight, cost, margin, tax, totals — is produced by unit-tested code with no model
involvement.**

✅ **Implemented a deterministic costing engine using Python `Decimal`
arithmetic, with correct gross-margin and markup mathematics reported separately,
guaranteeing that every printed subtotal reconciles exactly to the invoice
total.**

✅ **Built a rule-based manufacturing feasibility engine whose capability limits
live in configurable database tables rather than code, so a plant can correct a
size or tolerance limit through an admin screen without a release.**

✅ **Built an AI evaluation harness measuring field accuracy, missing-field
detection, hallucination rate and schema validity separately; it identified four
extraction defects that a passing unit-test suite had missed, each of which
produced a plausible incorrect specification.**

✅ **Implemented retrieval-augmented answering over company documents with
mandatory source citations and an explicit refusal path, using IDF-weighted term
coverage to reject questions the documents do not actually address.**

✅ **Wrote 381 automated tests covering engineering formulas, commercial
mathematics, workflow state machines, role-based authorisation, upload security
and API error contracts.**

✅ **Built a role-based Next.js and TypeScript interface with six user roles,
including a specification review screen that presents each AI-extracted value
alongside its confidence score and the source text it was read from.**

✅ **Implemented security controls including bcrypt password hashing, JWT
authentication, role-based authorisation, upload content-type verification,
path-traversal-safe filename handling, and a startup check that refuses to run in
production with an insecure configuration.**

✅ **Integrated the WhatsApp Business Cloud API so customers can send enquiries
by message, with HMAC-SHA256 webhook signature verification, idempotent handling
of Meta's retry delivery, and an automatic acknowledgement that reflects the
extracted specification back to the customer without quoting a price.**

✅ **Designed the system to operate in an offline mock mode with no API key, so
the application and its full test suite remain usable when the AI provider is
unavailable.**

### One-line version for a résumé header

> **RaiseIQ** — AI-assisted RFQ-to-quotation system for bright bar
> manufacturing. Python, FastAPI, PostgreSQL, Next.js, TypeScript. Deterministic
> costing engine, 381 tests, AI evaluation harness.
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
→ The harness currently reports **99.01% field accuracy and a 0% hallucination
rate on a synthetic set of 19 enquiries**. That is a real measurement of a real
system, but it is **not** production accuracy: the dataset was written by the
same person who wrote the extractor, so it is biased toward what it already
handles. If quoted at all, it must be stated in full as *"99.01% on a synthetic
set of 19 examples"* — never as "RaiseIQ is 96% accurate". Unlocking the real
figure needs 30-50 anonymised historical RFQs with a hand-written answer key.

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
