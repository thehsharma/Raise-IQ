"""Order and production job card endpoints (Modules K and L)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.models import (
    AuditAction,
    JobStatus,
    Order,
    OrderStatus,
    ProductionJob,
    Quotation,
    RFQItem,
    UserRole,
)
from app.schemas.quotation import (
    JobCardCreate,
    JobCardResponse,
    OrderResponse,
    OrderUpdate,
)
from app.services import audit, pdf
from app.services.numbering import next_job_number
from app.services.quotation_service import describe_item, describe_size

router = APIRouter(tags=["orders"])

ORDER_EDIT_ROLES = (UserRole.SALES, UserRole.PRODUCTION, UserRole.ADMIN)
PRODUCTION_ROLES = (UserRole.PRODUCTION, UserRole.ADMIN)


def _order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        order_number=order.order_number,
        quotation_id=order.quotation_id,
        quotation_number=order.quotation.quotation_number if order.quotation else None,
        customer_id=order.customer_id,
        customer_name=order.customer.company_name if order.customer else None,
        customer_po_number=order.customer_po_number,
        order_date=order.order_date,
        required_delivery_date=order.required_delivery_date,
        order_value=float(order.order_value),
        status=order.status,
        notes=order.notes,
        created_at=order.created_at,
    )


def _job_response(job: ProductionJob) -> JobCardResponse:
    return JobCardResponse(
        id=job.id,
        job_number=job.job_number,
        order_id=job.order_id,
        order_number=job.order.order_number if job.order else None,
        material_grade=job.material_grade,
        raw_material_description=job.raw_material_description,
        final_dimensions=job.final_dimensions,
        tolerance=job.tolerance,
        quantity_kg=job.quantity_kg,
        process_route=job.process_route,
        planned_input_kg=job.planned_input_kg,
        planned_output_kg=job.planned_output_kg,
        quality_checkpoints=job.quality_checkpoints,
        testing_requirements=job.testing_requirements,
        packaging_instructions=job.packaging_instructions,
        planned_start=job.planned_start,
        planned_completion=job.planned_completion,
        assigned_machine=job.assigned_machine,
        operator_notes=job.operator_notes,
        status=job.status,
        created_at=job.created_at,
    )


def _load_order(db, order_id: int) -> Order:
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .options(
            selectinload(Order.customer),
            selectinload(Order.quotation).selectinload(Quotation.items),
            selectinload(Order.jobs),
        )
    )
    if order is None:
        raise NotFoundError(f"No order with id {order_id}.")
    return order


@router.get("/orders", response_model=list[OrderResponse], summary="List orders")
def list_orders(
    db: DbSession,
    _user: CurrentUser,
    status: OrderStatus | None = Query(default=None),
    customer_id: int | None = Query(default=None),
    limit: int = Query(default=50, le=200),
) -> list[OrderResponse]:
    statement = select(Order).options(
        selectinload(Order.customer), selectinload(Order.quotation)
    )
    if status is not None:
        statement = statement.where(Order.status == status)
    if customer_id is not None:
        statement = statement.where(Order.customer_id == customer_id)
    statement = statement.order_by(Order.order_date.desc(), Order.id.desc()).limit(limit)
    return [_order_response(o) for o in db.scalars(statement)]


@router.get("/orders/{order_id}", response_model=OrderResponse, summary="Get one order")
def get_order(order_id: int, db: DbSession, _user: CurrentUser) -> OrderResponse:
    return _order_response(_load_order(db, order_id))


@router.patch(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Update an order",
    dependencies=[Depends(require_roles(*ORDER_EDIT_ROLES))],
)
def update_order(
    order_id: int, payload: OrderUpdate, db: DbSession, actor: CurrentUser
) -> OrderResponse:
    order = _load_order(db, order_id)
    changes = payload.model_dump(exclude_unset=True)
    before = {name: getattr(order, name) for name in changes}
    for name, value in changes.items():
        setattr(order, name, value)
    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="order", entity_id=order.id,
        user=actor, before=before, after=changes,
    )
    db.commit()
    return _order_response(_load_order(db, order_id))


@router.get(
    "/orders/{order_id}/jobs",
    response_model=list[JobCardResponse],
    summary="Job cards for an order",
)
def list_jobs(order_id: int, db: DbSession, _user: CurrentUser) -> list[JobCardResponse]:
    order = _load_order(db, order_id)
    return [_job_response(j) for j in order.jobs]


@router.post(
    "/orders/{order_id}/job-card",
    response_model=JobCardResponse,
    status_code=201,
    summary="Create a production job card",
    dependencies=[Depends(require_roles(*PRODUCTION_ROLES))],
)
def create_job_card(
    order_id: int, payload: JobCardCreate, db: DbSession, actor: CurrentUser
) -> JobCardResponse:
    """Create the instruction sheet that goes to the shop floor (Module L).

    The specification is copied from the order's quotation rather than looked
    up live: a job card is a printed instruction, and it must keep saying what
    it said when it was issued even if the source records change afterwards.
    """
    order = _load_order(db, order_id)
    quotation = order.quotation
    if quotation is None or not quotation.items:
        raise InvalidInputError(
            "This order has no quotation lines, so a job card cannot be built from it."
        )

    first = quotation.items[0]
    rfq_item = db.get(RFQItem, first.rfq_item_id) if first.rfq_item_id else None

    output_kg = float(first.quantity_kg)
    # Planned input is larger than output by the expected process loss. Printing
    # both lets a supervisor see at a glance whether a job is running to plan.
    input_kg = round(output_kg / (payload.process_yield_percent / 100.0), 3)

    job = ProductionJob(
        job_number=next_job_number(db),
        order_id=order.id,
        material_grade=first.material_grade,
        raw_material_description=(
            f"{first.material_grade or 'As specified'} bar, "
            f"{input_kg:,.0f} kg to be issued"
        ),
        final_dimensions=f"{first.size_description or '-'} x {first.length_mm or '-'} mm",
        tolerance=first.tolerance,
        quantity_kg=output_kg,
        process_route=payload.process_route or "Drawing - straightening - cutting - inspection",
        planned_input_kg=input_kg,
        planned_output_kg=output_kg,
        quality_checkpoints=payload.quality_checkpoints
        or "Dimensional check at start, middle and end of run; surface inspection.",
        testing_requirements=rfq_item.testing_requirements if rfq_item else None,
        packaging_instructions=payload.packaging_instructions
        or (rfq_item.packaging_requirements if rfq_item else None),
        planned_start=payload.planned_start or date.today(),
        planned_completion=payload.planned_completion or order.required_delivery_date,
        assigned_machine=payload.assigned_machine,
        operator_notes=payload.operator_notes,
        status=JobStatus.PLANNED,
        created_by_id=actor.id,
    )
    db.add(job)
    db.flush()

    if order.status is OrderStatus.CONFIRMED:
        order.status = OrderStatus.IN_PRODUCTION

    audit.record(
        db, action=AuditAction.CREATE, entity_type="production_job", entity_id=job.id,
        user=actor,
        summary=f"Created {job.job_number} for {order.order_number} "
                f"({output_kg:,.0f} kg output, {input_kg:,.0f} kg input)",
    )
    db.commit()
    db.refresh(job)
    return _job_response(job)


@router.get(
    "/jobs/{job_id}/pdf",
    summary="Download a job card as a PDF",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def job_card_pdf(job_id: int, db: DbSession, _user: CurrentUser) -> Response:
    job = db.scalar(
        select(ProductionJob)
        .where(ProductionJob.id == job_id)
        .options(selectinload(ProductionJob.order))
    )
    if job is None:
        raise NotFoundError(f"No job card with id {job_id}.")

    from app.core.config import get_settings

    content = pdf.build_job_card_pdf(
        job, is_demo_data=get_settings().commercial_policy_is_demo
    )
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{job.job_number}.pdf"'},
    )


@router.patch(
    "/jobs/{job_id}",
    response_model=JobCardResponse,
    summary="Update a job card status",
    dependencies=[Depends(require_roles(*PRODUCTION_ROLES))],
)
def update_job(
    job_id: int, status: JobStatus, db: DbSession, actor: CurrentUser
) -> JobCardResponse:
    job = db.get(ProductionJob, job_id)
    if job is None:
        raise NotFoundError(f"No job card with id {job_id}.")
    previous = job.status
    job.status = status
    audit.record(
        db, action=AuditAction.STATUS_CHANGE, entity_type="production_job", entity_id=job.id,
        user=actor, field_name="status", old_value=previous.value, new_value=status.value,
        summary=f"Job {job.job_number} moved to {status.value}",
    )
    db.commit()
    db.refresh(job)
    return _job_response(job)
