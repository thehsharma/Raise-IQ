# RaiseIQ shadow-mode pilot

## What a shadow-mode pilot is

RaiseIQ processes the same enquiries the team is already processing, **in
parallel**, and the two outputs are compared. Nothing RaiseIQ produces goes to a
customer.

That constraint is the whole point. It means the pilot can run from day one
without any risk to a customer relationship, and every disagreement between the
system and the person is free information about where the system is wrong.

## Why not just switch it on

Because the honest answer to "how accurate is it?" today is *"99.01% on nineteen
synthetic enquiries I wrote myself"*, which is not evidence about real
enquiries. A shadow pilot is how that becomes a real number.

## Before starting

- [ ] Real plant capabilities entered (`Administration → Plant capability`), and
      `is_demo_data` cleared on those rows
- [ ] Real material rates entered
- [ ] Approval thresholds agreed with management and set in configuration
- [ ] Company details set for the quotation letterhead
- [ ] One account per participant, with the correct role
- [ ] Everyone told: **nothing RaiseIQ produces is sent to a customer**

Until the first two are done, every RaiseIQ number is built on placeholders and
the comparison measures nothing.

## The loop

1. An enquiry arrives and is handled normally. The person notes their start and
   finish time.
2. The same enquiry is entered into RaiseIQ.
3. Both outputs are recorded in the sheet below.
4. Every correction the reviewer makes is recorded **with its reason** — that is
   the most valuable column in the sheet.
5. Weekly, review the corrections, fix the causes, and note what changed.

## Tracking sheet

Copy this per enquiry.

| Field | Value |
|---|---|
| RFQ ID (RaiseIQ) | |
| Date | |
| Source format | email / PDF / image / WhatsApp / Excel |
| Customer (anonymise if shared) | |
| **Manual process** | |
| Time taken (minutes) | |
| Final quoted value | |
| **RaiseIQ** | |
| Extraction time (seconds) | |
| Total time including review (minutes) | |
| Calculated value | |
| **Comparison** | |
| Extraction errors (count, by field) | |
| Fields RaiseIQ missed | |
| Fields RaiseIQ invented | |
| Costing deviation (% vs manual) | |
| Feasibility verdict — did a person agree? | |
| **Reviewer corrections and WHY** | |
| Would this have been safe to send? | yes / no / with changes |
| Comments | |

## What to measure, and how

| Metric | How to compute it |
|---|---|
| Extraction field accuracy | correct fields ÷ fields the enquiry actually stated |
| **Hallucination rate** | invented fields ÷ fields the enquiry did not state |
| Time saved | mean manual minutes − mean RaiseIQ minutes |
| Costing agreement | RFQs where the value is within an agreed tolerance of manual |
| Reviewer trust | share where "safe to send" is yes |

Report every one separately, with the sample size next to it. "94% on 42 real
RFQs" is a credible claim. "94% accurate" is not.

Watch **hallucination rate** above everything. A missed field gets flagged and
reviewed. An invented field looks exactly like a correct one.

## Sample size

Below about 20 enquiries the numbers are noise. Aim for 30–50 across a mix of
formats, and keep the easy typed emails and the awful photographs in separate
buckets — averaging them hides the case that actually matters.

## When to stop the pilot

Move on when hallucination rate is at or near zero across a real sample, the
reviewer's "safe to send" rate is high enough that management is comfortable,
and time saved is measurable rather than assumed.

Stop and reconsider if corrections are not falling week on week — that means
the failures are structural, not a matter of tuning.
