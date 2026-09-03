# RaiseIQ interview guide

How to talk about this project. It covers only what is actually built — claiming
an unbuilt feature fails fast, because the next question is always "show me".

---

## The 60-second pitch

> RaiseIQ is an RFQ-to-quotation copilot for a bright bar manufacturer.
> Enquiries arrive as email, PDFs, photos and WhatsApp screenshots, and someone
> has to turn each one into a costed quotation.
>
> The design rule is **AI reads, deterministic code calculates, a human
> approves**. A language model is good at pulling `EN8, 28 mm round, h9, 5 MT`
> out of a messy scan. It is the wrong tool for pricing, because it produces a
> confident, plausible, unauditable number — and a misread dimension doesn't
> look like an error, it looks like a quotation.
>
> So the AI extracts, a person confirms every field, and then tested Python does
> the weight, cost, margin and tax. The full flow runs end to end — intake,
> extraction, review, feasibility, costing, approval, PDF, order, job card —
> with 381 tests behind it.

Then stop. Let them pick where to dig.

---

## The five questions worth rehearsing

### 1. "Why not just let the LLM do the costing too?"

Three reasons, in order:

1. **Auditability.** A customer asks why the price is ₹102.30/kg. The engine
   shows every line. A model can only produce a story.
2. **Determinism.** The same enquiry must produce the same price on Monday and
   Friday.
3. **Correctness.** It is arithmetic. Arithmetic has a right answer.

The deeper point: deciding what the AI is *not allowed to do* was the
architectural decision. It shaped the folder structure — `domain/` contains the
engines and imports nothing from the AI layer at all.

### 2. "Margin versus markup"

**The single best thing in this project to be asked about.**

Cost ₹100, selling price ₹125:

- Markup = profit ÷ **cost** = 25 ÷ 100 = **25%**
- Margin = profit ÷ **selling price** = 25 ÷ 125 = **20%**

Same sale, two numbers. Someone told to "keep 25%" who applies it as markup
earns 20%. On a ₹50 lakh order that gap is real money.

RaiseIQ never names a function just "percentage". `price_from_margin()` and
`price_from_markup()` are separate, and every costing result reports **both**.

```
price  = cost ÷ (1 − margin)      # to hit a target margin
price  = cost × (1 + markup)      # to add a markup
markup = margin ÷ (1 − margin)    # converting between them
```

**Follow-up they will ask:** *why is a 100% margin impossible?*
`price = cost ÷ (1 − 1.00)` divides by zero — you'd need an infinite price. A
100% *markup* is ordinary (it just doubles the price). The engine rejects
margins ≥ 100% with that explanation in the error message.

**Second follow-up:** *a customer wants 2% off — what happens?*
Margin falls by more than 2 points, because the discount comes off the price
while the cost is fixed. An 18% target with a 2% discount realises 16.33%. The
engine computes margin on the **net** price and warns, naming both numbers.

### 3. "How do you stop it hallucinating a dimension?"

Four layers, and it is worth naming all four:

1. **Structured output.** The model fills a schema. `null` is a valid, expected
   answer for anything the enquiry does not state.
2. **Provenance.** Every value carries the exact snippet of the customer's
   document it came from. If it cannot point at the words, it has not read it.
3. **Deterministic normalisation.** The model is told *not* to convert units.
   `5 MT → 5000 kg` is tested code. The model reads; it does not compute.
4. **Mandatory human review.** Only fields a person confirms or corrects are
   written to the specification the engines use. Unreviewed AI output cannot
   reach a price.

And it is measured: the evaluation harness reports **hallucination rate as its
own number**, never averaged into an accuracy figure — because a missed field
gets reviewed, while an invented field looks exactly like a correct one.

### 4. "Is this actually used at the factory?"

> No. It is designed for a shadow-mode pilot there — running alongside the
> existing manual process so the outputs can be compared, with nothing going to
> a customer automatically. It is not deployed, and the factory's real rates and
> capabilities are not in it. Everything is placeholder data, marked as such in
> the database, the UI and on generated PDFs, and there's a document listing
> exactly which values I still need.

That answer is stronger than a fake yes. It shows you know the difference
between a working prototype and a production system, which is most of what
separates a junior engineer from a mid-level one.

### 5. "What was the hardest part?"

Not the code. Deciding **where the AI's authority stops** — and then being
disciplined about it when it would have been easier to let the model do more.

---

## Bugs the evaluation harness found

The most useful thing to talk about, because it shows the method working.

The harness ran, and immediately failed four cases. All four produced a
*plausible wrong number* — the dangerous kind, because nothing downstream flags
it.

