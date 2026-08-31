"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { weight } from "@/lib/format";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  PageHeader,
  Select,
  Spinner,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import type { Availability, InventoryItem } from "@/lib/types";

export default function InventoryPage() {
  const { can } = useAuth();
  const [rows, setRows] = useState<InventoryItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const load = useCallback(() => {
    api.inventory
      .list()
      .then(setRows)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load stock."),
      );
  }, []);

  useEffect(load, [load]);

  const adjust = async (item: InventoryItem, action: "reserve" | "release") => {
    const input = window.prompt(
      `${action === "reserve" ? "Reserve" : "Release"} how many kg of ${item.material_code} ${item.shape} ${item.size_mm} mm?`,
      "1000",
    );
    if (!input) return;
    setBusy(item.id);
    setError(null);
    try {
      if (action === "reserve") await api.inventory.reserve(item.id, Number(input));
      else await api.inventory.release(item.id, Number(input));
      load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That adjustment failed.");
    } finally {
      setBusy(null);
    }
  };

  const demo = rows?.some((row) => row.is_demo_data);

  return (
    <>
      <PageHeader
        title="Inventory"
        description="Raw material available, and what is already promised elsewhere."
      />

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      <div className="mb-4">
        <AvailabilityChecker />
      </div>

      <Card
        title="Stock"
        description={
          demo
            ? "Rows marked DEMO are placeholder quantities, not real stock."
            : undefined
        }
        padded={false}
      >
        {rows === null ? (
          <Spinner label="Loading stock" />
        ) : rows.length === 0 ? (
          <EmptyState title="No stock recorded" description="Add raw material holdings here." />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Grade</Th>
                <Th>Shape</Th>
                <Th align="right">Size</Th>
                <Th align="right">Available</Th>
                <Th align="right">Reserved</Th>
                <Th align="right">Usable</Th>
                <Th>Location</Th>
                {can("production", "costing") && <Th>Actions</Th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((item) => (
                <Tr key={item.id}>
                  <Td className="font-medium">
                    {item.material_code}
                    {item.is_demo_data && (
                      <Badge tone="warn" className="ml-2">
                        DEMO
                      </Badge>
                    )}
                  </Td>
                  <Td className="capitalize text-ink-600">{item.shape}</Td>
                  <Td align="right" className="tabular">
                    {item.size_mm} mm
                  </Td>
                  <Td align="right" className="tabular">
                    {weight(item.available_weight_kg, 0)}
                  </Td>
                  <Td align="right" className="tabular text-warn-700">
                    {weight(item.reserved_weight_kg, 0)}
                  </Td>
                  <Td align="right" className="tabular font-medium">
                    <span className={item.usable_weight_kg <= 0 ? "text-bad-600" : ""}>
                      {weight(item.usable_weight_kg, 0)}
                    </span>
                  </Td>
                  <Td className="text-xs text-ink-500">{item.location ?? "-"}</Td>
                  {can("production", "costing") && (
                    <Td>
                      <div className="flex gap-1.5">
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={busy === item.id}
                          onClick={() => adjust(item, "reserve")}
                        >
                          Reserve
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => adjust(item, "release")}
                        >
                          Release
                        </Button>
                      </div>
                    </Td>
                  )}
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
    </>
  );
}

/** Ask the same question the costing engine asks: can we cover this job? */
function AvailabilityChecker() {
  const [grade, setGrade] = useState("EN8");
  const [shape, setShape] = useState("round");
  const [size, setSize] = useState("30");
  const [required, setRequired] = useState("5000");
  const [result, setResult] = useState<Availability | null>(null);
  const [busy, setBusy] = useState(false);

  const check = async () => {
    setBusy(true);
    try {
      setResult(
        await api.inventory.availability({
          material_code: grade,
          shape,
          size_mm: size ? Number(size) : undefined,
          required_kg: Number(required),
        }),
      );
    } catch {
      setResult(null);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Can we cover a job?" description="Checks usable stock, excluding reservations.">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Grade" className="w-32">
          <Input value={grade} onChange={(event) => setGrade(event.target.value)} />
        </Field>
        <Field label="Shape" className="w-32">
          <Select value={shape} onChange={(event) => setShape(event.target.value)}>
            {["round", "square", "hex", "flat"].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Size mm" className="w-28">
          <Input type="number" value={size} onChange={(event) => setSize(event.target.value)} />
        </Field>
        <Field label="Required kg" className="w-32">
          <Input
            type="number"
            value={required}
            onChange={(event) => setRequired(event.target.value)}
          />
        </Field>
        <Button onClick={check} loading={busy}>
          Check
        </Button>
      </div>

      {result && (
        <div className="mt-4 rounded-md border border-ink-200 bg-ink-50 p-4">
          <p className="text-sm text-ink-700">{result.note}</p>
          <dl className="mt-3 grid grid-cols-4 gap-3 text-center">
            {[
              ["Required", weight(result.required_kg, 0), ""],
              ["Available", weight(result.available_kg, 0), ""],
              ["Reserved", weight(result.reserved_kg, 0), "text-warn-700"],
              [
                "Shortage",
                weight(result.shortage_kg, 0),
                result.shortage_kg > 0 ? "text-bad-600" : "text-good-700",
              ],
            ].map(([label, value, tone]) => (
              <div key={label}>
                <dt className="text-[10px] text-ink-500 uppercase">{label}</dt>
                <dd className={`tabular text-sm font-semibold ${tone}`}>{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </Card>
  );
}
