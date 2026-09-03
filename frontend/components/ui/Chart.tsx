"use client";

/**
 * The small chart vocabulary the dashboard needs.
 *
 * DESIGN NOTE - why every bar is the same colour
 * ----------------------------------------------
 * A breakdown of "how many enquiries are in each status" is a *magnitude*
 * chart with one series, so it takes one hue. Giving each status its own
 * colour would look richer and be worse: it makes the reader decode a legend
 * to learn something the row label already says, and a palette check showed
 * the amber and red statuses only 14.4 ΔE apart - hard to tell apart even
 * with full colour vision.
 *
 * Status colour is still used, but only on badges, where a status appears on
 * its own next to its own name. That is the case colour handles well.
 *
 * The bar hue (steel-500) was checked against the card surface rather than
 * chosen by eye: it clears the lightness band, the chroma floor and 3:1
 * contrast. steel-600 looked fine but read as grey under the chroma check.
 */

import type { ReactNode } from "react";

export interface BarDatum {
  label: string;
  value: number;
  /** Optional secondary figure shown in muted text, e.g. a rupee total. */
  detail?: string;
  href?: string;
}

export function BarList({
  data,
  valueFormatter = (value: number) => value.toLocaleString("en-IN"),
  emptyMessage = "No data yet.",
  unit,
}: {
  data: BarDatum[];
  valueFormatter?: (value: number) => string;
  emptyMessage?: string;
  unit?: string;
}) {
  if (data.length === 0) {
    return <p className="py-6 text-center text-xs text-ink-500">{emptyMessage}</p>;
  }

  // Scale to the largest bar, not to a round number: with counts this small,
  // rounding the axis up would leave every bar looking like a stub.
  const max = Math.max(...data.map((row) => row.value), 1);

  return (
    <ul className="space-y-2.5">
      {data.map((row) => {
        const share = (row.value / max) * 100;
        return (
          <li key={row.label} className="group">
            <div className="mb-1 flex items-baseline justify-between gap-3">
              <span className="truncate text-xs text-ink-700">{row.label}</span>
              <span className="tabular shrink-0 text-xs font-medium text-ink-900">
                {valueFormatter(row.value)}
                {unit && <span className="ml-0.5 font-normal text-ink-400">{unit}</span>}
                {row.detail && (
                  <span className="ml-2 font-normal text-ink-400">{row.detail}</span>
                )}
              </span>
            </div>
            {/* The track is recessive; only the filled bar carries ink. */}
            <div
              className="h-2 w-full overflow-hidden rounded-full bg-ink-100"
              role="img"
              aria-label={`${row.label}: ${valueFormatter(row.value)}`}
              title={`${row.label} — ${valueFormatter(row.value)}${unit ?? ""}`}
            >
              <div
                className="h-full rounded-full bg-steel-500 transition-[width] duration-500 group-hover:bg-steel-600"
                style={{ width: `${Math.max(share, 2)}%` }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * A single proportion, shown as a meter.
 *
 * Used for conversion rate, where the interesting thing is the share, not the
 * comparison against other categories.
 */
export function Meter({
  value,
  max = 100,
  label,
  caption,
}: {
  value: number;
  max?: number;
  label: string;
  caption?: ReactNode;
}) {
  const share = Math.min(100, Math.max(0, (value / max) * 100));
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-xs text-ink-500">{label}</span>
        <span className="tabular text-lg font-semibold text-ink-900">{value.toFixed(1)}%</span>
      </div>
      <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-ink-100">
        <div
          className="h-full rounded-full bg-steel-500"
          style={{ width: `${Math.max(share, 1)}%` }}
        />
      </div>
      {caption && <p className="mt-1.5 text-[11px] text-ink-500">{caption}</p>}
    </div>
  );
}
