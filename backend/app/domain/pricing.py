"""Margin and markup mathematics.

These two are constantly confused, and confusing them quietly loses money.

    Cost = 100, Selling price = 125

    Markup  = profit / COST          = 25 / 100 = 25%
    Margin  = profit / SELLING PRICE = 25 / 125 = 20%

Same transaction, two different numbers. A salesperson who is told "keep 25%"
and applies it as markup earns 20% margin, not 25%. RaiseIQ therefore never
uses a bare word like "percentage": every function below says which of the two
it means, and the costing engine reports both.

Conversions between them:

    markup = margin / (1 - margin)
    margin = markup / (1 + markup)
"""

from __future__ import annotations

from decimal import Decimal

from app.core.errors import InvalidInputError
from app.domain.money import HUNDRED, ZERO

#: A 100% margin would mean selling at infinite price for any non-zero cost,
#: so the target margin must stay strictly below this.
MAX_MARGIN_PERCENT = Decimal("99.99")


def price_from_margin(cost: Decimal, margin_percent: Decimal) -> Decimal:
    """Selling price that yields ``margin_percent`` GROSS MARGIN on that price.

    Derivation: margin = (price - cost) / price, so price = cost / (1 - margin).
    """
    if cost < ZERO:
        raise InvalidInputError(f"Cost cannot be negative (received {cost}).")
    if margin_percent < ZERO:
        raise InvalidInputError(
            f"Target gross margin cannot be negative (received {margin_percent}%)."
        )
    if margin_percent > MAX_MARGIN_PERCENT:
        raise InvalidInputError(
            f"Target gross margin must be below {MAX_MARGIN_PERCENT}% "
            f"(received {margin_percent}%). A margin of 100% is mathematically "
            "impossible because it would need an infinite selling price."
        )
    return cost / (Decimal("1") - margin_percent / HUNDRED)


def price_from_markup(cost: Decimal, markup_percent: Decimal) -> Decimal:
    """Selling price that adds ``markup_percent`` ON TOP OF COST."""
    if cost < ZERO:
        raise InvalidInputError(f"Cost cannot be negative (received {cost}).")
    if markup_percent < ZERO:
        raise InvalidInputError(f"Markup cannot be negative (received {markup_percent}%).")
    return cost * (Decimal("1") + markup_percent / HUNDRED)


def margin_percent(price: Decimal, cost: Decimal) -> Decimal:
    """Gross margin as a percentage OF THE SELLING PRICE.

    Returns 0 when the price is 0, because margin is undefined on a zero sale
    and raising here would break an otherwise valid draft costing.
    """
    if price == ZERO:
        return ZERO
    return (price - cost) / price * HUNDRED


def markup_percent(price: Decimal, cost: Decimal) -> Decimal:
    """Markup as a percentage OF COST.

    Returns 0 when cost is 0, because markup is undefined against zero cost.
    """
    if cost == ZERO:
        return ZERO
    return (price - cost) / cost * HUNDRED


def margin_to_markup(margin_pct: Decimal) -> Decimal:
    """Convert a gross margin percentage into the equivalent markup."""
    if margin_pct >= HUNDRED:
        raise InvalidInputError("A margin of 100% or more has no equivalent markup.")
    return margin_pct / (HUNDRED - margin_pct) * HUNDRED


def markup_to_margin(markup_pct: Decimal) -> Decimal:
    """Convert a markup percentage into the equivalent gross margin."""
    if markup_pct <= Decimal("-100"):
        raise InvalidInputError("A markup of -100% or less has no equivalent margin.")
    return markup_pct / (HUNDRED + markup_pct) * HUNDRED
