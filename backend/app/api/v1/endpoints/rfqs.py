"""RFQ intake, extraction and review endpoints (Modules C and D)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.domain.rfq_status import assert_transition, next_statuses
from app.models import (
    AuditAction,
    Customer,
    ExtractionResult,
    RFQ,
    RFQSource,
    RFQStatus,
    UserRole,
)
from app.schemas.feasibility import (
    AvailabilityResponse,
    CheckResponse,
    FeasibilityResponse,
)
from app.schemas.quotation import (
    LineCostingResponse,
    RFQCostingRequest,
    RFQCostingResponse,
)
from app.schemas.rfq import (
    ExtractedFieldResponse,
    ExtractionResponse,
    RFQCreate,
    RFQItemResponse,
    RFQResponse,
    RFQReviewRequest,
    RFQSummary,
    RFQUpdate,
    UploadResponse,
)
from app.services import audit, costing_service, feasibility_service, files, rfq_service

router = APIRouter(prefix="/rfqs", tags=["rfqs"])

#: Roles permitted to create and review enquiries.
INTAKE_ROLES = (UserRole.SALES, UserRole.COSTING, UserRole.ADMIN)


def _load(db, rfq_id: int) -> RFQ:
    """Fetch one RFQ with its related rows in a single query.

    ``selectinload`` avoids the N+1 problem: without it, reading 20 line items
    would issue 21 separate queries.
    """
    rfq = db.scalar(
        select(RFQ)
        .where(RFQ.id == rfq_id)
        .options(
            selectinload(RFQ.items),
            selectinload(RFQ.extractions).selectinload(ExtractionResult.fields),
            selectinload(RFQ.customer),
        )
    )
    if rfq is None:
        raise NotFoundError(f"No enquiry with id {rfq_id}.")
    return rfq


def _to_response(rfq: RFQ) -> RFQResponse:
    """Assemble the full detail view, newest extraction included."""
    latest = max(rfq.extractions, key=lambda e: e.id) if rfq.extractions else None
    extraction = None
    if latest is not None:
        extraction = ExtractionResponse(
            id=latest.id,
            mode=latest.mode.value,
            model_used=latest.model_used,
            overall_confidence=latest.overall_confidence,
            missing_fields=latest.missing_fields.split("\n") if latest.missing_fields else [],
            ambiguities=latest.ambiguities.split("\n") if latest.ambiguities else [],
            processing_ms=latest.processing_ms,
            error_message=latest.error_message,
            created_at=latest.created_at,
            fields=[
                ExtractedFieldResponse(
                    id=f.id,
                    field_name=f.field_name,
                    extracted_value=f.extracted_value,
                    confidence=f.confidence,
                    source_snippet=f.source_snippet,
                    validation_status=f.validation_status,
                    corrected_value=f.corrected_value,
                    final_value=f.final_value,
                )
                for f in sorted(latest.fields, key=lambda f: f.field_name)
            ],
        )

    return RFQResponse(
        id=rfq.id,
        rfq_number=rfq.rfq_number,
        status=rfq.status,
        source_type=rfq.source_type,
        source_filename=rfq.source_filename,
        raw_text=rfq.raw_text,
        customer_id=rfq.customer_id,
        customer_name=rfq.customer.company_name if rfq.customer else None,
        assigned_user_id=rfq.assigned_user_id,
        created_by_id=rfq.created_by_id,
        created_at=rfq.created_at,
        updated_at=rfq.updated_at,
        items=[RFQItemResponse.model_validate(i) for i in rfq.items],
        latest_extraction=extraction,
        allowed_next_statuses=next_statuses(rfq.status),
    )


@router.get("", response_model=list[RFQSummary], summary="List and search enquiries")
def list_rfqs(
    db: DbSession,
    _user: CurrentUser,
    status: RFQStatus | None = Query(default=None),
    customer_id: int | None = Query(default=None),
    search: str | None = Query(default=None, description="Match RFQ number or enquiry text."),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[RFQSummary]:
    statement = select(RFQ).options(selectinload(RFQ.items), selectinload(RFQ.customer))

    if status is not None:
        statement = statement.where(RFQ.status == status)
    if customer_id is not None:
        statement = statement.where(RFQ.customer_id == customer_id)
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(RFQ.rfq_number.ilike(pattern), RFQ.raw_text.ilike(pattern))
        )

    statement = statement.order_by(RFQ.created_at.desc()).limit(limit).offset(offset)
    return [
        RFQSummary(
            id=r.id,
            rfq_number=r.rfq_number,
            status=r.status,
            source_type=r.source_type,
            customer_id=r.customer_id,
            customer_name=r.customer.company_name if r.customer else None,
            item_count=len(r.items),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in db.scalars(statement)
    ]


@router.post(
    "",
    response_model=RFQResponse,
    status_code=201,
    summary="Create an enquiry from text",
    dependencies=[Depends(require_roles(*INTAKE_ROLES))],
)
def create_rfq(payload: RFQCreate, db: DbSession, actor: CurrentUser) -> RFQResponse:
    """Create an enquiry from typed or pasted text."""
    if payload.customer_id is not None and db.get(Customer, payload.customer_id) is None:
        raise NotFoundError(f"No customer with id {payload.customer_id}.")

    rfq = rfq_service.create_rfq(
        db,
        customer_id=payload.customer_id,
        source_type=payload.source_type,
        raw_text=payload.raw_text,
        user=actor,
        assigned_user_id=payload.assigned_user_id,
    )
    for index, item_payload in enumerate(payload.items, start=1):
        item = rfq_service._ensure_item(db, rfq, index)
        rfq_service._apply_payload_to_item(db, item, item_payload, actor)

    db.commit()
    return _to_response(_load(db, rfq.id))


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=201,
    summary="Create an enquiry from an uploaded document",
    dependencies=[Depends(require_roles(*INTAKE_ROLES))],
)
def upload_rfq(
    db: DbSession,
    actor: CurrentUser,
    file: UploadFile = File(..., description="PDF, image, spreadsheet or text file."),
    customer_id: int | None = Form(default=None),
) -> UploadResponse:
    """Upload an enquiry document.

    The file is validated (size, extension, and its actual leading bytes) before
    anything is written to disk. Readable text is pulled out immediately; an
    image or scanned PDF returns an explanation of what to do instead, rather
    than failing silently.
    """
    content = file.file.read()
    stored = files.store_upload(file.filename or "upload", content)

    if customer_id is not None and db.get(Customer, customer_id) is None:
        raise NotFoundError(f"No customer with id {customer_id}.")

    rfq = rfq_service.create_rfq(
        db,
        customer_id=customer_id,
        source_type=stored.source_type,
        raw_text=stored.extracted_text or None,
        user=actor,
        source_filename=stored.original_filename,
        stored_path=stored.stored_path,
    )
    db.commit()

    return UploadResponse(
        rfq=_to_response(_load(db, rfq.id)),
        extracted_characters=len(stored.extracted_text),
        extraction_note=stored.extraction_note,
    )


@router.get("/{rfq_id}", response_model=RFQResponse, summary="Get one enquiry")
def get_rfq(rfq_id: int, db: DbSession, _user: CurrentUser) -> RFQResponse:
    return _to_response(_load(db, rfq_id))


@router.post(
    "/{rfq_id}/extract",
    response_model=RFQResponse,
    summary="Run AI extraction on an enquiry",
    dependencies=[Depends(require_roles(*INTAKE_ROLES))],
)
def extract(rfq_id: int, db: DbSession, actor: CurrentUser) -> RFQResponse:
    """Read the enquiry and produce a draft specification for review.

    The result is never applied automatically. The enquiry moves to
    'needs review' so a person confirms every critical field before costing.
    """
    rfq = _load(db, rfq_id)
    rfq_service.run_extraction(db, rfq, actor)
    db.commit()
    return _to_response(_load(db, rfq_id))


@router.patch(
    "/{rfq_id}/review",
    response_model=RFQResponse,
    summary="Submit the human review of an extraction",
    dependencies=[Depends(require_roles(*INTAKE_ROLES))],
)
def review(
    rfq_id: int, payload: RFQReviewRequest, db: DbSession, actor: CurrentUser
) -> RFQResponse:
    """Confirm or correct what the AI read (Rule 2: human approval is mandatory)."""
    rfq = _load(db, rfq_id)
    rfq_service.apply_review(
        db,
        rfq,
        field_reviews=payload.field_reviews,
        items=payload.items,
        apply_to_items=payload.apply_to_items,
        mark_ready_for_costing=payload.mark_ready_for_costing,
        user=actor,
    )
    db.commit()
    return _to_response(_load(db, rfq_id))


@router.patch(
    "/{rfq_id}",
    response_model=RFQResponse,
    summary="Update an enquiry",
    dependencies=[Depends(require_roles(*INTAKE_ROLES))],
)
def update_rfq(
    rfq_id: int, payload: RFQUpdate, db: DbSession, actor: CurrentUser
) -> RFQResponse:
    rfq = _load(db, rfq_id)
    changes = payload.model_dump(exclude_unset=True)

    if "status" in changes and changes["status"] is not None:
        target = RFQStatus(changes["status"])
        assert_transition(rfq.status, target)
        if target is not rfq.status:
            audit.record(
                db, action=AuditAction.STATUS_CHANGE, entity_type="rfq", entity_id=rfq.id,
                user=actor, field_name="status", old_value=rfq.status.value,
                new_value=target.value, summary=f"Status changed to {target.value}",
            )
        rfq.status = target
        changes.pop("status")

    if changes.get("customer_id") is not None:
        if db.get(Customer, changes["customer_id"]) is None:
            raise NotFoundError(f"No customer with id {changes['customer_id']}.")

    before = {name: getattr(rfq, name) for name in changes}
    for name, value in changes.items():
        setattr(rfq, name, value)
    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="rfq", entity_id=rfq.id,
        user=actor, before=before, after=changes,
    )
    db.commit()
    return _to_response(_load(db, rfq_id))


@router.get("/{rfq_id}/audit", summary="Change history for one enquiry")
def rfq_audit(rfq_id: int, db: DbSession, _user: CurrentUser) -> list[dict]:
    """Everything that has happened to this enquiry, newest first."""
    _load(db, rfq_id)
    return [
        {
            "id": entry.id,
            "action": entry.action.value,
            "user_email": entry.user_email,
            "field_name": entry.field_name,
            "old_value": entry.old_value,
            "new_value": entry.new_value,
            "summary": entry.summary,
            "created_at": entry.created_at.isoformat(),
        }
        for entry in audit.history_for(db, "rfq", rfq_id)
    ]


@router.post(
    "/{rfq_id}/feasibility",
    response_model=list[FeasibilityResponse],
    summary="Check manufacturing feasibility",
)
def feasibility(rfq_id: int, db: DbSession, _user: CurrentUser) -> list[FeasibilityResponse]:
    """Check every line of the enquiry against the plant's configured capability.

    Entirely deterministic: it compares numbers against rules held in the
    database. No AI is involved, because "can we make this" is a question about
    machines, not about language.
    """
    rfq = _load(db, rfq_id)
    if not rfq.items:
        raise InvalidInputError(
            "This enquiry has no specification lines yet. Run extraction and "
            "complete the review first."
        )

    responses: list[FeasibilityResponse] = []
    for item in rfq.items:
        result, availability = feasibility_service.assess(db, item)
        responses.append(
            FeasibilityResponse(
                rfq_item_id=item.id,
                verdict=result.verdict,
                is_quotable=result.is_quotable,
                checks=[
                    CheckResponse(
                        name=c.name, passed=c.passed, verdict=c.verdict, message=c.message
                    )
                    for c in result.checks
                ],
                reasons=result.reasons,
                warnings=result.warnings,
                required_actions=result.required_actions,
                assumptions=result.assumptions,
                inventory=AvailabilityResponse(**availability.__dict__),
            )
        )
    return responses


@router.post(
    "/{rfq_id}/costing",
    response_model=RFQCostingResponse,
    summary="Cost every line of an enquiry",
    dependencies=[Depends(require_roles(UserRole.COSTING, UserRole.ADMIN))],
)
def costing(
    rfq_id: int, payload: RFQCostingRequest, db: DbSession, actor: CurrentUser
) -> RFQCostingResponse:
    """Run the deterministic costing engine over every line and store the result.

    The commercial inputs supplied here apply to all lines. The raw material
    rate is optional - when omitted it is read from the rate master for that
    grade, and the response says which rate was used and whether it is still a
    placeholder.
    """
    from decimal import Decimal

    from app.domain.approval_policy import evaluate
    from app.services.quotation_service import current_policy, describe_item

    rfq = _load(db, rfq_id)
    if not rfq.items:
        raise InvalidInputError(
            "This enquiry has no specification lines yet. Run extraction and "
            "complete the review first."
        )

    overrides = {
        name: value
        for name, value in payload.model_dump(exclude_none=True).items()
    }

    lines: list[LineCostingResponse] = []
    total_value = Decimal("0")
    total_cost = Decimal("0")

    for item in rfq.items:
        _, result, notes = costing_service.calculate_and_store(db, item, dict(overrides), actor)
        total_value += result.net_selling_price
        total_cost += result.total_cost
        lines.append(
            LineCostingResponse(
                rfq_item_id=item.id,
                line_number=item.line_number,
                description=describe_item(item),
                finished_weight_kg=float(result.finished_weight_kg),
                raw_material_required_kg=float(result.raw_material_required_kg),
                total_cost=float(result.total_cost),
                cost_per_kg=float(result.cost_per_kg),
                net_selling_price=float(result.net_selling_price),
                selling_rate_per_kg=float(result.selling_rate_per_kg),
                gross_profit=float(result.gross_profit),
                gross_margin_percent=float(result.gross_margin_percent),
                markup_on_cost_percent=float(result.markup_on_cost_percent),
                tax_amount=float(result.tax_amount),
                quotation_value=float(result.quotation_value),
                warnings=result.warnings,
                notes=notes,
            )
        )

    overall_margin = (
        ((total_value - total_cost) / total_value * 100).quantize(Decimal("0.01"))
        if total_value > 0
        else Decimal("0")
    )
    decision = evaluate(
        current_policy(),
        gross_margin_percent=overall_margin,
        discount_percent=Decimal(str(payload.discount_percent)),
        order_value=total_value,
    )

    db.commit()
    return RFQCostingResponse(
        rfq_id=rfq.id,
        rfq_number=rfq.rfq_number,
        lines=lines,
        total_value=float(total_value),
        total_cost=float(total_cost),
        overall_margin_percent=float(overall_margin),
        approval_required=decision.approval_required,
        approval_reasons=decision.reasons,
        approval_warnings=decision.warnings,
    )
