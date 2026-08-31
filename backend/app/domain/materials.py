"""Reference material densities.

IMPORTANT - WHAT THIS FILE IS AND IS NOT
----------------------------------------
This is a table of *published engineering densities* for common bar steels and
non-ferrous materials. Density is a property of the metal, not a business
secret, so these numbers are safe defaults.

This file does NOT say anything about Raise Industries. It is not a list of
grades the plant stocks, can roll, can draw, or can supply, and it deliberately
contains no prices, no rates and no capacities. Those are business facts and
must come from Sanchit / Raise Industries before they appear anywhere in this
codebase. See ``docs/FACTORY_DATA_REQUIRED.md``.

Every calculator accepts an explicit density argument, so nothing here is
hard-coded into the maths - this table only supplies convenient defaults.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Fallback density used when a grade is unknown but is known to be a steel.
#: 7.85 g/cm3 is the conventional figure for plain carbon steel.
DEFAULT_STEEL_DENSITY_G_PER_CM3 = 7.85


@dataclass(frozen=True)
class Material:
    """A material grade and the physical property we need from it."""

    code: str
    name: str
    density_g_per_cm3: float
    family: str
    aliases: tuple[str, ...] = field(default_factory=tuple)


#: Reference densities (g/cm3). Public engineering values, not factory data.
REFERENCE_MATERIALS: dict[str, Material] = {
    m.code: m
    for m in (
        Material("EN8", "EN8 medium carbon steel", 7.85, "carbon_steel", ("EN-8", "EN 8", "080M40")),
        Material("EN9", "EN9 medium carbon steel", 7.85, "carbon_steel", ("EN-9", "EN 9", "070M55")),
        Material("EN19", "EN19 alloy steel", 7.85, "alloy_steel", ("EN-19", "EN 19", "709M40")),
        Material("EN24", "EN24 alloy steel", 7.85, "alloy_steel", ("EN-24", "EN 24", "817M40")),
        Material("EN31", "EN31 bearing steel", 7.81, "alloy_steel", ("EN-31", "EN 31", "534A99")),
        Material("C45", "C45 carbon steel", 7.85, "carbon_steel", ("CK45", "1045", "SAE1045")),
        Material("MS", "Mild steel", 7.85, "carbon_steel", ("MILD STEEL", "1018", "SAE1018")),
        Material("SS304", "Stainless steel 304", 7.93, "stainless_steel", ("304", "AISI304", "SS-304")),
        Material("SS316", "Stainless steel 316", 7.98, "stainless_steel", ("316", "AISI316", "SS-316")),
        Material("SS410", "Stainless steel 410", 7.74, "stainless_steel", ("410", "AISI410", "SS-410")),
        Material("BRASS", "Brass", 8.50, "non_ferrous", ()),
        Material("ALUMINIUM", "Aluminium", 2.70, "non_ferrous", ("AL", "ALUMINUM")),
    )
}


def _normalise_key(raw: str) -> str:
    """Strip the punctuation people type so ``en-8`` and ``EN 8`` both match."""
    return "".join(ch for ch in raw.upper() if ch.isalnum())


#: Lookup index built once, mapping every code and alias to its material.
_INDEX: dict[str, Material] = {}
for _material in REFERENCE_MATERIALS.values():
    _INDEX[_normalise_key(_material.code)] = _material
    for _alias in _material.aliases:
        _INDEX.setdefault(_normalise_key(_alias), _material)


def find_material(grade: str) -> Material | None:
    """Look up a grade by code or known alias.

    Returns ``None`` when the grade is not recognised. It deliberately does not
    guess: silently mapping an unknown grade to a similar-looking one is how a
    quotation ends up priced against the wrong steel.
    """
    if not grade or not grade.strip():
        return None
    return _INDEX.get(_normalise_key(grade))


def density_for_grade(grade: str) -> float | None:
    """Return the reference density for a grade, or ``None`` if unknown."""
    material = find_material(grade)
    return material.density_g_per_cm3 if material else None
