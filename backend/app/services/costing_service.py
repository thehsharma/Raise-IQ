"""Persisting costings for RFQ lines (Module H, applied).

The arithmetic itself lives in ``app.domain.costing`` and is not repeated here.
This module's job is to gather the inputs - weight from the engineering
calculator, material rate from the rate master - run the engine, and store both
the inputs and the outputs so the figure can be re-checked later.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import InvalidInputError
from app.domain.costing import CostingInput, CostingResult, calculate_costing
from app.domain.materials import find_material
from app.domain.weights import BarShape, calculate_weight
from app.models import AuditAction, Costing, Material, MaterialRate, RFQItem, User
from app.services import audit

#: Costing fields a user may override per job.
OVERRIDABLE = {
    "process_yield_percent",
    "raw_material_rate_per_kg",
    "process_rate_per_kg",
    "setup_cost",
    "machine_conversion_cost",
    "subcontract_cost",
    "testing_cost",
    "packaging_cost",
    "freight_cost",
    "overhead_percent",
    "target_gross_margin_percent",
    "discount_percent",
    "tax_percent",
}


def resolve_finished_weight_kg(item: RFQItem) -> tuple[Decimal, str]:
    """Work out how many kilograms this line represents.

    Two routes, in order of trust:

    1. The customer gave a weight (5 MT). Use it directly.
    2. The customer gave a piece count. Calculate the weight from the geometry
       using the tested weight engine - never by estimating.
    """
    if item.quantity_kg and item.quantity_kg > 0:
        return Decimal(str(item.quantity_kg)), "stated by the customer as a weight"

    if not item.quantity or item.quantity <= 0:
        raise InvalidInputError(
            "This line has no quantity. Complete the specification review before costing."
        )

    if not item.shape:
        raise InvalidInputError("A shape is needed to calculate weight from a piece count.")
    if not item.length_mm:
        raise InvalidInputError("A bar length is needed to calculate weight from a piece count.")

    material = find_material(item.material_grade) if item.material_grade else None
    if material is None:
        raise InvalidInputError(
            f"Material '{item.material_grade or 'unknown'}' is not in the material "
            "master, so its density is unknown and the weight cannot be calculated."
        )

    try:
        shape = BarShape(item.shape.lower())
    except ValueError as exc:
        raise InvalidInputError(f"'{item.shape}' is not a shape RaiseIQ can weigh.") from exc

    result = calculate_weight(
        shape,
        density_g_per_cm3=material.density_g_per_cm3,
        length_mm=item.length_mm,
        quantity_pieces=int(item.quantity),
        diameter_mm=item.diameter_mm,
        side_mm=item.width_mm,
        across_flats_mm=item.across_flats_mm,
        width_mm=item.width_mm,
        thickness_mm=item.thickness_mm,
    )
    return (
        Decimal(str(result.total_weight_kg)),
        f"calculated from {result.quantity_pieces} pieces at "
        f"{result.weight_per_piece_kg} kg each",
    )


def current_rate_for(db: Session, grade: str | None) -> tuple[Decimal | None, bool]:
    """The latest configured purchase rate for a grade, and whether it is demo data."""
    if not grade:
        return None, False
    material = db.scalar(select(Material).where(Material.code == grade.upper()))
    if material is None:
        return None, False
    rate = db.scalar(
        select(MaterialRate)
        .where(MaterialRate.material_id == material.id)
        .order_by(MaterialRate.effective_from.desc(), MaterialRate.id.desc())
        .limit(1)
    )
    if rate is None:
        return None, False
    return Decimal(rate.rate_per_kg), rate.is_demo_data


def calculate_and_store(
    db: Session, item: RFQItem, overrides: dict, user: User | None
) -> tuple[Costing, CostingResult, list[str]]:
    """Cost one RFQ line and save the result."""
    notes: list[str] = []

    finished_weight, weight_source = resolve_finished_weight_kg(item)
    notes.append(f"Finished weight {finished_weight} kg - {weight_source}.")

    unknown = set(overrides) - OVERRIDABLE
    if unknown:
        raise InvalidInputError(
            "Unknown costing input(s): " + ", ".join(sorted(unknown))
        )

    if "raw_material_rate_per_kg" not in overrides:
        rate, is_demo = current_rate_for(db, item.material_grade)
        if rate is None:
            raise InvalidInputError(
                f"No purchase rate is configured for '{item.material_grade or 'unknown'}'. "
                "Enter a rate for this costing, or add one to the rate master."
            )
        overrides = {**overrides, "raw_material_rate_per_kg": rate}
        notes.append(
            f"Raw material rate {rate}/kg taken from the rate master"
            + (" (PLACEHOLDER DEMO RATE)." if is_demo else ".")
        )
    else:
        notes.append(f"Raw material rate {overrides['raw_material_rate_per_kg']}/kg entered manually.")

    inputs = CostingInput.from_raw(finished_weight_kg=finished_weight, **overrides)
    result = calculate_costing(inputs)

    costing = Costing(
        rfq_item_id=item.id,
        created_by_id=user.id if user else None,
        finished_weight_kg=inputs.finished_weight_kg,
        process_yield_percent=inputs.process_yield_percent,
        raw_material_rate_per_kg=inputs.raw_material_rate_per_kg,
        process_rate_per_kg=inputs.process_rate_per_kg,
        setup_cost=inputs.setup_cost,
        machine_conversion_cost=inputs.machine_conversion_cost,
        subcontract_cost=inputs.subcontract_cost,
        testing_cost=inputs.testing_cost,
        packaging_cost=inputs.packaging_cost,
        freight_cost=inputs.freight_cost,
        overhead_percent=inputs.overhead_percent,
        target_gross_margin_percent=inputs.target_gross_margin_percent,
        discount_percent=inputs.discount_percent,
        tax_percent=inputs.tax_percent,
        raw_material_required_kg=result.raw_material_required_kg,
        total_cost=result.total_cost,
        cost_per_kg=result.cost_per_kg,
        net_selling_price=result.net_selling_price,
        selling_rate_per_kg=result.selling_rate_per_kg,
        gross_profit=result.gross_profit,
        gross_margin_percent=result.gross_margin_percent,
        markup_on_cost_percent=result.markup_on_cost_percent,
        tax_amount=result.tax_amount,
        quotation_value=result.quotation_value,
        warnings="\n".join(result.warnings) or None,
    )
    db.add(costing)
    db.flush()

    audit.record(
        db, action=AuditAction.COSTING_CALCULATED, entity_type="rfq_item", entity_id=item.id,
        user=user,
        summary=(
            f"Costed at {result.selling_rate_per_kg}/kg, margin "
            f"{result.gross_margin_percent}%, value {result.net_selling_price}"
        ),
    )
    return costing, result, notes


def latest_costing_for(db: Session, item_id: int) -> Costing | None:
    """The most recent costing for a line."""
    return db.scalar(
        select(Costing)
        .where(Costing.rfq_item_id == item_id)
        .order_by(Costing.id.desc())
        .limit(1)
    )
