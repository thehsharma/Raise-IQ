"use client";

/**
 * The shared building blocks.
 *
 * Every screen is assembled from these, so spacing, colour and behaviour stay
 * consistent without anyone having to remember the rules. A status badge means
 * the same thing on the RFQ list as on the quotation page because both render
 * the same component.
 */

import Link from "next/link";
import type { ReactNode } from "react";

/* ---------------------------------------------------------------- Card -- */

export function Card({
  title,
  description,
  actions,
  children,
  className = "",
  padded = true,
}: {
  title?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <section
      className={`rounded-lg border border-ink-200 bg-white shadow-[0_1px_2px_rgba(20,36,58,0.04)] ${className}`}
    >
      {(title || actions) && (
        <header className="flex items-start justify-between gap-4 border-b border-ink-200 px-5 py-3.5">
          <div className="min-w-0">
            {title && (
              <h2 className="text-sm font-semibold tracking-tight text-ink-900">{title}</h2>
            )}
            {description && <p className="mt-0.5 text-xs text-ink-500">{description}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={padded ? "p-5" : ""}>{children}</div>
    </section>
  );
}

/* -------------------------------------------------------------- Button -- */

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

const BUTTON_STYLES: Record<ButtonVariant, string> = {
  primary:
    "bg-steel-600 text-white hover:bg-steel-700 focus-visible:outline-steel-600 disabled:bg-ink-300",
  secondary:
    "bg-white text-ink-800 border border-ink-300 hover:bg-ink-50 focus-visible:outline-steel-600 disabled:text-ink-400",
  ghost:
    "bg-transparent text-ink-600 hover:bg-ink-100 hover:text-ink-900 focus-visible:outline-steel-600",
  danger:
    "bg-bad-600 text-white hover:bg-bad-700 focus-visible:outline-bad-600 disabled:bg-ink-300",
};

export function Button({
  children,
  variant = "primary",
  size = "md",
  type = "button",
  disabled,
  loading,
  onClick,
  className = "",
  title,
}: {
  children: ReactNode;
  variant?: ButtonVariant;
  size?: "sm" | "md";
  type?: "button" | "submit";
  disabled?: boolean;
  loading?: boolean;
  onClick?: () => void;
  className?: string;
  title?: string;
}) {
  const sizing = size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm";
  return (
    <button
      type={type}
      title={title}
      disabled={disabled || loading}
      onClick={onClick}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed ${sizing} ${BUTTON_STYLES[variant]} ${className}`}
    >
      {loading && (
        <span
          aria-hidden
          className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent"
        />
      )}
      {children}
    </button>
  );
}

export function LinkButton({
  href,
  children,
  variant = "secondary",
  size = "md",
}: {
  href: string;
  children: ReactNode;
  variant?: ButtonVariant;
  size?: "sm" | "md";
}) {
  const sizing = size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm";
  return (
    <Link
      href={href}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors ${sizing} ${BUTTON_STYLES[variant]}`}
    >
      {children}
    </Link>
  );
}

/* --------------------------------------------------------------- Badge -- */

export type Tone = "neutral" | "info" | "good" | "warn" | "bad";

const TONE_STYLES: Record<Tone, string> = {
  neutral: "bg-ink-100 text-ink-700 ring-ink-200",
  info: "bg-steel-50 text-steel-700 ring-steel-200",
  good: "bg-good-50 text-good-700 ring-good-200",
  warn: "bg-warn-50 text-warn-700 ring-warn-200",
  bad: "bg-bad-50 text-bad-700 ring-bad-200",
};

export function Badge({
  children,
  tone = "neutral",
  className = "",
}: {
  children: ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset whitespace-nowrap ${TONE_STYLES[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

/**
 * Map a workflow status to a colour.
 *
 * Held in one place so "won" is green everywhere and nobody has to remember
 * the mapping while building a new screen.
 */
export function statusTone(status: string | null | undefined): Tone {
  switch (status) {
    case "won":
    case "approved":
    case "accepted":
    case "completed":
    case "feasible":
    case "confirmed":
      return "good";
    case "needs_review":
    case "pending_approval":
    case "processing":
    case "feasible_with_conditions":
    case "management_review_required":
    case "on_hold":
      return "warn";
    case "lost":
    case "cancelled":
    case "rejected":
    case "not_feasible":
    case "expired":
      return "bad";
    case "ready_for_costing":
    case "quoted":
    case "sent":
    case "in_production":
    case "in_progress":
    case "released":
      return "info";
    default:
      return "neutral";
  }
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const label = (status ?? "unknown").replace(/_/g, " ");
  return (
    <Badge tone={statusTone(status)}>
      {label.charAt(0).toUpperCase() + label.slice(1)}
    </Badge>
  );
}

/* ------------------------------------------------------------ Feedback -- */

export function ErrorBanner({ message, details }: { message: string; details?: string[] }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="rounded-md border border-bad-200 bg-bad-50 px-4 py-3 text-sm text-bad-700"
    >
      <p className="font-medium">{message}</p>
      {details && details.length > 0 && (
        <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-xs">
          {details.map((detail) => (
            <li key={detail}>{detail}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function InfoBanner({
  children,
  tone = "info",
}: {
  children: ReactNode;
  tone?: Tone;
}) {
  const styles: Record<Tone, string> = {
    neutral: "border-ink-200 bg-ink-50 text-ink-700",
    info: "border-steel-200 bg-steel-50 text-steel-800",
    good: "border-good-200 bg-good-50 text-good-700",
    warn: "border-warn-200 bg-warn-50 text-warn-700",
    bad: "border-bad-200 bg-bad-50 text-bad-700",
  };
  return (
    <div className={`rounded-md border px-4 py-3 text-sm ${styles[tone]}`}>{children}</div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-sm text-ink-500">
      <span
        aria-hidden
        className="h-4 w-4 animate-spin rounded-full border-2 border-ink-300 border-t-steel-600"
      />
      {label}…
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-14 text-center">
      <p className="text-sm font-medium text-ink-700">{title}</p>
      {description && <p className="max-w-md text-xs text-ink-500">{description}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

/* --------------------------------------------------------------- Table -- */

export function Table({ children }: { children: ReactNode }) {
  return (
    <div className="scroll-thin overflow-x-auto">
      <table className="w-full min-w-full border-collapse text-sm">{children}</table>
    </div>
  );
}

/**
 * Alignment classes are written out in full rather than built with a template
 * string. Tailwind scans the source for complete class names, so `text-${align}`
 * would produce a class it never generates - the style would silently not apply.
 */
const ALIGN_CLASS = {
  left: "text-left",
  right: "text-right",
  center: "text-center",
} as const;

export function Th({
  children,
  align = "left",
  className = "",
}: {
  children?: ReactNode;
  align?: "left" | "right" | "center";
  className?: string;
}) {
  return (
    <th
      className={`border-b border-ink-200 bg-ink-50 px-4 py-2.5 text-[11px] font-semibold tracking-wide text-ink-600 uppercase ${ALIGN_CLASS[align]} ${className}`}
    >
      {children}
    </th>
  );
}

export function Td({
  children,
  align = "left",
  className = "",
}: {
  children?: ReactNode;
  align?: "left" | "right" | "center";
  className?: string;
}) {
  return (
    <td
      className={`border-b border-ink-100 px-4 py-2.5 align-top text-ink-800 ${ALIGN_CLASS[align]} ${className}`}
    >
      {children}
    </td>
  );
}

export function Tr({
  children,
  onClick,
}: {
  children: ReactNode;
  onClick?: () => void;
}) {
  return (
    <tr
      onClick={onClick}
      className={onClick ? "cursor-pointer transition-colors hover:bg-steel-50/60" : undefined}
    >
      {children}
    </tr>
  );
}

/* --------------------------------------------------------------- Forms -- */

export function Field({
  label,
  hint,
  error,
  required,
  children,
  className = "",
}: {
  label: string;
  hint?: string;
  error?: string;
  required?: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`block ${className}`}>
      <span className="mb-1 block text-xs font-medium text-ink-700">
        {label}
        {required && <span className="ml-0.5 text-bad-600">*</span>}
      </span>
      {children}
      {hint && !error && <span className="mt-1 block text-[11px] text-ink-500">{hint}</span>}
      {error && <span className="mt-1 block text-[11px] text-bad-600">{error}</span>}
    </label>
  );
}

const CONTROL_CLASS =
  "w-full rounded-md border border-ink-300 bg-white px-3 py-2 text-sm text-ink-900 placeholder:text-ink-400 focus:border-steel-500 focus:outline-none focus:ring-2 focus:ring-steel-500/20 disabled:bg-ink-50 disabled:text-ink-500";

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${CONTROL_CLASS} ${props.className ?? ""}`} />;
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea {...props} className={`${CONTROL_CLASS} ${props.className ?? ""}`} />
  );
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${CONTROL_CLASS} ${props.className ?? ""}`} />;
}

/* ---------------------------------------------------------- Stat tiles -- */

export function StatTile({
  label,
  value,
  sublabel,
  tone = "neutral",
  href,
}: {
  label: string;
  value: ReactNode;
  sublabel?: string;
  tone?: Tone;
  href?: string;
}) {
  const accent: Record<Tone, string> = {
    neutral: "text-ink-900",
    info: "text-steel-700",
    good: "text-good-700",
    warn: "text-warn-700",
    bad: "text-bad-700",
  };
  const body = (
    <div className="rounded-lg border border-ink-200 bg-white px-4 py-3.5 transition-colors hover:border-ink-300">
      <p className="text-[11px] font-medium tracking-wide text-ink-500 uppercase">{label}</p>
      <p className={`tabular mt-1.5 text-2xl font-semibold tracking-tight ${accent[tone]}`}>
        {value}
      </p>
      {sublabel && <p className="mt-0.5 text-[11px] text-ink-500">{sublabel}</p>}
    </div>
  );
  return href ? (
    <Link href={href} className="block">
      {body}
    </Link>
  ) : (
    body
  );
}

/** A labelled value, used all over the detail screens. */
export function DetailRow({
  label,
  children,
  mono = false,
}: {
  label: string;
  children: ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-ink-100 py-2 last:border-0">
      <dt className="shrink-0 text-xs text-ink-500">{label}</dt>
      <dd className={`text-right text-sm text-ink-900 ${mono ? "tabular" : ""}`}>{children}</dd>
    </div>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  breadcrumb,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  breadcrumb?: { label: string; href: string }[];
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        {breadcrumb && breadcrumb.length > 0 && (
          <nav className="mb-1 flex items-center gap-1.5 text-xs text-ink-500">
            {breadcrumb.map((crumb, index) => (
              <span key={crumb.href} className="flex items-center gap-1.5">
                {index > 0 && <span aria-hidden>/</span>}
                <Link href={crumb.href} className="hover:text-steel-600 hover:underline">
                  {crumb.label}
                </Link>
              </span>
            ))}
          </nav>
        )}
        <h1 className="text-xl font-semibold tracking-tight text-ink-900">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-ink-500">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

/** The bar that marks demo data. Deliberately hard to miss. */
export function DemoDataNotice({ children }: { children: ReactNode }) {
  return (
    <div className="mb-4 flex items-start gap-2 rounded-md border border-warn-200 bg-warn-50 px-4 py-2.5 text-xs text-warn-700">
      <span aria-hidden className="mt-0.5 font-bold">
        !
      </span>
      <p>{children}</p>
    </div>
  );
}
