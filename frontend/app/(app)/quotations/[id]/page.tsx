"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date, dateTime, percent, rupees, weight } from "@/lib/format";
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
  Textarea,
  Th,
  Tr,
} from "@/components/ui";
import type { Quotation } from "@/lib/types";

export default function QuotationDetailPage() {
  const params = useParams<{ id: string }>();
  const quotationId = Number(params.id);
  const router = useRouter();
  const { can } = useAuth();

  const [quotation, setQuotation] = useState<Quotation | null>(null);
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notes, setNotes] = useState("");
  const [poNumber, setPoNumber] = useState("");

  const load = useCallback(() => {
    api.quotations
      .get(quotationId)
      .then(setQuotation)
      .catch((caught) =>
        setError({
          message: caught instanceof ApiError ? caught.message : "Could not load the quotation.",
          details: [],
        }),
      );
  }, [quotationId]);

  useEffect(load, [load]);

  const act = async (name: string, action: () => Promise<unknown>) => {
    setBusy(name);
    setError(null);
    try {
      await action();
      load();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "That action failed.", details: [] },
      );
    } finally {
      setBusy(null);
    }
  };

  const openPdf = async () => {
    setBusy("pdf");
    try {
      const url = await api.quotations.pdfUrl(quotationId);
      window.open(url, "_blank", "noopener");
    } catch {
      setError({ message: "The PDF could not be generated.", details: [] });
    } finally {
      setBusy(null);
    }
  };

  if (error && !quotation) return <ErrorBanner message={error.message} />;
  if (!quotation) return <Spinner label="Loading quotation" />;

  const canApprove = can("management") && quotation.status === "pending_approval";
  const canConvert =
    can("sales", "costing") &&
    ["approved", "sent", "accepted"].includes(quotation.status);

  return (
    <>
      <PageHeader
        title={quotation.quotation_number}
        description={quotation.customer_name ?? undefined}
        breadcrumb={[{ label: "Quotations", href: "/quotations" }]}
        actions={
          <>
            <StatusBadge status={quotation.status} />
            <Button variant="secondary" onClick={openPdf} loading={busy === "pdf"}>
              View PDF
            </Button>
          </>
        }
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error.message} details={error.details} />
        </div>
      )}

      {quotation.approval_required && (
        <div className="mb-4">
          <InfoBanner tone="warn">
            <p className="font-medium">Waiting for management approval.</p>
            {quotation.approval_reasons.length > 0 && (
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs">
                {quotation.approval_reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            )}
          </InfoBanner>
        </div>
      )}

      {quotation.approval_warnings.map((warning) => (
        <div key={warning} className="mb-4">
          <InfoBanner tone="warn">{warning}</InfoBanner>
        </div>
      ))}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Items" className="lg:col-span-2" padded={false}>
          <Table>
            <thead>
              <tr>
                <Th align="right">#</Th>
                <Th>Description</Th>
                <Th>Size</Th>
                <Th>Tol.</Th>
                <Th align="right">Qty</Th>
                <Th align="right">Rate/kg</Th>
                <Th align="right">Amount</Th>
              </tr>
            </thead>
            <tbody>
              {quotation.items.map((item) => (
                <Tr key={item.id}>
                  <Td align="right" className="tabular text-ink-400">
                    {item.line_number}
                  </Td>
                  <Td className="font-medium">{item.description}</Td>
                  <Td className="tabular text-xs">{item.size_description ?? "-"}</Td>
                  <Td className="text-xs">{item.tolerance ?? "-"}</Td>
                  <Td align="right" className="tabular">
                    {weight(item.quantity_kg)}
                  </Td>
                  <Td align="right" className="tabular">
                    {rupees(item.rate_per_kg, 4)}
                  </Td>
                  <Td align="right" className="tabular font-medium">
                    {rupees(item.amount)}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>

          <div className="flex justify-end border-t border-ink-200 px-5 py-4">
            <dl className="w-64 space-y-1.5">
              <div className="flex justify-between text-sm">
                <dt className="text-ink-500">Subtotal</dt>
                <dd className="tabular">{rupees(quotation.subtotal)}</dd>
              </div>
              <div className="flex justify-between text-sm">
                <dt className="text-ink-500">Tax</dt>
                <dd className="tabular">{rupees(quotation.tax_amount)}</dd>
              </div>
              <div className="flex justify-between border-t border-ink-200 pt-1.5 text-base font-semibold">
                <dt>Total</dt>
                <dd className="tabular">{rupees(quotation.total_value)}</dd>
              </div>
            </dl>
          </div>
        </Card>

        <div className="space-y-4">
          <Card title="Commercial">
            <dl>
              <DetailRow label="Date">{date(quotation.quotation_date)}</DetailRow>
              <DetailRow label="Valid until">{date(quotation.valid_until)}</DetailRow>
              <DetailRow label="Total cost" mono>
                {rupees(quotation.total_cost)}
              </DetailRow>
              <DetailRow label="Gross margin">
                <Badge tone={quotation.gross_margin_percent >= 12 ? "good" : "warn"}>
                  {percent(quotation.gross_margin_percent)}
                </Badge>
              </DetailRow>
              <DetailRow label="Delivery">{quotation.delivery_terms ?? "-"}</DetailRow>
              <DetailRow label="Payment">{quotation.payment_terms ?? "-"}</DetailRow>
              <DetailRow label="Freight">{quotation.freight_terms ?? "-"}</DetailRow>
            </dl>
          </Card>

          {quotation.approved_at && (
            <Card title="Approval">
              <dl>
                <DetailRow label="Approved by">{quotation.approved_by_name ?? "-"}</DetailRow>
                <DetailRow label="When">{dateTime(quotation.approved_at)}</DetailRow>
                {quotation.sent_at && (
                  <DetailRow label="Sent">{dateTime(quotation.sent_at)}</DetailRow>
                )}
              </dl>
            </Card>
          )}

          {canApprove && (
            <Card title="Management decision">
              <Field label="Notes" hint="Recorded against the approval.">
                <Textarea
                  rows={2}
                  value={notes}
                  onChange={(event) => setNotes(event.target.value)}
                  placeholder="Reason for the decision"
                />
              </Field>
              <div className="mt-3 flex gap-2">
                <Button
                  loading={busy === "approve"}
                  onClick={() =>
                    act("approve", () => api.quotations.approve(quotationId, { notes }))
                  }
                >
                  Approve
                </Button>
                <Button
                  variant="danger"
                  loading={busy === "reject"}
                  onClick={() =>
                    act("reject", () => api.quotations.reject(quotationId, { notes }))
                  }
                >
                  Reject
                </Button>
              </div>
            </Card>
          )}

          {quotation.status === "approved" && can("sales", "costing") && (
            <Card title="Send to customer">
              <p className="mb-3 text-xs text-ink-500">
                RaiseIQ never emails a customer by itself. Send the PDF yourself, then record
                it here so the history is accurate.
              </p>
              <Button
                variant="secondary"
                loading={busy === "sent"}
                onClick={() => act("sent", () => api.quotations.markSent(quotationId))}
              >
                Mark as sent
              </Button>
            </Card>
          )}

          {canConvert && (
            <Card title="Customer accepted">
              <Field label="Customer PO number" hint="What they will quote back to you.">
                <Input
                  value={poNumber}
                  onChange={(event) => setPoNumber(event.target.value)}
                  placeholder="PO-2026-001"
                />
              </Field>
              <Button
                className="mt-3 w-full"
                loading={busy === "order"}
                onClick={() =>
                  act("order", async () => {
                    const order = await api.quotations.convertToOrder(quotationId, {
                      customer_po_number: poNumber || null,
                    });
                    router.push(`/orders/${order.id}`);
                  })
                }
              >
                Convert to order
              </Button>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
