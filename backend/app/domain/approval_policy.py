"""Module I - when does a quotation need management approval?

The thresholds are configuration, not constants, because "what margin is
acceptable" is a business decision that changes with the market and belongs to
management, not to a developer.

The policy is evaluated in deterministic code and returns *reasons*, so a
salesperson is told exactly why their quotation stopped, and management sees
exactly what they are being asked to accept.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class ApprovalPolicy:
    """The thresholds in force."""

    min_margin_percent: Decimal
    max_discount_percent: Decimal
    order_value_threshold: Decimal
    is_demo: bool = True


@dataclass
class ApprovalDecision:
    """Whether management sign-off is needed, and why."""

    approval_required: bool
    triggered_rules: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if not self.approval_required:
            return "Within policy - no management approval required."
        return "Management approval required: " + "; ".join(self.reasons)


def evaluate(
    policy: ApprovalPolicy,
    *,
    gross_margin_percent: Decimal,
    discount_percent: Decimal,
    order_value: Decimal,
) -> ApprovalDecision:
    """Apply the approval policy to one quotation.

    Every rule is checked, not just the first that fires, so management sees
    the whole picture rather than one symptom of it.
    """
    decision = ApprovalDecision(approval_required=False)

    if gross_margin_percent < policy.min_margin_percent:
        decision.approval_required = True
        decision.triggered_rules.append("min_margin")
        decision.reasons.append(
            f"the gross margin of {gross_margin_percent}% is below the "
            f"{policy.min_margin_percent}% minimum"
        )

    if discount_percent > policy.max_discount_percent:
        decision.approval_required = True
        decision.triggered_rules.append("max_discount")
        decision.reasons.append(
            f"the discount of {discount_percent}% exceeds the "
            f"{policy.max_discount_percent}% limit"
        )

    if order_value > policy.order_value_threshold:
        decision.approval_required = True
        decision.triggered_rules.append("order_value")
        decision.reasons.append(
            f"the value of {order_value:,.2f} is above the "
            f"{policy.order_value_threshold:,.2f} threshold"
        )

    if gross_margin_percent < 0:
        decision.warnings.append(
            "This quotation is priced BELOW cost. It will lose money on every "
            "kilogram supplied."
        )

    if policy.is_demo:
        decision.warnings.append(
            "These approval thresholds are PLACEHOLDER values, not Raise "
            "Industries' agreed policy."
        )

    return decision
