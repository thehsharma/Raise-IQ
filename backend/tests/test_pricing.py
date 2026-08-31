"""Tests for margin vs markup (the distinction that quietly loses money)."""

from decimal import Decimal as D

import pytest

from app.core.errors import InvalidInputError
from app.domain.pricing import (
    margin_percent,
    margin_to_markup,
    markup_percent,
    markup_to_margin,
    price_from_margin,
    price_from_markup,
)


class TestMarginIsNotMarkup:
    def test_same_sale_gives_two_different_percentages(self):
        """Cost 100, price 125: that is 25% markup but only 20% margin."""
        cost, price = D("100"), D("125")
        assert markup_percent(price, cost) == pytest.approx(D("25"))
        assert margin_percent(price, cost) == pytest.approx(D("20"))

    def test_margin_pricing_is_not_the_same_as_markup_pricing(self):
        """Applying 25% as a markup earns less than 25% margin."""
        cost = D("100")
        assert price_from_margin(cost, D("25")) == pytest.approx(D("133.3333"), abs=D("0.001"))
        assert price_from_markup(cost, D("25")) == D("125.00")


class TestPriceFromMargin:
    @pytest.mark.parametrize(
        "margin,expected",
        [(D("0"), D("100")), (D("20"), D("125")), (D("50"), D("200")), (D("80"), D("500"))],
    )
    def test_known_values(self, margin, expected):
        assert price_from_margin(D("100"), margin) == pytest.approx(expected)

    def test_price_actually_delivers_the_requested_margin(self):
        """Round trip: price it for 18%, then measure the margin - it must be 18%."""
        cost = D("419429.38")
        price = price_from_margin(cost, D("18"))
        assert margin_percent(price, cost) == pytest.approx(D("18"), abs=D("0.0001"))

    def test_hundred_percent_margin_is_rejected(self):
        with pytest.raises(InvalidInputError, match="mathematically"):
            price_from_margin(D("100"), D("100"))

    def test_negative_margin_is_rejected(self):
        with pytest.raises(InvalidInputError, match="cannot be negative"):
            price_from_margin(D("100"), D("-5"))


class TestConversions:
    @pytest.mark.parametrize(
        "margin,markup", [(D("20"), D("25")), (D("50"), D("100")), (D("0"), D("0"))]
    )
    def test_margin_and_markup_convert_both_ways(self, margin, markup):
        assert margin_to_markup(margin) == pytest.approx(markup)
        assert markup_to_margin(markup) == pytest.approx(margin)

    def test_undefined_measures_return_zero_rather_than_crashing(self):
        """A draft costing with no price or no cost must not blow up."""
        assert margin_percent(D("0"), D("100")) == D("0")
        assert markup_percent(D("100"), D("0")) == D("0")
