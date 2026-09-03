"""Enumerations shared by the database models and the API schemas.

Defining these once means the database, the API and the frontend can never
disagree about what a valid status is.
"""

from __future__ import annotations

from enum import Enum


class UserRole(str, Enum):
    """Who can do what. Checked on every protected endpoint."""

    ADMIN = "admin"
    SALES = "sales"
    COSTING = "costing"
    MANAGEMENT = "management"
    PRODUCTION = "production"
    VIEWER = "viewer"


class RFQSource(str, Enum):
    """How the enquiry arrived."""

    TEXT = "text"
    EMAIL = "email"
    PDF = "pdf"
    IMAGE = "image"
    WHATSAPP = "whatsapp"
    SPREADSHEET = "spreadsheet"


class RFQStatus(str, Enum):
    """The lifecycle of an enquiry.

    The order matters: it is the path a real enquiry walks through the office.
    """

    DRAFT = "draft"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    READY_FOR_COSTING = "ready_for_costing"
    QUOTED = "quoted"
    WON = "won"
    LOST = "lost"
    CANCELLED = "cancelled"


class ExtractionMode(str, Enum):
    """Which engine produced an extraction. Recorded for auditability."""

    MOCK = "mock"
    LIVE = "live"
    MANUAL = "manual"


class ValidationStatus(str, Enum):
    """What a human decided about an AI-extracted field."""

    UNREVIEWED = "unreviewed"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    REJECTED = "rejected"


class FeasibilityVerdict(str, Enum):
    """The four possible answers from the manufacturing rule engine."""

    FEASIBLE = "feasible"
    FEASIBLE_WITH_CONDITIONS = "feasible_with_conditions"
    MANAGEMENT_REVIEW_REQUIRED = "management_review_required"
    NOT_FEASIBLE = "not_feasible"


class QuotationStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SENT = "sent"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class OrderStatus(str, Enum):
    CONFIRMED = "confirmed"
    IN_PRODUCTION = "in_production"
    READY_TO_DISPATCH = "ready_to_dispatch"
    DISPATCHED = "dispatched"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class JobStatus(str, Enum):
    PLANNED = "planned"
    RELEASED = "released"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"


class AuditAction(str, Enum):
    """Every action worth reconstructing later."""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    AI_EXTRACTION = "ai_extraction"
    MANUAL_CORRECTION = "manual_correction"
    COSTING_CALCULATED = "costing_calculated"
    RATE_CHANGED = "rate_changed"
    MARGIN_CHANGED = "margin_changed"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    STATUS_CHANGE = "status_change"
    ORDER_CONVERSION = "order_conversion"
    WHATSAPP_INBOUND = "whatsapp_inbound"
    WHATSAPP_OUTBOUND = "whatsapp_outbound"
    LOGIN = "login"


class MessageDirection(str, Enum):
    """Which way a WhatsApp message travelled."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"


class MessageStatus(str, Enum):
    """What happened to a message we tried to send."""

    RECEIVED = "received"
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


class WhatsAppMessageType(str, Enum):
    """The kinds of message RaiseIQ knows how to handle."""

    TEXT = "text"
    IMAGE = "image"
    DOCUMENT = "document"
    AUDIO = "audio"
    UNSUPPORTED = "unsupported"
