"""RFQ intake, line items and AI extraction records (Modules C and D)."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ExtractionMode, RFQSource, RFQStatus, ValidationStatus

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.user import User


class RFQ(Base, TimestampMixin):
    """One customer enquiry, whatever format it arrived in."""

    __tablename__ = "rfqs"

    id: Mapped[int] = mapped_column(primary_key=True)
    rfq_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)

    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), index=True)
    customer: Mapped["Customer | None"] = relationship(back_populates="rfqs")

    source_type: Mapped[RFQSource] = mapped_column(
        SAEnum(RFQSource, native_enum=False, length=32), nullable=False
    )
    #: Original filename for uploads. Sanitised before it is stored.
    source_filename: Mapped[str | None] = mapped_column(String(255))
    #: Path on disk for an uploaded file. Files live outside the repository.
    stored_path: Mapped[str | None] = mapped_column(String(512))
    #: The enquiry text - typed in, or extracted from the uploaded document.
    raw_text: Mapped[str | None] = mapped_column(Text)

    status: Mapped[RFQStatus] = mapped_column(
        SAEnum(RFQStatus, native_enum=False, length=32),
        default=RFQStatus.DRAFT,
        nullable=False,
        index=True,
    )

    assigned_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    assigned_user: Mapped["User | None"] = relationship(foreign_keys=[assigned_user_id])
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])

    items: Mapped[list["RFQItem"]] = relationship(
        back_populates="rfq", cascade="all, delete-orphan", order_by="RFQItem.line_number"
    )
    extractions: Mapped[list["ExtractionResult"]] = relationship(
        back_populates="rfq", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RFQ {self.rfq_number} ({self.status.value})>"


class RFQItem(Base, TimestampMixin):
    """One line of a technical specification.

    These are typed columns rather than a JSON blob, because the feasibility
    engine and the costing engine both need to query and compare them. A JSON
    column would make "find every enquiry for EN8 above 50 mm" impossible to
    index.

    Almost every field is nullable on purpose: a real enquiry rarely states
    everything, and an empty field that is flagged for review is far safer than
    a plausible guess.
    """

    __tablename__ = "rfq_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    rfq_id: Mapped[int] = mapped_column(ForeignKey("rfqs.id"), index=True, nullable=False)
    rfq: Mapped["RFQ"] = relationship(back_populates="items")
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Material
    material_grade: Mapped[str | None] = mapped_column(String(64), index=True)
    standard: Mapped[str | None] = mapped_column(String(64))
    equivalent_grade: Mapped[str | None] = mapped_column(String(64))

    # Geometry
    shape: Mapped[str | None] = mapped_column(String(32), index=True)
    diameter_mm: Mapped[float | None] = mapped_column(Float)
    width_mm: Mapped[float | None] = mapped_column(Float)
    thickness_mm: Mapped[float | None] = mapped_column(Float)
    across_flats_mm: Mapped[float | None] = mapped_column(Float)
    length_mm: Mapped[float | None] = mapped_column(Float)

    # Quality
    tolerance: Mapped[str | None] = mapped_column(String(32))
    straightness: Mapped[str | None] = mapped_column(String(64))
    surface_finish: Mapped[str | None] = mapped_column(String(64))
    hardness: Mapped[str | None] = mapped_column(String(64))
    heat_treatment: Mapped[str | None] = mapped_column(String(64))
    testing_requirements: Mapped[str | None] = mapped_column(Text)
    certification_requirements: Mapped[str | None] = mapped_column(Text)

    # Commercial
    quantity: Mapped[float | None] = mapped_column(Float)
    quantity_unit: Mapped[str | None] = mapped_column(String(16))
    #: Quantity converted to kilograms, so every downstream engine works in one
    #: unit. Null when the enquiry gave pieces without a length.
    quantity_kg: Mapped[float | None] = mapped_column(Float)
    packaging_requirements: Mapped[str | None] = mapped_column(Text)
    delivery_location: Mapped[str | None] = mapped_column(String(255))
    requested_delivery_date: Mapped[date | None] = mapped_column(Date)
    customer_notes: Mapped[str | None] = mapped_column(Text)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RFQItem {self.material_grade} {self.shape} {self.diameter_mm}>"


class ExtractionResult(Base, TimestampMixin):
    """One run of the AI extractor over one RFQ.

    Kept as history rather than overwritten: if the model is changed or
    re-prompted, the previous attempt is still on record. That is what makes it
    possible to answer "why did it say that?" three months later.
    """

    __tablename__ = "extraction_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    rfq_id: Mapped[int] = mapped_column(ForeignKey("rfqs.id"), index=True, nullable=False)
    rfq: Mapped["RFQ"] = relationship(back_populates="extractions")

    mode: Mapped[ExtractionMode] = mapped_column(
        SAEnum(ExtractionMode, native_enum=False, length=16), nullable=False
    )
    model_used: Mapped[str | None] = mapped_column(String(128))
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    #: Fields the enquiry did not state. Drives the "missing information" panel.
    missing_fields: Mapped[str | None] = mapped_column(Text)
    #: Things the extractor was unsure about and a human must settle.
    ambiguities: Mapped[str | None] = mapped_column(Text)
    processing_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)

    fields: Mapped[list["ExtractedField"]] = relationship(
        back_populates="extraction", cascade="all, delete-orphan"
    )


class ExtractedField(Base, TimestampMixin):
    """One field the AI pulled out, with its evidence and review state.

    This is the table that makes the AI auditable. Every value carries:

    - what the model said,
    - how confident it was,
    - the exact snippet of the customer's document it came from,
    - whether a human confirmed, corrected or rejected it.

    Without the source snippet a reviewer has to re-read the whole document to
    check one number, and in practice nobody does.
    """

    __tablename__ = "extracted_fields"

    id: Mapped[int] = mapped_column(primary_key=True)
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("extraction_results.id"), index=True, nullable=False
    )
    extraction: Mapped["ExtractionResult"] = relationship(back_populates="fields")
    rfq_item_id: Mapped[int | None] = mapped_column(ForeignKey("rfq_items.id"))

    field_name: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_value: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    source_snippet: Mapped[str | None] = mapped_column(Text)

    validation_status: Mapped[ValidationStatus] = mapped_column(
        SAEnum(ValidationStatus, native_enum=False, length=16),
        default=ValidationStatus.UNREVIEWED,
        nullable=False,
    )
    corrected_value: Mapped[str | None] = mapped_column(Text)
    corrected_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def final_value(self) -> str | None:
        """What the business should actually use: the human's word over the AI's."""
        return self.corrected_value if self.corrected_value is not None else self.extracted_value