| # | Bug | Consequence | Cause | Fix |
|---|---|---|---|---|
| 1 | `across flats 25mm` read the shape as **flat** | Every hex enquiry weighed with the wrong area formula | The word "flats" in a dimension label matched the shape synonym | Strip dimension labels before shape detection |
| 2 | `EN-9 Ø32` read the diameter as **9** | Bar costed at 9 mm instead of 32 mm — a twelfth of the weight | One regex alternation let an earlier *suffix* match (`9 Ø`) beat the correct prefix match | Two separate patterns, prefix tried first, plus a lookbehind so a grade's digits can't be a dimension |
| 3 | Two-item enquiry returned the **second** grade | Quoting EN19 when the customer asked for EN8 first | Patterns tried longest-first, not by position in the text | Pick the grade named earliest, ties to the longer match |
| 4 | `en8 28 dia 3mtr` read a **3 mm** diameter | Wrong bar entirely | "dia 3" matched — the `dia` belongs to the 28 *before* it | Negative lookahead rejecting a number followed by a length unit |
| 5 | `need EN19 bars` read a quantity of **19 pieces** | Would have costed 19 pieces instead of the real tonnage | The grade's digits sat next to the word "bars" | Lookbehind: a digit inside a grade token is not a quantity |
| 6 | `5000kgs` (no space) matched **nothing** | The quantity was silently dropped | The pattern demanded a word boundary before the unit | Boundary removed at the front, kept at the back so `3mtr` still isn't 3 tonnes |

Field accuracy went 93.26% → 99.01% across the six fixes, hallucination stayed
at 0%, and the dataset grew from 16 to 19 cases. Every bug is pinned by a
regression test named after the case that found it.

Bugs 5 and 6 are worth their own note: they were found not by the harness but
**by reading the WhatsApp bot's own replies out loud**. The acknowledgement
message said *"Quantity: 19 pcs"* for an enquiry that never mentioned a
quantity. Making the system explain itself to a customer surfaced a defect that
a passing test suite and a labelled dataset had both missed — because writing
the output where a human will read it is itself a test.

**The lesson worth stating:** all four were invisible to unit tests written by
the same person who wrote the parser, because they encoded the same assumptions.
It took a labelled dataset with an independent answer key to surface them.

A second one worth mentioning: the retrieval layer confidently answered *"what
is the share price of the company?"* with a paragraph about wooden boxes,
because both texts contain "price" and "company". Raw relevance score was not
enough — the fix weights term coverage by how *discriminating* each word is, so
matching "company" earns almost nothing and missing "share" costs a lot.

---

## Feature-by-feature

### Weight engine (Module G)

One conversion covers every shape, because one metre of a bar with area A mm² is
exactly A cm³ of metal:

```
kg per metre = section area (mm²) × density (g/cm³) ÷ 1000
```

Only the area formula changes — round `πd²/4`, square `a²`, hex `(√3/2)·AF²`,
flat `w×t`. One tested conversion, four small formulas.

**Alternative rejected:** hard-coding the shop-floor rule `kg/m = d² × 0.006165`.
That constant silently assumes mild steel at 7.85 g/cm³ and is wrong for
stainless. It is kept as a **test cross-check** instead: a test asserts the exact
formula agrees with it to within 0.01% across seven diameters, which would catch
a missing π/4.

### Costing engine (Module H)

**`Decimal`, not `float`.** `0.1 + 0.2 == 0.30000000000000004` in binary floating
point. Fine for graphics; not fine across the line items of an invoice.

**Each line rounds before feeding the next.** Slightly less accurate, and
correct: a manager who re-keys the printed numbers must land on the printed
total. A sheet off by ₹0.03 with no visible reason destroys trust faster than a
rounding error costs money. A test class enforces it.

**Every result carries its assumptions** in plain language — e.g. "process rate
is charged per finished kilogram". A reviewer can disagree with a stated
assumption; they cannot disagree with arithmetic they have to reverse-engineer.

### Feasibility engine (Module F)

Deterministic rules, and — the part worth emphasising — **the rules are database
rows, not constants**. Correcting a size limit is a data edit through the admin
screen, not a code change and a release. That is what makes it usable by a
factory rather than by its developer.

Four verdicts, worst failing check wins. A short bar is a *condition* (it needs
cutting, which costs money); an oversize bar is a *refusal*. Stock shortage is a
warning, never a refusal — being out of stock changes how a job is planned, not
whether it is possible.

### WhatsApp channel (Module U)

**"Why is the bot not allowed to quote?"** — the question they will ask.

Because a number sent over WhatsApp reads as a commitment from the company, it
arrives with no terms around it, and it cannot be withdrawn. The bot
acknowledges the enquiry, reflects the specification back so the customer can
correct a misreading at the cheapest possible moment, and hands over. There is a
test that fails if a price ever appears in an automatic reply.

**"Why not whatsapp-web.js? It's much easier."** — the second question, and the
one that separates a considered answer from a quick one.

