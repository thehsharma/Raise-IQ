"""Orders and production job cards (Modules K and L)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Date, Enum as SAEnum, Float, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.enums import JobStatus, OrderStatus

if TYPE_CHECKING:
    from app.models.commercial import Quotation
    from app.models.customer import Customer


class Order(Base, TimestampMixin):
    """A confirmed customer order, created from an accepted quotation."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)

    quotation_id: Mapped[int] = mapped_column(
        ForeignKey("quotations.id"), index=True, nullable=False
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True, nullable=False)
    quotation: Mapped["Quotation"] = relationship()
    customer: Mapped["Customer"] = relationship()

    #: The customer's own purchase order reference - what they will quote back
    #: to us in every email about this job.
    customer_po_number: Mapped[str | None] = mapped_column(String(64), index=True)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    required_delivery_date: Mapped[date | None] = mapped_column(Date)

    order_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[OrderStatus] = mapped_column(
        SAEnum(OrderStatus, native_enum=False, length=32),
        default=OrderStatus.CONFIRMED,
        nullable=False,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    jobs: Mapped[list["ProductionJob"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class ProductionJob(Base, TimestampMixin):
    """A job card: the instruction sheet that goes to the shop floor.

    ``planned_input_kg`` is larger than ``planned_output_kg`` by the process
    yield. Printing both on the card is what lets a supervisor see immediately
    whether a job is running to plan or losing more metal than expected.
    """

    __tablename__ = "production_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True, nullable=False)
    order: Mapped["Order"] = relationship(back_populates="jobs")

    material_grade: Mapped[str | None] = mapped_column(String(64))
    raw_material_description: Mapped[str | None] = mapped_column(String(255))
    final_dimensions: Mapped[str | None] = mapped_column(String(255))
    tolerance: Mapped[str | None] = mapped_column(String(32))
    quantity_kg: Mapped[float | None] = mapped_column(Float)

    process_route: Mapped[str | None] = mapped_column(Text)
    planned_input_kg: Mapped[float | None] = mapped_column(Float)
    planned_output_kg: Mapped[float | None] = mapped_column(Float)

    quality_checkpoints: Mapped[str | None] = mapped_column(Text)
    testing_requirements: Mapped[str | None] = mapped_column(Text)
    packaging_instructions: Mapped[str | None] = mapped_column(Text)

    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_completion: Mapped[date | None] = mapped_column(Date)
    assigned_machine: Mapped[str | None] = mapped_column(String(128))
    operator_notes: Mapped[str | None] = mapped_column(Text)

    status: Mapped[JobStatus] = mapped_column(
        SAEnum(JobStatus, native_enum=False, length=32),
        default=JobStatus.PLANNED,
        nullable=False,
        index=True,
    )
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
