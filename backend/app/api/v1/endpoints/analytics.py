"""Dashboard, global search and lifecycle endpoints (Modules O and P)."""

from __future__ import annotations

from fastapi import APIRouter, Query
from sqlalchemy import Float, case, cast, func, or_, select

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import (
    Customer,
    ExtractionResult,
    InventoryItem,
    Order,
    OrderStatus,
    ProductionJob,
    Quotation,
    QuotationStatus,
    RFQ,
    RFQItem,
    RFQStatus,
)
from app.schemas.knowledge import (
    DashboardResponse,
    GlobalSearchResponse,
    LifecycleResponse,
    LifecycleStage,
    NamedTotal,
    SearchResult,
    StatusCount,
)

router = APIRouter(tags=["analytics"])


@router.get("/dashboard", response_model=DashboardResponse, summary="Dashboard metrics")
def dashboard(db: DbSession, _user: CurrentUser) -> DashboardResponse:
    """Headline numbers for the dashboard.

    Every figure is a SQL aggregate rather than a Python loop over loaded rows,
    so the endpoint stays fast as the data grows.
    """
    def count(model, *conditions) -> int:
        statement = select(func.count()).select_from(model)
        for condition in conditions:
            statement = statement.where(condition)
        return db.scalar(statement) or 0

    total_rfqs = count(RFQ)
    awaiting_review = count(RFQ, RFQ.status == RFQStatus.NEEDS_REVIEW)
    ready_for_costing = count(RFQ, RFQ.status == RFQStatus.READY_FOR_COSTING)

    quotations_total = count(Quotation)
    pending_approval = count(Quotation, Quotation.status == QuotationStatus.PENDING_APPROVAL)
    sent = count(Quotation, Quotation.status.in_(
        [QuotationStatus.SENT, QuotationStatus.ACCEPTED]
    ))

    orders_total = count(Order)
    in_production = count(Order, Order.status == OrderStatus.IN_PRODUCTION)

    quoted_value = float(
        db.scalar(select(func.coalesce(func.sum(Quotation.total_value), 0))) or 0
    )
    order_value = float(db.scalar(select(func.coalesce(func.sum(Order.order_value), 0))) or 0)
    average_margin = float(
        db.scalar(select(func.coalesce(func.avg(Quotation.gross_margin_percent), 0))) or 0
    )

    # Conversion is measured against quotations issued, not enquiries received:
    # an enquiry that was never quoted was never a real opportunity.
    conversion = (orders_total / quotations_total * 100) if quotations_total else 0.0

    status_rows = db.execute(
        select(RFQ.status, func.count()).group_by(RFQ.status)
    ).all()

    grade_rows = db.execute(
        select(RFQItem.material_grade, func.count())
        .where(RFQItem.material_grade.isnot(None))
        .group_by(RFQItem.material_grade)
        .order_by(func.count().desc())
        .limit(5)
    ).all()

    customer_rows = db.execute(
        select(
            Customer.company_name,
            func.count(Order.id),
            func.coalesce(func.sum(Order.order_value), 0),
        )
        .join(Order, Order.customer_id == Customer.id)
        .group_by(Customer.id)
        .order_by(func.coalesce(func.sum(Order.order_value), 0).desc())
        .limit(5)
    ).all()

    shortages = count(
        InventoryItem, InventoryItem.available_weight_kg <= InventoryItem.reserved_weight_kg
    )

    demo_rows = count(InventoryItem, InventoryItem.is_demo_data.is_(True))

    return DashboardResponse(
        total_rfqs=total_rfqs,
        rfqs_awaiting_review=awaiting_review,
        rfqs_ready_for_costing=ready_for_costing,
        quotations_total=quotations_total,
        quotations_pending_approval=pending_approval,
        quotations_sent=sent,
        orders_total=orders_total,
        orders_in_production=in_production,
        conversion_rate_percent=round(conversion, 2),
        total_quoted_value=round(quoted_value, 2),
        total_order_value=round(order_value, 2),
        average_margin_percent=round(average_margin, 2),
        average_quotation_value=round(quoted_value / quotations_total, 2) if quotations_total else 0.0,
        rfq_status_breakdown=[
            StatusCount(status=status.value, count=number) for status, number in status_rows
        ],
        top_grades=[NamedTotal(name=grade, count=number) for grade, number in grade_rows],
        top_customers=[
            NamedTotal(name=name, count=number, value=float(value))
            for name, number, value in customer_rows
        ],
        inventory_shortage_count=shortages,
        contains_demo_data=demo_rows > 0,
        data_note=(
            "This dashboard includes clearly-labelled DEMO data. Figures shown "
            "here are not real Raise Industries results."
            if demo_rows > 0
            else "All figures are from live records."
        ),
    )


