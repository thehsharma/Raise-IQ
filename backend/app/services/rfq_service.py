"""RFQ workflow: intake, extraction, normalisation and human review.

This is the seam between the AI layer and the deterministic engines. Everything
the model produces passes through here, gets normalised by tested code, and
waits for a person to confirm it before any price is calculated.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.core.errors import InvalidInputError
from app.domain import normalisation as norm
from app.domain.rfq_status import assert_transition
from app.models import (
    AuditAction,
    ExtractedField,
    ExtractionMode,
    ExtractionResult,
    RFQ,
    RFQItem,
    RFQSource,
    RFQStatus,
    User,
    ValidationStatus,
)
from app.services import audit
from app.services.ai import ExtractedItem, ExtractionResultBundle, get_extraction_provider
from app.services.numbering import next_rfq_number

#: Extracted field name -> the RFQItem column it populates.
FIELD_TO_COLUMN: dict[str, str] = {
    "material_grade": "material_grade",
    "standard": "standard",
    "equivalent_grade": "equivalent_grade",
    "shape": "shape",
    "diameter_mm": "diameter_mm",
    "width_mm": "width_mm",
    "thickness_mm": "thickness_mm",
    "across_flats_mm": "across_flats_mm",
    "length_mm": "length_mm",
    "tolerance": "tolerance",
    "straightness": "straightness",
    "quantity": "quantity",
    "quantity_unit": "quantity_unit",
    "surface_finish": "surface_finish",
    "hardness": "hardness",
    "heat_treatment": "heat_treatment",
    "testing_requirements": "testing_requirements",
    "certification_requirements": "certification_requirements",
    "packaging_requirements": "packaging_requirements",
    "delivery_location": "delivery_location",
    "requested_delivery_date": "requested_delivery_date",
    "customer_notes": "customer_notes",
}

_FLOAT_COLUMNS = {
    "diameter_mm", "width_mm", "thickness_mm", "across_flats_mm", "length_mm",
    "quantity", "quantity_kg",
}
_DATE_COLUMNS = {"requested_delivery_date"}


def create_rfq(
    db: Session,
    *,
    customer_id: int | None,
    source_type: RFQSource,
    raw_text: str | None,
    user: User | None,
    assigned_user_id: int | None = None,
    source_filename: str | None = None,
    stored_path: str | None = None,
) -> RFQ:
    """Create an enquiry record."""
    rfq = RFQ(
        rfq_number=next_rfq_number(db),
        customer_id=customer_id,
        source_type=source_type,
        raw_text=raw_text,
        source_filename=source_filename,
        stored_path=stored_path,
        status=RFQStatus.DRAFT,
        assigned_user_id=assigned_user_id,
        created_by_id=user.id if user else None,
    )
    db.add(rfq)
    db.flush()
    audit.record(
        db, action=AuditAction.CREATE, entity_type="rfq", entity_id=rfq.id, user=user,
        summary=f"Created {rfq.rfq_number} from {source_type.value}",
    )
    return rfq


def run_extraction(db: Session, rfq: RFQ, user: User | None) -> ExtractionResult:
    """Extract a specification from the enquiry and store it for review.

    The result is never applied straight to the RFQ line. It is stored with its
    confidence and source evidence, and the enquiry moves to 'needs review' so
    a person confirms it first. That is Rule 2 of the project, enforced here.
    """
    if not rfq.raw_text or not rfq.raw_text.strip():
        raise InvalidInputError(
            "This enquiry has no text to read. Type the enquiry in, or upload a "
            "document RaiseIQ can read."
        )

    if rfq.status is RFQStatus.DRAFT:
        rfq.status = RFQStatus.PROCESSING

    provider = get_extraction_provider()
    bundle: ExtractionResultBundle = provider.extract(rfq.raw_text)

    extraction = ExtractionResult(
        rfq_id=rfq.id,
        mode=ExtractionMode(bundle.mode),
        model_used=bundle.model_used,
        overall_confidence=bundle.overall_confidence,
        missing_fields="\n".join(bundle.missing_fields) or None,
        ambiguities="\n".join(bundle.output.ambiguities) or None,
        processing_ms=bundle.processing_ms,
        error_message=bundle.error_message,
    )
    db.add(extraction)
    db.flush()

    for index, extracted_item in enumerate(bundle.output.items, start=1):
        item = _ensure_item(db, rfq, index)
        for field_name in FIELD_TO_COLUMN:
            value = getattr(extracted_item, field_name, None)
            if value is None:
                continue
            db.add(
                ExtractedField(
                    extraction_id=extraction.id,
                    rfq_item_id=item.id,
                    field_name=field_name,
                    extracted_value=value.value,
                    confidence=value.confidence,
                    source_snippet=value.source_snippet,
                    validation_status=ValidationStatus.UNREVIEWED,
                )
            )

    rfq.status = RFQStatus.NEEDS_REVIEW
    audit.record(
        db, action=AuditAction.AI_EXTRACTION, entity_type="rfq", entity_id=rfq.id, user=user,
        summary=(
            f"Extraction ({bundle.mode}, {bundle.model_used}) - confidence "
            f"{bundle.overall_confidence}, {len(bundle.missing_fields)} field(s) missing"
        ),
    )
    db.flush()
    return extraction


def apply_review(
    db: Session,
    rfq: RFQ,
    *,
    field_reviews: list,
    items: list,
    apply_to_items: bool,
    mark_ready_for_costing: bool,
    user: User | None,
) -> RFQ:
    """Record a human's decisions about an extraction (Rule 2).

    Corrections are audited individually. That record is what makes it possible
    to measure later which fields the AI gets wrong most often - the single most
    useful input for improving it.
    """
    now = datetime.now(timezone.utc)

    for review in field_reviews:
        field = db.get(ExtractedField, review.field_id)
        if field is None:
            raise InvalidInputError(f"No extracted field with id {review.field_id}.")
        if field.extraction.rfq_id != rfq.id:
            raise InvalidInputError(
                f"Field {review.field_id} does not belong to {rfq.rfq_number}."
            )

        field.validation_status = review.validation_status
        if review.corrected_value is not None:
            old_value = field.extracted_value
            field.corrected_value = review.corrected_value
            field.corrected_by_id = user.id if user else None
            field.corrected_at = now
            audit.record(
                db, action=AuditAction.MANUAL_CORRECTION, entity_type="rfq_item",
                entity_id=field.rfq_item_id, user=user, field_name=field.field_name,
                old_value=old_value, new_value=review.corrected_value,
                summary=f"Corrected {field.field_name} on {rfq.rfq_number}",
            )

    if apply_to_items:
        _apply_confirmed_fields_to_items(db, rfq, user)

    for index, payload in enumerate(items, start=1):
        item = _ensure_item(db, rfq, index)
        _apply_payload_to_item(db, item, payload, user)

    if mark_ready_for_costing:
        assert_transition(rfq.status, RFQStatus.READY_FOR_COSTING)
        previous = rfq.status
        rfq.status = RFQStatus.READY_FOR_COSTING
        audit.record(
            db, action=AuditAction.STATUS_CHANGE, entity_type="rfq", entity_id=rfq.id,
            user=user, field_name="status", old_value=previous.value,
            new_value=rfq.status.value, summary="Review complete; ready for costing",
        )

    db.flush()
    return rfq


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

def _ensure_item(db: Session, rfq: RFQ, line_number: int) -> RFQItem:
    """Find or create the RFQ line for this line number."""
    for item in rfq.items:
        if item.line_number == line_number:
            return item
    item = RFQItem(rfq_id=rfq.id, line_number=line_number)
    db.add(item)
    db.flush()
    rfq.items.append(item)
    return item


def _apply_confirmed_fields_to_items(db: Session, rfq: RFQ, user: User | None) -> None:
    """Write reviewed values onto the RFQ lines.

    Only fields a human confirmed or corrected are applied. An unreviewed or
    rejected value never reaches the specification the engines work from.
    """
    if not rfq.extractions:
        return
    latest = max(rfq.extractions, key=lambda e: e.id)

    for field in latest.fields:
        if field.validation_status not in (
            ValidationStatus.CONFIRMED, ValidationStatus.CORRECTED
        ):
            continue
        item = db.get(RFQItem, field.rfq_item_id) if field.rfq_item_id else None
        if item is None:
            continue
        _set_column(item, field.field_name, field.final_value)


def _apply_payload_to_item(db: Session, item: RFQItem, payload, user: User | None) -> None:
    """Apply a manually entered specification line."""
    changes = payload.model_dump(exclude_unset=True)
    before = {name: getattr(item, name, None) for name in changes}
    for name, value in changes.items():
        if hasattr(item, name):
            setattr(item, name, value)
    _derive_quantity_kg(item)
    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="rfq_item", entity_id=item.id,
        user=user, before=before, after=changes,
    )


def _set_column(item: RFQItem, field_name: str, value: str | None) -> None:
    """Normalise one extracted value and write it to its typed column.

    Normalisation runs here rather than in the extractor so that both mock and
    live output are converted by the same tested code - the model is never
    trusted to do arithmetic.
    """
    column = FIELD_TO_COLUMN.get(field_name)
    if column is None or value is None or str(value).strip() == "":
        return

    text = str(value).strip()

    if column == "material_grade":
        result = norm.normalise_grade(text)
        item.material_grade = result.normalised
        return

    if column == "shape":
        result = norm.normalise_shape(text)
        if result.value:
            item.shape = str(result.value)
        return

    if column == "tolerance":
        result = norm.normalise_tolerance(text)
        if result.value:
            item.tolerance = str(result.value)
        return

    if column == "length_mm":
        result = norm.normalise_length(text)
        if result.value is not None:
            item.length_mm = float(result.value)
        return

    if column in {"diameter_mm", "width_mm", "thickness_mm", "across_flats_mm"}:
        result = norm.normalise_dimension(text)
        if result.value is not None:
            setattr(item, column, float(result.value))
        return

    if column == "quantity":
        unit = item.quantity_unit or ""
        result = norm.normalise_quantity(f"{text} {unit}".strip())
        if result.quantity is not None:
            item.quantity = result.quantity
        if result.quantity_kg is not None:
            item.quantity_kg = result.quantity_kg
        return

    if column == "quantity_unit":
        item.quantity_unit = text
        _derive_quantity_kg(item)
        return

    if column in _DATE_COLUMNS:
        try:
            item.requested_delivery_date = date.fromisoformat(text[:10])
        except ValueError:
            # An unparseable date is left empty rather than guessed at.
            pass
        return

    if column in _FLOAT_COLUMNS:
        try:
            setattr(item, column, float(text))
        except ValueError:
            pass
        return

    setattr(item, column, text)


def _derive_quantity_kg(item: RFQItem) -> None:
    """Recompute the kilogram quantity whenever quantity or unit changes."""
    if item.quantity is None or not item.quantity_unit:
        return
    result = norm.normalise_quantity(f"{item.quantity} {item.quantity_unit}")
    if result.quantity_kg is not None:
        item.quantity_kg = result.quantity_kg
