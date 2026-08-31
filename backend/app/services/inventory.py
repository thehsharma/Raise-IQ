"""Module M - inventory availability.

Deliberately small. This is not an ERP and does not try to be one: it answers
one question - "do we have the raw material for this job, and if not, how much
must be bought?" - which is what feasibility and costing actually need.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import InvalidInputError
from app.models import InventoryItem

#: How far the stocked bar size may differ from the required size and still be
#: usable. Bright bar is drawn down from a larger input, so a slightly oversize
#: bar is normal; an undersize one is useless.
_SIZE_TOLERANCE_MM = 6.0


@dataclass(frozen=True)
class AvailabilityResult:
    """What stock exists against a requirement."""

    required_kg: float
    available_kg: float
    reserved_kg: float
    usable_kg: float
    shortage_kg: float
    purchase_required: bool
    matching_locations: list[str]
    note: str
    is_demo_data: bool

    @property
    def fully_available(self) -> bool:
        return self.shortage_kg <= 0


def check_availability(
    db: Session,
    *,
    material_code: str | None,
    shape: str | None,
    size_mm: float | None,
    required_kg: float | None,
) -> AvailabilityResult:
    """Compare a requirement against usable stock.

    Reserved stock is subtracted before answering. Counting material that is
    already promised to another order is how a plant ends up double-committing
    the same bar.
    """
    if required_kg is None or required_kg <= 0:
        return AvailabilityResult(
            required_kg=0.0, available_kg=0.0, reserved_kg=0.0, usable_kg=0.0,
            shortage_kg=0.0, purchase_required=False, matching_locations=[],
            note="No quantity specified, so stock could not be checked.",
            is_demo_data=False,
        )

    if not material_code or not shape:
        return AvailabilityResult(
            required_kg=required_kg, available_kg=0.0, reserved_kg=0.0, usable_kg=0.0,
            shortage_kg=required_kg, purchase_required=True, matching_locations=[],
            note="Grade and shape are needed before stock can be checked.",
            is_demo_data=False,
        )

    statement = select(InventoryItem).where(
        func.lower(InventoryItem.material_code) == material_code.lower(),
        func.lower(InventoryItem.shape) == shape.lower(),
    )
    if size_mm is not None:
        # A bar must be at least the finished size, and not so much bigger that
        # drawing it down would waste the whole difference.
        statement = statement.where(
            InventoryItem.size_mm >= size_mm,
            InventoryItem.size_mm <= size_mm + _SIZE_TOLERANCE_MM,
        )

    matches = list(db.scalars(statement))

    available = sum(m.available_weight_kg for m in matches)
    reserved = sum(m.reserved_weight_kg for m in matches)
    usable = sum(m.usable_weight_kg for m in matches)
    shortage = max(0.0, required_kg - usable)

    if not matches:
        note = (
            f"No stock of {material_code} {shape} bar"
            + (f" near {size_mm:g} mm" if size_mm else "")
            + " was found. The full quantity must be purchased."
        )
    elif shortage > 0:
        note = (
            f"{usable:,.0f} kg usable against {required_kg:,.0f} kg required. "
            f"{shortage:,.0f} kg must be purchased."
        )
    else:
        note = f"{usable:,.0f} kg usable covers the {required_kg:,.0f} kg required."

    return AvailabilityResult(
        required_kg=round(required_kg, 3),
        available_kg=round(available, 3),
        reserved_kg=round(reserved, 3),
        usable_kg=round(usable, 3),
        shortage_kg=round(shortage, 3),
        purchase_required=shortage > 0,
        matching_locations=sorted({m.location for m in matches if m.location}),
        note=note,
        is_demo_data=any(m.is_demo_data for m in matches),
    )


def reserve(db: Session, item_id: int, weight_kg: float) -> InventoryItem:
    """Reserve stock against an order.

    Refuses to reserve more than is usable. Allowing a negative usable balance
    would let the plant promise metal it does not have.
    """
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise InvalidInputError(f"No inventory item with id {item_id}.")
    if weight_kg <= 0:
        raise InvalidInputError("Reserved weight must be greater than 0 kg.")
    if weight_kg > item.usable_weight_kg:
        raise InvalidInputError(
            f"Cannot reserve {weight_kg:,.0f} kg: only {item.usable_weight_kg:,.0f} kg "
            "is usable at this location."
        )
    item.reserved_weight_kg += weight_kg
    return item


def release(db: Session, item_id: int, weight_kg: float) -> InventoryItem:
    """Release a reservation, e.g. when an order is cancelled."""
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise InvalidInputError(f"No inventory item with id {item_id}.")
    if weight_kg <= 0:
        raise InvalidInputError("Released weight must be greater than 0 kg.")
    item.reserved_weight_kg = max(0.0, item.reserved_weight_kg - weight_kg)
    return item
