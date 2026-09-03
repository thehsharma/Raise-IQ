"""Tests for the commercial costing engine (Module H)."""

from decimal import Decimal as D

import pytest

from app.core.errors import InvalidInputError
from app.domain.costing import CostingInput, calculate_costing


def build(**overrides) -> CostingInput:
    """A realistic baseline costing, with fields overridable per test.

    All figures are PLACEHOLDER demo values, not Raise Industries data.
    """
    base = {
        "finished_weight_kg": 5000,
        "process_yield_percent": 92,
        "raw_material_rate_per_kg": 62,
        "process_rate_per_kg": 8,
        "setup_cost": 5000,
        "testing_cost": 2500,
        "packaging_cost": 3000,
        "freight_cost": 12000,
        "overhead_percent": 5,
        "target_gross_margin_percent": 18,
        "tax_percent": 18,
    }
    base.update(overrides)
    return CostingInput.from_raw(**base)


class TestYieldMathematics:
    def test_raw_material_required_accounts_for_process_loss(self):
        """At 92% yield, shipping 5000 kg needs 5434.783 kg of input."""
        result = calculate_costing(build())
        assert result.raw_material_required_kg == D("5434.783")

    def test_full_yield_needs_exactly_the_finished_weight(self):
        result = calculate_costing(build(process_yield_percent=100))
        assert result.raw_material_required_kg == D("5000.000")

    def test_lower_yield_costs_more(self):
        high = calculate_costing(build(process_yield_percent=95))
        low = calculate_costing(build(process_yield_percent=75))
        assert low.total_cost > high.total_cost

    def test_yield_above_100_percent_is_rejected(self):
        """A yield over 100% would mean the process created metal from nothing."""
        with pytest.raises(InvalidInputError, match="created metal out of nothing"):
            build(process_yield_percent=105)

    @pytest.mark.parametrize("bad_yield", [0, -10])
    def test_zero_or_negative_yield_is_rejected(self, bad_yield):
        with pytest.raises(InvalidInputError, match="Process yield"):
            build(process_yield_percent=bad_yield)


class TestSheetReconciles:
    """Every printed subtotal must add up to the printed total, exactly."""

    def test_direct_cost_is_the_sum_of_its_parts(self):
        r = calculate_costing(build())
        assert r.direct_cost == r.raw_material_cost + r.process_cost + r.other_cost

    def test_total_cost_is_direct_plus_overhead(self):
        r = calculate_costing(build())
        assert r.total_cost == r.direct_cost + r.overhead_amount

    def test_net_price_is_list_minus_discount(self):
        r = calculate_costing(build(discount_percent=5))
        assert r.net_selling_price == r.list_price - r.discount_amount

    def test_quotation_value_is_net_plus_tax(self):
        r = calculate_costing(build())
        assert r.quotation_value == r.net_selling_price + r.tax_amount

    def test_gross_profit_is_net_price_minus_total_cost(self):
        r = calculate_costing(build())
        assert r.gross_profit == r.net_selling_price - r.total_cost

    def test_other_cost_collects_every_lump_sum(self):
        r = calculate_costing(
            build(
                setup_cost=1000,
                machine_conversion_cost=2000,
                subcontract_cost=3000,
                testing_cost=4000,
                packaging_cost=5000,
                freight_cost=6000,
            )
        )
        assert r.other_cost == D("21000.00")


