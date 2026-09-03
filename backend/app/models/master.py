"""Configurable master data: materials, rates, capabilities, inventory.

EVERYTHING IN THESE TABLES IS CONFIGURATION, NOT CODE.

That is deliberate. Raise Industries' real bar size limits, tolerances and
material rates are not known yet and must not be invented. By putting them in
database tables instead of Python constants, the rules can be corrected by an
admin the day the real figures arrive - with no code change, no deployment and
no developer.

Until then the tables are seeded with clearly labelled DEMO values.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, Float, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Material(Base, TimestampMixin):
    """A grade the company works with."""

    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    density_g_per_cm3: Mapped[float] = mapped_column(Float, nullable=False)
    family: Mapped[str | None] = mapped_column(String(64))
    #: Comma-separated alternative names, e.g. "EN-8,080M40".
    aliases: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    rates: Mapped[list["MaterialRate"]] = relationship(
        back_populates="material", cascade="all, delete-orphan"
    )


class MaterialRate(Base, TimestampMixin):
    """A purchase rate for a grade, valid from a date.

    Rates are kept as history rather than overwritten, because a quotation
    issued last month must still be explainable using last month's rate.

    DEMO DATA until verified rates are supplied.
    """

    __tablename__ = "material_rates"

    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True, nullable=False)
    material: Mapped["Material"] = relationship(back_populates="rates")

    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str | None] = mapped_column(String(255))
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class ProcessCapability(Base, TimestampMixin):
    """What the plant can physically make, per shape.

    The feasibility engine reads these rows. It contains no hard-coded limits
    of its own, so correcting a limit is a data edit, not a code change.

    DEMO DATA until real capability is supplied - see
    docs/FACTORY_DATA_REQUIRED.md section 1.
    """

    __tablename__ = "process_capabilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    shape: Mapped[str] = mapped_column(String(32), index=True, nullable=False)

    min_size_mm: Mapped[float] = mapped_column(Float, nullable=False)
    max_size_mm: Mapped[float] = mapped_column(Float, nullable=False)
    min_length_mm: Mapped[float | None] = mapped_column(Float)
    max_length_mm: Mapped[float | None] = mapped_column(Float)

    #: Comma-separated tolerance grades achievable, e.g. "h9,h10,h11".
    tolerance_grades: Mapped[str | None] = mapped_column(Text)
    #: Comma-separated processes available, e.g. "drawing,peeling,grinding".
    available_processes: Mapped[str | None] = mapped_column(Text)
    #: Comma-separated grade families supported, e.g. "carbon_steel,alloy_steel".
    supported_families: Mapped[str | None] = mapped_column(Text)

    standard_lead_time_days: Mapped[int | None] = mapped_column()
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class InventoryItem(Base, TimestampMixin):
    """Raw material physically available (Module M).

    ``usable_weight_kg`` is deliberately a computed property rather than a
    stored column. A stored total can drift out of step with the two numbers it
    is derived from; a computed one cannot.
    """

    __tablename__ = "inventory_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    material_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    shape: Mapped[str] = mapped_column(String(32), nullable=False)
    size_mm: Mapped[float] = mapped_column(Float, nullable=False)
    length_mm: Mapped[float | None] = mapped_column(Float)

    available_weight_kg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reserved_weight_kg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    location: Mapped[str | None] = mapped_column(String(128))
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    @property
    def usable_weight_kg(self) -> float:
        """Stock that is genuinely free to allocate to a new order."""
        return max(0.0, self.available_weight_kg - self.reserved_weight_kg)
