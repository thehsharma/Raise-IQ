# RaiseIQ extraction evaluation

## What this measures, and what it does not

This harness measures how well the extraction layer reads customer enquiries.

**The dataset is synthetic.** Every enquiry in `dataset/` was written for this
project. None of it is a real Raise Industries enquiry, and none of it contains
real customer data.

That matters for one reason:

> **A score measured here is NOT the product's accuracy.**

Synthetic enquiries are written by the same person who built the extractor, so
they are unconsciously biased towards what it already handles. Real enquiries
are messier: abbreviations nobody documents, missing units, three products in
one paragraph, a photograph of a fax. Expect real accuracy to be materially
lower.

Any figure from this harness must be quoted as *"on a synthetic set of N
examples"*, never as *"RaiseIQ is X% accurate"*. See
`docs/resume-material.md`.

## What it measures

| Metric | Question it answers |
|---|---|
| Field accuracy | Of the fields the enquiry actually states, how many were read correctly? |
| Missing-field detection | When the enquiry does not state something, does the extractor correctly return nothing? |
| **Hallucination rate** | How often does it invent a value the enquiry never contained? |
| Schema-valid rate | How often is the output structurally usable at all? |

Hallucination rate is the one to watch. A missed field gets flagged and
reviewed; an invented field looks exactly like a correct one and reaches a
customer.

## Running it

```bash
cd backend
.venv/bin/python -m evals.run                 # mock (offline) extractor
RAISEIQ_AI_MODE=live .venv/bin/python -m evals.run   # a real model
```

A JSON report is written to `evals/reports/`.

## Adding real enquiries later

1. Take a historical enquiry and **remove the customer's name and contact
   details**.
2. Add it to `dataset/real_anonymised.json` in the same shape as the synthetic
   cases.
3. Fill in `expected` by hand from what the enquiry actually says - not from
   what the extractor produced, which would make the test meaningless.
4. Re-run. Report the two sets separately; never average them together.
