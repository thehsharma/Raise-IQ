"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, ErrorBanner, Field, Input } from "@/components/ui";
import type { Health } from "@/lib/types";

export default function LoginPage() {
  const { user, loading, signIn, error } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [reachable, setReachable] = useState<boolean | null>(null);

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [user, loading, router]);

  // Check the backend before anyone tries to sign in. "Cannot reach the
  // server" is a much more useful message than a login that silently fails.
  useEffect(() => {
    api
      .health()
      .then((result) => {
        setHealth(result);
        setReachable(true);
      })
      .catch(() => setReachable(false));
  }, []);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      await signIn(email.trim(), password);
    } catch {
      // The error is already shown from auth state.
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen">
      {/* Left: the sign-in form */}
      <div className="flex w-full flex-col justify-center px-6 py-12 lg:w-[46%] lg:px-16">
        <div className="mx-auto w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded bg-steel-600 text-sm font-bold text-white">
              R
            </span>
            <div className="leading-tight">
              <p className="text-lg font-semibold tracking-tight text-ink-900">RaiseIQ</p>
              <p className="text-[11px] tracking-wide text-ink-500 uppercase">
                RFQ to quotation
              </p>
            </div>
          </div>

          <h1 className="text-xl font-semibold tracking-tight text-ink-900">Sign in</h1>
          <p className="mt-1 mb-6 text-sm text-ink-500">
            Use the account your administrator gave you.
          </p>

          {reachable === false && (
            <div className="mb-4">
              <ErrorBanner
                message="Cannot reach the RaiseIQ server."
                details={[
                  "Start the backend with: uvicorn app.main:app --reload",
                  "Check NEXT_PUBLIC_API_URL points at the right address.",
                ]}
              />
            </div>
          )}

          {error && (
            <div className="mb-4">
              <ErrorBanner message={error} />
            </div>
          )}

          <form onSubmit={submit} className="space-y-4">
            <Field label="Email" required>
              <Input
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@company.com"
              />
            </Field>
            <Field label="Password" required>
              <Input
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
              />
            </Field>
            <Button type="submit" loading={submitting} className="w-full">
              Sign in
            </Button>
          </form>

          <div className="mt-8 rounded-md border border-ink-200 bg-ink-50 p-4">
            <p className="text-xs font-semibold text-ink-700">Demo accounts</p>
            <p className="mt-1 text-[11px] text-ink-500">
              Seeded by <code className="tabular">python -m app.db.seed</code>. Password for
              all of them is <code className="tabular">demo-password-123</code>.
            </p>
            <ul className="mt-2 space-y-0.5 text-[11px] text-ink-600">
              {[
                ["admin@raiseiq.demo", "everything"],
                ["sales@raiseiq.demo", "enquiries, customers"],
                ["costing@raiseiq.demo", "costing, quotations"],
                ["management@raiseiq.demo", "approvals"],
                ["production@raiseiq.demo", "job cards, stock"],
              ].map(([account, scope]) => (
                <li key={account} className="flex items-baseline justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setEmail(account);
                      setPassword("demo-password-123");
                    }}
                    className="tabular text-steel-700 underline-offset-2 hover:underline"
                  >
                    {account}
                  </button>
                  <span className="text-ink-400">{scope}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      {/* Right: what the product is. Hidden on small screens. */}
      <div className="relative hidden flex-1 flex-col justify-center bg-ink-950 px-16 lg:flex">
        <div className="max-w-lg">
          <p className="text-[11px] font-semibold tracking-widest text-steel-300 uppercase">
            Design rule
          </p>
          <h2 className="mt-3 text-2xl leading-snug font-semibold text-white">
            AI reads. Deterministic code calculates. A human approves.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-ink-300">
            A language model is good at pulling <span className="text-white">EN8, 28 mm
            round, h9, 5 MT</span> out of a messy scan. It is the wrong tool for pricing,
            because it produces a confident, plausible, unauditable number.
          </p>
          <p className="mt-3 text-sm leading-relaxed text-ink-300">
            So in RaiseIQ every weight, cost, margin and total is calculated by
            unit-tested code, and no quotation reaches a customer without a person
            approving it.
          </p>

          <dl className="mt-10 grid grid-cols-3 gap-4 border-t border-ink-800 pt-6">
            {[
              ["AI decides", "nothing commercial"],
              ["Every price", "recomputable"],
              ["Every quotation", "human approved"],
            ].map(([term, detail]) => (
              <div key={term}>
                <dt className="text-xs font-medium text-white">{term}</dt>
                <dd className="mt-0.5 text-[11px] text-ink-400">{detail}</dd>
              </div>
            ))}
          </dl>

          {health && (
            <p className="mt-10 text-[11px] text-ink-500">
              Server {health.version} · {health.environment} · AI mode{" "}
              <span className="text-ink-300">{health.ai_mode}</span>
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
