"""Quotation endpoints: creation, approval, PDF and order conversion."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.models import (
    Approval,
    ApprovalStatus,
    Order,
    Quotation,
    QuotationStatus,
    RFQ,
    UserRole,
)
from app.schemas.quotation import (
    ApprovalDecisionRequest,
    OrderCreate,
    OrderResponse,
    QuotationCreate,
    QuotationItemResponse,
    QuotationResponse,
)
from app.services import pdf, quotation_service
from app.services.quotation_service import current_policy

router = APIRouter(prefix="/quotations", tags=["quotations"])

CREATE_ROLES = (UserRole.SALES, UserRole.COSTING, UserRole.ADMIN)
APPROVE_ROLES = (UserRole.MANAGEMENT, UserRole.ADMIN)


def _load(db, quotation_id: int) -> Quotation:
    quotation = db.scalar(
        select(Quotation)
        .where(Quotation.id == quotation_id)
        .options(
            selectinload(Quotation.items),
            selectinload(Quotation.customer),
            selectinload(Quotation.approved_by),
            selectinload(Quotation.rfq),
        )
    )
    if quotation is None:
        raise NotFoundError(f"No quotation with id {quotation_id}.")
    return quotation


def _pending_approval(db, quotation: Quotation) -> Approval | None:
    return db.scalar(
        select(Approval).where(
            Approval.entity_type == "quotation",
            Approval.entity_id == quotation.id,
            Approval.status == ApprovalStatus.PENDING,
        )
    )


def _to_response(db, quotation: Quotation) -> QuotationResponse:
    """Assemble the response, re-stating why approval is needed."""
    from app.domain.approval_policy import evaluate

    decision = evaluate(
        current_policy(),
        gross_margin_percent=Decimal(quotation.gross_margin_percent),
        discount_percent=Decimal("0"),
        order_value=Decimal(quotation.total_value),
    )
    still_pending = _pending_approval(db, quotation) is not None

    return QuotationResponse(
        id=quotation.id,
        quotation_number=quotation.quotation_number,
        status=quotation.status,
        rfq_id=quotation.rfq_id,
        customer_id=quotation.customer_id,
        customer_name=quotation.customer.company_name if quotation.customer else None,
        quotation_date=quotation.quotation_date,
        valid_until=quotation.valid_until,
        subtotal=float(quotation.subtotal),
        tax_amount=float(quotation.tax_amount),
        total_value=float(quotation.total_value),
        total_cost=float(quotation.total_cost),
        gross_margin_percent=float(quotation.gross_margin_percent),
        delivery_terms=quotation.delivery_terms,
        payment_terms=quotation.payment_terms,
        freight_terms=quotation.freight_terms,
        notes=quotation.notes,
        approved_by_id=quotation.approved_by_id,
        approved_by_name=quotation.approved_by.full_name if quotation.approved_by else None,
        approved_at=quotation.approved_at,
        sent_at=quotation.sent_at,
        created_at=quotation.created_at,
        items=[QuotationItemResponse.model_validate(i) for i in quotation.items],
        approval_required=still_pending,
        approval_reasons=decision.reasons if still_pending else [],
        approval_warnings=decision.warnings,
    )


@router.get("", response_model=list[QuotationResponse], summary="List quotations")
def list_quotations(
    db: DbSession,
    _user: CurrentUser,
    status: QuotationStatus | None = Query(default=None),
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=50, le=200),
) -> list[QuotationResponse]:
    statement = select(Quotation).options(
        selectinload(Quotation.items),
        selectinload(Quotation.customer),
        selectinload(Quotation.approved_by),
    )
    if status is not None:
        statement = statement.where(Quotation.status == status)
    if customer_id is not None:
        statement = statement.where(Quotation.customer_id == customer_id)
    statement = statement.order_by(Quotation.created_at.desc()).limit(limit)
    return [_to_response(db, q) for q in db.scalars(statement)]


@router.post(
    "",
    response_model=QuotationResponse,
    status_code=201,
    summary="Create a quotation from a costed enquiry",
    dependencies=[Depends(require_roles(*CREATE_ROLES))],
)
def create_quotation(
    payload: QuotationCreate, db: DbSession, actor: CurrentUser
) -> QuotationResponse:
    """Assemble a quotation from stored costings.

    No price is calculated here - the figures come from costings the engine
    already produced, so a quotation can never contain an invented number.
    """
    rfq = db.scalar(
        select(RFQ)
        .where(RFQ.id == payload.rfq_id)
        .options(selectinload(RFQ.items), selectinload(RFQ.customer))
    )
    if rfq is None:
        raise NotFoundError(f"No enquiry with id {payload.rfq_id}.")

    quotation, decision = quotation_service.create_from_rfq(
        db,
        rfq,
        user=actor,
        delivery_terms=payload.delivery_terms,
        payment_terms=payload.payment_terms,
        freight_terms=payload.freight_terms,
        notes=payload.notes,
        validity_days=payload.validity_days,
    )
    db.commit()

    response = _to_response(db, _load(db, quotation.id))
    response.approval_required = decision.approval_required
    response.approval_reasons = decision.reasons
    response.approval_warnings = decision.warnings
    return response


@router.get("/{quotation_id}", response_model=QuotationResponse, summary="Get one quotation")
def get_quotation(quotation_id: int, db: DbSession, _user: CurrentUser) -> QuotationResponse:
    return _to_response(db, _load(db, quotation_id))


@router.post(
    "/{quotation_id}/approve",
    response_model=QuotationResponse,
    summary="Approve a quotation (management only)",
    dependencies=[Depends(require_roles(*APPROVE_ROLES))],
)
def approve(
    quotation_id: int, payload: ApprovalDecisionRequest, db: DbSession, actor: CurrentUser
) -> QuotationResponse:
    """Record a management decision to approve.

    Nothing approves itself. A quotation becomes approved only because a person
    with the management role decided so, and their name and the time are stored.
    """
    quotation = _load(db, quotation_id)
    quotation_service.approve(
        db,
        quotation,
        user=actor,
        notes=payload.notes,
        approved_price=Decimal(str(payload.approved_price)) if payload.approved_price else None,
    )
    db.commit()
    return _to_response(db, _load(db, quotation_id))


@router.post(
    "/{quotation_id}/reject",
    response_model=QuotationResponse,
    summary="Reject a quotation (management only)",
    dependencies=[Depends(require_roles(*APPROVE_ROLES))],
)
def reject(
    quotation_id: int, payload: ApprovalDecisionRequest, db: DbSession, actor: CurrentUser
) -> QuotationResponse:
    quotation = _load(db, quotation_id)
    quotation_service.reject(db, quotation, user=actor, notes=payload.notes)
    db.commit()
    return _to_response(db, _load(db, quotation_id))


@router.post(
    "/{quotation_id}/mark-sent",
    response_model=QuotationResponse,
    summary="Record that the quotation was sent to the customer",
    dependencies=[Depends(require_roles(*CREATE_ROLES))],
)
def mark_sent(quotation_id: int, db: DbSession, actor: CurrentUser) -> QuotationResponse:
    """Record that a person sent the quotation.

    RaiseIQ never emails a customer by itself. This endpoint only records that
    a human did - sending remains a deliberate human act.
    """
    quotation = _load(db, quotation_id)
    quotation_service.mark_sent(db, quotation, actor)
    db.commit()
    return _to_response(db, _load(db, quotation_id))


@router.get(
    "/{quotation_id}/pdf",
    summary="Download the quotation as a PDF",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def quotation_pdf(quotation_id: int, db: DbSession, _user: CurrentUser) -> Response:
    """Render the quotation as a PDF.

    A quotation built from placeholder rates is stamped as a demonstration
    document, because a convincing PDF is exactly the artefact most likely to
    be mistaken for a real commercial offer.
    """
    quotation = _load(db, quotation_id)
    if not quotation.items:
        raise InvalidInputError("This quotation has no lines to print.")

    from app.core.config import get_settings

    content = pdf.build_quotation_pdf(
        quotation, quotation.items, is_demo_data=get_settings().commercial_policy_is_demo
    )
    filename = f"{quotation.quotation_number}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post(
    "/{quotation_id}/convert-to-order",
    response_model=OrderResponse,
    status_code=201,
    summary="Convert an approved quotation into an order",
    dependencies=[Depends(require_roles(*CREATE_ROLES))],
)
def convert_to_order(
    quotation_id: int, payload: OrderCreate, db: DbSession, actor: CurrentUser
) -> OrderResponse:
    """Create a confirmed order from an approved quotation (Module K)."""
    quotation = _load(db, quotation_id)
    order = quotation_service.convert_to_order(
        db,
        quotation,
        user=actor,
        customer_po_number=payload.customer_po_number,
        required_delivery_date=payload.required_delivery_date,
        notes=payload.notes,
    )
    db.commit()
    db.refresh(order)

    return OrderResponse(
        id=order.id,
        order_number=order.order_number,
        quotation_id=order.quotation_id,
        quotation_number=quotation.quotation_number,
        customer_id=order.customer_id,
        customer_name=quotation.customer.company_name if quotation.customer else None,
        customer_po_number=order.customer_po_number,
        order_date=order.order_date,
        required_delivery_date=order.required_delivery_date,
        order_value=float(order.order_value),
        status=order.status,
        notes=order.notes,
        created_at=order.created_at,
    )
