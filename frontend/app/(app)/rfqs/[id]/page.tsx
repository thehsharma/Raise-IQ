"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, describeSize, humanise, percent, rupees, weight } from "@/lib/format";
import {
  Badge,
  Button,
  Card,
  DetailRow,
  ErrorBanner,
  Field,
  InfoBanner,
  Input,
  PageHeader,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
  Tr,
  statusTone,
} from "@/components/ui";
import type {
  ExtractedField,
  Feasibility,
  RFQ,
  RFQCosting,
  ValidationStatus,
} from "@/lib/types";

type Tab = "specification" | "review" | "feasibility" | "costing" | "history";

export default function RFQDetailPage() {
  const params = useParams<{ id: string }>();
  const rfqId = Number(params.id);
  const router = useRouter();
  const { can } = useAuth();

  const [rfq, setRfq] = useState<RFQ | null>(null);
  const [tab, setTab] = useState<Tab>("review");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.rfqs
      .get(rfqId)
      .then((result) => {
        setRfq(result);
        // Land people on the tab that matches where the work actually is.
        if (!result.latest_extraction) setTab("specification");
        else if (result.status === "needs_review") setTab("review");
        else if (result.status === "ready_for_costing") setTab("costing");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the enquiry."),
      );
  }, [rfqId]);

  useEffect(load, [load]);

  const runExtraction = async () => {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.rfqs.extract(rfqId);
      setRfq(updated);
      setTab("review");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Extraction failed.");
    } finally {
      setBusy(false);
    }
  };

  if (error && !rfq) return <ErrorBanner message={error} />;
  if (!rfq) return <Spinner label="Loading enquiry" />;

  const tabs: { id: Tab; label: string; badge?: number }[] = [
    { id: "specification", label: "Enquiry" },
    {
      id: "review",
      label: "AI review",
      badge: rfq.latest_extraction?.missing_fields.length || undefined,
    },
    { id: "feasibility", label: "Feasibility" },
    { id: "costing", label: "Costing" },
    { id: "history", label: "History" },
  ];

  return (
    <>
      <PageHeader
        title={rfq.rfq_number}
        description={rfq.customer_name ?? "No customer linked yet"}
        breadcrumb={[{ label: "Enquiries", href: "/rfqs" }]}
        actions={
          <>
            <StatusBadge status={rfq.status} />
            {can("sales", "costing") && (
              <Button onClick={runExtraction} loading={busy} variant="secondary">
                {rfq.latest_extraction ? "Re-run extraction" : "Run AI extraction"}
              </Button>
            )}
          </>
        }
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      <nav className="mb-4 flex gap-1 border-b border-ink-200">
        {tabs.map((item) => (
          <button
            key={item.id}
            onClick={() => setTab(item.id)}
            className={`-mb-px flex items-center gap-1.5 border-b-2 px-3.5 py-2 text-sm font-medium transition-colors ${
              tab === item.id
                ? "border-steel-600 text-steel-700"
                : "border-transparent text-ink-500 hover:text-ink-800"
            }`}
          >
            {item.label}
            {item.badge ? (
              <span className="rounded-full bg-warn-100 px-1.5 text-[10px] font-semibold text-warn-700">
                {item.badge}
              </span>
            ) : null}
          </button>
        ))}
      </nav>

      {tab === "specification" && <SpecificationTab rfq={rfq} onExtract={runExtraction} busy={busy} />}
      {tab === "review" && <ReviewTab rfq={rfq} onSaved={load} />}
      {tab === "feasibility" && <FeasibilityTab rfq={rfq} />}
      {tab === "costing" && <CostingTab rfq={rfq} onQuoted={(id) => router.push(`/quotations/${id}`)} />}
      {tab === "history" && <HistoryTab rfqId={rfq.id} />}
    </>
  );
}

/* ------------------------------------------------------------- Enquiry -- */

