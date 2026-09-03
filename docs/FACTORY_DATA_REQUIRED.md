# Factory data required from Raise Industries

## Why this file exists

RaiseIQ contains **no real Raise Industries business data**. Every number in the
code, tests and examples is a placeholder chosen to exercise the arithmetic.

This is deliberate. Inventing a plausible-looking machine capacity or material
rate would produce a demo that looks impressive and is quietly false — and a
system built on invented rules cannot be piloted, because nobody could tell
which of its answers were real.

So: the software is built *around* these unknowns. Each one is a configurable
input, not a hard-coded constant. When Sanchit supplies a verified value, it
goes in a configuration table and the behaviour becomes real without any code
change.

**Status key:** ⬜ not yet supplied · ✅ verified and configured

---

## 1. Manufacturing capability (needed for the feasibility engine)

| # | Data needed | Status | Used by |
|---|---|---|---|
| 1.1 | Minimum round bar diameter the plant can produce (mm) | ⬜ | Feasibility |
| 1.2 | Maximum round bar diameter (mm) | ⬜ | Feasibility |
| 1.3 | Min/max size for square, hex and flat sections | ⬜ | Feasibility |
| 1.4 | Achievable tolerance bands (h9, h10, h11 …) per size range | ⬜ | Feasibility |
| 1.5 | Achievable straightness specification | ⬜ | Feasibility |
| 1.6 | Standard and maximum bar lengths that can be supplied | ⬜ | Feasibility |
| 1.7 | Surface finish capability | ⬜ | Feasibility |
| 1.8 | Which grades the plant actually processes | ⬜ | Feasibility, materials |
| 1.9 | Available processes (drawing, peeling, grinding, straightening, heat treatment) | ⬜ | Process routing |
| 1.10 | In-house vs subcontracted testing and certification | ⬜ | Feasibility, costing |

## 2. Commercial data (needed for real costing)

| # | Data needed | Status | Used by |
|---|---|---|---|
| 2.1 | Raw material purchase rate per kg, per grade | ⬜ | Costing |
| 2.2 | Conversion / process rate per kg | ⬜ | Costing |
| 2.3 | Typical process yield (bar-to-bar loss %) per process | ⬜ | Costing |
| 2.4 | Standard setup cost per job | ⬜ | Costing |
| 2.5 | Testing and certification charges | ⬜ | Costing |
| 2.6 | Packaging cost basis | ⬜ | Costing |
| 2.7 | Freight basis (per kg, per trip, by distance) | ⬜ | Costing |
| 2.8 | Overhead recovery percentage | ⬜ | Costing |
| 2.9 | Applicable GST rate for bright bar | ⬜ | Costing |
| 2.10 | Standard payment terms and quotation validity period | ⬜ | Quotation |

## 3. Approval policy (needed for Module I)

| # | Data needed | Status |
|---|---|---|
| 3.1 | Minimum gross margin allowed without management approval | ⬜ |
| 3.2 | Discount percentage that triggers management approval | ⬜ |
| 3.3 | Order value above which management approval is required | ⬜ |
| 3.4 | Who holds each approval role | ⬜ |

## 4. Capacity and lead time

| # | Data needed | Status |
|---|---|---|
| 4.1 | Production capacity per machine per shift | ⬜ |
| 4.2 | Normal quoted lead time by order size | ⬜ |
| 4.3 | Current order book load (for realistic delivery promises) | ⬜ |

## 5. Reference documents (needed for the knowledge base)

| # | Document | Status |
|---|---|---|
| 5.1 | Grade equivalence tables actually used by the company | ⬜ |
| 5.2 | Tolerance reference charts | ⬜ |
| 5.3 | Machine capability sheets | ⬜ |
| 5.4 | Quality procedures and inspection guidelines | ⬜ |
| 5.5 | Standard quotation terms and conditions | ⬜ |
| 5.6 | Company logo and letterhead for the quotation PDF | ⬜ |

## 6. For evaluation (Module R)

| # | Data needed | Status |
|---|---|---|
| 6.1 | 20–50 **anonymised** historical RFQs in their original formats | ⬜ |
| 6.2 | The correct extracted specification for each (the answer key) | ⬜ |
| 6.3 | Average time currently taken to prepare one quotation manually | ⬜ |

Item 6.3 is the only honest source of a "time saved" claim. Until it is
measured, no such claim goes in the README or on a résumé.

---

## Rules for supplying this data

1. **Never commit it to git.** Rates and capacities are commercially sensitive.
   They belong in `.env` or a configuration table, both git-ignored.
2. **Anonymise customer data.** Replace real customer names before any file
   enters the repository.
3. **Date every value.** Steel rates move constantly; a rate without a date is
   not usable.
4. **Mark the source.** "Told by the production manager" and "measured from
   last year's job cards" are different levels of confidence.
