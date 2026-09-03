"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { api, ApiError } from "@/lib/api";
import { dateTime, humanise } from "@/lib/format";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LinkButton,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import type { RFQStatus, RFQSummary } from "@/lib/types";

const STATUSES: RFQStatus[] = [
  "draft",
  "processing",
  "needs_review",
  "ready_for_costing",
  "quoted",
  "won",
  "lost",
  "cancelled",
];

function RFQList() {
  const router = useRouter();
  const params = useSearchParams();
  const initialStatus = params.get("status") ?? "";

  const [status, setStatus] = useState(initialStatus);
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<RFQSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Deliberately NOT clearing rows here. Setting state synchronously in an
    // effect causes a cascading render, and clearing would also flash an empty
    // table on every keystroke. Showing the previous results until the new ones
    // arrive is both cheaper and calmer to use.
    const timer = setTimeout(() => {
      api.rfqs
        .list({ status: status || undefined, search: search || undefined })
        .then(setRows)
        .catch((caught) =>
          setError(caught instanceof ApiError ? caught.message : "Could not load enquiries."),
        );
    }, 200);
    return () => clearTimeout(timer);
  }, [status, search]);

  return (
    <>
      <PageHeader
        title="Enquiries"
        description="Every customer enquiry, whatever format it arrived in."
        actions={
          <LinkButton href="/rfqs/new" variant="primary">
            New enquiry
          </LinkButton>
        }
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      <Card padded={false}>
        <div className="flex flex-wrap items-center gap-2 border-b border-ink-200 px-4 py-3">
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by number or enquiry text…"
            className="min-w-56 flex-1 rounded-md border border-ink-300 px-3 py-1.5 text-sm placeholder:text-ink-400 focus:border-steel-500 focus:outline-none focus:ring-2 focus:ring-steel-500/20"
          />
          <Select
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            className="w-52"
          >
            <option value="">All statuses</option>
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {humanise(value)}
              </option>
            ))}
          </Select>
        </div>

        {rows === null ? (
          <Spinner label="Loading enquiries" />
        ) : rows.length === 0 ? (
          <EmptyState
            title="No enquiries found"
            description={
              status || search
                ? "Nothing matches these filters. Try clearing them."
                : "When a customer sends an enquiry, create it here and RaiseIQ will read it."
            }
            action={<LinkButton href="/rfqs/new">Create the first enquiry</LinkButton>}
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Number</Th>
                <Th>Customer</Th>
                <Th>Source</Th>
                <Th align="right">Lines</Th>
                <Th>Status</Th>
                <Th>Received</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <Tr key={row.id} onClick={() => router.push(`/rfqs/${row.id}`)}>
                  <Td className="tabular font-medium text-steel-700">{row.rfq_number}</Td>
                  <Td>{row.customer_name ?? <span className="text-ink-400">Not linked</span>}</Td>
                  <Td className="text-ink-600">{humanise(row.source_type)}</Td>
                  <Td align="right" className="tabular">
                    {row.item_count}
                  </Td>
                  <Td>
                    <StatusBadge status={row.status} />
                  </Td>
                  <Td className="text-xs text-ink-500">{dateTime(row.created_at)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}

export default function RFQsPage() {
  // useSearchParams needs a Suspense boundary in the app router.
  return (
    <Suspense fallback={<Spinner label="Loading enquiries" />}>
      <RFQList />
    </Suspense>
  );
}
