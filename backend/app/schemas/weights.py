"""Request and response models for the weight endpoints.

Note on numbers: the API speaks in plain JSON numbers, but the calculation
itself is done in the domain layer. The schema's job is only to describe the
shape of the message, not to re-implement any business rule.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.domain.weights import BarShape


class WeightRequest(BaseModel):
    """One bar item to be weighed."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "shape": "round",
                "material_grade": "EN8",
                "diameter_mm": 28,
                "length_mm": 3000,
                "quantity_pieces": 100,
            }
        }
    )

    shape: BarShape = Field(description="Bar cross-section: round, square, hex or flat.")
    length_mm: float = Field(description="Cut length of one piece, in millimetres.")
    quantity_pieces: int = Field(default=1, description="Number of pieces.")

    # Supply either a known grade (density is looked up) or an explicit density.
    material_grade: str | None = Field(
        default=None, description="Grade code such as EN8. Used to look up density."
    )
    density_g_per_cm3: float | None = Field(
        default=None,
        description="Explicit density. Overrides the grade lookup when supplied.",
    )

    # Shape-specific dimensions. Only the ones the shape needs are used.
    diameter_mm: float | None = Field(default=None, description="Round bar only.")
    side_mm: float | None = Field(default=None, description="Square bar only.")
    across_flats_mm: float | None = Field(default=None, description="Hex bar only.")
    width_mm: float | None = Field(default=None, description="Flat bar only.")
    thickness_mm: float | None = Field(default=None, description="Flat bar only.")


class WeightResponse(BaseModel):
    """The calculated theoretical weight and the working behind it."""

    shape: BarShape
    density_g_per_cm3: float
    density_source: str = Field(
        description="Where the density came from: the grade table or the caller."
    )
    section_area_mm2: float
    kg_per_metre: float
    length_mm: float
    weight_per_piece_kg: float
    quantity_pieces: int
    total_weight_kg: float
    dimensions_mm: dict[str, float]
    note: str = Field(
        default=(
            "Theoretical weight from nominal dimensions. It excludes tolerance "
            "band, cutting loss and end crops - those belong in the costing yield."
        )
    )


class MaterialResponse(BaseModel):
    """A grade in the reference density table."""

    code: str
    name: str
    density_g_per_cm3: float
    family: str
    aliases: list[str]
