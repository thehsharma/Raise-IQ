"""Knowledge base, dashboard and search schemas (Modules N, O and P)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    doc_type: str | None = Field(default=None, max_length=64)
    content: str = Field(min_length=1, max_length=500_000)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    doc_type: str | None
    filename: str | None
    is_demo_data: bool
    created_at: datetime
    character_count: int = 0


class CitationResponse(BaseModel):
    document_id: int
    document_title: str
    doc_type: str | None
    excerpt: str
    score: float
    matched_terms: list[str]


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    limit: int = Field(default=4, ge=1, le=10)


class AskResponse(BaseModel):
    """An answer that always shows where it came from."""

    question: str
    answered: bool
    answer: str
    citations: list[CitationResponse]
    mode: str
    confidence: float
    notes: list[str]


# ---------------------------------------------------------------------------
# Dashboard (Module O)
# ---------------------------------------------------------------------------

class StatusCount(BaseModel):
    status: str
    count: int


class NamedTotal(BaseModel):
    name: str
    count: int
    value: float = 0.0


class DashboardResponse(BaseModel):
    """Headline numbers for the dashboard.

    ``contains_demo_data`` is deliberately prominent: a dashboard is the most
    screenshot-able screen in any product, and a chart of invented numbers is
    the easiest thing in the world to mistake for a real result.
    """

    total_rfqs: int
    rfqs_awaiting_review: int
    rfqs_ready_for_costing: int
    quotations_total: int
    quotations_pending_approval: int
    quotations_sent: int
    orders_total: int
    orders_in_production: int

    conversion_rate_percent: float
    total_quoted_value: float
    total_order_value: float
    average_margin_percent: float
    average_quotation_value: float

    rfq_status_breakdown: list[StatusCount]
    top_grades: list[NamedTotal]
    top_customers: list[NamedTotal]
    inventory_shortage_count: int

    contains_demo_data: bool
    data_note: str


# ---------------------------------------------------------------------------
# Global search (Module P)
# ---------------------------------------------------------------------------

class SearchResult(BaseModel):
    entity_type: str
    entity_id: int
    reference: str
    title: str
    subtitle: str | None = None
    status: str | None = None


class GlobalSearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total: int


class LifecycleStage(BaseModel):
    """One step of an enquiry's journey, for the timeline view."""

    stage: str
    reference: str | None = None
    status: str | None = None
    occurred_at: datetime | None = None
    detail: str | None = None
    complete: bool = False


class LifecycleResponse(BaseModel):
    rfq_id: int
    rfq_number: str
    stages: list[LifecycleStage]
