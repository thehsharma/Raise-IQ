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
  StatusBadge,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import type { Order } from "@/lib/types";

export default function OrdersPage() {
  const router = useRouter();
  const [rows, setRows] = useState<Order[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.orders
      .list()
      .then(setRows)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load orders."),
      );
  }, []);

  return (
    <>
      <PageHeader title="Orders" description="Confirmed work, converted from accepted quotations." />
      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      <Card padded={false}>
        {rows === null ? (
          <Spinner label="Loading orders" />
        ) : rows.length === 0 ? (
          <EmptyState
            title="No orders yet"
            description="When a customer accepts a quotation, convert it into an order."
          />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Order</Th>
                <Th>Customer</Th>
                <Th>Customer PO</Th>
                <Th>Ordered</Th>
                <Th>Required by</Th>
                <Th align="right">Value</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((order) => (
                <Tr key={order.id} onClick={() => router.push(`/orders/${order.id}`)}>
                  <Td className="tabular font-medium text-steel-700">{order.order_number}</Td>
                  <Td>{order.customer_name ?? "-"}</Td>
                  <Td className="tabular text-xs">{order.customer_po_number ?? "-"}</Td>
                  <Td className="text-xs text-ink-500">{date(order.order_date)}</Td>
                  <Td className="text-xs text-ink-500">{date(order.required_delivery_date)}</Td>
                  <Td align="right" className="tabular font-medium">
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
