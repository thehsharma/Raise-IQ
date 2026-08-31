"""Module F - the manufacturing feasibility engine.

Deterministic and rule-based. "Can we make this?" is a question about physical
machines and published capability, so it is answered by checking numbers
against configured limits - never by asking a language model, which would
produce a confident opinion with nothing behind it.

WHERE THE RULES LIVE
--------------------
Not here. This module contains the *logic* for applying capability rules; the
rules themselves are rows in ``process_capabilities``, loaded by the service
layer and passed in. That separation is what lets Raise Industries correct a
size limit by editing a record instead of asking a developer for a release.

Until real limits are supplied, the seeded rows are marked ``is_demo_data`` and
every verdict built on them says so out loud.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from app.models.enums import FeasibilityVerdict

#: Worst verdict wins when several checks disagree.
_SEVERITY: dict[FeasibilityVerdict, int] = {
    FeasibilityVerdict.FEASIBLE: 0,
    FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS: 1,
    FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED: 2,
    FeasibilityVerdict.NOT_FEASIBLE: 3,
}

_TOLERANCE_RE = re.compile(r"^([hjk])(\d{1,2})$", re.IGNORECASE)


@dataclass(frozen=True)
class CapabilityRule:
    """What the plant can do for one shape. Loaded from the database."""

    shape: str
    min_size_mm: float
    max_size_mm: float
    min_length_mm: float | None = None
    max_length_mm: float | None = None
    tolerance_grades: tuple[str, ...] = ()
    available_processes: tuple[str, ...] = ()
    supported_families: tuple[str, ...] = ()
    standard_lead_time_days: int | None = None
    is_demo_data: bool = True


@dataclass(frozen=True)
class FeasibilityRequest:
    """What the customer is asking for."""

    shape: str | None = None
    size_mm: float | None = None
    length_mm: float | None = None
    tolerance: str | None = None
    material_grade: str | None = None
    material_family: str | None = None
    material_is_known: bool = False
    quantity_kg: float | None = None
    requested_delivery_date: date | None = None
    testing_requirements: str | None = None
    surface_finish: str | None = None


@dataclass(frozen=True)
class Check:
    """One rule that was applied, and what it concluded."""

    name: str
    passed: bool
    verdict: FeasibilityVerdict
    message: str


@dataclass
class FeasibilityResult:
    """The engine's answer, with its full working shown."""

    verdict: FeasibilityVerdict
    checks: list[Check] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    required_actions: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    @property
    def is_quotable(self) -> bool:
        """Whether a quotation may proceed without stopping for management."""
        return self.verdict in (
            FeasibilityVerdict.FEASIBLE,
            FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS,
        )


def parse_tolerance_grade(tolerance: str | None) -> tuple[str, int] | None:
    """Split an ISO tolerance such as ``h9`` into its letter and number."""
    if not tolerance:
        return None
    match = _TOLERANCE_RE.match(tolerance.strip())
    if not match:
        return None
    return match.group(1).lower(), int(match.group(2))


def check_feasibility(
    request: FeasibilityRequest, rules: list[CapabilityRule]
) -> FeasibilityResult:
    """Decide whether the plant can make what the customer asked for."""
    checks: list[Check] = []
    warnings: list[str] = []
    required_actions: list[str] = []
    assumptions: list[str] = []

    # --- 1. Do we even know what shape this is? ---------------------------
    if not request.shape:
        checks.append(
            Check(
                "shape_stated", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                "No shape was specified, so no capability rule can be applied.",
            )
        )
        required_actions.append("Confirm the bar shape with the customer.")
        return _build(checks, warnings, required_actions, assumptions)

    rule = next((r for r in rules if r.shape.lower() == request.shape.lower()), None)
    if rule is None:
        checks.append(
            Check(
                "shape_supported", False, FeasibilityVerdict.NOT_FEASIBLE,
                f"No manufacturing capability is configured for '{request.shape}' bar.",
            )
        )
        required_actions.append(
            f"Add a capability rule for '{request.shape}', or decline the enquiry."
        )
        return _build(checks, warnings, required_actions, assumptions)

    checks.append(
        Check("shape_supported", True, FeasibilityVerdict.FEASIBLE,
              f"{rule.shape.title()} bar is a supported shape.")
    )

    if rule.is_demo_data:
        warnings.append(
            "This verdict is based on PLACEHOLDER capability data, not Raise "
            "Industries' actual limits. Confirm before quoting."
        )

    # --- 2. Material -------------------------------------------------------
    _check_material(request, rule, checks, required_actions)

    # --- 3. Size -----------------------------------------------------------
    _check_size(request, rule, checks, required_actions, assumptions)

    # --- 4. Length ---------------------------------------------------------
    _check_length(request, rule, checks, required_actions, warnings)

    # --- 5. Tolerance ------------------------------------------------------
    _check_tolerance(request, rule, checks, required_actions, assumptions)

    # --- 6. Testing --------------------------------------------------------
    _check_testing(request, rule, checks, required_actions)

    # --- 7. Lead time ------------------------------------------------------
    _check_lead_time(request, rule, checks, required_actions, assumptions)

    return _build(checks, warnings, required_actions, assumptions)


