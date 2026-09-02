"use client";

/**
 * The frame every signed-in screen sits inside: navigation on the left,
 * search and account on top.
 *
 * Desktop-first, because this is software used at a desk with a wide screen
 * and dense tables. It still collapses to a drawer on a narrow screen so a
 * manager can check a quotation from a phone.
 */

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { SearchResult, UserRole } from "@/lib/types";

interface NavItem {
  label: string;
  href: string;
  roles?: UserRole[];
}

interface NavSection {
  heading: string;
  items: NavItem[];
}

const NAVIGATION: NavSection[] = [
  {
    heading: "Overview",
    items: [{ label: "Dashboard", href: "/dashboard" }],
  },
  {
    heading: "Sales",
    items: [
      { label: "Enquiries", href: "/rfqs" },
      { label: "New enquiry", href: "/rfqs/new", roles: ["sales", "costing"] },
      { label: "Customers", href: "/customers" },
      { label: "WhatsApp", href: "/whatsapp" },
    ],
  },
  {
    heading: "Commercial",
    items: [
      { label: "Quotations", href: "/quotations" },
      { label: "Orders", href: "/orders" },
    ],
  },
  {
    heading: "Operations",
    items: [
      { label: "Production", href: "/production" },
      { label: "Inventory", href: "/inventory" },
    ],
  },
  {
    heading: "Reference",
    items: [
      { label: "Knowledge base", href: "/knowledge" },
      { label: "Calculators", href: "/calculators" },
    ],
  },
  {
    heading: "Administration",
    items: [{ label: "Settings", href: "/admin", roles: ["admin"] }],
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, signOut, can } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ink-50">
        <div className="flex items-center gap-2 text-sm text-ink-500">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-ink-300 border-t-steel-600" />
          Loading RaiseIQ…
        </div>
      </div>
    );
  }

  if (!user) return null;

  return (
    <div className="flex min-h-screen bg-ink-50">
      {drawerOpen && (
        <button
          aria-label="Close navigation"
          onClick={() => setDrawerOpen(false)}
          className="fixed inset-0 z-30 bg-ink-950/40 lg:hidden"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-ink-800 bg-ink-950 transition-transform lg:static lg:translate-x-0 ${
          drawerOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 shrink-0 items-center gap-2.5 border-b border-ink-800 px-5">
          <span className="flex h-7 w-7 items-center justify-center rounded bg-steel-500 text-xs font-bold text-white">
            R
          </span>
          <div className="leading-tight">
            <p className="text-sm font-semibold text-white">RaiseIQ</p>
            <p className="text-[10px] tracking-wide text-ink-400 uppercase">
              RFQ to quotation
            </p>
          </div>
        </div>

        <nav className="scroll-thin flex-1 overflow-y-auto px-3 py-4">
          {NAVIGATION.map((section) => {
            const visible = section.items.filter(
              (item) => !item.roles || can(...item.roles),
            );
            if (visible.length === 0) return null;
            return (
              <div key={section.heading} className="mb-5">
                <p className="mb-1.5 px-2 text-[10px] font-semibold tracking-wider text-ink-500 uppercase">
                  {section.heading}
                </p>
                <ul className="space-y-0.5">
                  {visible.map((item) => {
                    const active =
                      pathname === item.href ||
                      (item.href !== "/dashboard" &&
                        pathname.startsWith(`${item.href}/`) &&
                        item.href !== "/rfqs/new");
                    return (
                      <li key={item.href}>
                        <Link
                          href={item.href}
                          // Closed here rather than in an effect on pathname:
                          // navigating IS the event, so handling it directly
                          // avoids a synchronous setState during render.
                          onClick={() => setDrawerOpen(false)}
                          className={`block rounded-md px-2.5 py-1.5 text-[13px] transition-colors ${
                            active
                              ? "bg-steel-600 font-medium text-white"
                              : "text-ink-300 hover:bg-ink-800 hover:text-white"
                          }`}
                        >
                          {item.label}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </nav>

        <div className="shrink-0 border-t border-ink-800 px-4 py-3">
          <p className="truncate text-xs font-medium text-white">{user.full_name}</p>
          <p className="truncate text-[11px] text-ink-400 capitalize">{user.role}</p>
          <button
            onClick={signOut}
            className="mt-2 text-[11px] text-ink-400 underline-offset-2 hover:text-white hover:underline"
          >
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-3 border-b border-ink-200 bg-white px-4 lg:px-6">
          <button
            aria-label="Open navigation"
            onClick={() => setDrawerOpen(true)}
            className="rounded p-1.5 text-ink-600 hover:bg-ink-100 lg:hidden"
          >
            <span className="block h-0.5 w-4 bg-current" />
            <span className="mt-1 block h-0.5 w-4 bg-current" />
            <span className="mt-1 block h-0.5 w-4 bg-current" />
          </button>
          <GlobalSearch />
        </header>

        <main className="scroll-thin flex-1 overflow-y-auto p-4 lg:p-6">
          <div className="mx-auto w-full max-w-[1400px]">{children}</div>
        </main>
      </div>
    </div>
  );
}

/**
 * One search box across everything.
 *
 * Staff think in reference numbers - "what happened to QT-2026-0042?" - not in
 * entity types, so the search does not make them choose a section first.
 */
function GlobalSearch() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [open, setOpen] = useState(false);
  const router = useRouter();

  // Whether to show the dropdown is DERIVED from the query, not stored. Storing
  // it meant clearing results synchronously inside the effect, which triggers a
  // cascading render.
  const active = query.trim().length >= 2;

  useEffect(() => {
    if (!active) return;
    // Wait for a pause in typing before asking the server, so a five-letter
    // search is one request rather than four.
    const timer = setTimeout(() => {
      api
        .search(query.trim())
        .then((response) => {
          setResults(response.results);
          setOpen(true);
        })
        .catch(() => setResults([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [query, active]);

  const routeFor = (result: SearchResult) => {
    switch (result.entity_type) {
      case "rfq":
        return `/rfqs/${result.entity_id}`;
      case "quotation":
        return `/quotations/${result.entity_id}`;
      case "order":
        return `/orders/${result.entity_id}`;
      case "customer":
        return `/customers/${result.entity_id}`;
      default:
        return "/dashboard";
    }
  };

  return (
    <div className="relative w-full max-w-md">
      <input
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        onFocus={() => results.length > 0 && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder="Search enquiries, quotations, orders, customers…"
        className="w-full rounded-md border border-ink-300 bg-ink-50 px-3 py-1.5 text-sm placeholder:text-ink-400 focus:border-steel-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-steel-500/20"
      />
      {open && active && results.length > 0 && (
        <ul className="scroll-thin absolute top-full z-30 mt-1 max-h-80 w-full overflow-y-auto rounded-md border border-ink-200 bg-white py-1 shadow-lg">
          {results.map((result) => (
            <li key={`${result.entity_type}-${result.entity_id}`}>
              <button
                onMouseDown={() => router.push(routeFor(result))}
                className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left hover:bg-ink-50"
              >
                <span className="min-w-0">
                  <span className="tabular block text-xs font-medium text-steel-700">
                    {result.reference}
                  </span>
                  <span className="block truncate text-xs text-ink-600">{result.title}</span>
                </span>
                <span className="shrink-0 text-[10px] tracking-wide text-ink-400 uppercase">
                  {result.entity_type}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