@router.get("/search", response_model=GlobalSearchResponse, summary="Search across the system")
def global_search(
    db: DbSession,
    _user: CurrentUser,
    q: str = Query(..., min_length=2, description="Reference number, customer, grade or status."),
    limit: int = Query(default=25, le=100),
) -> GlobalSearchResponse:
    """One search box across enquiries, quotations, orders and customers.

    Staff think in reference numbers ("what happened to QT-2026-0042?"), not in
    entity types, so one box searches everything rather than making them pick
    a section first.
    """
    pattern = f"%{q.strip()}%"
    results: list[SearchResult] = []

    for rfq in db.scalars(
        select(RFQ)
        .outerjoin(Customer, RFQ.customer_id == Customer.id)
        .outerjoin(RFQItem, RFQItem.rfq_id == RFQ.id)
        .where(
            or_(
                RFQ.rfq_number.ilike(pattern),
                RFQ.raw_text.ilike(pattern),
                Customer.company_name.ilike(pattern),
                RFQItem.material_grade.ilike(pattern),
            )
        )
        .distinct()
        .limit(limit)
    ):
        results.append(
            SearchResult(
                entity_type="rfq",
                entity_id=rfq.id,
                reference=rfq.rfq_number,
                title=rfq.customer.company_name if rfq.customer else "No customer linked",
                subtitle=(rfq.raw_text or "")[:110] or None,
                status=rfq.status.value,
            )
        )

    for quotation in db.scalars(
        select(Quotation)
        .outerjoin(Customer, Quotation.customer_id == Customer.id)
        .where(
            or_(Quotation.quotation_number.ilike(pattern), Customer.company_name.ilike(pattern))
        )
        .limit(limit)
    ):
        results.append(
            SearchResult(
                entity_type="quotation",
                entity_id=quotation.id,
                reference=quotation.quotation_number,
                title=quotation.customer.company_name if quotation.customer else "-",
                subtitle=f"{quotation.total_value:,.2f}",
                status=quotation.status.value,
            )
        )

    for order in db.scalars(
        select(Order)
        .outerjoin(Customer, Order.customer_id == Customer.id)
        .where(
            or_(
                Order.order_number.ilike(pattern),
                Order.customer_po_number.ilike(pattern),
                Customer.company_name.ilike(pattern),
            )
        )
        .limit(limit)
    ):
        results.append(
            SearchResult(
                entity_type="order",
                entity_id=order.id,
                reference=order.order_number,
                title=order.customer.company_name if order.customer else "-",
                subtitle=f"PO {order.customer_po_number}" if order.customer_po_number else None,
                status=order.status.value,
            )
        )

    for customer in db.scalars(
        select(Customer)
        .where(
            or_(
                Customer.company_name.ilike(pattern),
                Customer.contact_person.ilike(pattern),
                Customer.email.ilike(pattern),
            )
        )
        .limit(limit)
    ):
        results.append(
            SearchResult(
                entity_type="customer",
                entity_id=customer.id,
                reference=f"CUST-{customer.id}",
                title=customer.company_name,
                subtitle=customer.contact_person,
                status="active" if customer.is_active else "inactive",
            )
        )

    return GlobalSearchResponse(query=q, results=results[:limit], total=len(results))


