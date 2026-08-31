"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  Badge,
  Button,
  Card,
  ErrorBanner,
  Field,
  InfoBanner,
  Input,
  PageHeader,
  Select,
  Spinner,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import type { Capability, Health, User } from "@/lib/types";

const ROLES = ["admin", "sales", "costing", "management", "production", "viewer"];

export default function AdminPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<User[] | null>(null);
  const [capabilities, setCapabilities] = useState<Capability[] | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    api.users.list().then(setUsers).catch(() => setUsers([]));
    api.capabilities.list().then(setCapabilities).catch(() => setCapabilities([]));
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(load, [load]);

  if (user?.role !== "admin") {
    return (
      <Card>
        <InfoBanner tone="neutral">This area is for administrators only.</InfoBanner>
      </Card>
    );
  }

  return (
    <>
      <PageHeader
        title="Administration"
        description="Users, plant capability and system configuration."
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      {health && (
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[
            ["Version", health.version],
            ["Environment", health.environment],
            ["AI mode", health.ai_mode],
            ["Status", health.status],
          ].map(([label, value]) => (
            <div key={label} className="rounded-lg border border-ink-200 bg-white px-4 py-3">
              <p className="text-[10px] tracking-wide text-ink-500 uppercase">{label}</p>
              <p className="mt-0.5 text-sm font-medium text-ink-900 capitalize">{value}</p>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-4">
        <Card
          title="Plant capability"
          description="The rules the feasibility engine applies. Correcting a limit here is a data change, not a code change."
          padded={false}
        >
          {capabilities === null ? (
            <Spinner />
          ) : (
            <>
              {capabilities.some((row) => row.is_demo_data) && (
                <div className="border-b border-warn-200 bg-warn-50 px-5 py-2.5 text-xs text-warn-700">
                  Rows marked DEMO still hold placeholder limits. Replace them with Raise
                  Industries&apos; verified figures before quoting anything real — see
                  docs/FACTORY_DATA_REQUIRED.md.
                </div>
              )}
              <Table>
                <thead>
                  <tr>
                    <Th>Shape</Th>
                    <Th align="right">Min size</Th>
                    <Th align="right">Max size</Th>
                    <Th align="right">Max length</Th>
                    <Th>Tolerances</Th>
                    <Th align="right">Lead time</Th>
                    <Th>Data</Th>
                  </tr>
                </thead>
                <tbody>
                  {capabilities.map((row) => (
                    <Tr key={row.id}>
                      <Td className="font-medium capitalize">{row.shape}</Td>
                      <Td align="right" className="tabular">
                        {row.min_size_mm} mm
                      </Td>
                      <Td align="right" className="tabular">
                        {row.max_size_mm} mm
                      </Td>
                      <Td align="right" className="tabular">
                        {row.max_length_mm ?? "-"} mm
                      </Td>
                      <Td className="tabular text-xs">{row.tolerance_grades ?? "-"}</Td>
                      <Td align="right" className="tabular">
                        {row.standard_lead_time_days ?? "-"} d
                      </Td>
                      <Td>
                        <Badge tone={row.is_demo_data ? "warn" : "good"}>
                          {row.is_demo_data ? "DEMO" : "Verified"}
                        </Badge>
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </>
          )}
        </Card>

        <Card
          title="Users"
          padded={false}
          actions={
            <Button size="sm" onClick={() => setCreating((value) => !value)}>
              {creating ? "Cancel" : "Add user"}
            </Button>
          }
        >
          {creating && (
            <div className="border-b border-ink-200 p-5">
              <NewUserForm
                onCreated={() => {
                  setCreating(false);
                  load();
                }}
              />
            </div>
          )}
          {users === null ? (
            <Spinner />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Email</Th>
                  <Th>Role</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {users.map((row) => (
                  <Tr key={row.id}>
                    <Td className="font-medium">{row.full_name}</Td>
                    <Td className="text-ink-600">{row.email}</Td>
                    <Td>
                      <Select
                        value={row.role}
                        disabled={row.id === user.id}
                        onChange={async (event) => {
                          try {
                            await api.users.update(row.id, { role: event.target.value });
                            load();
                          } catch (caught) {
                            setError(
                              caught instanceof ApiError
                                ? caught.message
                                : "Could not change the role.",
                            );
                          }
                        }}
                        className="w-36 px-2 py-1 text-xs"
                      >
                        {ROLES.map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </Select>
                    </Td>
                    <Td>
                      <Badge tone={row.is_active ? "good" : "neutral"}>
                        {row.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      </div>
    </>
  );
}

function NewUserForm({ onCreated }: { onCreated: () => void }) {
  const [values, setValues] = useState({
    email: "",
    full_name: "",
    password: "",
    role: "viewer",
  });
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [saving, setSaving] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.users.create(values);
      onCreated();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "Could not create the user.", details: [] },
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-4">
        <Field label="Full name" required>
          <Input
            required
            value={values.full_name}
            onChange={(event) => setValues({ ...values, full_name: event.target.value })}
          />
        </Field>
        <Field label="Email" required>
          <Input
            type="email"
            required
            value={values.email}
            onChange={(event) => setValues({ ...values, email: event.target.value })}
          />
        </Field>
        <Field label="Password" required hint="At least 8 characters.">
          <Input
            type="password"
            required
            minLength={8}
            value={values.password}
            onChange={(event) => setValues({ ...values, password: event.target.value })}
          />
        </Field>
        <Field label="Role">
          <Select
            value={values.role}
            onChange={(event) => setValues({ ...values, role: event.target.value })}
          >
            {ROLES.map((role) => (
              <option key={role} value={role}>
                {role}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      {error && <ErrorBanner message={error.message} details={error.details} />}
      <Button type="submit" loading={saving}>
        Create user
      </Button>
    </form>
  );
}
