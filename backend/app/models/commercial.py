"""Costing, quotations and approvals (Modules H, I, J)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import ApprovalStatus, QuotationStatus

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.rfq import RFQ
    from app.models.user import User


class Costing(Base, TimestampMixin):
    """A saved costing calculation for one RFQ line.

    Both the inputs and the outputs are stored. Storing only the outputs would
    make the number impossible to re-derive later; storing only the inputs would
    mean a change to the engine silently changes history. Keeping both means a
    stored costing can always be re-checked against the engine.
    """

    __tablename__ = "costings"

    id: Mapped[int] = mapped_column(primary_key=True)
    rfq_item_id: Mapped[int] = mapped_column(ForeignKey("rfq_items.id"), index=True, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    # --- inputs, exactly as supplied ---
    finished_weight_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    process_yield_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    raw_material_rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    process_rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 4), default=0)
    setup_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    machine_conversion_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    subcontract_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    testing_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    packaging_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    freight_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    overhead_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=0)
    target_gross_margin_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=0)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=0)
    tax_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=0)

    # --- outputs, as calculated at the time ---
    raw_material_required_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    total_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    net_selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    selling_rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    gross_profit: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    gross_margin_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    markup_on_cost_percent: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    quotation_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    warnings: Mapped[str | None] = mapped_column(Text)


class Quotation(Base, TimestampMixin):
    """A priced offer to a customer (Module J)."""

    __tablename__ = "quotations"

    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_number: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )
    rfq_id: Mapped[int | None] = mapped_column(ForeignKey("rfqs.id"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True, nullable=False)

    rfq: Mapped["RFQ | None"] = relationship()
    customer: Mapped["Customer"] = relationship()

    status: Mapped[QuotationStatus] = mapped_column(
        SAEnum(QuotationStatus, native_enum=False, length=32),
        default=QuotationStatus.DRAFT,
        nullable=False,
        index=True,
    )

    quotation_date: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date)

    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    total_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    #: Kept so management can see profitability without recomputing.
    total_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, nullable=False)
    gross_margin_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=0, nullable=False)

    delivery_terms: Mapped[str | None] = mapped_column(String(255))
    payment_terms: Mapped[str | None] = mapped_column(String(255))
    freight_terms: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Set only when a person explicitly sends it. Nothing is ever sent
    #: automatically.
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])
    approved_by: Mapped["User | None"] = relationship(foreign_keys=[approved_by_id])

    items: Mapped[list["QuotationItem"]] = relationship(
        back_populates="quotation", cascade="all, delete-orphan", order_by="QuotationItem.line_number"
    )


class QuotationItem(Base, TimestampMixin):
    """One priced line on a quotation.

    The description fields are copied rather than joined from the RFQ item on
    purpose: a quotation is a legal offer, and it must keep saying what it said
    on the day it was issued even if the RFQ is edited afterwards.
    """

    __tablename__ = "quotation_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_id: Mapped[int] = mapped_column(
        ForeignKey("quotations.id"), index=True, nullable=False
    )
    quotation: Mapped["Quotation"] = relationship(back_populates="items")
    rfq_item_id: Mapped[int | None] = mapped_column(ForeignKey("rfq_items.id"))
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    description: Mapped[str] = mapped_column(Text, nullable=False)
    material_grade: Mapped[str | None] = mapped_column(String(64))
    size_description: Mapped[str | None] = mapped_column(String(128))
    tolerance: Mapped[str | None] = mapped_column(String(32))
    length_mm: Mapped[float | None] = mapped_column(Float)

    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class Approval(Base, TimestampMixin):
    """A request for a human decision (Module I).

    Nothing in RaiseIQ approves itself. This table is the record of who decided
    what, when, and on what basis.
    """

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)

    status: Mapped[ApprovalStatus] = mapped_column(
        SAEnum(ApprovalStatus, native_enum=False, length=16),
        default=ApprovalStatus.PENDING,
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text)
    trigger_rule: Mapped[str | None] = mapped_column(String(255))

    previous_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    approved_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    margin_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))

    requested_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_notes: Mapped[str | None] = mapped_column(Text)
