"""Money helpers.

Why ``Decimal`` and not ``float``?

    >>> 0.1 + 0.2
    0.30000000000000004

Floats store numbers in binary, so ordinary decimal fractions like 0.1 cannot
be represented exactly. For graphics that is irrelevant; for a quotation a
customer will pay against, those tiny errors accumulate across line items and
the totals stop adding up. ``Decimal`` stores digits the way a human writes
them, so rupees behave like rupees.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.core.errors import InvalidInputError

#: Rupees and paise.
MONEY_DP = Decimal("0.01")
#: Weights down to the gram.
WEIGHT_DP = Decimal("0.001")
#: Per-kg rates keep more digits, because they get multiplied by big weights.
RATE_DP = Decimal("0.0001")
#: Percentages shown to two decimals.
PERCENT_DP = Decimal("0.01")

ZERO = Decimal("0")
HUNDRED = Decimal("100")


def to_decimal(value: object, field_name: str) -> Decimal:
    """Convert user input into a Decimal, or fail with a readable message.

    Floats are converted via ``str`` on purpose: ``Decimal(0.1)`` keeps the
    binary error, while ``Decimal(str(0.1))`` gives exactly ``0.1``.
    """
    if isinstance(value, Decimal):
        candidate = value
    else:
        try:
            candidate = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise InvalidInputError(
                f"{field_name} must be a number (received {value!r})."
            ) from exc

    if not candidate.is_finite():
        raise InvalidInputError(f"{field_name} must be a finite number (received {value!r}).")
    return candidate


def money(value: Decimal) -> Decimal:
    """Round to 2 decimal places, half-up - the way an invoice rounds."""
    return value.quantize(MONEY_DP, rounding=ROUND_HALF_UP)


def weight(value: Decimal) -> Decimal:
    """Round a weight to the nearest gram."""
    return value.quantize(WEIGHT_DP, rounding=ROUND_HALF_UP)


def rate(value: Decimal) -> Decimal:
    """Round a per-kg rate to 4 decimal places."""
    return value.quantize(RATE_DP, rounding=ROUND_HALF_UP)


def percent(value: Decimal) -> Decimal:
    """Round a percentage to 2 decimal places."""
    return value.quantize(PERCENT_DP, rounding=ROUND_HALF_UP)
