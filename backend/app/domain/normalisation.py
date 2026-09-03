"""Module E - normalising the many ways people write the same thing.

A customer writes ``EN-8``, ``EN 8`` or ``en8``. They write ``Ø28``, ``DIA 28``,
``28mm dia`` or ``28 Ø``. They write ``5 MT``, ``5 tonne``, ``5000 kgs``.

All of these mean one thing, and the rest of the system should only ever see
that one thing. Normalising here - in deterministic, tested code rather than in
a prompt - means the conversion is exact and identical every time.

THE ONE RULE: never silently map something uncertain.

Converting ``MT`` to kilograms is arithmetic and always safe. Deciding that a
customer's ``SAE 1040`` is "close enough" to ``C45`` is an engineering judgement
that could put the wrong steel in a furnace, so that kind of mapping is flagged
for a human instead of applied.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.domain.materials import find_material

# ---------------------------------------------------------------------------
# Weight units
# ---------------------------------------------------------------------------

#: Multipliers to convert a quantity into kilograms.
WEIGHT_UNITS_TO_KG: dict[str, float] = {
    "kg": 1.0, "kgs": 1.0, "kilo": 1.0, "kilos": 1.0,
    "kilogram": 1.0, "kilograms": 1.0,
    "g": 0.001, "gram": 0.001, "grams": 0.001,
    "mt": 1000.0, "ton": 1000.0, "tons": 1000.0,
    "tonne": 1000.0, "tonnes": 1000.0, "t": 1000.0,
    "quintal": 100.0, "qtl": 100.0,
    "lb": 0.453592, "lbs": 0.453592, "pound": 0.453592, "pounds": 0.453592,
}

#: Units that count pieces rather than weight. These cannot become kilograms
#: without also knowing the size and length of each piece.
PIECE_UNITS = {"pc", "pcs", "piece", "pieces", "no", "nos", "number", "bar", "bars"}

#: Multipliers to convert a length into millimetres.
LENGTH_UNITS_TO_MM: dict[str, float] = {
    "mm": 1.0, "millimetre": 1.0, "millimeter": 1.0, "millimetres": 1.0,
    "cm": 10.0, "centimetre": 10.0, "centimeter": 10.0,
    "m": 1000.0, "mtr": 1000.0, "mtrs": 1000.0, "meter": 1000.0,
    "metre": 1000.0, "meters": 1000.0, "metres": 1000.0,
    "ft": 304.8, "feet": 304.8, "foot": 304.8,
    "in": 25.4, "inch": 25.4, "inches": 25.4,
}

#: Words customers use for each cross-section.
SHAPE_SYNONYMS: dict[str, str] = {
    "round": "round", "rounds": "round", "rnd": "round", "circular": "round",
    "dia": "round", "diameter": "round", "bright bar": "round", "rod": "round",
    "square": "square", "sq": "square", "squares": "square",
    "hex": "hex", "hexagon": "hex", "hexagonal": "hex", "hexa": "hex",
    "flat": "flat", "flats": "flat", "rectangular": "flat", "rectangle": "flat",
    "strip": "flat",
}


@dataclass
class NormalisedValue:
    """A converted value plus an honest account of how it was obtained."""

    value: float | str | None
    original: str
    #: 1.0 = pure arithmetic. Lower means a judgement was involved.
    confidence: float = 1.0
    note: str | None = None
    #: True when a human must confirm before the value is used commercially.
    needs_review: bool = False


@dataclass
class GradeNormalisation:
    """The result of interpreting a material grade."""

    normalised: str | None
    original: str
    matched_code: str | None = None
    density_g_per_cm3: float | None = None
    confidence: float = 0.0
    needs_review: bool = True
    note: str | None = None
    warnings: list[str] = field(default_factory=list)


def _clean(text: str) -> str:
    return (text or "").strip()


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------

def normalise_grade(raw: str) -> GradeNormalisation:
    """Interpret a material grade written any of the usual ways.

    ``EN-8``, ``EN 8`` and ``en8`` all resolve to ``EN8`` with full confidence,
    because that is just punctuation. A grade that is not in the reference table
    is returned as-is, marked ``needs_review`` - it is never mapped onto a
    similar-looking grade, because "close enough" steel is the wrong steel.
    """
    original = _clean(raw)
    if not original:
        return GradeNormalisation(
            normalised=None, original=original, confidence=0.0, needs_review=True,
            note="No grade was stated in the enquiry.",
        )

    material = find_material(original)
    if material is not None:
        # Same grade, different punctuation or a documented alias.
        is_exact = original.upper().replace("-", "").replace(" ", "") == material.code
        return GradeNormalisation(
            normalised=material.code,
            original=original,
            matched_code=material.code,
            density_g_per_cm3=material.density_g_per_cm3,
            confidence=1.0 if is_exact else 0.95,
            needs_review=False,
            note=None if is_exact else f"Recognised '{original}' as the known alias {material.code}.",
        )

    return GradeNormalisation(
        normalised=original.upper(),
        original=original,
        confidence=0.3,
        needs_review=True,
        note=(
            f"'{original}' is not in the material master. It has NOT been mapped "
            "to a similar grade. Add it to the material master, or confirm the "
            "equivalent grade manually before quoting."
        ),
        warnings=[f"Unknown material grade: {original}"],
    )


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------

#: "across flats" is a dimension label on a HEX bar, not the shape "flat".
#: Reading it as a shape turned every hex enquiry into a flat bar - found by
#: the evaluation harness on case easy-03.
_ACROSS_FLATS_PHRASE = re.compile(r"\ba\.?\s*/?\s*f\.?\b|\bacross\s+flats?\b", re.IGNORECASE)


def normalise_shape(raw: str) -> NormalisedValue:
    """Turn any of the words for a cross-section into round/square/hex/flat."""
    original = _clean(raw)
    # Remove dimension labels before looking for shape words, so the "flats"
    # in "across flats" cannot be mistaken for a flat bar.
    lowered = _ACROSS_FLATS_PHRASE.sub(" ", original.lower())

    if not lowered:
        return NormalisedValue(None, original, 0.0, "No shape stated.", needs_review=True)

    if lowered in SHAPE_SYNONYMS:
        return NormalisedValue(SHAPE_SYNONYMS[lowered], original, 1.0)

    # Longest match first, so "bright bar" is preferred over "bar".
    for word in sorted(SHAPE_SYNONYMS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(word)}\b", lowered):
            return NormalisedValue(
                SHAPE_SYNONYMS[word], original, 0.9, f"Read '{word}' as a shape."
            )

    return NormalisedValue(
        None, original, 0.0, f"'{original}' is not a shape RaiseIQ recognises.",
        needs_review=True,
    )


# ---------------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------------

#: The unit alternation is built from the conversion table itself, longest
#: first. Two reasons: a unit can never be in the table but missing from the
#: regex (the bug that made "10 ft" parse as 10 metres), and longest-first
#: ordering stops "mtr" being matched as a bare "m".
_LENGTH_UNIT_ALTERNATION = "|".join(
    re.escape(unit) for unit in sorted(LENGTH_UNITS_TO_MM, key=len, reverse=True)
)

#: Matches "28", "28.5", "Ø28", "dia 28", "28 mm", "28mm dia", "1 inch", "10 ft".
#: The trailing lookahead requires the unit to end at a non-letter, so "28
#: minutes" is not read as 28 metres.
_DIMENSION_PATTERN = re.compile(
    r"(?:(?P<prefix>\u00f8|dia\.?|diameter|af|across\s+flats)\s*)?"
    r"(?P<number>\d+(?:\.\d+)?)\s*"
    rf"(?P<unit>{_LENGTH_UNIT_ALTERNATION}|\"|')?"
    r"(?![a-zA-Z])",
    re.IGNORECASE,
)


def normalise_dimension(raw: str, default_unit: str = "mm") -> NormalisedValue:
    """Read a cross-section dimension and return it in millimetres.

    A bare number is assumed to be millimetres, because that is what a bright
    bar enquiry means by default - but the assumption is recorded in the note
    rather than hidden.
    """
    original = _clean(raw)
    if not original:
        return NormalisedValue(None, original, 0.0, "No dimension stated.", needs_review=True)

    match = _DIMENSION_PATTERN.search(original)
    if not match:
        return NormalisedValue(
            None, original, 0.0, f"No number found in '{original}'.", needs_review=True
        )

    number = float(match.group("number"))
    unit = (match.group("unit") or default_unit).lower().strip()
    unit = {'"': "in", "'": "ft"}.get(unit, unit)

    factor = LENGTH_UNITS_TO_MM.get(unit)
    if factor is None:
        return NormalisedValue(
            None, original, 0.0, f"Unit '{unit}' is not recognised.", needs_review=True
        )

    millimetres = round(number * factor, 4)
    if unit == default_unit == "mm" and not match.group("unit"):
        return NormalisedValue(
            millimetres, original, 0.9, "No unit was given; assumed millimetres."
        )
    return NormalisedValue(millimetres, original, 1.0)


def normalise_length(raw: str) -> NormalisedValue:
    """Read a bar length and return it in millimetres.

    Lengths are the one place where a bare number is genuinely ambiguous:
    ``3`` almost certainly means 3 metres, while ``3000`` means 3000 mm. The
    rule below encodes that, and flags the guess for review either way.
    """
    original = _clean(raw)
    if not original:
        return NormalisedValue(None, original, 0.0, "No length stated.", needs_review=True)

    match = _DIMENSION_PATTERN.search(original)
    if not match:
        return NormalisedValue(
            None, original, 0.0, f"No number found in '{original}'.", needs_review=True
        )

    number = float(match.group("number"))
    unit_text = match.group("unit")

    if unit_text:
        unit = unit_text.lower().strip()
        unit = {'"': "in", "'": "ft"}.get(unit, unit)
        factor = LENGTH_UNITS_TO_MM.get(unit)
        if factor is None:
            return NormalisedValue(
                None, original, 0.0, f"Unit '{unit}' is not recognised.", needs_review=True
            )
        return NormalisedValue(round(number * factor, 4), original, 1.0)

    # No unit given. A small number is metres; a large one is millimetres.
    if number <= 20:
        return NormalisedValue(
            round(number * 1000.0, 4), original, 0.7,
            f"'{original}' had no unit. A length of {number:g} was read as metres.",
            needs_review=True,
        )
    return NormalisedValue(
        number, original, 0.8,
        f"'{original}' had no unit; read as millimetres.", needs_review=True,
    )


# ---------------------------------------------------------------------------
# Quantities
# ---------------------------------------------------------------------------

_QUANTITY_PATTERN = re.compile(
    r"(?P<number>\d+(?:[.,]\d+)?)\s*(?P<unit>[a-zA-Z]+\.?)?", re.IGNORECASE
)


@dataclass
class QuantityNormalisation:
    """A quantity, plus its weight in kilograms when that is knowable."""

    quantity: float | None
    unit: str | None
    quantity_kg: float | None
    original: str
    confidence: float = 0.0
    needs_review: bool = False
    note: str | None = None


def normalise_quantity(raw: str) -> QuantityNormalisation:
    """Read a quantity and convert it to kilograms where possible.

    A quantity in pieces deliberately returns ``quantity_kg=None``: turning
    pieces into kilograms needs the size and length as well, and that
    calculation belongs to the weight engine, not to a text parser.
    """
    original = _clean(raw)
    if not original:
        return QuantityNormalisation(
            None, None, None, original, 0.0, True, "No quantity stated."
        )

    match = _QUANTITY_PATTERN.search(original.replace(",", ""))
    if not match:
        return QuantityNormalisation(
            None, None, None, original, 0.0, True, f"No number found in '{original}'."
        )

    number = float(match.group("number"))
    unit_raw = (match.group("unit") or "").lower().rstrip(".")

    if not unit_raw:
        return QuantityNormalisation(
            number, None, None, original, 0.4, True,
            f"'{original}' has no unit. Confirm whether this is kilograms, "
            "tonnes or pieces.",
        )

    if unit_raw in WEIGHT_UNITS_TO_KG:
        kilograms = round(number * WEIGHT_UNITS_TO_KG[unit_raw], 4)
        return QuantityNormalisation(
            number, unit_raw, kilograms, original, 1.0, False,
            None if unit_raw in {"kg", "kgs"} else f"{number:g} {unit_raw} = {kilograms:g} kg.",
        )

    if unit_raw in PIECE_UNITS:
        return QuantityNormalisation(
            number, "pcs", None, original, 1.0, False,
            "Quantity is in pieces. The total weight is calculated from the "
            "size and length, once those are confirmed.",
        )

    return QuantityNormalisation(
        number, unit_raw, None, original, 0.3, True,
        f"Unit '{unit_raw}' is not recognised. Confirm the quantity manually.",
    )


# ---------------------------------------------------------------------------
# Tolerance
# ---------------------------------------------------------------------------

#: ISO shaft tolerance grades commonly quoted for bright bar.
_TOLERANCE_PATTERN = re.compile(r"\b([hjk])\s?(\d{1,2})\b", re.IGNORECASE)


def normalise_tolerance(raw: str) -> NormalisedValue:
    """Read an ISO tolerance such as ``h9``, ``H 9`` or ``h-9``."""
    original = _clean(raw)
    if not original:
        return NormalisedValue(None, original, 0.0, "No tolerance stated.", needs_review=True)

    match = _TOLERANCE_PATTERN.search(original.replace("-", " "))
    if match:
        letter, number = match.group(1).lower(), match.group(2)
        return NormalisedValue(f"{letter}{number}", original, 1.0)

    return NormalisedValue(
        original, original, 0.4,
        f"'{original}' is not a standard ISO tolerance grade. Confirm manually.",
        needs_review=True,
    )
