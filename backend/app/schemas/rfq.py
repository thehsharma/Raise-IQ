"""RFQ intake and review schemas (Modules C and D)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RFQSource, RFQStatus, ValidationStatus


class RFQItemBase(BaseModel):
    """One technical line of an enquiry.

    Every field is optional. A real enquiry rarely states everything, and an
    empty field that gets flagged for review is far safer than a guess.
    """

    material_grade: str | None = Field(default=None, max_length=64)
    standard: str | None = Field(default=None, max_length=64)
    equivalent_grade: str | None = Field(default=None, max_length=64)

    shape: str | None = Field(default=None, max_length=32)
    diameter_mm: float | None = Field(default=None, gt=0)
    width_mm: float | None = Field(default=None, gt=0)
    thickness_mm: float | None = Field(default=None, gt=0)
    across_flats_mm: float | None = Field(default=None, gt=0)
    length_mm: float | None = Field(default=None, gt=0)

    tolerance: str | None = Field(default=None, max_length=32)
    straightness: str | None = Field(default=None, max_length=64)
    surface_finish: str | None = Field(default=None, max_length=64)
    hardness: str | None = Field(default=None, max_length=64)
    heat_treatment: str | None = Field(default=None, max_length=64)
    testing_requirements: str | None = None
    certification_requirements: str | None = None

    quantity: float | None = Field(default=None, gt=0)
    quantity_unit: str | None = Field(default=None, max_length=16)
    quantity_kg: float | None = Field(default=None, gt=0)
    packaging_requirements: str | None = None
    delivery_location: str | None = Field(default=None, max_length=255)
    requested_delivery_date: date | None = None
    customer_notes: str | None = None


class RFQItemCreate(RFQItemBase):
    pass


class RFQItemResponse(RFQItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    line_number: int


class RFQCreate(BaseModel):
    """Create an enquiry from typed or pasted text."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "customer_id": 1,
                "source_type": "email",
                "raw_text": "Please quote EN8 round bar 28mm dia x 3 mtr, h9, 5 MT, "
                "delivery in 15 days to Faridabad.",
            }
        }
    )

    customer_id: int | None = None
    source_type: RFQSource = RFQSource.TEXT
    raw_text: str | None = Field(default=None, max_length=100_000)
    assigned_user_id: int | None = None
    items: list[RFQItemCreate] = Field(default_factory=list)


class RFQUpdate(BaseModel):
    customer_id: int | None = None
    assigned_user_id: int | None = None
    status: RFQStatus | None = None
    raw_text: str | None = Field(default=None, max_length=100_000)


class ExtractedFieldResponse(BaseModel):
    """One AI-extracted value together with its evidence."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    field_name: str
    extracted_value: str | None
    confidence: float | None
    source_snippet: str | None
    validation_status: ValidationStatus
    corrected_value: str | None
    final_value: str | None


class ExtractionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: str
    model_used: str | None
    overall_confidence: float | None
    missing_fields: list[str]
    ambiguities: list[str]
    processing_ms: int | None
    error_message: str | None
    created_at: datetime
    fields: list[ExtractedFieldResponse]


class RFQSummary(BaseModel):
    """Row shape for the RFQ list screen."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rfq_number: str
    status: RFQStatus
    source_type: RFQSource
    customer_id: int | None
    customer_name: str | None = None
    item_count: int = 0
    created_at: datetime
    updated_at: datetime


class RFQResponse(BaseModel):
    """Full enquiry detail."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    rfq_number: str
    status: RFQStatus
    source_type: RFQSource
    source_filename: str | None
    raw_text: str | None
    customer_id: int | None
    customer_name: str | None = None
    assigned_user_id: int | None
    created_by_id: int | None
    created_at: datetime
    updated_at: datetime
    items: list[RFQItemResponse] = Field(default_factory=list)
    latest_extraction: ExtractionResponse | None = None
    #: What this enquiry is allowed to do next, so the UI need not hard-code it.
    allowed_next_statuses: list[RFQStatus] = Field(default_factory=list)


class FieldReview(BaseModel):
    """A human's decision about one extracted field."""

    field_id: int
    validation_status: ValidationStatus
    corrected_value: str | None = None


class RFQReviewRequest(BaseModel):
    """Submit the human review of an extraction (Rule 2).

    ``apply_to_items`` writes the confirmed values onto the RFQ line so the
    costing and feasibility engines use human-approved numbers, never raw AI
    output.
    """

    field_reviews: list[FieldReview] = Field(default_factory=list)
    items: list[RFQItemCreate] = Field(default_factory=list)
    apply_to_items: bool = True
    mark_ready_for_costing: bool = False


class UploadResponse(BaseModel):
    """What came back from an uploaded enquiry document."""

    rfq: RFQResponse
    extracted_characters: int
    extraction_note: str | None = None
