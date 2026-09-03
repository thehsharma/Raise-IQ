"""All database models.

Importing them here means anything that imports ``app.models`` registers every
table on the shared ``Base.metadata`` - which is what Alembic needs in order to
see the whole schema when generating a migration.
"""

from app.models.base import Base, TimestampMixin, utcnow
from app.models.commercial import Approval, Costing, Quotation, QuotationItem
from app.models.customer import Customer
from app.models.enums import (
    ApprovalStatus,
    AuditAction,
    MessageDirection,
    MessageStatus,
    ExtractionMode,
    FeasibilityVerdict,
    JobStatus,
    OrderStatus,
    QuotationStatus,
    RFQSource,
    RFQStatus,
    UserRole,
    ValidationStatus,
    WhatsAppMessageType,
)
from app.models.master import InventoryItem, Material, MaterialRate, ProcessCapability
from app.models.production import Order, ProductionJob
from app.models.rfq import RFQ, ExtractedField, ExtractionResult, RFQItem
from app.models.system import AuditLog, KnowledgeDocument
from app.models.user import User
from app.models.whatsapp import WhatsAppContact, WhatsAppMessage

__all__ = [
    "Base", "TimestampMixin", "utcnow",
    "User", "UserRole",
    "Customer",
    "RFQ", "RFQItem", "ExtractionResult", "ExtractedField",
    "RFQSource", "RFQStatus", "ExtractionMode", "ValidationStatus", "FeasibilityVerdict",
    "Material", "MaterialRate", "ProcessCapability", "InventoryItem",
    "Costing", "Quotation", "QuotationItem", "Approval",
    "QuotationStatus", "ApprovalStatus",
    "Order", "ProductionJob", "OrderStatus", "JobStatus",
    "KnowledgeDocument", "AuditLog", "AuditAction",
    "WhatsAppContact", "WhatsAppMessage",
    "MessageDirection", "MessageStatus", "WhatsAppMessageType",
]