function SpecificationTab({
  rfq,
  onExtract,
  busy,
}: {
  rfq: RFQ;
  onExtract: () => void;
  busy: boolean;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card
        title="What the customer sent"
        description={rfq.source_filename ?? humanise(rfq.source_type)}
        className="lg:col-span-2"
      >
        {rfq.raw_text ? (
          <pre className="scroll-thin max-h-96 overflow-auto rounded-md bg-ink-50 p-4 font-sans text-sm leading-relaxed whitespace-pre-wrap text-ink-800">
            {rfq.raw_text}
          </pre>
        ) : (
          <InfoBanner tone="warn">
            This enquiry has no readable text. If it was a photo or a scanned PDF, either run
            extraction in live AI mode, or type the specification in on this page.
          </InfoBanner>
        )}
        {!rfq.latest_extraction && rfq.raw_text && (
          <div className="mt-4">
            <Button onClick={onExtract} loading={busy}>
              Run AI extraction
            </Button>
            <p className="mt-2 text-[11px] text-ink-500">
              This proposes a specification for you to check. Nothing is priced until you
              confirm it.
            </p>
          </div>
        )}
      </Card>

      <div className="space-y-4">
        <Card title="Details">
          <dl>
            <DetailRow label="Number">
              <span className="tabular">{rfq.rfq_number}</span>
            </DetailRow>
            <DetailRow label="Status">
              <StatusBadge status={rfq.status} />
            </DetailRow>
            <DetailRow label="Source">{humanise(rfq.source_type)}</DetailRow>
            <DetailRow label="Customer">{rfq.customer_name ?? "Not linked"}</DetailRow>
            <DetailRow label="Received">{dateTime(rfq.created_at)}</DetailRow>
            <DetailRow label="Lines">{rfq.items.length}</DetailRow>
          </dl>
        </Card>

        {rfq.items.length > 0 && (
          <Card title="Confirmed specification">
            {rfq.items.map((item) => (
              <dl key={item.id} className="mb-3 last:mb-0">
                <DetailRow label="Grade">{item.material_grade ?? "-"}</DetailRow>
                <DetailRow label="Shape">{humanise(item.shape)}</DetailRow>
                <DetailRow label="Size">{describeSize(item)}</DetailRow>
                <DetailRow label="Length" mono>
                  {item.length_mm ? `${item.length_mm} mm` : "-"}
                </DetailRow>
                <DetailRow label="Tolerance">{item.tolerance ?? "-"}</DetailRow>
                <DetailRow label="Quantity" mono>
                  {item.quantity_kg ? weight(item.quantity_kg) : "-"}
                </DetailRow>
              </dl>
            ))}
          </Card>
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- Review -- */

/** Confidence shown as a word plus a number, never colour alone. */
function ConfidenceBadge({ value }: { value: number | null }) {
  if (value === null) return <span className="text-xs text-ink-400">-</span>;
  const pct = Math.round(value * 100);
  if (pct >= 90) return <Badge tone="good">High · {pct}%</Badge>;
  if (pct >= 70) return <Badge tone="info">Medium · {pct}%</Badge>;
  return <Badge tone="warn">Low · {pct}%</Badge>;
}

function ReviewTab({ rfq, onSaved }: { rfq: RFQ; onSaved: () => void }) {
  const { can } = useAuth();
  const extraction = rfq.latest_extraction;
  const [decisions, setDecisions] = useState<
    Record<number, { status: ValidationStatus; corrected: string }>
  >({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!extraction) {
    return (
      <Card>
        <InfoBanner tone="neutral">
          Extraction has not been run on this enquiry yet. Open the Enquiry tab and run it.
        </InfoBanner>
      </Card>
    );
  }

  const found = extraction.fields.filter((field) => field.extracted_value);
  const editable = can("sales", "costing");

  const setDecision = (field: ExtractedField, status: ValidationStatus, corrected?: string) =>
    setDecisions((current) => ({
      ...current,
      [field.id]: {
        status,
        corrected: corrected ?? current[field.id]?.corrected ?? "",
      },
    }));

  const confirmAll = () =>
    setDecisions(
      Object.fromEntries(
        found.map((field) => [field.id, { status: "confirmed" as ValidationStatus, corrected: "" }]),
      ),
    );

  const save = async (markReady: boolean) => {
    setSaving(true);
    setError(null);
    try {
      await api.rfqs.review(rfq.id, {
        field_reviews: Object.entries(decisions).map(([id, decision]) => ({
          field_id: Number(id),
          validation_status: decision.status,
          corrected_value:
            decision.status === "corrected" && decision.corrected ? decision.corrected : null,
        })),
        apply_to_items: true,
        mark_ready_for_costing: markReady,
      });
      setDecisions({});
      onSaved();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not save the review.");
    } finally {
      setSaving(false);
    }
  };

  const reviewedCount = Object.keys(decisions).length;

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-4">
        <Card title="Extraction">
          <dl>
            <DetailRow label="Mode">
              <Badge tone={extraction.mode === "live" ? "info" : "neutral"}>
                {extraction.mode}
              </Badge>
            </DetailRow>
            <DetailRow label="Model">
              <span className="text-xs">{extraction.model_used ?? "-"}</span>
            </DetailRow>
            <DetailRow label="Confidence" mono>
              {extraction.overall_confidence !== null
                ? percent(extraction.overall_confidence * 100, 0)
                : "-"}
            </DetailRow>
            <DetailRow label="Took" mono>
              {extraction.processing_ms ?? 0} ms
            </DetailRow>
          </dl>
        </Card>

        <Card title="Missing information" className="lg:col-span-3">
          {extraction.missing_fields.length === 0 && extraction.ambiguities.length === 0 ? (
            <InfoBanner tone="good">
              Every field needed for costing was found. Confirm the values below.
            </InfoBanner>
          ) : (
            <div className="space-y-3">
              {extraction.missing_fields.length > 0 && (
                <div>
                  <p className="mb-1.5 text-xs font-medium text-ink-700">
                    Not stated in the enquiry — ask the customer, or fill in below
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {extraction.missing_fields.map((field) => (
                      <Badge key={field} tone="warn">
                        {field.replace(/_/g, " ")}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
              {extraction.ambiguities.length > 0 && (
                <div>
                  <p className="mb-1.5 text-xs font-medium text-ink-700">Needs a decision</p>
                  <ul className="list-disc space-y-1 pl-5 text-xs text-ink-600">
                    {extraction.ambiguities.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
          {extraction.error_message && (
            <div className="mt-3">
              <ErrorBanner message={extraction.error_message} />
            </div>
          )}
        </Card>
      </div>

      <Card
        title="What the AI read"
        description="Confirm each value, or correct it. Nothing is used for costing until you do."
        padded={false}
        actions={
          editable && (
            <Button size="sm" variant="secondary" onClick={confirmAll}>
              Confirm all
            </Button>
          )
        }
      >
        {found.length === 0 ? (
          <InfoBanner tone="warn">
            The extractor found nothing in this enquiry. Rather than guess, it returned
            empty. Type the specification in manually, or ask the customer for details.
          </InfoBanner>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Field</Th>
                <Th>Value read</Th>
                <Th>Confidence</Th>
                <Th>From the customer&apos;s words</Th>
                <Th>Your decision</Th>
              </tr>
            </thead>
            <tbody>
              {found.map((field) => {
                const decision = decisions[field.id];
                return (
                  <Tr key={field.id}>
                    <Td className="text-xs font-medium text-ink-700">
                      {field.field_name.replace(/_/g, " ")}
                    </Td>
                    <Td className="tabular font-medium">{field.extracted_value}</Td>
                    <Td>
                      <ConfidenceBadge value={field.confidence} />
                    </Td>
                    <Td className="max-w-xs">
                      {field.source_snippet ? (
                        <span className="text-xs text-ink-500 italic">
                          “{field.source_snippet}”
                        </span>
                      ) : (
                        <span className="text-xs text-ink-400">-</span>
                      )}
                    </Td>
                    <Td>
                      {!editable ? (
                        <StatusBadge status={field.validation_status} />
                      ) : (
                        <div className="flex flex-col gap-1.5">
                          <div className="flex gap-1">
                            <button
                              onClick={() => setDecision(field, "confirmed")}
                              className={`rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                                decision?.status === "confirmed"
                                  ? "bg-good-600 text-white"
                                  : "bg-ink-100 text-ink-600 hover:bg-ink-200"
                              }`}
                            >
                              Correct
                            </button>
                            <button
                              onClick={() => setDecision(field, "corrected")}
                              className={`rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                                decision?.status === "corrected"
                                  ? "bg-warn-600 text-white"
                                  : "bg-ink-100 text-ink-600 hover:bg-ink-200"
                              }`}
                            >
                              Fix
                            </button>
                            <button
                              onClick={() => setDecision(field, "rejected")}
                              className={`rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                                decision?.status === "rejected"
                                  ? "bg-bad-600 text-white"
                                  : "bg-ink-100 text-ink-600 hover:bg-ink-200"
                              }`}
                            >
                              Wrong
                            </button>
                          </div>
                          {decision?.status === "corrected" && (
                            <Input
                              autoFocus
                              value={decision.corrected}
                              placeholder="Correct value"
                              onChange={(event) =>
                                setDecision(field, "corrected", event.target.value)
                              }
                              className="w-36 px-2 py-1 text-xs"
                            />
                          )}
                        </div>
                      )}
                    </Td>
                  </Tr>
                );
              })}
            </tbody>
          </Table>
        )}

        {editable && found.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-200 px-5 py-3.5">
            <p className="text-xs text-ink-500">
              {reviewedCount} of {found.length} field{found.length === 1 ? "" : "s"} decided.
              Only confirmed and corrected values are written to the specification.
            </p>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                onClick={() => save(false)}
                loading={saving}
                disabled={reviewedCount === 0}
              >
                Save review
              </Button>
              <Button
                onClick={() => save(true)}
                loading={saving}
                disabled={reviewedCount === 0}
              >
                Save and send to costing
              </Button>
            </div>
          </div>
        )}
      </Card>

      {error && <ErrorBanner message={error} />}
    </div>
  );
}

/* --------------------------------------------------------- Feasibility -- */

function FeasibilityTab({ rfq }: { rfq: RFQ }) {
  const [results, setResults] = useState<Feasibility[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setResults(await api.rfqs.feasibility(rfq.id));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Feasibility check failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <Card
        title="Manufacturing feasibility"
        description="Checks the specification against the plant's configured capability. No AI involved — this is arithmetic against rules."
        actions={
          <Button onClick={run} loading={busy}>
            Run check
          </Button>
        }
      >
        {error && <ErrorBanner message={error} />}
        {!results && !error && (
          <p className="text-sm text-ink-500">
            Run the check to see whether the plant can make this, and what it would need.
          </p>
        )}
      </Card>

      {results?.map((result) => (
        <Card
          key={result.rfq_item_id}
          title={`Line result`}
          actions={<Badge tone={statusTone(result.verdict)}>{humanise(result.verdict)}</Badge>}
        >
          <div className="grid gap-5 lg:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-medium text-ink-700">Checks applied</p>
              <ul className="space-y-1.5">
                {result.checks.map((check) => (
                  <li key={check.name} className="flex items-start gap-2 text-xs">
                    <span
                      aria-hidden
                      className={`mt-0.5 flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full text-[9px] font-bold text-white ${
                        check.passed ? "bg-good-600" : "bg-warn-600"
                      }`}
                    >
                      {check.passed ? "✓" : "!"}
                    </span>
                    <span className="text-ink-600">{check.message}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-4">
              {result.required_actions.length > 0 && (
                <div>
                  <p className="mb-1.5 text-xs font-medium text-ink-700">What to do</p>
                  <ul className="list-disc space-y-1 pl-5 text-xs text-ink-600">
                    {result.required_actions.map((action) => (
                      <li key={action}>{action}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="rounded-md border border-ink-200 bg-ink-50 p-3">
                <p className="mb-1.5 text-xs font-medium text-ink-700">Raw material</p>
                <p className="text-xs text-ink-600">{result.inventory.note}</p>
                {result.inventory.required_kg > 0 && (
                  <dl className="mt-2 grid grid-cols-3 gap-2 text-center">
                    {[
                      ["Required", weight(result.inventory.required_kg, 0)],
                      ["Usable stock", weight(result.inventory.usable_kg, 0)],
                      ["To purchase", weight(result.inventory.shortage_kg, 0)],
                    ].map(([label, value]) => (
                      <div key={label}>
                        <dt className="text-[10px] text-ink-500 uppercase">{label}</dt>
                        <dd className="tabular text-xs font-medium text-ink-900">{value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
              </div>

              {result.warnings.map((warning) => (
                <InfoBanner key={warning} tone="warn">
                  {warning}
                </InfoBanner>
              ))}
            </div>
          </div>

          {result.assumptions.length > 0 && (
            <details className="mt-4 border-t border-ink-100 pt-3">
              <summary className="cursor-pointer text-xs font-medium text-ink-600">
                Assumptions this verdict rests on ({result.assumptions.length})
              </summary>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-ink-500">
                {result.assumptions.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </details>
          )}
        </Card>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------- Costing -- */

const COSTING_FIELDS: { name: string; label: string; hint?: string; step?: string }[] = [
  { name: "process_yield_percent", label: "Process yield %", hint: "Finished ÷ input weight" },
  { name: "raw_material_rate_per_kg", label: "Material rate ₹/kg", hint: "Blank = use rate master" },
  { name: "process_rate_per_kg", label: "Process rate ₹/kg" },
  { name: "setup_cost", label: "Setup ₹" },
  { name: "testing_cost", label: "Testing ₹" },
  { name: "packaging_cost", label: "Packaging ₹" },
  { name: "freight_cost", label: "Freight ₹" },
  { name: "overhead_percent", label: "Overhead %" },
  { name: "target_gross_margin_percent", label: "Target gross margin %", hint: "On selling price, not markup" },
  { name: "discount_percent", label: "Discount %" },
  { name: "tax_percent", label: "Tax (GST) %" },
];

function CostingTab({ rfq, onQuoted }: { rfq: RFQ; onQuoted: (id: number) => void }) {
  const { can } = useAuth();
  const [inputs, setInputs] = useState<Record<string, string>>({
    process_yield_percent: "92",
    process_rate_per_kg: "8",
    setup_cost: "5000",
    testing_cost: "2500",
    packaging_cost: "3000",
    freight_cost: "12000",
    overhead_percent: "5",
    target_gross_margin_percent: "18",
    discount_percent: "0",
    tax_percent: "18",
  });
  const [result, setResult] = useState<RFQCosting | null>(null);
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [quoting, setQuoting] = useState(false);

  const calculate = async () => {
    setBusy(true);
    setError(null);
    try {
      const payload: Record<string, number> = {};
      for (const [key, value] of Object.entries(inputs)) {
        if (value !== "") payload[key] = Number(value);
      }
      setResult(await api.rfqs.costing(rfq.id, payload));
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "Costing failed.", details: [] },
      );
    } finally {
      setBusy(false);
    }
  };

  const createQuotation = async () => {
    setQuoting(true);
    setError(null);
    try {
      const quotation = await api.quotations.create({ rfq_id: rfq.id });
      onQuoted(quotation.id);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "Could not create the quotation.", details: [] },
      );
      setQuoting(false);
    }
  };

  if (!can("costing")) {
    return (
      <Card>
        <InfoBanner tone="neutral">
          Costing is restricted to the costing and admin roles.
        </InfoBanner>
      </Card>
    );
  }

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="Commercial inputs" description="Applied to every line of this enquiry">
        <div className="grid grid-cols-2 gap-3">
          {COSTING_FIELDS.map((field) => (
            <Field key={field.name} label={field.label} hint={field.hint}>
              <Input
                type="number"
                step="any"
                min="0"
                value={inputs[field.name] ?? ""}
                onChange={(event) =>
                  setInputs((current) => ({ ...current, [field.name]: event.target.value }))
                }
                className="px-2 py-1.5 text-sm"
              />
            </Field>
          ))}
        </div>
        <Button onClick={calculate} loading={busy} className="mt-4 w-full">
          Calculate
        </Button>
        <p className="mt-2 text-[11px] leading-relaxed text-ink-500">
          Every figure below is produced by tested code from these inputs. No AI is involved
          in pricing, so the same inputs always give the same price.
        </p>
      </Card>

      <div className="space-y-4 lg:col-span-2">
        {error && <ErrorBanner message={error.message} details={error.details} />}

        {!result && !error && (
          <Card>
            <p className="py-8 text-center text-sm text-ink-500">
              Enter the commercial inputs and press Calculate.
            </p>
          </Card>
        )}

        {result && (
          <>
            {result.approval_required && (
              <InfoBanner tone="warn">
                <p className="font-medium">This will need management approval.</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs">
                  {result.approval_reasons.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </InfoBanner>
            )}
            {result.approval_warnings.map((warning) => (
              <InfoBanner key={warning} tone="warn">
                {warning}
              </InfoBanner>
            ))}

            {result.lines.map((line) => (
              <Card key={line.rfq_item_id} title={line.description}>
                <div className="grid gap-4 sm:grid-cols-2">
                  <dl>
                    <DetailRow label="Finished weight" mono>
                      {weight(line.finished_weight_kg)}
                    </DetailRow>
                    <DetailRow label="Raw material needed" mono>
                      {weight(line.raw_material_required_kg)}
                    </DetailRow>
                    <DetailRow label="Total cost" mono>
                      {rupees(line.total_cost)}
                    </DetailRow>
                    <DetailRow label="Cost per kg" mono>
                      {rupees(line.cost_per_kg, 4)}
                    </DetailRow>
                  </dl>
                  <dl>
                    <DetailRow label="Selling rate" mono>
                      {rupees(line.selling_rate_per_kg, 4)}/kg
                    </DetailRow>
                    <DetailRow label="Gross profit" mono>
                      {rupees(line.gross_profit)}
                    </DetailRow>
                    <DetailRow label="Gross margin" mono>
                      <Badge tone={line.gross_margin_percent >= 12 ? "good" : "warn"}>
                        {percent(line.gross_margin_percent)}
                      </Badge>
                    </DetailRow>
                    <DetailRow label="Markup on cost" mono>
                      {percent(line.markup_on_cost_percent)}
                    </DetailRow>
                  </dl>
                </div>

                <div className="mt-3 flex items-baseline justify-between border-t border-ink-200 pt-3">
                  <span className="text-sm font-medium text-ink-700">
                    Quotation value (incl. tax)
                  </span>
                  <span className="tabular text-lg font-semibold text-ink-900">
                    {rupees(line.quotation_value)}
                  </span>
                </div>

                {line.warnings.map((warning) => (
                  <p key={warning} className="mt-2 text-xs text-warn-700">
                    {warning}
                  </p>
                ))}
                <details className="mt-3">
                  <summary className="cursor-pointer text-[11px] text-ink-500">
                    How these numbers were reached
                  </summary>
                  <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-[11px] text-ink-500">
                    {line.notes.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                </details>
              </Card>
            ))}

            <Card>
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="text-xs text-ink-500">Total for this enquiry</p>
                  <p className="tabular text-2xl font-semibold text-ink-900">
                    {rupees(result.total_value)}
                  </p>
                  <p className="mt-0.5 text-xs text-ink-500">
                    Cost {rupees(result.total_cost)} · margin{" "}
                    {percent(result.overall_margin_percent)}
                  </p>
                </div>
                <Button onClick={createQuotation} loading={quoting}>
                  Create quotation
                </Button>
              </div>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------- History -- */

function HistoryTab({ rfqId }: { rfqId: number }) {
  const [entries, setEntries] = useState<
    Awaited<ReturnType<typeof api.rfqs.audit>> | null
  >(null);
  const [stages, setStages] = useState<
    Awaited<ReturnType<typeof api.rfqs.lifecycle>> | null
  >(null);

  useEffect(() => {
    api.rfqs.audit(rfqId).then(setEntries).catch(() => setEntries([]));
    api.rfqs.lifecycle(rfqId).then(setStages).catch(() => setStages(null));
  }, [rfqId]);

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card title="Lifecycle" description="Every stage this enquiry has reached">
        {!stages ? (
          <Spinner />
        ) : (
          <ol className="relative space-y-4 border-l border-ink-200 pl-5">
            {stages.stages.map((stage) => (
              <li key={stage.stage} className="relative">
                <span
                  aria-hidden
                  className={`absolute top-1 -left-[26px] h-3 w-3 rounded-full border-2 border-white ${
                    stage.complete ? "bg-good-600" : "bg-ink-300"
                  }`}
                />
                <p
                  className={`text-xs font-medium ${
                    stage.complete ? "text-ink-900" : "text-ink-400"
                  }`}
                >
                  {stage.stage}
                </p>
                {stage.reference && (
                  <p className="tabular text-[11px] text-steel-700">{stage.reference}</p>
                )}
                {stage.detail && <p className="text-[11px] text-ink-500">{stage.detail}</p>}
                {stage.occurred_at && (
                  <p className="text-[10px] text-ink-400">{dateTime(stage.occurred_at)}</p>
                )}
              </li>
            ))}
          </ol>
        )}
      </Card>

      <Card
        title="Audit trail"
        description="Append-only. Every change to this enquiry, newest first."
        className="lg:col-span-2"
        padded={false}
      >
        {!entries ? (
          <Spinner />
        ) : entries.length === 0 ? (
          <p className="p-5 text-sm text-ink-500">Nothing recorded yet.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>When</Th>
                <Th>Who</Th>
                <Th>Action</Th>
                <Th>Change</Th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <Tr key={entry.id}>
                  <Td className="text-xs whitespace-nowrap text-ink-500">
                    {dateTime(entry.created_at)}
                  </Td>
                  <Td className="text-xs">{entry.user_email ?? "system"}</Td>
                  <Td>
                    <Badge tone="neutral">{humanise(entry.action)}</Badge>
                  </Td>
                  <Td className="text-xs text-ink-600">
                    {entry.field_name ? (
                      <span>
                        <span className="font-medium">{entry.field_name}</span>:{" "}
                        <span className="text-bad-600 line-through">
                          {entry.old_value ?? "empty"}
                        </span>{" "}
                        → <span className="text-good-700">{entry.new_value ?? "empty"}</span>
                      </span>
                    ) : (
                      entry.summary
                    )}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </div>
  );
}
