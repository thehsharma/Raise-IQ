/**
 * Types mirroring the backend's API schemas.
 *
 * Hand-written rather than generated, because the surface is small and an
 * explicit type is easier for a beginner to read than a generated one. If the
 * API grows much further, generating these from the OpenAPI schema would be
 * the right move.
 */

export type UserRole =
  | "admin"
  | "sales"
  | "costing"
  | "management"
  | "production"
  | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export type RFQStatus =
  | "draft"
  | "processing"
  | "needs_review"
  | "ready_for_costing"
  | "quoted"
  | "won"
  | "lost"
  | "cancelled";

export type RFQSource =
  | "text"
  | "email"
  | "pdf"
  | "image"
  | "whatsapp"
  | "spreadsheet";

export type ValidationStatus = "unreviewed" | "confirmed" | "corrected" | "rejected";

export interface Customer {
  id: number;
  company_name: string;
  contact_person: string | null;
  phone: string | null;
  email: string | null;
  billing_address: string | null;
  delivery_address: string | null;
  gst_number: string | null;
  payment_terms: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CustomerHistory {
  customer: Customer;
  total_rfqs: number;
  total_quotations: number;
  total_orders: number;
  total_order_value: number;
  recent_rfqs: { id: number; rfq_number: string; status: string; created_at: string }[];
}

export interface RFQItem {
  id: number;
  line_number: number;
  material_grade: string | null;
  standard: string | null;
  equivalent_grade: string | null;
  shape: string | null;
  diameter_mm: number | null;
  width_mm: number | null;
  thickness_mm: number | null;
  across_flats_mm: number | null;
  length_mm: number | null;
  tolerance: string | null;
  straightness: string | null;
  surface_finish: string | null;
  hardness: string | null;
  heat_treatment: string | null;
  testing_requirements: string | null;
  certification_requirements: string | null;
  quantity: number | null;
  quantity_unit: string | null;
  quantity_kg: number | null;
  packaging_requirements: string | null;
  delivery_location: string | null;
  requested_delivery_date: string | null;
  customer_notes: string | null;
}

export interface ExtractedField {
  id: number;
  field_name: string;
  extracted_value: string | null;
  confidence: number | null;
  source_snippet: string | null;
  validation_status: ValidationStatus;
  corrected_value: string | null;
  final_value: string | null;
}

export interface Extraction {
  id: number;
  mode: string;
  model_used: string | null;
  overall_confidence: number | null;
  missing_fields: string[];
  ambiguities: string[];
  processing_ms: number | null;
  error_message: string | null;
  created_at: string;
  fields: ExtractedField[];
}

export interface RFQ {
  id: number;
  rfq_number: string;
  status: RFQStatus;
  source_type: RFQSource;
  source_filename: string | null;
  raw_text: string | null;
  customer_id: number | null;
  customer_name: string | null;
  assigned_user_id: number | null;
  created_by_id: number | null;
  created_at: string;
  updated_at: string;
  items: RFQItem[];
  latest_extraction: Extraction | null;
  allowed_next_statuses: RFQStatus[];
}

export interface RFQSummary {
  id: number;
  rfq_number: string;
  status: RFQStatus;
  source_type: RFQSource;
  customer_id: number | null;
  customer_name: string | null;
  item_count: number;
  created_at: string;
  updated_at: string;
}

export type FeasibilityVerdict =
  | "feasible"
  | "feasible_with_conditions"
  | "management_review_required"
  | "not_feasible";

export interface Availability {
  required_kg: number;
  available_kg: number;
  reserved_kg: number;
  usable_kg: number;
  shortage_kg: number;
  purchase_required: boolean;
  matching_locations: string[];
  note: string;
  is_demo_data: boolean;
}

export interface Feasibility {
  rfq_item_id: number;
  verdict: FeasibilityVerdict;
  is_quotable: boolean;
  checks: { name: string; passed: boolean; verdict: FeasibilityVerdict; message: string }[];
  reasons: string[];
  warnings: string[];
  required_actions: string[];
  assumptions: string[];
  inventory: Availability;
}

export interface LineCosting {
  rfq_item_id: number;
  line_number: number;
  description: string;
  finished_weight_kg: number;
  raw_material_required_kg: number;
  total_cost: number;
  cost_per_kg: number;
  net_selling_price: number;
  selling_rate_per_kg: number;
  gross_profit: number;
  gross_margin_percent: number;
  markup_on_cost_percent: number;
  tax_amount: number;
  quotation_value: number;
  warnings: string[];
  notes: string[];
}

export interface RFQCosting {
  rfq_id: number;
  rfq_number: string;
  lines: LineCosting[];
  total_value: number;
  total_cost: number;
  overall_margin_percent: number;
  approval_required: boolean;
  approval_reasons: string[];
  approval_warnings: string[];
}

export type QuotationStatus =
  | "draft"
  | "pending_approval"
  | "approved"
  | "sent"
  | "accepted"
  | "rejected"
  | "expired";

export interface QuotationItem {
  id: number;
  line_number: number;
  description: string;
  material_grade: string | null;
  size_description: string | null;
  tolerance: string | null;
  length_mm: number | null;
  quantity_kg: number;
  rate_per_kg: number;
  amount: number;
}

export interface Quotation {
  id: number;
  quotation_number: string;
  status: QuotationStatus;
  rfq_id: number | null;
  customer_id: number;
  customer_name: string | null;
  quotation_date: string;
  valid_until: string | null;
  subtotal: number;
  tax_amount: number;
  total_value: number;
  total_cost: number;
  gross_margin_percent: number;
  delivery_terms: string | null;
  payment_terms: string | null;
  freight_terms: string | null;
  notes: string | null;
  approved_by_id: number | null;
  approved_by_name: string | null;
  approved_at: string | null;
  sent_at: string | null;
  created_at: string;
  items: QuotationItem[];
  approval_required: boolean;
  approval_reasons: string[];
  approval_warnings: string[];
}

export type OrderStatus =
  | "confirmed"
  | "in_production"
  | "ready_to_dispatch"
  | "dispatched"
  | "completed"
  | "cancelled";

export interface Order {
  id: number;
  order_number: string;
  quotation_id: number;
  quotation_number: string | null;
  customer_id: number;
  customer_name: string | null;
  customer_po_number: string | null;
  order_date: string;
  required_delivery_date: string | null;
  order_value: number;
  status: OrderStatus;
  notes: string | null;
  created_at: string;
}

export type JobStatus = "planned" | "released" | "in_progress" | "completed" | "on_hold";

export interface JobCard {
  id: number;
  job_number: string;
  order_id: number;
  order_number: string | null;
  material_grade: string | null;
  raw_material_description: string | null;
  final_dimensions: string | null;
  tolerance: string | null;
  quantity_kg: number | null;
  process_route: string | null;
  planned_input_kg: number | null;
  planned_output_kg: number | null;
  quality_checkpoints: string | null;
  testing_requirements: string | null;
  packaging_instructions: string | null;
  planned_start: string | null;
  planned_completion: string | null;
  assigned_machine: string | null;
  operator_notes: string | null;
  status: JobStatus;
  created_at: string;
}

export interface InventoryItem {
  id: number;
  material_code: string;
  shape: string;
  size_mm: number;
  length_mm: number | null;
  available_weight_kg: number;
  reserved_weight_kg: number;
  usable_weight_kg: number;
  location: string | null;
  is_demo_data: boolean;
  updated_at: string;
}

export interface Capability {
  id: number;
  shape: string;
  min_size_mm: number;
  max_size_mm: number;
  min_length_mm: number | null;
  max_length_mm: number | null;
  tolerance_grades: string | null;
  available_processes: string | null;
  supported_families: string | null;
  standard_lead_time_days: number | null;
  is_demo_data: boolean;
  is_active: boolean;
  notes: string | null;
}

export interface Dashboard {
  total_rfqs: number;
  rfqs_awaiting_review: number;
  rfqs_ready_for_costing: number;
  quotations_total: number;
  quotations_pending_approval: number;
  quotations_sent: number;
  orders_total: number;
  orders_in_production: number;
  conversion_rate_percent: number;
  total_quoted_value: number;
  total_order_value: number;
  average_margin_percent: number;
  average_quotation_value: number;
  rfq_status_breakdown: { status: string; count: number }[];
  top_grades: { name: string; count: number; value: number }[];
  top_customers: { name: string; count: number; value: number }[];
  inventory_shortage_count: number;
  contains_demo_data: boolean;
  data_note: string;
}

export interface KnowledgeDocument {
  id: number;
  title: string;
  doc_type: string | null;
  filename: string | null;
  is_demo_data: boolean;
  created_at: string;
  character_count: number;
}

export interface Citation {
  document_id: number;
  document_title: string;
  doc_type: string | null;
  excerpt: string;
  score: number;
  matched_terms: string[];
}

export interface KnowledgeAnswer {
  question: string;
  answered: boolean;
  answer: string;
  citations: Citation[];
  mode: string;
  confidence: number;
  notes: string[];
}

export interface SearchResult {
  entity_type: string;
  entity_id: number;
  reference: string;
  title: string;
  subtitle: string | null;
  status: string | null;
}

export interface LifecycleStage {
  stage: string;
  reference: string | null;
  status: string | null;
  occurred_at: string | null;
  detail: string | null;
  complete: boolean;
}

export interface Health {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  ai_mode: string;
}

export type MessageDirection = "inbound" | "outbound";
export type MessageStatus =
  | "received"
  | "queued"
  | "sent"
  | "delivered"
  | "read"
  | "failed";
export type WhatsAppMessageType =
  | "text"
  | "image"
  | "document"
  | "audio"
  | "unsupported";

export interface WhatsAppMessage {
  id: number;
  wa_message_id: string | null;
  direction: MessageDirection;
  message_type: WhatsAppMessageType;
  status: MessageStatus;
  body: string | null;
  media_mime_type: string | null;
  rfq_id: number | null;
  rfq_number: string | null;
  error_message: string | null;
  created_at: string;
}

export interface WhatsAppContact {
  id: number;
  wa_id: string;
  phone_number: string | null;
  display_name: string | null;
  customer_id: number | null;
  customer_name: string | null;
  is_blocked: boolean;
  last_inbound_at: string | null;
  last_outbound_at: string | null;
  /** Whether WhatsApp's 24-hour reply window is still open. */
  can_reply: boolean;
  message_count: number;
  notes: string | null;
  created_at: string;
}

export interface WhatsAppConversation {
  contact: WhatsAppContact;
  messages: WhatsAppMessage[];
}

export interface WhatsAppStatus {
  enabled: boolean;
  mode: string;
  configured: boolean;
  webhook_path: string;
  session_window_hours: number;
  note: string;
}
