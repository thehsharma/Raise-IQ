"""Costing, quotation, order and job card schemas (Modules H, I, J, K, L)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import JobStatus, OrderStatus, QuotationStatus


# ---------------------------------------------------------------------------
# Costing an RFQ line
# ---------------------------------------------------------------------------

class RFQCostingRequest(BaseModel):
    """Commercial inputs applied to every line of an enquiry.

    The raw material rate is optional: if omitted it is taken from the rate
    master for that grade. Anything the costing engine rejects as impossible is
    rejected here too, because the engine remains the single source of truth.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "process_yield_percent": 92,
                "process_rate_per_kg": 8,
                "setup_cost": 5000,
                "freight_cost": 12000,
                "overhead_percent": 5,
                "target_gross_margin_percent": 18,
                "tax_percent": 18,
            }
        }
    )

    process_yield_percent: float = 100
    raw_material_rate_per_kg: float | None = None
    process_rate_per_kg: float = 0
    setup_cost: float = 0
    machine_conversion_cost: float = 0
    subcontract_cost: float = 0
    testing_cost: float = 0
    packaging_cost: float = 0
    freight_cost: float = 0
    overhead_percent: float = 0
    target_gross_margin_percent: float = 0
    discount_percent: float = 0
    tax_percent: float = 0


class LineCostingResponse(BaseModel):
    """The costed result for one enquiry line."""

    rfq_item_id: int
    line_number: int
    description: str

    finished_weight_kg: float
    raw_material_required_kg: float
    total_cost: float
    cost_per_kg: float
    net_selling_price: float
    selling_rate_per_kg: float
    gross_profit: float
    gross_margin_percent: float
    markup_on_cost_percent: float
    tax_amount: float
    quotation_value: float

    warnings: list[str]
    notes: list[str]


class RFQCostingResponse(BaseModel):
    rfq_id: int
    rfq_number: str
    lines: list[LineCostingResponse]
    total_value: float
    total_cost: float
    overall_margin_percent: float
    approval_required: bool
    approval_reasons: list[str]
    approval_warnings: list[str]


# ---------------------------------------------------------------------------
# Quotations
# ---------------------------------------------------------------------------

class QuotationCreate(BaseModel):
    rfq_id: int
    delivery_terms: str | None = Field(default=None, max_length=255)
    payment_terms: str | None = Field(default=None, max_length=255)
    freight_terms: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    validity_days: int | None = Field(default=None, ge=1, le=365)


class QuotationItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    line_number: int
    description: str
    material_grade: str | None
    size_description: str | None
    tolerance: str | None
    length_mm: float | None
    quantity_kg: float
    rate_per_kg: float
    amount: float


class QuotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quotation_number: str
    status: QuotationStatus
    rfq_id: int | None
    customer_id: int
    customer_name: str | None = None
    quotation_date: date
    valid_until: date | None

    subtotal: float
    tax_amount: float
    total_value: float
    total_cost: float
    gross_margin_percent: float

    delivery_terms: str | None
    payment_terms: str | None
    freight_terms: str | None
    notes: str | None

    approved_by_id: int | None
    approved_by_name: str | None = None
    approved_at: datetime | None
    sent_at: datetime | None
    created_at: datetime

    items: list[QuotationItemResponse] = Field(default_factory=list)
    #: Why this quotation needs sign-off, if it does.
    approval_required: bool = False
    approval_reasons: list[str] = Field(default_factory=list)
    approval_warnings: list[str] = Field(default_factory=list)


class ApprovalDecisionRequest(BaseModel):
    notes: str | None = None
    #: Management may approve at a different value than was proposed.
    approved_price: float | None = Field(default=None, gt=0)


# ---------------------------------------------------------------------------
# Orders and job cards
# ---------------------------------------------------------------------------

class OrderCreate(BaseModel):
    customer_po_number: str | None = Field(default=None, max_length=64)
    required_delivery_date: date | None = None
    notes: str | None = None


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    quotation_id: int
    quotation_number: str | None = None
    customer_id: int
    customer_name: str | None = None
    customer_po_number: str | None
    order_date: date
    required_delivery_date: date | None
    order_value: float
    status: OrderStatus
    notes: str | None
    created_at: datetime


class OrderUpdate(BaseModel):
    status: OrderStatus | None = None
    customer_po_number: str | None = Field(default=None, max_length=64)
    required_delivery_date: date | None = None
    notes: str | None = None


class JobCardCreate(BaseModel):
    """Most fields are filled in from the order; these are the planning inputs."""

    process_route: str | None = None
    planned_start: date | None = None
    planned_completion: date | None = None
    assigned_machine: str | None = Field(default=None, max_length=128)
    quality_checkpoints: str | None = None
    packaging_instructions: str | None = None
    operator_notes: str | None = None
    #: Expected yield, used to compute the planned input weight.
    process_yield_percent: float = Field(default=100, gt=0, le=100)


class JobCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_number: str
    order_id: int
    order_number: str | None = None
    material_grade: str | None
    raw_material_description: str | None
    final_dimensions: str | None
    tolerance: str | None
    quantity_kg: float | None
    process_route: str | None
    planned_input_kg: float | None
    planned_output_kg: float | None
    quality_checkpoints: str | None
    testing_requirements: str | None
    packaging_instructions: str | None
    planned_start: date | None
    planned_completion: date | None
    assigned_machine: str | None
    operator_notes: str | None
    status: JobStatus
    created_at: datetime
