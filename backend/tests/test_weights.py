"""Tests for the weight engine (Module G).

These are the foundation of every commercial number in RaiseIQ, so they are
tested against values that can be checked by hand.
"""

import math

import pytest

from app.core.errors import InvalidInputError
from app.domain.weights import (
    BarShape,
    calculate_weight,
    kg_per_metre,
    round_bar_kg_per_metre_rule_of_thumb,
    section_area_mm2,
)

STEEL = 7.85


class TestSectionArea:
    def test_round_area_matches_circle_formula(self):
        assert section_area_mm2(BarShape.ROUND, diameter_mm=28) == pytest.approx(
            math.pi / 4 * 28**2
        )

    def test_square_area_is_side_squared(self):
        assert section_area_mm2(BarShape.SQUARE, side_mm=25) == pytest.approx(625.0)

    def test_hex_area_uses_across_flats(self):
        # (sqrt(3)/2) * AF^2 = 0.86603 * 625
        assert section_area_mm2(BarShape.HEX, across_flats_mm=25) == pytest.approx(
            541.2659, abs=1e-4
        )

    def test_flat_area_is_width_times_thickness(self):
        assert section_area_mm2(BarShape.FLAT, width_mm=50, thickness_mm=10) == pytest.approx(500.0)

    @pytest.mark.parametrize("bad", [0, -1, -0.001])
    def test_zero_or_negative_dimension_is_rejected(self, bad):
        with pytest.raises(InvalidInputError):
            section_area_mm2(BarShape.ROUND, diameter_mm=bad)

    def test_missing_dimension_is_rejected(self):
        with pytest.raises(InvalidInputError, match="diameter_mm is required"):
            section_area_mm2(BarShape.ROUND)

    def test_nan_dimension_is_rejected(self):
        with pytest.raises(InvalidInputError):
            section_area_mm2(BarShape.ROUND, diameter_mm=float("nan"))

    def test_flat_needs_both_dimensions(self):
        with pytest.raises(InvalidInputError, match="thickness_mm is required"):
            section_area_mm2(BarShape.FLAT, width_mm=50)


class TestKgPerMetre:
    def test_known_steel_round_bar(self):
        # 28 mm mild steel round: 615.752 mm2 * 7.85 / 1000
        area = section_area_mm2(BarShape.ROUND, diameter_mm=28)
        assert kg_per_metre(area, STEEL) == pytest.approx(4.8337, abs=1e-4)

    def test_matches_shop_floor_rule_of_thumb(self):
        """The exact formula and the d^2 x 0.006165 rule must agree closely.

        This is the test that would catch a wrong constant or a missing pi/4.
        """
        for diameter in (10, 16, 20, 28, 40, 63, 100):
            exact = kg_per_metre(section_area_mm2(BarShape.ROUND, diameter_mm=diameter), STEEL)
            approx = round_bar_kg_per_metre_rule_of_thumb(diameter)
            assert exact == pytest.approx(approx, rel=1e-4)

    @pytest.mark.parametrize("bad_density", [0, -7.85])
    def test_invalid_density_is_rejected(self, bad_density):
        with pytest.raises(InvalidInputError, match="Density"):
            kg_per_metre(500.0, bad_density)


class TestCalculateWeight:
    def test_full_result_for_a_realistic_item(self):
        """EN8 round 28 mm x 3000 mm, 100 pieces."""
        result = calculate_weight(
            BarShape.ROUND,
            density_g_per_cm3=STEEL,
            length_mm=3000,
            quantity_pieces=100,
            diameter_mm=28,
        )
        assert result.section_area_mm2 == pytest.approx(615.7522, abs=1e-4)
        assert result.kg_per_metre == pytest.approx(4.8337, abs=1e-4)
        assert result.weight_per_piece_kg == pytest.approx(14.5010, abs=1e-3)
        assert result.total_weight_kg == pytest.approx(1450.10, abs=1e-2)

    def test_total_is_computed_before_rounding(self):
        """Rounding per piece first would drift on large quantities.

        Per-piece weight here is a long decimal; multiplying the rounded value
        by 10,000 pieces would visibly diverge from the correct total.
        """
        result = calculate_weight(
            BarShape.ROUND,
            density_g_per_cm3=STEEL,
            length_mm=1000,
            quantity_pieces=10_000,
            diameter_mm=28,
        )
        exact_total = math.pi / 4 * 28**2 * STEEL / 1000 * 1.0 * 10_000
        assert result.total_weight_kg == pytest.approx(exact_total, abs=0.01)

    def test_density_is_configurable_not_hard_coded(self):
        """Stainless is denser than carbon steel, so it must weigh more."""
        carbon = calculate_weight(
            BarShape.ROUND, density_g_per_cm3=7.85, length_mm=1000, diameter_mm=20
        )
        stainless = calculate_weight(
            BarShape.ROUND, density_g_per_cm3=7.98, length_mm=1000, diameter_mm=20
        )
        assert stainless.total_weight_kg > carbon.total_weight_kg

    def test_all_four_shapes_are_supported(self):
        cases = {
            BarShape.ROUND: {"diameter_mm": 20},
            BarShape.SQUARE: {"side_mm": 20},
            BarShape.HEX: {"across_flats_mm": 20},
            BarShape.FLAT: {"width_mm": 20, "thickness_mm": 20},
        }
        for shape, dims in cases.items():
            result = calculate_weight(
                shape, density_g_per_cm3=STEEL, length_mm=1000, **dims
            )
            assert result.total_weight_kg > 0

    def test_square_is_heavier_than_round_of_same_size(self):
        """A sanity check on geometry: a circle fits inside its square."""
        round_bar = calculate_weight(
            BarShape.ROUND, density_g_per_cm3=STEEL, length_mm=1000, diameter_mm=25
        )
        square_bar = calculate_weight(
            BarShape.SQUARE, density_g_per_cm3=STEEL, length_mm=1000, side_mm=25
        )
        assert square_bar.total_weight_kg > round_bar.total_weight_kg

    @pytest.mark.parametrize("bad_qty", [0, -5])
    def test_quantity_must_be_at_least_one(self, bad_qty):
        with pytest.raises(InvalidInputError, match="at least 1 piece"):
            calculate_weight(
                BarShape.ROUND,
                density_g_per_cm3=STEEL,
                length_mm=1000,
                quantity_pieces=bad_qty,
                diameter_mm=20,
            )

    def test_zero_length_is_rejected(self):
        with pytest.raises(InvalidInputError, match="length_mm"):
            calculate_weight(
                BarShape.ROUND, density_g_per_cm3=STEEL, length_mm=0, diameter_mm=20
            )

    def test_dimensions_are_echoed_back(self):
        """The result carries the inputs so a quotation can print them."""
        result = calculate_weight(
            BarShape.FLAT,
            density_g_per_cm3=STEEL,
            length_mm=6000,
            width_mm=50,
            thickness_mm=12,
        )
        assert result.dimensions_mm == {"width_mm": 50.0, "thickness_mm": 12.0}
