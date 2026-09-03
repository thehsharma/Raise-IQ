"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { api, ApiError } from "@/lib/api";
import {
  Button,
  Card,
  ErrorBanner,
  Field,
  InfoBanner,
  PageHeader,
  Select,
  Textarea,
} from "@/components/ui";
import type { Customer } from "@/lib/types";

const EXAMPLE =
  "Please quote EN8 round bar 28mm dia x 3 mtr, h9 tolerance, 5 MT, bright finish, " +
  "EN 10204 3.1 certificate, delivery in 30 days to Faridabad.";

type Mode = "text" | "upload";

export default function NewRFQPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("text");
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [customerId, setCustomerId] = useState("");
  const [sourceType, setSourceType] = useState("email");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<{ message: string; details: string[] } | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    api.customers.list({ is_active: true }).then(setCustomers).catch(() => setCustomers([]));
  }, []);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setNote(null);
    setSubmitting(true);
    try {
      if (mode === "upload") {
        if (!file) throw new ApiError("Choose a file to upload.", "no_file", 400);
        const result = await api.rfqs.upload(
          file,
          customerId ? Number(customerId) : undefined,
        );
        if (result.extraction_note) {
          // Tell the user why an image or scan produced no text, rather than
          // dropping them into an empty review screen with no explanation.
          setNote(result.extraction_note);
          setSubmitting(false);
          setTimeout(() => router.push(`/rfqs/${result.rfq.id}`), 2500);
          return;
        }
        router.push(`/rfqs/${result.rfq.id}`);
      } else {
        const rfq = await api.rfqs.create({
          customer_id: customerId ? Number(customerId) : null,
          source_type: sourceType,
          raw_text: text,
        });
        router.push(`/rfqs/${rfq.id}`);
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? { message: caught.message, details: caught.details }
          : { message: "Could not create the enquiry.", details: [] },
      );
      setSubmitting(false);
    }
  };

  return (
    <>
      <PageHeader
        title="New enquiry"
        description="Paste the enquiry text, or upload the document the customer sent."
        breadcrumb={[{ label: "Enquiries", href: "/rfqs" }]}
      />

      <form onSubmit={submit} className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card title="Enquiry">
            <div className="mb-4 inline-flex rounded-md border border-ink-300 p-0.5">
              {(["text", "upload"] as Mode[]).map((value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setMode(value)}
                  className={`rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                    mode === value
                      ? "bg-steel-600 text-white"
                      : "text-ink-600 hover:text-ink-900"
                  }`}
                >
                  {value === "text" ? "Type or paste" : "Upload a document"}
                </button>
              ))}
            </div>

            {mode === "text" ? (
              <div className="space-y-4">
                <Field
                  label="Enquiry text"
                  required
                  hint="Paste the email, WhatsApp message or note exactly as the customer wrote it. RaiseIQ reads it as-is."
                >
                  <Textarea
                    rows={9}
                    required
                    value={text}
                    onChange={(event) => setText(event.target.value)}
                    placeholder={EXAMPLE}
                  />
                </Field>
                <button
                  type="button"
                  onClick={() => setText(EXAMPLE)}
                  className="text-xs text-steel-700 underline-offset-2 hover:underline"
                >
                  Use the example enquiry
                </button>
              </div>
            ) : (
              <div className="space-y-4">
                <Field
                  label="Document"
                  required
                  hint="PDF, image, WhatsApp screenshot, Excel or CSV. Maximum 10 MB."
                >
                  <input
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg,.webp,.csv,.xlsx,.txt"
                    onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                    className="block w-full text-sm text-ink-700 file:mr-3 file:rounded-md file:border-0 file:bg-steel-600 file:px-3 file:py-2 file:text-sm file:font-medium file:text-white hover:file:bg-steel-700"
                  />
                </Field>
                <InfoBanner tone="neutral">
                  A photograph or scanned PDF has no text layer to read. RaiseIQ will say so
                  and let you type the details in, rather than silently creating an empty
                  enquiry.
                </InfoBanner>
              </div>
            )}
          </Card>

          {error && <ErrorBanner message={error.message} details={error.details} />}
          {note && <InfoBanner tone="warn">{note} Taking you to the enquiry…</InfoBanner>}
        </div>

        <div className="space-y-4">
          <Card title="Details">
            <div className="space-y-4">
              <Field
                label="Customer"
                hint="Can be linked later, but a quotation needs one."
              >
                <Select
                  value={customerId}
                  onChange={(event) => setCustomerId(event.target.value)}
                >
                  <option value="">Not linked yet</option>
                  {customers.map((customer) => (
                    <option key={customer.id} value={customer.id}>
                      {customer.company_name}
                    </option>
                  ))}
                </Select>
              </Field>

              {mode === "text" && (
                <Field label="How did it arrive?">
                  <Select
                    value={sourceType}
                    onChange={(event) => setSourceType(event.target.value)}
                  >
                    <option value="email">Email</option>
                    <option value="text">Typed in</option>
                    <option value="whatsapp">WhatsApp</option>
                  </Select>
                </Field>
              )}

              <Button type="submit" loading={submitting} className="w-full">
                Create enquiry
              </Button>
              <p className="text-[11px] leading-relaxed text-ink-500">
                Creating the enquiry only stores it. You choose when to run extraction, and
                nothing is priced until you have confirmed what was read.
              </p>
            </div>
          </Card>

          <Card title="What happens next">
            <ol className="space-y-2.5 text-xs text-ink-600">
              {[
                "RaiseIQ reads the enquiry and proposes a specification.",
                "You confirm or correct every field it found.",
                "The feasibility engine checks the plant can make it.",
                "The costing engine prices it - no AI involved.",
                "Management approves, then the quotation PDF is generated.",
              ].map((step, index) => (
                <li key={step} className="flex gap-2.5">
                  <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-ink-200 text-[10px] font-semibold text-ink-700">
                    {index + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </form>
    </>
  );
}
