/** Shared formatting, so a number looks the same on every screen. */

/** Indian rupee formatting with lakh/crore grouping. */
export function money(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "-";
  return value.toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function rupees(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined) return "-";
  return `₹${money(value, decimals)}`;
}

/** Large money values shortened for dashboard tiles. */
export function compactRupees(value: number | null | undefined): string {
  if (value === null || value === undefined) return "-";
  if (Math.abs(value) >= 10_000_000) return `₹${(value / 10_000_000).toFixed(2)} Cr`;
  if (Math.abs(value) >= 100_000) return `₹${(value / 100_000).toFixed(2)} L`;
  return `₹${money(value, 0)}`;
}

export function weight(value: number | null | undefined, decimals = 3): string {
  if (value === null || value === undefined) return "-";
  return `${money(value, decimals)} kg`;
}

export function percent(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined) return "-";
  return `${value.toFixed(decimals)}%`;
}

export function date(value: string | null | undefined): string {
  if (!value) return "-";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "-";
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return "-";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "-";
  return `${date(value)}, ${parsed.toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
  })}`;
}

/** "needs_review" -> "Needs review" */
export function humanise(value: string | null | undefined): string {
  if (!value) return "-";
  const spaced = value.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

/** Describe a bar's size the way its shape calls for. */
export function describeSize(item: {
  shape: string | null;
  diameter_mm: number | null;
  across_flats_mm: number | null;
  width_mm: number | null;
  thickness_mm: number | null;
}): string {
  if (item.shape === "round" && item.diameter_mm) return `Ø${item.diameter_mm} mm`;
  if (item.shape === "hex" && item.across_flats_mm) return `AF ${item.across_flats_mm} mm`;
  if (item.shape === "flat" && item.width_mm && item.thickness_mm)
    return `${item.width_mm} × ${item.thickness_mm} mm`;
  if (item.shape === "square" && (item.width_mm || item.thickness_mm))
    return `${item.width_mm ?? item.thickness_mm} mm sq`;
  const fallback = item.diameter_mm ?? item.across_flats_mm ?? item.width_mm;
  return fallback ? `${fallback} mm` : "-";
}
