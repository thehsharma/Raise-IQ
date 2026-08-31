"use client";

import { useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { money, weight } from "@/lib/format";
import {
  Button,
  Card,
  DetailRow,
  ErrorBanner,
  Field,
  InfoBanner,
  Input,
  PageHeader,
  Select,
} from "@/components/ui";

type WeightResult = Awaited<ReturnType<typeof api.engineering.weight>>;

const SHAPE_DIMENSIONS: Record<string, { name: string; label: string }[]> = {
  round: [{ name: "diameter_mm", label: "Diameter mm" }],
  square: [{ name: "side_mm", label: "Side mm" }],
  hex: [{ name: "across_flats_mm", label: "Across flats mm" }],
  flat: [
    { name: "width_mm", label: "Width mm" },
    { name: "thickness_mm", label: "Thickness mm" },
  ],
};

export default function CalculatorsPage() {
  const [materials, setMaterials] = useState<
    Awaited<ReturnType<typeof api.engineering.materials>>
  >([]);
  const [shape, setShape] = useState("round");
  const [grade, setGrade] = useState("EN8");
  const [dimensions, setDimensions] = useState<Record<string, string>>({ diameter_mm: "28" });
  const [length, setLength] = useState("3000");
  const [pieces, setPieces] = useState("100");
  const [result, setResult] = useState<WeightResult | null>(null);
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.engineering.materials().then(setMaterials).catch(() => setMaterials([]));
  }, []);

  const calculate = async () => {
    setBusy(true);
    setError(null);
    try {
      const payload: Record<string, unknown> = {
        shape,
        material_grade: grade,
        length_mm: Number(length),
        quantity_pieces: Number(pieces),
      };
      for (const field of SHAPE_DIMENSIONS[shape]) {
        payload[field.name] = Number(dimensions[field.name] ?? 0);
      }
      setResult(await api.engineering.weight(payload));
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "The calculation failed.", details: [] },
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Weight calculator"
        description="Theoretical bar weight from nominal dimensions. The same engine the costing screen uses."
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Bar">
          <div className="space-y-3">
            <Field label="Shape">
              <Select
                value={shape}
                onChange={(event) => {
                  setShape(event.target.value);
                  setDimensions({});
                  setResult(null);
                }}
              >
                {Object.keys(SHAPE_DIMENSIONS).map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </Select>
            </Field>

            <Field label="Grade" hint="Density comes from the material master.">
              <Select value={grade} onChange={(event) => setGrade(event.target.value)}>
                {materials.map((material) => (
                  <option key={material.code} value={material.code}>
                    {material.code} — {material.name}
                  </option>
                ))}
              </Select>
            </Field>

            {SHAPE_DIMENSIONS[shape].map((field) => (
              <Field key={field.name} label={field.label}>
                <Input
                  type="number"
                  step="any"
                  min="0"
                  value={dimensions[field.name] ?? ""}
                  onChange={(event) =>
                    setDimensions((current) => ({ ...current, [field.name]: event.target.value }))
                  }
                />
              </Field>
            ))}

            <Field label="Length mm">
              <Input
                type="number"
                value={length}
                onChange={(event) => setLength(event.target.value)}
              />
            </Field>
            <Field label="Pieces">
              <Input
                type="number"
                min="1"
                value={pieces}
                onChange={(event) => setPieces(event.target.value)}
              />
            </Field>

            <Button onClick={calculate} loading={busy} className="w-full">
              Calculate
            </Button>
          </div>
        </Card>

        <div className="space-y-4 lg:col-span-2">
          {error && <ErrorBanner message={error.message} details={error.details} />}

          {!result && !error && (
            <Card>
              <p className="py-10 text-center text-sm text-ink-500">
                Enter the bar details and press Calculate.
              </p>
            </Card>
          )}

          {result && (
            <>
              <Card title="Result">
                <div className="grid gap-4 sm:grid-cols-2">
                  <dl>
                    <DetailRow label="Density" mono>
                      {result.density_g_per_cm3} g/cm³
                    </DetailRow>
                    <DetailRow label="Density from">
                      <span className="text-xs">{result.density_source}</span>
                    </DetailRow>
                    <DetailRow label="Section area" mono>
                      {money(result.section_area_mm2, 2)} mm²
                    </DetailRow>
                  </dl>
                  <dl>
                    <DetailRow label="Weight per metre" mono>
                      {money(result.kg_per_metre, 4)} kg/m
                    </DetailRow>
                    <DetailRow label="Weight per piece" mono>
                      {weight(result.weight_per_piece_kg, 4)}
                    </DetailRow>
                    <DetailRow label="Pieces" mono>
                      {result.quantity_pieces}
                    </DetailRow>
                  </dl>
                </div>

                <div className="mt-4 flex items-baseline justify-between border-t border-ink-200 pt-4">
                  <span className="text-sm font-medium text-ink-700">Total weight</span>
                  <span className="tabular text-2xl font-semibold text-ink-900">
                    {weight(result.total_weight_kg)}
                  </span>
                </div>
              </Card>

              <InfoBanner tone="neutral">{result.note}</InfoBanner>
            </>
          )}
        </div>
      </div>
    </>
  );
}
