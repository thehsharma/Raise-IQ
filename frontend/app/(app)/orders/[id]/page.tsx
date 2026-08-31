"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date, rupees, weight } from "@/lib/format";
import {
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
} from "@/components/ui";
import type { JobCard, Order } from "@/lib/types";

export default function OrderDetailPage() {
  const params = useParams<{ id: string }>();
  const orderId = Number(params.id);
  const { can } = useAuth();

  const [order, setOrder] = useState<Order | null>(null);
  const [jobs, setJobs] = useState<JobCard[]>([]);
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [machine, setMachine] = useState("");
  const [yieldPercent, setYieldPercent] = useState("92");

  const load = useCallback(() => {
    api.orders.get(orderId).then(setOrder).catch(() => setOrder(null));
    api.orders.jobs(orderId).then(setJobs).catch(() => setJobs([]));
  }, [orderId]);

  useEffect(load, [load]);

  const createJobCard = async () => {
    setBusy("job");
    setError(null);
    try {
      await api.orders.createJobCard(orderId, {
        assigned_machine: machine || null,
        process_yield_percent: Number(yieldPercent),
      });
      load();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "Could not create the job card.", details: [] },
      );
    } finally {
      setBusy(null);
    }
  };

  const openJobPdf = async (jobId: number) => {
    setBusy(`pdf-${jobId}`);
    try {
      const url = await api.jobs.pdfUrl(jobId);
      window.open(url, "_blank", "noopener");
    } catch {
      setError({ message: "The job card PDF could not be generated.", details: [] });
    } finally {
      setBusy(null);
    }
  };

  if (!order) return <Spinner label="Loading order" />;

  return (
    <>
      <PageHeader
        title={order.order_number}
        description={order.customer_name ?? undefined}
        breadcrumb={[{ label: "Orders", href: "/orders" }]}
        actions={<StatusBadge status={order.status} />}
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error.message} details={error.details} />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Order">
          <dl>
            <DetailRow label="Quotation">
              <a
                href={`/quotations/${order.quotation_id}`}
                className="tabular text-steel-700 hover:underline"
              >
                {order.quotation_number ?? `#${order.quotation_id}`}
              </a>
            </DetailRow>
            <DetailRow label="Customer PO">
              <span className="tabular">{order.customer_po_number ?? "-"}</span>
            </DetailRow>
            <DetailRow label="Ordered">{date(order.order_date)}</DetailRow>
            <DetailRow label="Required by">{date(order.required_delivery_date)}</DetailRow>
            <DetailRow label="Value" mono>
              {rupees(order.order_value)}
            </DetailRow>
          </dl>
        </Card>

        <Card title="Job cards" className="lg:col-span-2">
          {jobs.length === 0 ? (
            <p className="mb-4 text-sm text-ink-500">
              No job card yet. Create one to release this order to the shop floor.
            </p>
          ) : (
            <div className="mb-4 space-y-3">
              {jobs.map((job) => (
                <div
                  key={job.id}
                  className="rounded-md border border-ink-200 p-4"
                >
                  <div className="mb-2 flex items-center justify-between">
                    <div>
                      <p className="tabular text-sm font-semibold text-ink-900">
                        {job.job_number}
                      </p>
                      <p className="text-xs text-ink-500">{job.final_dimensions}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={job.status} />
                      <Button
                        size="sm"
                        variant="secondary"
                        loading={busy === `pdf-${job.id}`}
                        onClick={() => openJobPdf(job.id)}
                      >
                        PDF
                      </Button>
                    </div>
                  </div>
                  <dl className="grid grid-cols-2 gap-x-6 sm:grid-cols-4">
                    <DetailRow label="Grade">{job.material_grade ?? "-"}</DetailRow>
                    <DetailRow label="Machine">{job.assigned_machine ?? "Unallocated"}</DetailRow>
                    <DetailRow label="Planned input" mono>
                      {weight(job.planned_input_kg, 0)}
                    </DetailRow>
                    <DetailRow label="Planned output" mono>
                      {weight(job.planned_output_kg, 0)}
                    </DetailRow>
                  </dl>
                </div>
              ))}
            </div>
          )}

          {can("production") ? (
            <div className="flex flex-wrap items-end gap-3 border-t border-ink-200 pt-4">
              <Field label="Machine" className="w-48">
                <Input
                  value={machine}
                  onChange={(event) => setMachine(event.target.value)}
                  placeholder="Draw Bench 1"
                />
              </Field>
              <Field
                label="Expected yield %"
                className="w-36"
                hint="Sets the planned input weight"
              >
                <Input
                  type="number"
                  min="1"
                  max="100"
                  value={yieldPercent}
                  onChange={(event) => setYieldPercent(event.target.value)}
                />
              </Field>
              <Button onClick={createJobCard} loading={busy === "job"}>
                Create job card
              </Button>
            </div>
          ) : (
            <InfoBanner tone="neutral">
              Job cards are created by the production role.
            </InfoBanner>
          )}
        </Card>
      </div>
    </>
  );
}