def _check_material(request, rule, checks, required_actions) -> None:
    if not request.material_grade:
        checks.append(
            Check("material_stated", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                  "No material grade was specified.")
        )
        required_actions.append("Confirm the material grade with the customer.")
        return

    if not request.material_is_known:
        checks.append(
            Check(
                "material_known", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                f"'{request.material_grade}' is not in the material master. It has "
                "NOT been treated as equivalent to any similar grade.",
            )
        )
        required_actions.append(
            f"Add '{request.material_grade}' to the material master, or confirm the "
            "correct equivalent grade with engineering."
        )
        return

    if rule.supported_families and request.material_family:
        if request.material_family.lower() not in {f.lower() for f in rule.supported_families}:
            checks.append(
                Check(
                    "material_family_supported", False,
                    FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                    f"{request.material_family} is not in the configured family list "
                    f"for {rule.shape} bar ({', '.join(rule.supported_families)}).",
                )
            )
            required_actions.append("Confirm with production whether this family can be processed.")
            return

    checks.append(
        Check("material_supported", True, FeasibilityVerdict.FEASIBLE,
              f"{request.material_grade} is a known, supported grade.")
    )


def _check_size(request, rule, checks, required_actions, assumptions) -> None:
    if request.size_mm is None:
        checks.append(
            Check("size_stated", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                  "No cross-section size was specified.")
        )
        required_actions.append("Confirm the bar size with the customer.")
        return

    if request.size_mm < rule.min_size_mm:
        checks.append(
            Check(
                "size_within_limits", False, FeasibilityVerdict.NOT_FEASIBLE,
                f"{request.size_mm:g} mm is below the minimum {rule.min_size_mm:g} mm "
                f"for {rule.shape} bar.",
            )
        )
        required_actions.append("Decline, or offer the nearest size the plant can produce.")
        return

    if request.size_mm > rule.max_size_mm:
        checks.append(
            Check(
                "size_within_limits", False, FeasibilityVerdict.NOT_FEASIBLE,
                f"{request.size_mm:g} mm exceeds the maximum {rule.max_size_mm:g} mm "
                f"for {rule.shape} bar.",
            )
        )
        required_actions.append("Decline, or quote as a bought-out item.")
        return

    checks.append(
        Check("size_within_limits", True, FeasibilityVerdict.FEASIBLE,
              f"{request.size_mm:g} mm is within the {rule.min_size_mm:g}-"
              f"{rule.max_size_mm:g} mm range.")
    )
    assumptions.append(
        f"Size checked against the configured range for {rule.shape} bar "
        f"({rule.min_size_mm:g}-{rule.max_size_mm:g} mm)."
    )


def _check_length(request, rule, checks, required_actions, warnings) -> None:
    if request.length_mm is None:
        checks.append(
            Check("length_stated", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                  "No bar length was specified.")
        )
        required_actions.append("Confirm the cut length with the customer.")
        return

    if rule.max_length_mm is not None and request.length_mm > rule.max_length_mm:
        checks.append(
            Check(
                "length_within_limits", False, FeasibilityVerdict.NOT_FEASIBLE,
                f"{request.length_mm:g} mm exceeds the maximum length "
                f"{rule.max_length_mm:g} mm.",
            )
        )
        required_actions.append("Offer the maximum producible length, or decline.")
        return

    if rule.min_length_mm is not None and request.length_mm < rule.min_length_mm:
        # Short bars are usually still possible - they just need cutting, which
        # costs time and creates scrap. That is a condition, not a refusal.
        checks.append(
            Check(
                "length_within_limits", False, FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS,
                f"{request.length_mm:g} mm is shorter than the standard minimum "
                f"{rule.min_length_mm:g} mm; the bar will need cutting.",
            )
        )
        warnings.append("Add cutting cost and expect additional scrap on short lengths.")
        return

    checks.append(
        Check("length_within_limits", True, FeasibilityVerdict.FEASIBLE,
              f"{request.length_mm:g} mm is a producible length.")
    )


