"""Tests for the Decimal money helpers."""

from decimal import Decimal as D

import pytest

from app.core.errors import InvalidInputError
from app.domain.money import money, percent, rate, to_decimal, weight


class TestToDecimal:
    def test_float_input_does_not_inherit_binary_error(self):
        """Decimal(0.1) keeps the float error; Decimal(str(0.1)) does not."""
        assert to_decimal(0.1, "x") == D("0.1")
        assert to_decimal(0.1, "x") + to_decimal(0.2, "x") == D("0.3")

    @pytest.mark.parametrize("value", ["12.5", 12.5, 12, D("12.5")])
    def test_accepts_the_shapes_a_web_form_sends(self, value):
        assert to_decimal(value, "x") == D(str(value))

    @pytest.mark.parametrize("bad", ["abc", None, "", float("inf"), float("nan")])
    def test_rejects_values_that_are_not_real_numbers(self, bad):
        with pytest.raises(InvalidInputError, match="x must be"):
            to_decimal(bad, "x")


class TestRounding:
    def test_money_rounds_half_up_like_an_invoice(self):
        # Python's default banker's rounding would give 2.66 here, which is not
        # what an accountant expects.
        assert money(D("2.665")) == D("2.67")
        assert money(D("2.674")) == D("2.67")

    def test_precision_of_each_helper(self):
        assert money(D("1.23456")) == D("1.23")
        assert weight(D("1.23456")) == D("1.235")
        assert rate(D("1.23456")) == D("1.2346")
        assert percent(D("1.23456")) == D("1.23")
