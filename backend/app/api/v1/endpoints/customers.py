"""Customer management endpoints (Module B)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.models import AuditAction, Customer, Order, Quotation, RFQ, UserRole
from app.schemas.customer import (
    CustomerCreate,
    CustomerHistory,
    CustomerResponse,
    CustomerUpdate,
    RFQSummaryForCustomer,
)
from app.services import audit

router = APIRouter(prefix="/customers", tags=["customers"])

#: Roles allowed to change customer records. Everyone signed in may read them.
EDIT_ROLES = (UserRole.SALES, UserRole.ADMIN)


@router.get("", response_model=list[CustomerResponse], summary="List and search customers")
def list_customers(
    db: DbSession,
    _user: CurrentUser,
    search: str | None = Query(default=None, description="Match company, contact or email."),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[CustomerResponse]:
    """List customers, optionally filtered by a free-text search."""
    statement = select(Customer).order_by(Customer.company_name)

    if search:
        # ILIKE-style matching. SQLite's LIKE is case-insensitive for ASCII,
        # and PostgreSQL's ilike() is used here so both behave the same.
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Customer.company_name.ilike(pattern),
                Customer.contact_person.ilike(pattern),
                Customer.email.ilike(pattern),
            )
        )
    if is_active is not None:
        statement = statement.where(Customer.is_active.is_(is_active))

    statement = statement.limit(limit).offset(offset)
    return [CustomerResponse.model_validate(c) for c in db.scalars(statement)]


@router.post(
    "",
    response_model=CustomerResponse,
    status_code=201,
    summary="Create a customer",
    dependencies=[Depends(require_roles(*EDIT_ROLES))],
)
def create_customer(payload: CustomerCreate, db: DbSession, actor: CurrentUser) -> CustomerResponse:
    existing = db.scalar(
        select(Customer).where(func.lower(Customer.company_name) == payload.company_name.lower())
    )
    if existing:
        raise InvalidInputError(
            f"A customer called '{payload.company_name}' already exists (id {existing.id}). "
            "Update that record instead of creating a duplicate."
        )

    customer = Customer(**payload.model_dump())
    db.add(customer)
    db.flush()
    audit.record(
        db, action=AuditAction.CREATE, entity_type="customer", entity_id=customer.id,
        user=actor, summary=f"Created customer {customer.company_name}",
    )
    db.commit()
    db.refresh(customer)
    return CustomerResponse.model_validate(customer)


@router.get("/{customer_id}", response_model=CustomerResponse, summary="Get one customer")
def get_customer(customer_id: int, db: DbSession, _user: CurrentUser) -> CustomerResponse:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError(f"No customer with id {customer_id}.")
    return CustomerResponse.model_validate(customer)


@router.get(
    "/{customer_id}/history",
    response_model=CustomerHistory,
    summary="Customer history and totals",
)
def customer_history(customer_id: int, db: DbSession, _user: CurrentUser) -> CustomerHistory:
    """Everything this customer has ever sent us, summarised.

    Counts are done with SQL aggregates rather than by loading every related
    row into Python - a customer with 5,000 RFQs would otherwise make this
    endpoint slow and memory-hungry.
    """
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError(f"No customer with id {customer_id}.")

    total_rfqs = db.scalar(
        select(func.count()).select_from(RFQ).where(RFQ.customer_id == customer_id)
    ) or 0
    total_quotations = db.scalar(
        select(func.count()).select_from(Quotation).where(Quotation.customer_id == customer_id)
    ) or 0
    total_orders = db.scalar(
        select(func.count()).select_from(Order).where(Order.customer_id == customer_id)
    ) or 0
    total_value = db.scalar(
        select(func.coalesce(func.sum(Order.order_value), 0)).where(
            Order.customer_id == customer_id
        )
    ) or 0

    recent = db.scalars(
        select(RFQ)
        .where(RFQ.customer_id == customer_id)
        .order_by(RFQ.created_at.desc())
        .limit(10)
    )

    return CustomerHistory(
        customer=CustomerResponse.model_validate(customer),
        total_rfqs=total_rfqs,
        total_quotations=total_quotations,
        total_orders=total_orders,
        total_order_value=float(total_value),
        recent_rfqs=[
            RFQSummaryForCustomer(
                id=r.id, rfq_number=r.rfq_number, status=r.status.value, created_at=r.created_at
            )
            for r in recent
        ],
    )


@router.patch(
    "/{customer_id}",
    response_model=CustomerResponse,
    summary="Update a customer",
    dependencies=[Depends(require_roles(*EDIT_ROLES))],
)
def update_customer(
    customer_id: int, payload: CustomerUpdate, db: DbSession, actor: CurrentUser
) -> CustomerResponse:
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError(f"No customer with id {customer_id}.")

    # exclude_unset means a field the client did not mention is left alone,
    # rather than being overwritten with null.
    changes = payload.model_dump(exclude_unset=True)
    before = {field: getattr(customer, field) for field in changes}
    for field, value in changes.items():
        setattr(customer, field, value)

    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="customer", entity_id=customer.id,
        user=actor, before=before, after=changes,
    )
    db.commit()
    db.refresh(customer)
    return CustomerResponse.model_validate(customer)


@router.delete(
    "/{customer_id}",
    response_model=CustomerResponse,
    summary="Deactivate a customer",
    dependencies=[Depends(require_roles(*EDIT_ROLES))],
)
def deactivate_customer(customer_id: int, db: DbSession, actor: CurrentUser) -> CustomerResponse:
    """Deactivate rather than delete.

    Deleting a customer would orphan every RFQ, quotation and order that refers
    to them, and destroy the commercial history the business needs to keep.
    """
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise NotFoundError(f"No customer with id {customer_id}.")

    customer.is_active = False
    audit.record(
        db, action=AuditAction.UPDATE, entity_type="customer", entity_id=customer.id,
        user=actor, field_name="is_active", old_value=True, new_value=False,
        summary="Customer deactivated",
    )
    db.commit()
    db.refresh(customer)
    return CustomerResponse.model_validate(customer)
