"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, humanise } from "@/lib/format";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  InfoBanner,
  PageHeader,
  Select,
  Spinner,
  StatusBadge,
  Textarea,
} from "@/components/ui";
import type {
  Customer,
  WhatsAppContact,
  WhatsAppConversation,
  WhatsAppStatus,
} from "@/lib/types";

export default function WhatsAppPage() {
  const { can } = useAuth();
  const [status, setStatus] = useState<WhatsAppStatus | null>(null);
  const [contacts, setContacts] = useState<WhatsAppContact[] | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [conversation, setConversation] = useState<WhatsAppConversation | null>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadContacts = useCallback(() => {
    api.whatsapp
      .contacts()
      .then((rows) => {
        setContacts(rows);
        setSelectedId((current) => current ?? rows[0]?.id ?? null);
      })
      .catch((caught) =>
        setError(
          caught instanceof ApiError ? caught.message : "Could not load WhatsApp messages.",
        ),
      );
  }, []);

  useEffect(() => {
    api.whatsapp.status().then(setStatus).catch(() => setStatus(null));
    api.customers.list({ is_active: true }).then(setCustomers).catch(() => setCustomers([]));
    loadContacts();
  }, [loadContacts]);

  const loadConversation = useCallback(() => {
    if (selectedId === null) return;
    api.whatsapp
      .conversation(selectedId)
      .then(setConversation)
      .catch(() => setConversation(null));
  }, [selectedId]);

  useEffect(loadConversation, [loadConversation]);

  return (
    <>
      <PageHeader
        title="WhatsApp"
        description="Enquiries that arrived over WhatsApp, and the replies sent back."
      />

      {status && !status.enabled && (
        <div className="mb-4">
          <InfoBanner tone="warn">{status.note}</InfoBanner>
        </div>
      )}
      {status?.enabled && status.mode === "mock" && (
        <div className="mb-4">
          {/* The note already names the mode, so no label is prefixed here -
              doing so produced "Offline mode. Offline mode. Messages are…". */}
          <InfoBanner tone="neutral">{status.note}</InfoBanner>
        </div>
      )}
      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Conversations" padded={false}>
          {contacts === null ? (
            <Spinner label="Loading conversations" />
          ) : contacts.length === 0 ? (
            <EmptyState
              title="No WhatsApp messages yet"
              description="Enquiries sent to the business WhatsApp number appear here automatically."
            />
          ) : (
            <ul className="divide-y divide-ink-100">
              {contacts.map((contact) => (
                <li key={contact.id}>
                  <button
                    onClick={() => setSelectedId(contact.id)}
                    className={`w-full px-4 py-3 text-left transition-colors ${
                      selectedId === contact.id ? "bg-steel-50" : "hover:bg-ink-50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-ink-900">
                          {contact.display_name ?? contact.phone_number ?? contact.wa_id}
                        </p>
                        <p className="tabular truncate text-[11px] text-ink-500">
                          {contact.phone_number ?? contact.wa_id}
                        </p>
                        {contact.customer_name && (
                          <p className="mt-0.5 truncate text-[11px] text-steel-700">
                            {contact.customer_name}
                          </p>
                        )}
                      </div>
                      <div className="flex shrink-0 flex-col items-end gap-1">
                        {contact.is_blocked && <Badge tone="bad">Blocked</Badge>}
                        {!contact.customer_name && !contact.is_blocked && (
                          <Badge tone="warn">Unlinked</Badge>
                        )}
                        <span className="tabular text-[10px] text-ink-400">
                          {contact.message_count} msg
                        </span>
                      </div>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="lg:col-span-2">
          {conversation ? (
            <Conversation
              conversation={conversation}
              customers={customers}
              canReply={can("sales", "costing")}
              onChanged={() => {
                loadConversation();
                loadContacts();
              }}
            />
          ) : (
            <Card>
              <p className="py-16 text-center text-sm text-ink-500">
                Select a conversation to read it.
              </p>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

function Conversation({
  conversation,
  customers,
  canReply,
  onChanged,
}: {
  conversation: WhatsAppConversation;
  customers: Customer[];
  canReply: boolean;
  onChanged: () => void;
}) {
  const { contact, messages } = conversation;
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length]);

  const send = async () => {
    if (!draft.trim()) return;
    setSending(true);
    setError(null);
    try {
      await api.whatsapp.send(contact.id, draft.trim());
      setDraft("");
      onChanged();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The message could not be sent.");
    } finally {
      setSending(false);
    }
  };

  return (
    <Card
      title={contact.display_name ?? contact.wa_id}
      description={contact.phone_number ?? undefined}
      padded={false}
      actions={
        canReply && (
          <>
            <Select
              value={contact.customer_id ?? ""}
              onChange={async (event) => {
                const value = event.target.value;
                await api.whatsapp.linkCustomer(contact.id, value ? Number(value) : null);
                onChanged();
              }}
              className="w-48 px-2 py-1 text-xs"
            >
              <option value="">Not linked to a customer</option>
              {customers.map((customer) => (
                <option key={customer.id} value={customer.id}>
                  {customer.company_name}
                </option>
              ))}
            </Select>
            <Button
              size="sm"
              variant={contact.is_blocked ? "secondary" : "ghost"}
              onClick={async () => {
                await api.whatsapp.setBlocked(contact.id, !contact.is_blocked);
                onChanged();
              }}
            >
              {contact.is_blocked ? "Unblock" : "Block"}
            </Button>
          </>
        )
      }
    >
      <div className="scroll-thin max-h-[26rem] space-y-3 overflow-y-auto bg-ink-50 p-4">
        {messages.map((message) => {
          const inbound = message.direction === "inbound";
          return (
            <div
              key={message.id}
              className={`flex ${inbound ? "justify-start" : "justify-end"}`}
            >
              <div
                className={`max-w-[78%] rounded-lg px-3.5 py-2.5 text-sm whitespace-pre-wrap ${
                  inbound
                    ? "rounded-tl-sm border border-ink-200 bg-white text-ink-800"
                    : "rounded-tr-sm bg-steel-600 text-white"
                }`}
              >
                {message.message_type !== "text" && (
                  <p
                    className={`mb-1 text-[11px] ${inbound ? "text-ink-500" : "text-steel-100"}`}
                  >
                    [{humanise(message.message_type)} attachment]
                  </p>
                )}
                {message.body || <span className="italic opacity-70">(no text)</span>}

                <div
                  className={`mt-1.5 flex items-center gap-2 text-[10px] ${
                    inbound ? "text-ink-400" : "text-steel-100"
                  }`}
                >
                  <span>{dateTime(message.created_at)}</span>
                  {message.rfq_number && (
                    <a
                      href={`/rfqs/${message.rfq_id}`}
                      className={`underline underline-offset-2 ${
                        inbound ? "text-steel-700" : "text-white"
                      }`}
                    >
                      {message.rfq_number}
                    </a>
                  )}
                  {!inbound && message.status !== "sent" && (
                    <StatusBadge status={message.status} />
                  )}
                </div>

                {message.error_message && (
                  <p className="mt-1 text-[10px] text-bad-600">{message.error_message}</p>
                )}
              </div>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>

      <div className="border-t border-ink-200 p-4">
        {!canReply ? (
          <InfoBanner tone="neutral">
            Replying is limited to the sales and costing roles.
          </InfoBanner>
        ) : !contact.can_reply ? (
          <InfoBanner tone="warn">
            WhatsApp only allows a free-form reply within 24 hours of the customer&apos;s last
            message, and that window has closed. Messaging them again needs an approved
            message template.
          </InfoBanner>
        ) : (
          <>
            <Textarea
              rows={2}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Type a reply…"
            />
            <div className="mt-2 flex items-center justify-between gap-3">
              <p className="text-[11px] text-ink-500">
                RaiseIQ never sends a price automatically. Quotations go out as an approved
                PDF, not as a chat message.
              </p>
              <Button onClick={send} loading={sending} disabled={!draft.trim()}>
                Send
              </Button>
            </div>
            {error && (
              <div className="mt-2">
                <ErrorBanner message={error} />
              </div>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
