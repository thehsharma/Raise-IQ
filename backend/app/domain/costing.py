"""Module H - commercial costing engine.

Deterministic, tested, and completely free of AI. An LLM is never asked what
something should cost; it only ever helps read the customer's enquiry. Prices
are arithmetic, and arithmetic is something a computer should get exactly
right every time.

RECONCILIATION RULE
-------------------
Every figure printed on a cost sheet is rounded *before* it is used in the
next step. That means a manager can re-key the printed numbers into a
calculator and land on exactly the printed total. Carrying hidden extra digits
would be marginally more "accurate" and would make the sheet look wrong, which
is worse.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app.core.errors import InvalidInputError
from app.domain.money import HUNDRED, ZERO, money, percent, rate, to_decimal, weight
from app.domain.pricing import (
    MAX_MARGIN_PERCENT,
    margin_percent,
    markup_percent,
    price_from_margin,
)

#: Yields below this are legal but unusual for bright bar; we flag them so a
#: typo like "5%" instead of "95%" is noticed before it reaches a customer.
LOW_YIELD_WARNING_THRESHOLD = Decimal("60")


@dataclass(frozen=True)
class CostingInput:
    """Validated inputs for one costing calculation.

    All fields are ``Decimal`` by the time they land here. Build one with
    :meth:`from_raw` so that conversion and validation always happen.
    """

    finished_weight_kg: Decimal
    raw_material_rate_per_kg: Decimal
    process_yield_percent: Decimal = HUNDRED
    process_rate_per_kg: Decimal = ZERO
    setup_cost: Decimal = ZERO
    machine_conversion_cost: Decimal = ZERO
    subcontract_cost: Decimal = ZERO
    testing_cost: Decimal = ZERO
    packaging_cost: Decimal = ZERO
    freight_cost: Decimal = ZERO
    overhead_percent: Decimal = ZERO
    target_gross_margin_percent: Decimal = ZERO
    discount_percent: Decimal = ZERO
    tax_percent: Decimal = ZERO

    @classmethod
    def from_raw(cls, **raw: object) -> "CostingInput":
        """Convert loose input (str/int/float) into validated Decimals."""
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(raw) - known
        if unknown:
            raise InvalidInputError(
                "Unknown costing field(s): " + ", ".join(sorted(unknown))
            )
        converted = {name: to_decimal(value, name) for name, value in raw.items()}
        instance = cls(**converted)  # type: ignore[arg-type]
        instance.validate()
        return instance

    def validate(self) -> None:
        """Reject inputs that are impossible, so nothing fails silently later."""
        if self.finished_weight_kg <= ZERO:
            raise InvalidInputError(
                f"Finished weight must be greater than 0 kg (received "
                f"{self.finished_weight_kg})."
            )

        if self.process_yield_percent <= ZERO or self.process_yield_percent > HUNDRED:
            raise InvalidInputError(
                f"Process yield must be greater than 0% and at most 100% (received "
                f"{self.process_yield_percent}%). A yield above 100% would mean "
                "the process created metal out of nothing."
            )

        non_negative = {
            "raw_material_rate_per_kg": self.raw_material_rate_per_kg,
            "process_rate_per_kg": self.process_rate_per_kg,
            "setup_cost": self.setup_cost,
            "machine_conversion_cost": self.machine_conversion_cost,
            "subcontract_cost": self.subcontract_cost,
            "testing_cost": self.testing_cost,
            "packaging_cost": self.packaging_cost,
            "freight_cost": self.freight_cost,
            "overhead_percent": self.overhead_percent,
            "tax_percent": self.tax_percent,
        }
        for name, value in non_negative.items():
            if value < ZERO:
                raise InvalidInputError(f"{name} cannot be negative (received {value}).")

        if self.target_gross_margin_percent < ZERO:
            raise InvalidInputError(
                f"Target gross margin cannot be negative (received "
                f"{self.target_gross_margin_percent}%)."
            )
        if self.target_gross_margin_percent > MAX_MARGIN_PERCENT:
            raise InvalidInputError(
                f"Target gross margin must be below {MAX_MARGIN_PERCENT}% (received "
                f"{self.target_gross_margin_percent}%)."
            )

        if self.discount_percent < ZERO or self.discount_percent >= HUNDRED:
            raise InvalidInputError(
                f"Discount must be at least 0% and below 100% (received "
                f"{self.discount_percent}%)."
            )


@dataclass(frozen=True)
class CostingResult:
    """The full commercial picture for one item."""

    # Quantities
    finished_weight_kg: Decimal
    raw_material_required_kg: Decimal

    # Costs
    raw_material_cost: Decimal
    process_cost: Decimal
    other_cost: Decimal
    direct_cost: Decimal
    overhead_amount: Decimal
    total_cost: Decimal
    cost_per_kg: Decimal

    # Price
    list_price: Decimal
    discount_amount: Decimal
    net_selling_price: Decimal
    selling_rate_per_kg: Decimal

    # Profitability. Both measures are reported so the two can never be mixed up.
    gross_profit: Decimal
    gross_margin_percent: Decimal
    markup_on_cost_percent: Decimal

    # Tax and the number the customer sees
    tax_amount: Decimal
    quotation_value: Decimal

    warnings: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)


def calculate_costing(inputs: CostingInput) -> CostingResult:
    """Turn validated costing inputs into a full commercial breakdown."""
    finished_kg = weight(inputs.finished_weight_kg)

    # 1. How much raw material must be issued to ship this finished weight?
    #    A 90% yield means 100 kg finished needs 111.111 kg of input.
    raw_required_kg = weight(finished_kg / (inputs.process_yield_percent / HUNDRED))

    # 2. Direct costs. Each line is rounded before being added, so the sheet
    #    adds up exactly as printed.
    raw_material_cost = money(raw_required_kg * inputs.raw_material_rate_per_kg)
    process_cost = money(finished_kg * inputs.process_rate_per_kg)
    other_cost = money(
        inputs.setup_cost
        + inputs.machine_conversion_cost
        + inputs.subcontract_cost
        + inputs.testing_cost
        + inputs.packaging_cost
        + inputs.freight_cost
    )
    direct_cost = money(raw_material_cost + process_cost + other_cost)

    # 3. Overhead as a percentage of direct cost.
    overhead_amount = money(direct_cost * inputs.overhead_percent / HUNDRED)
    total_cost = money(direct_cost + overhead_amount)
    cost_per_kg = rate(total_cost / finished_kg)

    # 4. Price the job to hit the TARGET GROSS MARGIN, then apply any discount.
    list_price = money(price_from_margin(total_cost, inputs.target_gross_margin_percent))
    discount_amount = money(list_price * inputs.discount_percent / HUNDRED)
    net_selling_price = money(list_price - discount_amount)

    if net_selling_price <= ZERO:
        raise InvalidInputError(
            "The discount removes the entire selling price. Reduce the discount "
            "or raise the target margin."
        )

    selling_rate_per_kg = rate(net_selling_price / finished_kg)

    # 5. Profitability is measured on the NET price actually charged, never on
    #    the list price - that is the number the business really earns.
    gross_profit = money(net_selling_price - total_cost)
    realised_margin = percent(margin_percent(net_selling_price, total_cost))
    realised_markup = percent(markup_percent(net_selling_price, total_cost))

    # 6. Tax sits on top of the net price and is not part of profit.
    tax_amount = money(net_selling_price * inputs.tax_percent / HUNDRED)
    quotation_value = money(net_selling_price + tax_amount)

    return CostingResult(
        finished_weight_kg=finished_kg,
        raw_material_required_kg=raw_required_kg,
        raw_material_cost=raw_material_cost,
        process_cost=process_cost,
        other_cost=other_cost,
        direct_cost=direct_cost,
        overhead_amount=overhead_amount,
        total_cost=total_cost,
        cost_per_kg=cost_per_kg,
        list_price=list_price,
        discount_amount=discount_amount,
        net_selling_price=net_selling_price,
        selling_rate_per_kg=selling_rate_per_kg,
        gross_profit=gross_profit,
        gross_margin_percent=realised_margin,
        markup_on_cost_percent=realised_markup,
        tax_amount=tax_amount,
        quotation_value=quotation_value,
        warnings=_build_warnings(inputs, realised_margin, gross_profit),
        assumptions=_build_assumptions(),
    )


def _build_warnings(
    inputs: CostingInput, realised_margin: Decimal, gross_profit: Decimal
) -> list[str]:
    """Non-fatal things a human should look at before approving."""
    warnings: list[str] = []

    if gross_profit < ZERO:
        warnings.append(
            "This job is priced BELOW cost - the gross profit is negative. "
            "Management approval is required."
        )
    elif inputs.discount_percent > ZERO and realised_margin < inputs.target_gross_margin_percent:
        warnings.append(
            f"The {inputs.discount_percent}% discount reduced the realised gross margin "
            f"from a target of {inputs.target_gross_margin_percent}% to "
            f"{realised_margin}%."
        )

    if inputs.process_yield_percent < LOW_YIELD_WARNING_THRESHOLD:
        warnings.append(
            f"Process yield of {inputs.process_yield_percent}% is unusually low. "
            "Please confirm this is not a data entry error."
        )

    if inputs.raw_material_rate_per_kg == ZERO:
        warnings.append(
            "Raw material rate is 0 - the costing has no material cost in it. "
            "Enter the actual purchase rate before quoting."
        )

    return warnings


def _build_assumptions() -> list[str]:
    """State the engine's conventions in plain language, on every result.

    Writing these down means a reviewer can disagree with an assumption instead
    of having to reverse-engineer the arithmetic.
    """
    return [
        "Raw material required = finished weight divided by process yield.",
        "Process rate is charged per finished kilogram, not per input kilogram.",
        "Setup, machine conversion, subcontract, testing, packaging and freight "
        "are treated as lump-sum costs for the whole order.",
        "Overhead is applied as a percentage of direct cost.",
        "The target margin is a GROSS MARGIN on the selling price, not a markup on cost.",
        "Discount is applied to the list price; tax is applied after discount.",
        "Every line is rounded to 2 decimals before the next step, so the printed "
        "sheet reconciles exactly.",
    ]
