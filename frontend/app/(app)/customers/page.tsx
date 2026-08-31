"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { compactRupees, date } from "@/lib/format";
import {
  Badge,
  Button,
  Card,
  DetailRow,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Spinner,
  Table,
  Td,
  Textarea,
  Th,
  Tr,
} from "@/components/ui";
import type { Customer, CustomerHistory } from "@/lib/types";

export default function CustomersPage() {
  const { can } = useAuth();
  const [rows, setRows] = useState<Customer[] | null>(null);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<CustomerHistory | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api.customers
      .list({ search: search || undefined })
      .then(setRows)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load customers."),
      );
  }, [search]);

  useEffect(() => {
    const timer = setTimeout(load, 200);
    return () => clearTimeout(timer);
  }, [load]);

  const open = (id: number) => {
    setSelected(null);
    api.customers.history(id).then(setSelected).catch(() => setSelected(null));
  };

  return (
    <>
      <PageHeader
        title="Customers"
        description="Who sends the enquiries, and what they have bought."
        actions={
          can("sales") && (
            <Button onClick={() => setCreating((value) => !value)}>
              {creating ? "Cancel" : "Add customer"}
            </Button>
          )
        }
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      {creating && (
        <div className="mb-4">
          <NewCustomerForm
            onCreated={() => {
              setCreating(false);
              load();
            }}
          />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card padded={false} className="lg:col-span-2">
          <div className="border-b border-ink-200 px-4 py-3">
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search company, contact or email…"
              className="w-full rounded-md border border-ink-300 px-3 py-1.5 text-sm placeholder:text-ink-400 focus:border-steel-500 focus:outline-none focus:ring-2 focus:ring-steel-500/20"
            />
          </div>

          {rows === null ? (
            <Spinner label="Loading customers" />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No customers found"
              description="Add the companies that send you enquiries."
            />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Company</Th>
                  <Th>Contact</Th>
                  <Th>Payment terms</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((customer) => (
                  <Tr key={customer.id} onClick={() => open(customer.id)}>
                    <Td className="font-medium text-ink-900">{customer.company_name}</Td>
                    <Td className="text-ink-600">
                      {customer.contact_person ?? "-"}
                      {customer.email && (
                        <span className="block text-xs text-ink-400">{customer.email}</span>
                      )}
                    </Td>
                    <Td className="text-xs text-ink-600">{customer.payment_terms ?? "-"}</Td>
                    <Td>
                      <Badge tone={customer.is_active ? "good" : "neutral"}>
                        {customer.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        <Card title={selected ? selected.customer.company_name : "Customer detail"}>
          {!selected ? (
            <p className="py-8 text-center text-sm text-ink-500">
              Select a customer to see their history.
            </p>
          ) : (
            <>
              <dl>
                <DetailRow label="Contact">
                  {selected.customer.contact_person ?? "-"}
                </DetailRow>
                <DetailRow label="Phone">{selected.customer.phone ?? "-"}</DetailRow>
                <DetailRow label="Email">{selected.customer.email ?? "-"}</DetailRow>
                <DetailRow label="GSTIN">
                  <span className="tabular text-xs">
                    {selected.customer.gst_number ?? "-"}
                  </span>
                </DetailRow>
                <DetailRow label="Payment terms">
                  {selected.customer.payment_terms ?? "-"}
                </DetailRow>
              </dl>

              <div className="mt-4 grid grid-cols-3 gap-2 border-t border-ink-100 pt-4 text-center">
                {[
                  ["Enquiries", selected.total_rfqs],
                  ["Quotations", selected.total_quotations],
                  ["Orders", selected.total_orders],
                ].map(([label, value]) => (
                  <div key={label as string}>
                    <p className="text-[10px] text-ink-500 uppercase">{label}</p>
                    <p className="tabular text-lg font-semibold text-ink-900">{value}</p>
                  </div>
                ))}
              </div>

              <div className="mt-3 rounded-md bg-ink-50 px-3 py-2 text-center">
                <p className="text-[10px] text-ink-500 uppercase">Total order value</p>
                <p className="tabular text-base font-semibold text-good-700">
                  {compactRupees(selected.total_order_value)}
                </p>
              </div>

              {selected.recent_rfqs.length > 0 && (
                <div className="mt-4 border-t border-ink-100 pt-3">
                  <p className="mb-2 text-xs font-medium text-ink-700">Recent enquiries</p>
                  <ul className="space-y-1.5">
                    {selected.recent_rfqs.map((rfq) => (
                      <li key={rfq.id} className="flex items-center justify-between text-xs">
                        <a
                          href={`/rfqs/${rfq.id}`}
                          className="tabular text-steel-700 hover:underline"
                        >
                          {rfq.rfq_number}
                        </a>
                        <span className="text-ink-400">{date(rfq.created_at)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </Card>
      </div>
    </>
  );
}

function NewCustomerForm({ onCreated }: { onCreated: () => void }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [saving, setSaving] = useState(false);

  const set = (name: string) => (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setValues((current) => ({ ...current, [name]: event.target.value }));

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = Object.fromEntries(
        Object.entries(values).filter(([, value]) => value !== ""),
      );
      await api.customers.create(payload);
      onCreated();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "Could not create the customer.", details: [] },
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card title="New customer">
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="Company name" required>
            <Input required value={values.company_name ?? ""} onChange={set("company_name")} />
          </Field>
          <Field label="Contact person">
            <Input value={values.contact_person ?? ""} onChange={set("contact_person")} />
          </Field>
          <Field label="Phone">
            <Input value={values.phone ?? ""} onChange={set("phone")} />
          </Field>
          <Field label="Email">
            <Input type="email" value={values.email ?? ""} onChange={set("email")} />
          </Field>
          <Field label="GSTIN">
            <Input value={values.gst_number ?? ""} onChange={set("gst_number")} />
          </Field>
          <Field label="Payment terms">
            <Input
              value={values.payment_terms ?? ""}
              onChange={set("payment_terms")}
              placeholder="30 days from invoice"
            />
          </Field>
        </div>
        <Field label="Billing address">
          <Textarea rows={2} value={values.billing_address ?? ""} onChange={set("billing_address")} />
        </Field>
        {error && <ErrorBanner message={error.message} details={error.details} />}
        <Button type="submit" loading={saving}>
          Save customer
        </Button>
      </form>
    </Card>
  );
}