Because it automates a personal account through WhatsApp Web. It breaches the
Business Terms, Meta bans numbers caught doing it, and the banned number would be
the one every customer already has saved. For a hobby project that is a risk; for
a manufacturer's commercial channel it is unacceptable. So: official Cloud API,
which is slower to set up once and then keeps working.

**Security.** The webhook URL is public by necessity. Every request carries an
HMAC-SHA256 signature over the raw body, checked with `hmac.compare_digest`
(constant time — a normal `==` returns faster the earlier it finds a difference,
which leaks the correct signature one character at a time). The hash must be
computed over the raw bytes: re-serialising parsed JSON changes key order and the
signature never matches. And a missing app secret rejects everything rather than
accepting everything — it fails closed.

**Idempotency.** Meta retries a webhook until it gets a 200, so every message is
deduplicated on its WhatsApp id. That is also *why* the endpoint returns 500 on
an internal failure instead of swallowing it: a retry is safe, and a lost
enquiry is not.

**The 24-hour window.** WhatsApp only permits a free-form reply within 24 hours
of the customer's last message. RaiseIQ checks that itself and explains it,
rather than surfacing Meta's error code 131047 to a salesperson.

### Knowledge base (Module N)

BM25 keyword retrieval, **no vector database**. At tens of documents, keyword
scoring finds the right passage every time, runs in microseconds, costs nothing
per query, and can explain *why* a passage matched. An embedding index would add
a service to operate in exchange for nothing measurable at this scale. The module
notes the single place to change if the corpus grows into the thousands.

Knowing when *not* to reach for the fashionable tool is a real answer to a system
design question.

---

## Questions by topic

**Python**
- `Decimal` vs `float` for money *(above)*
- `@dataclass(frozen=True)` — a costing result can't be edited after calculation
- `@lru_cache` on `get_settings()` — parse `.env` once, not per request
- `from __future__ import annotations` — lazy type hints, easier circular imports

**FastAPI / REST**
- Why version the URL as `/api/v1`?
- Why an app factory instead of a module-level `app`? *(tests build isolated instances)*
- Which status code for a business-rule violation? *(422 — well-formed JSON, unprocessable values)*
- Why does business validation live in the domain, not the Pydantic schema?
  *(duplicated rules drift; one source of truth means it can only be wrong once)*

**SQL / data modelling**
- Why typed columns for specifications rather than a JSON blob? *("find every
  enquiry for EN8 above 50 mm" must be indexable)*
- Why keep material rates as history instead of overwriting? *(a quotation issued
  last month must still be explainable with last month's rate)*
- Why does a quotation item copy its description instead of joining? *(a
  quotation is a legal offer; it must keep saying what it said)*
- N+1 queries and what `selectinload` does about them

**Security**
- Why bcrypt directly instead of passlib? *(passlib is unmaintained and breaks
  on bcrypt 4.x)*
- Why refuse a password over 72 bytes rather than truncate? *(silent truncation
  makes two different long passwords interchangeable)*
- Why one vague login failure message? *(otherwise it enumerates staff emails)*
- Why does the app refuse to boot in production with the dev key?

**React / Next.js**
- Why is search dropdown visibility derived rather than stored? *(setting state
  synchronously in an effect causes cascading renders)*
- Why does a Tailwind class built as `text-${align}` silently not work?
- Client vs server components, and why the auth context is a client component

**LLMs**
- Structured outputs and why `null` must be a valid answer
- How would you evaluate extraction? *(four separate metrics, never one)*
- Why is hallucination rate more important than accuracy?
- Why is RAG the right shape for company policy? *(changes without retraining,
  and answers can cite the document)*

**System design**
- Why a monolith? *(tens of enquiries a day; distributed infra adds failure modes
  and solves nothing)*
- Where does this break at 100×? *(AI extraction latency and cost first — move it
  to a background queue with the UI polling)*
- How would you deploy it? *(see `docs/deployment.md`)*

---

## Lessons learned

1. **Separating "reads" from "calculates" was a design decision, not a technical
   one.** Deciding what the AI is not allowed to do shaped the whole codebase.
2. **Validation belongs in exactly one place.** Duplicating a rule in the schema
   and the engine guarantees they eventually disagree, and nobody notices which
   is right.
3. **Rounding is a product decision.** The most accurate answer is not always the
   right one to print.
4. **Tests written by the author encode the author's assumptions.** Four real
   bugs survived a green test suite and were caught by a labelled dataset with an
   independent answer key.
5. **Run the thing.** The CORS bug — `localhost` and `127.0.0.1` being different
   origins — was invisible in code review and obvious within ten seconds of
   opening a browser.
6. **A confident wrong answer is the failure mode to design against**, in the
   extractor, in the retriever, and in the costing engine alike.
7. **Making the system explain itself to a customer is a testing technique.**
   Two extraction bugs survived both the test suite and the evaluation harness,
   and were obvious the moment the bot had to say out loud what it thought the
   customer had asked for.