class TestMarginBehaviour:
    def test_without_discount_the_target_margin_is_achieved(self):
        r = calculate_costing(build(discount_percent=0))
        assert r.gross_margin_percent == pytest.approx(D("18"), abs=D("0.01"))

    def test_discount_erodes_margin_and_is_reported_honestly(self):
        """A 2% discount off list is NOT a 2% drop in margin - it is more."""
        r = calculate_costing(build(discount_percent=2))
        assert r.gross_margin_percent < D("18")
        assert any("discount" in w.lower() for w in r.warnings)

    def test_margin_and_markup_are_both_reported_and_differ(self):
        r = calculate_costing(build(discount_percent=0))
        assert r.markup_on_cost_percent > r.gross_margin_percent

    def test_zero_margin_prices_at_cost(self):
        r = calculate_costing(build(target_gross_margin_percent=0, discount_percent=0))
        assert r.net_selling_price == r.total_cost
        assert r.gross_profit == D("0.00")

    def test_selling_below_cost_is_flagged_for_management(self):
        """Deep discounting can go below cost. It must not pass silently."""
        r = calculate_costing(build(target_gross_margin_percent=10, discount_percent=40))
        assert r.gross_profit < 0
        assert any("BELOW cost" in w for w in r.warnings)

    def test_cost_and_selling_rates_per_kg_are_consistent(self):
        r = calculate_costing(build(discount_percent=0))
        assert r.cost_per_kg == pytest.approx(
            r.total_cost / r.finished_weight_kg, abs=D("0.001")
        )
        assert r.selling_rate_per_kg > r.cost_per_kg


class TestInvalidInputsFailSafely:
    @pytest.mark.parametrize("bad_weight", [0, -100])
    def test_non_positive_finished_weight_is_rejected(self, bad_weight):
        with pytest.raises(InvalidInputError, match="Finished weight"):
            build(finished_weight_kg=bad_weight)

    @pytest.mark.parametrize(
        "field",
        [
            "raw_material_rate_per_kg",
            "process_rate_per_kg",
            "setup_cost",
            "freight_cost",
            "overhead_percent",
            "tax_percent",
        ],
    )
    def test_negative_costs_are_rejected(self, field):
        with pytest.raises(InvalidInputError, match="cannot be negative"):
            build(**{field: -1})

    def test_margin_of_100_percent_or_more_is_rejected(self):
        with pytest.raises(InvalidInputError, match="Target gross margin"):
            build(target_gross_margin_percent=100)

    def test_discount_of_100_percent_is_rejected(self):
        with pytest.raises(InvalidInputError, match="Discount"):
            build(discount_percent=100)

    def test_non_numeric_input_is_rejected_with_a_clear_message(self):
        with pytest.raises(InvalidInputError, match="must be a number"):
            build(raw_material_rate_per_kg="sixty two")

    def test_unknown_field_is_rejected_rather_than_ignored(self):
        """Silently dropping a typo'd field would hide a costing input."""
        with pytest.raises(InvalidInputError, match="Unknown costing field"):
            CostingInput.from_raw(
                finished_weight_kg=100, raw_material_rate_per_kg=60, magic_discount=99
            )


class TestTransparency:
    def test_every_result_states_its_assumptions(self):
        r = calculate_costing(build())
        assert len(r.assumptions) >= 5
        assert any("GROSS MARGIN" in a for a in r.assumptions)

    def test_zero_material_rate_is_warned_about(self):
        """Quoting with no material cost is almost always a mistake."""
        r = calculate_costing(build(raw_material_rate_per_kg=0))
        assert any("Raw material rate is 0" in w for w in r.warnings)

    def test_suspiciously_low_yield_is_warned_about(self):
        r = calculate_costing(build(process_yield_percent=9))
        assert any("unusually low" in w for w in r.warnings)


class TestGoldenCase:
    """One fully hand-checked case. If this breaks, the engine changed."""

    def test_end_to_end_numbers(self):
        r = calculate_costing(build(discount_percent=2))
        assert r.raw_material_required_kg == D("5434.783")
        assert r.raw_material_cost == D("336956.55")   # 5434.783 x 62
        assert r.process_cost == D("40000.00")         # 5000 x 8
        assert r.other_cost == D("22500.00")           # 5000+2500+3000+12000
        assert r.direct_cost == D("399456.55")
        assert r.overhead_amount == D("19972.83")      # 5% of direct
        assert r.total_cost == D("419429.38")
        assert r.list_price == D("511499.24")          # cost / (1 - 0.18)
        assert r.discount_amount == D("10229.98")      # 2% of list
        assert r.net_selling_price == D("501269.26")
        assert r.gross_profit == D("81839.88")
        assert r.gross_margin_percent == D("16.33")
        assert r.markup_on_cost_percent == D("19.51")
        assert r.tax_amount == D("90228.47")           # 18% of net
        assert r.quotation_value == D("591497.73")
