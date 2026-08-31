"use client";

import { useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { compactRupees, percent } from "@/lib/format";
import { BarList, Meter } from "@/components/ui/Chart";
import {
  Card,
  DemoDataNotice,
  ErrorBanner,
  LinkButton,
  PageHeader,
  Spinner,
  StatTile,
} from "@/components/ui";
import type { Dashboard } from "@/lib/types";

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .dashboard()
      .then(setData)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the dashboard."),
      );
  }, []);

  if (error) return <ErrorBanner message={error} />;
  if (!data) return <Spinner label="Loading dashboard" />;

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Where every enquiry currently stands."
        actions={
          <LinkButton href="/rfqs/new" variant="primary">
            New enquiry
          </LinkButton>
        }
      />

      {data.contains_demo_data && <DemoDataNotice>{data.data_note}</DemoDataNotice>}

      {/* Row 1: the work waiting for a person. Put first because it is the
          only part of this screen anyone can act on. */}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="Awaiting review"
          value={data.rfqs_awaiting_review}
          sublabel="AI has read; a person must confirm"
          tone={data.rfqs_awaiting_review > 0 ? "warn" : "neutral"}
          href="/rfqs?status=needs_review"
        />
        <StatTile
          label="Ready for costing"
          value={data.rfqs_ready_for_costing}
          sublabel="Reviewed, waiting to be priced"
          tone={data.rfqs_ready_for_costing > 0 ? "info" : "neutral"}
          href="/rfqs?status=ready_for_costing"
        />
        <StatTile
          label="Awaiting approval"
          value={data.quotations_pending_approval}
          sublabel="Management sign-off needed"
          tone={data.quotations_pending_approval > 0 ? "warn" : "neutral"}
          href="/quotations?status=pending_approval"
        />
        <StatTile
          label="Stock shortages"
          value={data.inventory_shortage_count}
          sublabel="Fully reserved or empty"
          tone={data.inventory_shortage_count > 0 ? "bad" : "good"}
          href="/inventory"
        />
      </div>

      {/* Row 2: volume and value. */}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Enquiries" value={data.total_rfqs} sublabel="All time" href="/rfqs" />
        <StatTile
          label="Quotations"
          value={data.quotations_total}
          sublabel={`${compactRupees(data.total_quoted_value)} quoted`}
          href="/quotations"
        />
        <StatTile
          label="Orders won"
          value={data.orders_total}
          sublabel={`${compactRupees(data.total_order_value)} booked`}
          tone="good"
          href="/orders"
        />
        <StatTile
          label="Average margin"
          value={percent(data.average_margin_percent)}
          sublabel="Across all quotations"
          tone={data.average_margin_percent >= 12 ? "good" : "warn"}
        />
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-3">
        <Card
          title="Enquiries by status"
          description="Where the pipeline is sitting right now"
          className="lg:col-span-2"
        >
          <BarList
            data={data.rfq_status_breakdown.map((row) => ({
              label: row.status.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()),
              value: row.count,
            }))}
            emptyMessage="No enquiries yet. Create one to get started."
          />
        </Card>

        <Card title="Conversion" description="Quotations that became orders">
          <Meter
            value={data.conversion_rate_percent}
            label="Quotation to order"
            caption={
              <>
                {data.orders_total} of {data.quotations_total} quotations converted. Measured
                against quotations issued, not enquiries received - an enquiry that was never
                quoted was never a real opportunity.
              </>
            }
          />
          <dl className="mt-5 space-y-2 border-t border-ink-100 pt-4">
            <div className="flex items-baseline justify-between">
              <dt className="text-xs text-ink-500">Average quotation</dt>
              <dd className="tabular text-sm font-medium text-ink-900">
                {compactRupees(data.average_quotation_value)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between">
              <dt className="text-xs text-ink-500">In production</dt>
              <dd className="tabular text-sm font-medium text-ink-900">
                {data.orders_in_production}
              </dd>
            </div>
            <div className="flex items-baseline justify-between">
              <dt className="text-xs text-ink-500">Quotations sent</dt>
              <dd className="tabular text-sm font-medium text-ink-900">
                {data.quotations_sent}
              </dd>
            </div>
          </dl>
        </Card>

        <Card title="Most enquired grades" description="By number of enquiry lines">
          <BarList
            data={data.top_grades.map((row) => ({ label: row.name, value: row.count }))}
            emptyMessage="No grades recorded yet."
          />
        </Card>

        <Card
          title="Top customers"
          description="By total order value"
          className="lg:col-span-2"
        >
          <BarList
            data={data.top_customers.map((row) => ({
              label: row.name,
              value: row.value,
              detail: `${row.count} order${row.count === 1 ? "" : "s"}`,
            }))}
            valueFormatter={(value) => compactRupees(value)}
            emptyMessage="No orders yet."
          />
        </Card>
      </div>
    </>
  );
}
