"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api, ApiError } from "@/lib/api";
import { date, rupees } from "@/lib/format";
import {
  Card,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Spinner,
  StatTile,
  StatusBadge,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import type { Order } from "@/lib/types";

export default function ProductionPage() {
  const router = useRouter();
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.orders
      .list()
      .then(setOrders)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load production."),
      );
  }, []);

  const active = orders?.filter((order) =>
    ["confirmed", "in_production", "ready_to_dispatch"].includes(order.status),
  );

  return (
    <>
      <PageHeader
        title="Production"
        description="Confirmed orders and the job cards released against them."
      />
      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      {orders && (
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile
            label="Awaiting release"
            value={orders.filter((o) => o.status === "confirmed").length}
            sublabel="Confirmed, no job card yet"
            tone="warn"
          />
          <StatTile
            label="In production"
            value={orders.filter((o) => o.status === "in_production").length}
            tone="info"
          />
          <StatTile
            label="Ready to dispatch"
            value={orders.filter((o) => o.status === "ready_to_dispatch").length}
            tone="good"
          />
          <StatTile
            label="Completed"
            value={orders.filter((o) => o.status === "completed").length}
          />
        </div>
      )}

      <Card title="Active orders" padded={false}>
        {orders === null ? (
          <Spinner label="Loading production" />
        ) : !active || active.length === 0 ? (
          <EmptyState
            title="Nothing in production"
            description="Orders appear here once a quotation has been accepted."
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Order</Th>
                <Th>Customer</Th>
                <Th>Required by</Th>
                <Th align="right">Value</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {active.map((order) => (
                <Tr key={order.id} onClick={() => router.push(`/orders/${order.id}`)}>
                  <Td className="tabular font-medium text-steel-700">{order.order_number}</Td>
                  <Td>{order.customer_name ?? "-"}</Td>
                  <Td className="text-xs text-ink-500">{date(order.required_delivery_date)}</Td>
                  <Td align="right" className="tabular">
                    {rupees(order.order_value)}
                  </Td>
                  <Td>
                    <StatusBadge status={order.status} />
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
