"""Module G - engineering weight calculations.

This module is deliberately pure: no database, no FastAPI, no AI. Given
dimensions and a density it returns a weight, and it will return the same
answer forever. Every commercial number downstream (raw material required,
cost per kg, quotation value) is built on top of these figures, so this is the
one place in RaiseIQ that must never guess.

THE CORE IDEA
-------------
Take the cross-section area of the bar in mm2. One metre of that bar is
``area_mm2 x 1000 mm3`` of metal, which is exactly ``area_mm2`` cm3 (because
1 cm3 = 1000 mm3). So:

    kg per metre = section area in mm2 x density in g/cm3 / 1000

That single conversion covers every shape; only the area formula changes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from app.core.errors import InvalidInputError

#: Classic shop-floor approximation for a mild steel round bar:
#: ``kg/m = diameter_mm^2 x 0.006165``. It is the exact formula with
#: pi/4 and 7.85 g/cm3 folded into one constant. Kept for cross-checking,
#: not used by the engine itself.
ROUND_BAR_RULE_OF_THUMB = 0.006165

# Output precision. Areas and rates keep 4 decimals; the shipped total keeps 3
# (i.e. down to the gram) which is finer than any weighbridge in a bar plant.
_AREA_DP = 4
_RATE_DP = 4
_WEIGHT_DP = 4
_TOTAL_DP = 3


class BarShape(str, Enum):
    """Bar cross-sections RaiseIQ can weigh."""

    ROUND = "round"
    SQUARE = "square"
    HEX = "hex"
    FLAT = "flat"


@dataclass(frozen=True)
class WeightResult:
    """Everything a costing sheet or quotation needs about weight."""

    shape: BarShape
    density_g_per_cm3: float
    section_area_mm2: float
    kg_per_metre: float
    length_mm: float
    weight_per_piece_kg: float
    quantity_pieces: int
    total_weight_kg: float
    dimensions_mm: dict[str, float]


def _require_positive(name: str, value: float | None) -> float:
    """Reject the dimension values that make a weight meaningless."""
    if value is None:
        raise InvalidInputError(f"{name} is required for this shape.")
    if not math.isfinite(value):
        raise InvalidInputError(f"{name} must be a real number.")
    if value <= 0:
        raise InvalidInputError(f"{name} must be greater than 0 mm (received {value}).")
    return float(value)


def section_area_mm2(
    shape: BarShape,
    *,
    diameter_mm: float | None = None,
    side_mm: float | None = None,
    across_flats_mm: float | None = None,
    width_mm: float | None = None,
    thickness_mm: float | None = None,
) -> float:
    """Return the cross-section area in mm2 for one bar.

    Formulas:
      round  : pi/4 x d^2
      square : a^2
      hex    : (sqrt(3)/2) x AF^2      where AF is the across-flats size
      flat   : width x thickness
    """
    if shape is BarShape.ROUND:
        d = _require_positive("diameter_mm", diameter_mm)
        return math.pi / 4.0 * d * d

    if shape is BarShape.SQUARE:
        a = _require_positive("side_mm", side_mm)
        return a * a

    if shape is BarShape.HEX:
        af = _require_positive("across_flats_mm", across_flats_mm)
        return math.sqrt(3.0) / 2.0 * af * af

    if shape is BarShape.FLAT:
        w = _require_positive("width_mm", width_mm)
        t = _require_positive("thickness_mm", thickness_mm)
        return w * t

    raise InvalidInputError(f"Unsupported shape: {shape!r}")


def kg_per_metre(section_area: float, density_g_per_cm3: float) -> float:
    """Convert a cross-section area (mm2) and density (g/cm3) into kg per metre."""
    if density_g_per_cm3 <= 0 or not math.isfinite(density_g_per_cm3):
        raise InvalidInputError(
            f"Density must be greater than 0 g/cm3 (received {density_g_per_cm3})."
        )
    return section_area * density_g_per_cm3 / 1000.0


def round_bar_kg_per_metre_rule_of_thumb(diameter_mm: float) -> float:
    """Shop-floor approximation for mild steel round bar. Cross-check only."""
    d = _require_positive("diameter_mm", diameter_mm)
    return d * d * ROUND_BAR_RULE_OF_THUMB


def calculate_weight(
    shape: BarShape,
    *,
    density_g_per_cm3: float,
    length_mm: float,
    quantity_pieces: int = 1,
    diameter_mm: float | None = None,
    side_mm: float | None = None,
    across_flats_mm: float | None = None,
    width_mm: float | None = None,
    thickness_mm: float | None = None,
) -> WeightResult:
    """Calculate the theoretical weight of a bar item.

    "Theoretical" matters: this is the geometric weight, before any real-world
    allowance for tolerance band, cutting loss or end crops. Those belong to
    the costing engine's yield input, not here - keeping them separate is what
    lets each number be checked on its own.
    """
    length = _require_positive("length_mm", length_mm)

    if quantity_pieces < 1:
        raise InvalidInputError(
            f"Quantity must be at least 1 piece (received {quantity_pieces})."
        )

    area = section_area_mm2(
        shape,
        diameter_mm=diameter_mm,
        side_mm=side_mm,
        across_flats_mm=across_flats_mm,
        width_mm=width_mm,
        thickness_mm=thickness_mm,
    )
    rate_per_metre = kg_per_metre(area, density_g_per_cm3)

    # Compute the total from the *unrounded* per-piece weight, then round once.
    # Rounding first and multiplying afterwards would drift on large orders.
    weight_per_piece = rate_per_metre * (length / 1000.0)
    total_weight = weight_per_piece * quantity_pieces

    dimensions = {
        key: float(value)
        for key, value in (
            ("diameter_mm", diameter_mm),
            ("side_mm", side_mm),
            ("across_flats_mm", across_flats_mm),
            ("width_mm", width_mm),
            ("thickness_mm", thickness_mm),
        )
        if value is not None
    }

    return WeightResult(
        shape=shape,
        density_g_per_cm3=density_g_per_cm3,
        section_area_mm2=round(area, _AREA_DP),
        kg_per_metre=round(rate_per_metre, _RATE_DP),
        length_mm=length,
        weight_per_piece_kg=round(weight_per_piece, _WEIGHT_DP),
        quantity_pieces=quantity_pieces,
        total_weight_kg=round(total_weight, _TOTAL_DP),
        dimensions_mm=dimensions,
    )
