"""Loads capability rules from the database and runs the feasibility engine."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.feasibility import (
    CapabilityRule,
    FeasibilityRequest,
    FeasibilityResult,
    check_feasibility,
)
from app.domain.materials import find_material
from app.models import ProcessCapability, RFQItem
from app.services import inventory


def _split(value: str | None) -> tuple[str, ...]:
    """Turn a stored comma-separated list into a tuple."""
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


def load_rules(db: Session) -> list[CapabilityRule]:
    """Read the active capability rows into plain domain objects.

    The domain engine never sees a SQLAlchemy model, which is what keeps it
    testable without a database.
    """
    rows = db.scalars(select(ProcessCapability).where(ProcessCapability.is_active.is_(True)))
    return [
        CapabilityRule(
            shape=row.shape,
            min_size_mm=row.min_size_mm,
            max_size_mm=row.max_size_mm,
            min_length_mm=row.min_length_mm,
            max_length_mm=row.max_length_mm,
            tolerance_grades=_split(row.tolerance_grades),
            available_processes=_split(row.available_processes),
            supported_families=_split(row.supported_families),
            standard_lead_time_days=row.standard_lead_time_days,
            is_demo_data=row.is_demo_data,
        )
        for row in rows
    ]


def size_for_item(item: RFQItem) -> float | None:
    """The dimension that defines this bar's cross-section."""
    if item.shape == "round":
        return item.diameter_mm
    if item.shape == "square":
        return item.width_mm or item.thickness_mm
    if item.shape == "hex":
        return item.across_flats_mm
    if item.shape == "flat":
        # For a flat bar the larger dimension is the one that limits the mill.
        candidates = [d for d in (item.width_mm, item.thickness_mm) if d]
        return max(candidates) if candidates else None
    return item.diameter_mm or item.across_flats_mm or item.width_mm


def build_request(item: RFQItem) -> FeasibilityRequest:
    """Translate an RFQ line into a feasibility question."""
    material = find_material(item.material_grade) if item.material_grade else None
    return FeasibilityRequest(
        shape=item.shape,
        size_mm=size_for_item(item),
        length_mm=item.length_mm,
        tolerance=item.tolerance,
        material_grade=item.material_grade,
        material_family=material.family if material else None,
        material_is_known=material is not None,
        quantity_kg=item.quantity_kg,
        requested_delivery_date=item.requested_delivery_date,
        testing_requirements=item.testing_requirements,
        surface_finish=item.surface_finish,
    )


def assess(db: Session, item: RFQItem) -> tuple[FeasibilityResult, inventory.AvailabilityResult]:
    """Run the full assessment: capability rules plus stock availability."""
    request = build_request(item)
    result = check_feasibility(request, load_rules(db))

    availability = inventory.check_availability(
        db,
        material_code=item.material_grade,
        shape=item.shape,
        size_mm=size_for_item(item),
        required_kg=item.quantity_kg,
    )

    # Stock does not change whether a job is *possible* - only how it is
    # planned and costed - so it is reported as a warning, never a refusal.
    if availability.purchase_required and availability.required_kg > 0:
        result.warnings.append(f"Stock: {availability.note}")
        result.required_actions.append(
            f"Raise a purchase requirement for {availability.shortage_kg:,.0f} kg "
            "of raw material."
        )
    elif availability.required_kg > 0:
        result.assumptions.append(f"Stock: {availability.note}")

    return result, availability
