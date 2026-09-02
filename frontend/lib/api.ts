/**
 * The single place the frontend talks to the backend.
 *
 * Everything goes through `request()`, which means authentication, error
 * handling and JSON parsing are written once rather than in every component.
 * A component that needs data calls `api.rfqs.list()` and never thinks about
 * headers or status codes.
 */

import type {
  Availability,
  Capability,
  Customer,
  CustomerHistory,
  Dashboard,
  Feasibility,
  Health,
  InventoryItem,
  JobCard,
  KnowledgeAnswer,
  KnowledgeDocument,
  LifecycleStage,
  Order,
  Quotation,
  RFQ,
  RFQCosting,
  RFQSummary,
  SearchResult,
  TokenResponse,
  User,
  WhatsAppContact,
  WhatsAppConversation,
  WhatsAppStatus,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000/api/v1";

const TOKEN_KEY = "raiseiq.token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

/**
 * An error carrying the backend's own message.
 *
 * The API returns one shape for every failure - {error: {code, message,
 * details}} - so the message it provides is already written for a user. We
 * show that rather than inventing our own, which keeps the wording consistent
 * and stops the UI from guessing what went wrong.
 */
export class ApiError extends Error {
  code: string;
  status: number;
  details: string[];

  constructor(message: string, code: string, status: number, details: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
  query?: Record<string, string | number | boolean | undefined | null>;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, formData, query } = options;

  const url = new URL(`${API_BASE}${path}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }

  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(url.toString(), {
      method,
      headers,
      body: formData ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    // The request never reached the server: wrong URL, backend not running,
    // or no network. Say that plainly instead of showing "Failed to fetch".
    throw new ApiError(
      `Could not reach the RaiseIQ server at ${API_BASE}. Check that the backend is running.`,
      "network_error",
      0,
    );
  }

  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    if (!response.ok) {
      throw new ApiError(
        `The server returned an unexpected response (${response.status}).`,
        "unexpected_response",
        response.status,
      );
    }
    return (await response.blob()) as T;
  }

  const payload = await response.json();

  if (!response.ok) {
    const error = payload?.error ?? {};
    // A 401 means the session is gone; clear it so the app redirects to login
    // rather than repeatedly retrying with a dead token.
    if (response.status === 401) setToken(null);
    throw new ApiError(
      error.message ?? "Something went wrong.",
      error.code ?? "unknown_error",
      response.status,
      error.details ?? [],
    );
  }

  return payload as T;
}

/** Fetch a PDF as an object URL the browser can open. */
export async function fetchPdf(path: string): Promise<string> {
  const token = getToken();
  const response = await fetch(`${API_BASE}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    throw new ApiError("The document could not be generated.", "pdf_error", response.status);
  }
  return URL.createObjectURL(await response.blob());
}

export const api = {
  health: () => request<Health>("/health"),

  auth: {
    login: (email: string, password: string) =>
      request<TokenResponse>("/auth/login", { method: "POST", body: { email, password } }),
    me: () => request<User>("/auth/me"),
    changePassword: (current_password: string, new_password: string) =>
      request<User>("/auth/change-password", {
        method: "POST",
        body: { current_password, new_password },
      }),
  },

  users: {
    list: () => request<User[]>("/users"),
    create: (payload: {
      email: string;
      full_name: string;
      password: string;
      role: string;
    }) => request<User>("/users", { method: "POST", body: payload }),
    update: (id: number, payload: Record<string, unknown>) =>
      request<User>(`/users/${id}`, { method: "PATCH", body: payload }),
  },

  customers: {
    list: (query?: { search?: string; is_active?: boolean }) =>
      request<Customer[]>("/customers", { query }),
    get: (id: number) => request<Customer>(`/customers/${id}`),
    history: (id: number) => request<CustomerHistory>(`/customers/${id}/history`),
    create: (payload: Record<string, unknown>) =>
      request<Customer>("/customers", { method: "POST", body: payload }),
    update: (id: number, payload: Record<string, unknown>) =>
      request<Customer>(`/customers/${id}`, { method: "PATCH", body: payload }),
    deactivate: (id: number) =>
      request<Customer>(`/customers/${id}`, { method: "DELETE" }),
  },

  rfqs: {
    list: (query?: { status?: string; search?: string; customer_id?: number }) =>
      request<RFQSummary[]>("/rfqs", { query }),
    get: (id: number) => request<RFQ>(`/rfqs/${id}`),
    create: (payload: Record<string, unknown>) =>
      request<RFQ>("/rfqs", { method: "POST", body: payload }),
    upload: (file: File, customerId?: number) => {
      const formData = new FormData();
      formData.append("file", file);
      if (customerId) formData.append("customer_id", String(customerId));
      return request<{ rfq: RFQ; extracted_characters: number; extraction_note: string | null }>(
        "/rfqs/upload",
        { method: "POST", formData },
      );
    },
    extract: (id: number) => request<RFQ>(`/rfqs/${id}/extract`, { method: "POST" }),
    review: (id: number, payload: Record<string, unknown>) =>
      request<RFQ>(`/rfqs/${id}/review`, { method: "PATCH", body: payload }),
    update: (id: number, payload: Record<string, unknown>) =>
      request<RFQ>(`/rfqs/${id}`, { method: "PATCH", body: payload }),
    feasibility: (id: number) =>
      request<Feasibility[]>(`/rfqs/${id}/feasibility`, { method: "POST" }),
    costing: (id: number, payload: Record<string, unknown>) =>
      request<RFQCosting>(`/rfqs/${id}/costing`, { method: "POST", body: payload }),
    lifecycle: (id: number) =>
      request<{ rfq_id: number; rfq_number: string; stages: LifecycleStage[] }>(
        `/rfqs/${id}/lifecycle`,
      ),
    audit: (id: number) =>
      request<
        {
          id: number;
          action: string;
          user_email: string | null;
          field_name: string | null;
          old_value: string | null;
          new_value: string | null;
          summary: string | null;
          created_at: string;
        }[]
      >(`/rfqs/${id}/audit`),
  },

  quotations: {
    list: (query?: { status?: string }) => request<Quotation[]>("/quotations", { query }),
    get: (id: number) => request<Quotation>(`/quotations/${id}`),
    create: (payload: Record<string, unknown>) =>
      request<Quotation>("/quotations", { method: "POST", body: payload }),
    approve: (id: number, payload: Record<string, unknown>) =>
      request<Quotation>(`/quotations/${id}/approve`, { method: "POST", body: payload }),
    reject: (id: number, payload: Record<string, unknown>) =>
      request<Quotation>(`/quotations/${id}/reject`, { method: "POST", body: payload }),
    markSent: (id: number) =>
      request<Quotation>(`/quotations/${id}/mark-sent`, { method: "POST" }),
    pdfUrl: (id: number) => fetchPdf(`/quotations/${id}/pdf`),
    convertToOrder: (id: number, payload: Record<string, unknown>) =>
      request<Order>(`/quotations/${id}/convert-to-order`, { method: "POST", body: payload }),
  },

  orders: {
    list: (query?: { status?: string }) => request<Order[]>("/orders", { query }),
    get: (id: number) => request<Order>(`/orders/${id}`),
    update: (id: number, payload: Record<string, unknown>) =>
      request<Order>(`/orders/${id}`, { method: "PATCH", body: payload }),
    jobs: (id: number) => request<JobCard[]>(`/orders/${id}/jobs`),
    createJobCard: (id: number, payload: Record<string, unknown>) =>
      request<JobCard>(`/orders/${id}/job-card`, { method: "POST", body: payload }),
  },

  jobs: {
    pdfUrl: (id: number) => fetchPdf(`/jobs/${id}/pdf`),
  },

  inventory: {
    list: (query?: { material_code?: string; shape?: string }) =>
      request<InventoryItem[]>("/inventory", { query }),
    availability: (query: {
      material_code: string;
      shape: string;
      required_kg: number;
      size_mm?: number;
    }) => request<Availability>("/inventory/availability", { query }),
    create: (payload: Record<string, unknown>) =>
      request<InventoryItem>("/inventory", { method: "POST", body: payload }),
    reserve: (id: number, weight_kg: number) =>
      request<InventoryItem>(`/inventory/${id}/reserve`, {
        method: "POST",
        body: { weight_kg },
      }),
    release: (id: number, weight_kg: number) =>
      request<InventoryItem>(`/inventory/${id}/release`, {
        method: "POST",
        body: { weight_kg },
      }),
  },

  capabilities: {
    list: () => request<Capability[]>("/capabilities"),
    update: (id: number, payload: Record<string, unknown>) =>
      request<Capability>(`/capabilities/${id}`, { method: "PATCH", body: payload }),
  },

  knowledge: {
    documents: () => request<KnowledgeDocument[]>("/knowledge/documents"),
    addDocument: (payload: { title: string; doc_type?: string; content: string }) =>
      request<KnowledgeDocument>("/knowledge/documents", { method: "POST", body: payload }),
    deleteDocument: (id: number) =>
      request<void>(`/knowledge/documents/${id}`, { method: "DELETE" }),
    ask: (question: string) =>
      request<KnowledgeAnswer>("/knowledge/ask", { method: "POST", body: { question } }),
  },

  whatsapp: {
    status: () => request<WhatsAppStatus>("/whatsapp/status"),
    contacts: () => request<WhatsAppContact[]>("/whatsapp/contacts"),
    conversation: (id: number) =>
      request<WhatsAppConversation>(`/whatsapp/contacts/${id}`),
    send: (id: number, body: string) =>
      request<{ id: number }>(`/whatsapp/contacts/${id}/send`, {
        method: "POST",
        body: { body },
      }),
    linkCustomer: (id: number, customer_id: number | null) =>
      request<WhatsAppContact>(`/whatsapp/contacts/${id}/customer`, {
        method: "PATCH",
        body: { customer_id },
      }),
    setBlocked: (id: number, is_blocked: boolean) =>
      request<WhatsAppContact>(`/whatsapp/contacts/${id}/block`, {
        method: "PATCH",
        body: { is_blocked },
      }),
  },

  dashboard: () => request<Dashboard>("/dashboard"),

  search: (q: string) =>
    request<{ query: string; results: SearchResult[]; total: number }>("/search", {
      query: { q },
    }),

  engineering: {
    materials: () =>
      request<
        { code: string; name: string; density_g_per_cm3: number; family: string; aliases: string[] }[]
      >("/engineering/materials"),
    weight: (payload: Record<string, unknown>) =>
      request<{
        shape: string;
        density_g_per_cm3: number;
        density_source: string;
        section_area_mm2: number;
        kg_per_metre: number;
        length_mm: number;
        weight_per_piece_kg: number;
        quantity_pieces: number;
        total_weight_kg: number;
        dimensions_mm: Record<string, number>;
        note: string;
      }>("/engineering/weight", { method: "POST", body: payload }),
  },
};
