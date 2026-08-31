"""Engineering endpoints - deterministic weight calculations (Module G)."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.errors import InvalidInputError
from app.domain.materials import REFERENCE_MATERIALS, find_material
from app.domain.weights import calculate_weight
from app.schemas.weights import MaterialResponse, WeightRequest, WeightResponse

router = APIRouter(prefix="/engineering", tags=["engineering"])


@router.get(
    "/materials",
    response_model=list[MaterialResponse],
    summary="List reference material densities",
)
def list_materials() -> list[MaterialResponse]:
    """Return the reference density table.

    These are published engineering densities, not a statement of what Raise
    Industries stocks or can produce.
    """
    return [
        MaterialResponse(
            code=m.code,
            name=m.name,
            density_g_per_cm3=m.density_g_per_cm3,
            family=m.family,
            aliases=list(m.aliases),
        )
        for m in REFERENCE_MATERIALS.values()
    ]


@router.post(
    "/weight",
    response_model=WeightResponse,
    summary="Calculate theoretical bar weight",
)
def calculate_bar_weight(payload: WeightRequest) -> WeightResponse:
    """Calculate the theoretical weight of a bar item.

    Density comes from an explicit ``density_g_per_cm3`` if given, otherwise
    from the grade table. An unrecognised grade is an error, not a guess:
    quoting the wrong steel's density would silently misprice the whole job.
    """
    density, source = _resolve_density(payload)

    result = calculate_weight(
        payload.shape,
        density_g_per_cm3=density,
        length_mm=payload.length_mm,
        quantity_pieces=payload.quantity_pieces,
        diameter_mm=payload.diameter_mm,
        side_mm=payload.side_mm,
        across_flats_mm=payload.across_flats_mm,
        width_mm=payload.width_mm,
        thickness_mm=payload.thickness_mm,
    )

    return WeightResponse(
        shape=result.shape,
        density_g_per_cm3=result.density_g_per_cm3,
        density_source=source,
        section_area_mm2=result.section_area_mm2,
        kg_per_metre=result.kg_per_metre,
        length_mm=result.length_mm,
        weight_per_piece_kg=result.weight_per_piece_kg,
        quantity_pieces=result.quantity_pieces,
        total_weight_kg=result.total_weight_kg,
        dimensions_mm=result.dimensions_mm,
    )


def _resolve_density(payload: WeightRequest) -> tuple[float, str]:
    """Work out which density to use, and record where it came from."""
    if payload.density_g_per_cm3 is not None:
        return payload.density_g_per_cm3, "supplied by caller"

    if payload.material_grade:
        material = find_material(payload.material_grade)
        if material is None:
            raise InvalidInputError(
                f"Grade '{payload.material_grade}' is not in the reference table. "
                "Send density_g_per_cm3 explicitly, or add the grade to the "
                "material master.",
            )
        return material.density_g_per_cm3, f"reference table ({material.code})"

    raise InvalidInputError(
        "Provide either material_grade or density_g_per_cm3 so the weight can "
        "be calculated."
    )