def _check_tolerance(request, rule, checks, required_actions, assumptions) -> None:
    if not request.tolerance:
        checks.append(
            Check(
                "tolerance_stated", False, FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS,
                "No tolerance was specified; the standard commercial tolerance is assumed.",
            )
        )
        assumptions.append("No tolerance stated - standard commercial tolerance assumed.")
        required_actions.append("Confirm the required tolerance with the customer.")
        return

    if not rule.tolerance_grades:
        checks.append(
            Check("tolerance_achievable", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                  "No achievable tolerance grades are configured for this shape.")
        )
        required_actions.append("Configure achievable tolerance grades for this shape.")
        return

    requested = parse_tolerance_grade(request.tolerance)
    achievable = [parse_tolerance_grade(t) for t in rule.tolerance_grades]
    achievable = [t for t in achievable if t]

    if requested is None or not achievable:
        checks.append(
            Check(
                "tolerance_achievable", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                f"'{request.tolerance}' is not a standard ISO grade and cannot be "
                "checked automatically.",
            )
        )
        required_actions.append("Have engineering confirm this tolerance is achievable.")
        return

    letter, number = requested
    # A lower ISO number is a tighter tolerance, so the tightest the plant can
    # hold is the smallest number in its list.
    tightest = min(n for _, n in achievable)

    if number < tightest:
        checks.append(
            Check(
                "tolerance_achievable", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                f"{letter}{number} is tighter than the tightest configured grade "
                f"({letter}{tightest}).",
            )
        )
        required_actions.append(
            "Confirm with production whether this tolerance can be held, or offer "
            f"{letter}{tightest}."
        )
        return

    checks.append(
        Check("tolerance_achievable", True, FeasibilityVerdict.FEASIBLE,
              f"{letter}{number} is within the configured capability.")
    )


def _check_testing(request, rule, checks, required_actions) -> None:
    if not request.testing_requirements:
        return

    available = {p.lower() for p in rule.available_processes}
    if "testing" in available or "in_house_testing" in available:
        checks.append(
            Check("testing_available", True, FeasibilityVerdict.FEASIBLE,
                  "Requested testing can be done in house.")
        )
        return

    checks.append(
        Check(
            "testing_available", False, FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS,
            f"Testing was requested ({request.testing_requirements}) but is not "
            "configured as an in-house process; it will need subcontracting.",
        )
    )
    required_actions.append("Obtain a subcontract testing quote and add it to the costing.")


def _check_lead_time(request, rule, checks, required_actions, assumptions) -> None:
    if request.requested_delivery_date is None or rule.standard_lead_time_days is None:
        return

    days_available = (request.requested_delivery_date - date.today()).days
    assumptions.append(
        f"Lead time compared against a configured standard of "
        f"{rule.standard_lead_time_days} days."
    )

    if days_available < 0:
        checks.append(
            Check("lead_time", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                  "The requested delivery date is in the past.")
        )
        required_actions.append("Confirm the correct delivery date with the customer.")
        return

    if days_available < rule.standard_lead_time_days:
        checks.append(
            Check(
                "lead_time", False, FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED,
                f"The customer wants delivery in {days_available} days, but the "
                f"standard lead time is {rule.standard_lead_time_days} days.",
            )
        )
        required_actions.append(
            "Management to confirm whether this can be expedited, and at what cost."
        )
        return

    checks.append(
        Check("lead_time", True, FeasibilityVerdict.FEASIBLE,
              f"{days_available} days available against a {rule.standard_lead_time_days} "
              "day standard lead time.")
    )


def _build(checks, warnings, required_actions, assumptions) -> FeasibilityResult:
    """Combine the individual checks into one verdict: the worst one wins."""
    failed = [c for c in checks if not c.passed]
    verdict = FeasibilityVerdict.FEASIBLE
    for check in failed:
        if _SEVERITY[check.verdict] > _SEVERITY[verdict]:
            verdict = check.verdict

    return FeasibilityResult(
        verdict=verdict,
        checks=checks,
        reasons=[c.message for c in failed] or ["All configured capability checks passed."],
        warnings=warnings,
        required_actions=required_actions,
        assumptions=assumptions,
    )
