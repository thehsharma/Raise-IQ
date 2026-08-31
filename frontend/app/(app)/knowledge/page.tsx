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
  Textarea,
} from "@/components/ui";
import type { KnowledgeAnswer, KnowledgeDocument } from "@/lib/types";

const SUGGESTIONS = [
  "What tolerance can we hold on drawn bright bar?",
  "Is EN19 comparable to AISI 4140?",
  "How should bar be packed for export?",
  "What are the standard payment terms?",
];

export default function KnowledgePage() {
  const { can } = useAuth();
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<KnowledgeAnswer | null>(null);
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const load = useCallback(() => {
    api.knowledge.documents().then(setDocuments).catch(() => setDocuments([]));
  }, []);

  useEffect(load, [load]);

  const ask = async (text?: string) => {
    const asked = (text ?? question).trim();
    if (asked.length < 2) return;
    setQuestion(asked);
    setBusy(true);
    setError(null);
    try {
      setAnswer(await api.knowledge.ask(asked));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not answer that.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Knowledge base"
        description="Answers drawn only from your own company documents, with the source quoted."
        actions={
          can("management") && (
            <Button variant="secondary" onClick={() => setAdding((value) => !value)}>
              {adding ? "Cancel" : "Add document"}
            </Button>
          )
        }
      />

      {adding && (
        <div className="mb-4">
          <AddDocumentForm
            onAdded={() => {
              setAdding(false);
              load();
            }}
          />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card title="Ask a question">
            <div className="flex gap-2">
              <Input
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => event.key === "Enter" && ask()}
                placeholder="What tolerance can we hold on 40 mm drawn bar?"
              />
              <Button onClick={() => ask()} loading={busy}>
                Ask
              </Button>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  onClick={() => ask(suggestion)}
                  className="rounded-full border border-ink-300 px-2.5 py-1 text-[11px] text-ink-600 transition-colors hover:border-steel-400 hover:text-steel-700"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </Card>

          {error && <ErrorBanner message={error} />}

          {answer && (
            <Card
              title="Answer"
              actions={
                <Badge tone={answer.answered ? "good" : "warn"}>
                  {answer.answered ? "Answered from documents" : "Not covered"}
                </Badge>
              }
            >
              {!answer.answered ? (
                <InfoBanner tone="warn">{answer.answer}</InfoBanner>
              ) : (
                <p className="text-sm leading-relaxed whitespace-pre-wrap text-ink-800">
                  {answer.answer}
                </p>
              )}

              {answer.notes.map((note) => (
                <p key={note} className="mt-3 text-[11px] text-ink-500">
                  {note}
                </p>
              ))}

              {answer.citations.length > 0 && (
                <div className="mt-4 border-t border-ink-100 pt-4">
                  <p className="mb-2 text-xs font-medium text-ink-700">
                    Sources ({answer.citations.length})
                  </p>
                  <ul className="space-y-2.5">
                    {answer.citations.map((citation) => (
                      <li
                        key={`${citation.document_id}-${citation.excerpt.slice(0, 20)}`}
                        className="rounded-md border border-ink-200 bg-ink-50 p-3"
                      >
                        <div className="mb-1 flex items-center justify-between gap-2">
                          <p className="text-xs font-medium text-steel-700">
                            {citation.document_title}
                          </p>
                          <span className="tabular text-[10px] text-ink-400">
                            score {citation.score.toFixed(2)}
                          </span>
                        </div>
                        <p className="text-xs leading-relaxed text-ink-600">
                          {citation.excerpt}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </Card>
          )}
        </div>

        <Card title="Documents" description={`${documents.length} in the library`}>
          {documents.length === 0 ? (
            <p className="py-6 text-center text-xs text-ink-500">
              No documents yet. Add your grade tables, tolerance charts and quotation terms.
            </p>
          ) : (
            <ul className="space-y-2">
              {documents.map((document) => (
                <li
                  key={document.id}
                  className="rounded-md border border-ink-200 px-3 py-2"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-medium text-ink-800">
                        {document.title}
                      </p>
                      <p className="text-[10px] text-ink-500">
                        {document.doc_type ?? "document"} ·{" "}
                        {document.character_count.toLocaleString()} characters
                      </p>
                    </div>
                    {document.is_demo_data && <Badge tone="warn">DEMO</Badge>}
                  </div>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 border-t border-ink-100 pt-3 text-[11px] leading-relaxed text-ink-500">
            RaiseIQ answers only from these documents. If they do not cover a question it
            says so rather than guessing — an invented internal policy is worse than no
            answer, because staff act on it.
          </p>
        </Card>
      </div>
    </>
  );
}

function AddDocumentForm({ onAdded }: { onAdded: () => void }) {
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("");
  const [content, setContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.knowledge.addDocument({
        title,
        doc_type: docType || undefined,
        content,
      });
      onAdded();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not add the document.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card title="Add a reference document">
      <form onSubmit={submit} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Title" required>
            <Input required value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
          <Field label="Type" hint="e.g. tolerance_reference, grade_table">
            <Input value={docType} onChange={(event) => setDocType(event.target.value)} />
          </Field>
        </div>
        <Field label="Content" required>
          <Textarea
            rows={6}
            required
            value={content}
            onChange={(event) => setContent(event.target.value)}
            placeholder="Paste the procedure, table or terms here."
          />
        </Field>
        {error && <ErrorBanner message={error} />}
        <Button type="submit" loading={saving}>
          Add document
        </Button>
      </form>
    </Card>
  );
}
