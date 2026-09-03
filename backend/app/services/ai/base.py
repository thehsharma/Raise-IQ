"""The contract every extraction provider must satisfy.

Keeping this interface separate from any provider is what lets RaiseIQ run
offline in mock mode, swap model vendors later, and test the whole workflow
without a network. Nothing outside this package knows which provider is in use.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field

#: Fields the extractor is asked to find. Anything not in this list is not
#: extracted at all, which keeps the model from inventing new fields.
EXTRACTABLE_FIELDS: tuple[str, ...] = (
    "customer_name",
    "material_grade",
    "standard",
    "equivalent_grade",
    "shape",
    "diameter_mm",
    "width_mm",
    "thickness_mm",
    "across_flats_mm",
    "length_mm",
    "tolerance",
    "straightness",
    "quantity",
    "quantity_unit",
    "surface_finish",
    "hardness",
    "heat_treatment",
    "testing_requirements",
    "certification_requirements",
    "packaging_requirements",
    "delivery_location",
    "requested_delivery_date",
    "customer_notes",
)

#: Fields a quotation cannot responsibly be produced without. Anything missing
#: from this list is what the review screen highlights first.
CRITICAL_FIELDS: tuple[str, ...] = (
    "material_grade",
    "shape",
    "length_mm",
    "quantity",
    "tolerance",
)


class FieldValue(BaseModel):
    """One extracted value, with the evidence needed to check it.

    ``value`` is deliberately typed as an optional string. Returning ``None``
    when the enquiry does not state something is the single most important
    behaviour of this whole layer - a plausible guess is far more dangerous
    than an obvious gap, because a gap gets reviewed and a guess does not.
    """

    value: str | None = Field(
        default=None,
        description="The value found, or null if the enquiry does not state it. Never guess.",
    )
    confidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="0 = not found, 1 = stated explicitly."
    )
    source_snippet: str | None = Field(
        default=None,
        description="The exact words from the enquiry this value came from.",
    )


class ExtractedItem(BaseModel):
    """One line of a technical specification, as read from the enquiry."""

    material_grade: FieldValue = Field(default_factory=FieldValue)
    standard: FieldValue = Field(default_factory=FieldValue)
    equivalent_grade: FieldValue = Field(default_factory=FieldValue)
    shape: FieldValue = Field(default_factory=FieldValue)
    diameter_mm: FieldValue = Field(default_factory=FieldValue)
    width_mm: FieldValue = Field(default_factory=FieldValue)
    thickness_mm: FieldValue = Field(default_factory=FieldValue)
    across_flats_mm: FieldValue = Field(default_factory=FieldValue)
    length_mm: FieldValue = Field(default_factory=FieldValue)
    tolerance: FieldValue = Field(default_factory=FieldValue)
    straightness: FieldValue = Field(default_factory=FieldValue)
    quantity: FieldValue = Field(default_factory=FieldValue)
    quantity_unit: FieldValue = Field(default_factory=FieldValue)
    surface_finish: FieldValue = Field(default_factory=FieldValue)
    hardness: FieldValue = Field(default_factory=FieldValue)
    heat_treatment: FieldValue = Field(default_factory=FieldValue)
    testing_requirements: FieldValue = Field(default_factory=FieldValue)
    certification_requirements: FieldValue = Field(default_factory=FieldValue)
    packaging_requirements: FieldValue = Field(default_factory=FieldValue)
    delivery_location: FieldValue = Field(default_factory=FieldValue)
    requested_delivery_date: FieldValue = Field(default_factory=FieldValue)
    customer_notes: FieldValue = Field(default_factory=FieldValue)


class ExtractionOutput(BaseModel):
    """The complete structured result of reading one enquiry."""

    customer_name: FieldValue = Field(default_factory=FieldValue)
    items: list[ExtractedItem] = Field(default_factory=list)
    ambiguities: list[str] = Field(
        default_factory=list,
        description="Things that are genuinely unclear and need a human decision.",
    )


class ExtractionResultBundle(BaseModel):
    """Everything the RFQ service needs to persist one extraction run."""

    output: ExtractionOutput
    mode: str
    model_used: str | None = None
    processing_ms: int = 0
    error_message: str | None = None
    #: Computed by deterministic code, not asked of the model - counting is not
    #: a job to delegate to a language model.
    missing_fields: list[str] = Field(default_factory=list)
    overall_confidence: float = 0.0


class ExtractionProvider(Protocol):
    """What any extractor must implement."""

    name: str

    def extract(self, text: str) -> ExtractionResultBundle:
        """Read an enquiry and return structured specifications."""
        ...


def compute_missing_fields(output: ExtractionOutput) -> list[str]:
    """Which critical fields were not found. Deterministic, not model-decided."""
    missing: list[str] = []
    if not output.items:
        return list(CRITICAL_FIELDS)

    for index, item in enumerate(output.items, start=1):
        for field_name in CRITICAL_FIELDS:
            field: FieldValue = getattr(item, field_name)
            if field.value is None or str(field.value).strip() == "":
                label = f"item {index}: {field_name}" if len(output.items) > 1 else field_name
                missing.append(label)
    return missing


def compute_overall_confidence(output: ExtractionOutput) -> float:
    """Average confidence across critical fields only.

    Averaging across every field would let a well-read "customer notes" mask a
    missing tolerance. Only the fields that matter commercially are scored.
    """
    scores: list[float] = []
    for item in output.items:
        for field_name in CRITICAL_FIELDS:
            field: FieldValue = getattr(item, field_name)
            scores.append(field.confidence)
    if not scores:
        return 0.0
    return round(sum(scores) / len(scores), 3)