@router.get(
    "/rfqs/{rfq_id}/lifecycle",
    response_model=LifecycleResponse,
    summary="The full journey of one enquiry",
)
def lifecycle(rfq_id: int, db: DbSession, _user: CurrentUser) -> LifecycleResponse:
    """Trace one enquiry from arrival to production, in order.

    This is the screen that makes the system explainable to a manager: every
    step, when it happened, and what it produced.
    """
    rfq = db.get(RFQ, rfq_id)
    if rfq is None:
        raise NotFoundError(f"No enquiry with id {rfq_id}.")

    stages: list[LifecycleStage] = [
        LifecycleStage(
            stage="Enquiry received",
            reference=rfq.rfq_number,
            status=rfq.status.value,
            occurred_at=rfq.created_at,
            detail=f"Arrived as {rfq.source_type.value}",
            complete=True,
        )
    ]

    extraction = db.scalar(
        select(ExtractionResult)
        .where(ExtractionResult.rfq_id == rfq.id)
        .order_by(ExtractionResult.id.desc())
        .limit(1)
    )
    stages.append(
        LifecycleStage(
            stage="AI extraction",
            status=extraction.mode.value if extraction else None,
            occurred_at=extraction.created_at if extraction else None,
            detail=(
                f"Confidence {extraction.overall_confidence}, model {extraction.model_used}"
                if extraction
                else "Not run yet"
            ),
            complete=extraction is not None,
        )
    )

    reviewed = any(
        field.validation_status.value in ("confirmed", "corrected")
        for field in (extraction.fields if extraction else [])
    )
    stages.append(
        LifecycleStage(
            stage="Human review",
            detail="Specification confirmed by a person" if reviewed else "Awaiting review",
            complete=reviewed,
        )
    )

    costed = db.scalar(
        select(func.count())
        .select_from(RFQItem)
        .where(RFQItem.rfq_id == rfq.id)
    )
    from app.models import Costing

    costing_count = db.scalar(
        select(func.count())
        .select_from(Costing)
        .join(RFQItem, Costing.rfq_item_id == RFQItem.id)
        .where(RFQItem.rfq_id == rfq.id)
    ) or 0
    stages.append(
        LifecycleStage(
            stage="Costing",
            detail=f"{costing_count} costing(s) stored for {costed} line(s)",
            complete=costing_count > 0,
        )
    )

    quotation = db.scalar(
        select(Quotation).where(Quotation.rfq_id == rfq.id).order_by(Quotation.id.desc()).limit(1)
    )
    stages.append(
        LifecycleStage(
            stage="Quotation",
            reference=quotation.quotation_number if quotation else None,
            status=quotation.status.value if quotation else None,
            occurred_at=quotation.created_at if quotation else None,
            detail=f"Value {quotation.total_value:,.2f}" if quotation else "Not quoted yet",
            complete=quotation is not None,
        )
    )
    stages.append(
        LifecycleStage(
            stage="Approval",
            occurred_at=quotation.approved_at if quotation else None,
            detail=(
                f"Approved by {quotation.approved_by.full_name}"
                if quotation and quotation.approved_by
                else "Not approved yet"
            ),
            complete=bool(quotation and quotation.approved_at),
        )
    )

    order = (
        db.scalar(select(Order).where(Order.quotation_id == quotation.id).limit(1))
        if quotation
        else None
    )
    stages.append(
        LifecycleStage(
            stage="Order",
            reference=order.order_number if order else None,
            status=order.status.value if order else None,
            occurred_at=order.created_at if order else None,
            detail=f"PO {order.customer_po_number}" if order and order.customer_po_number else None,
            complete=order is not None,
        )
    )

    job = (
        db.scalar(select(ProductionJob).where(ProductionJob.order_id == order.id).limit(1))
        if order
        else None
    )
    stages.append(
        LifecycleStage(
            stage="Production job card",
            reference=job.job_number if job else None,
            status=job.status.value if job else None,
            occurred_at=job.created_at if job else None,
            complete=job is not None,
        )
    )

    return LifecycleResponse(rfq_id=rfq.id, rfq_number=rfq.rfq_number, stages=stages)
