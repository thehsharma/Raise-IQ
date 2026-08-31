"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { api, ApiError } from "@/lib/api";
import { date, percent, rupees } from "@/lib/format";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import type { Quotation } from "@/lib/types";

const STATUSES = [
  "draft",
  "pending_approval",
  "approved",
  "sent",
  "accepted",
  "rejected",
  "expired",
];

function QuotationList() {
  const router = useRouter();
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [rows, setRows] = useState<Quotation[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Deliberately NOT clearing rows here. Setting state synchronously in an
    // effect causes a cascading render, and clearing would also flash an empty
    // table on every keystroke. Showing the previous results until the new ones
    // arrive is both cheaper and calmer to use.
    api.quotations
      .list({ status: status || undefined })
      .then(setRows)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load quotations."),
      );
  }, [status]);

  return (
    <>
      <PageHeader
        title="Quotations"
        description="Priced offers. Nothing reaches a customer without management approval."
      />
      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      <Card padded={false}>
        <div className="border-b border-ink-200 px-4 py-3">
          <Select
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            className="w-56"
          >
            <option value="">All statuses</option>
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {value.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        </div>

        {rows === null ? (
          <Spinner label="Loading quotations" />
        ) : rows.length === 0 ? (
          <EmptyState
            title="No quotations yet"
            description="Cost an enquiry, then create a quotation from it."
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Number</Th>
                <Th>Customer</Th>
                <Th>Date</Th>
                <Th align="right">Value</Th>
                <Th align="right">Margin</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((quotation) => (
                <Tr key={quotation.id} onClick={() => router.push(`/quotations/${quotation.id}`)}>
                  <Td className="tabular font-medium text-steel-700">
                    {quotation.quotation_number}
                  </Td>
                  <Td>{quotation.customer_name ?? "-"}</Td>
                  <Td className="text-xs text-ink-500">{date(quotation.quotation_date)}</Td>
                  <Td align="right" className="tabular font-medium">
                    {rupees(quotation.total_value)}
                  </Td>
                  <Td align="right">
                    <Badge tone={quotation.gross_margin_percent >= 12 ? "good" : "warn"}>
                      {percent(quotation.gross_margin_percent)}
                    </Badge>
                  </Td>
                  <Td>
                    <StatusBadge status={quotation.status} />
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}

export default function QuotationsPage() {
  return (
    <Suspense fallback={<Spinner label="Loading quotations" />}>
      <QuotationList />
    </Suspense>
  );
}
