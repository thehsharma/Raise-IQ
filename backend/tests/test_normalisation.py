"""Tests for Module E - normalising how people actually write specifications."""

import pytest

from app.domain.normalisation import (
    normalise_dimension,
    normalise_grade,
    normalise_length,
    normalise_quantity,
    normalise_shape,
    normalise_tolerance,
)


class TestGrades:
    @pytest.mark.parametrize("written", ["EN8", "EN-8", "EN 8", "en8", "  en-8  "])
    def test_punctuation_variants_all_resolve(self, written):
        result = normalise_grade(written)
        assert result.normalised == "EN8"
        assert result.needs_review is False

    def test_documented_alias_is_accepted_with_a_note(self):
        result = normalise_grade("080M40")
        assert result.normalised == "EN8"
        assert result.confidence < 1.0
        assert "alias" in (result.note or "")

    def test_unknown_grade_is_flagged_and_never_substituted(self):
        """The most important test in this file.

        Quietly mapping an unknown grade onto a similar one would put the wrong
        steel in the furnace, and nothing downstream would notice.
        """
        result = normalise_grade("SAE 1040")
        assert result.needs_review is True
        assert result.matched_code is None
        assert result.normalised == "SAE 1040".upper()
        assert result.warnings

    def test_empty_grade_is_not_an_error(self):
        assert normalise_grade("").normalised is None


class TestShapes:
    @pytest.mark.parametrize(
        "written,expected",
        [
            ("round", "round"), ("ROUNDS", "round"), ("rod", "round"),
            ("sq", "square"), ("hexagonal", "hex"), ("flats", "flat"),
            ("rectangular", "flat"),
        ],
    )
    def test_synonyms(self, written, expected):
        assert normalise_shape(written).value == expected

    def test_shape_found_inside_a_sentence(self):
        assert normalise_shape("please quote round bar 28mm").value == "round"

    def test_unknown_shape_is_flagged(self):
        assert normalise_shape("octagonal").needs_review is True


class TestDimensions:
    @pytest.mark.parametrize("written", ["28", "28mm", "28 mm", "Ø28", "dia 28", "DIA 28"])
    def test_all_the_ways_people_write_a_diameter(self, written):
        assert normalise_dimension(written).value == 28.0

    def test_imperial_is_converted(self):
        assert normalise_dimension("1 inch").value == 25.4

    def test_bare_number_records_its_assumption(self):
        result = normalise_dimension("28")
        assert result.confidence < 1.0
        assert "assumed millimetres" in (result.note or "")


class TestLengths:
    @pytest.mark.parametrize(
        "written,expected",
        [("3 mtr", 3000.0), ("3000mm", 3000.0), ("3 m", 3000.0), ("2.5 metres", 2500.0)],
    )
    def test_metric_lengths(self, written, expected):
        assert normalise_length(written).value == expected

    def test_feet_are_converted_not_treated_as_metres(self):
        """Regression test: 'ft' was once missing from the unit pattern, so
        '10 ft' parsed as 10 metres - a 3x error on every imperial enquiry."""
        assert normalise_length("10 ft").value == pytest.approx(3048.0)
        assert normalise_length("6 feet").value == pytest.approx(1828.8)

    def test_small_bare_number_is_read_as_metres_and_flagged(self):
        result = normalise_length("3")
        assert result.value == 3000.0
        assert result.needs_review is True

    def test_large_bare_number_is_read_as_millimetres_and_flagged(self):
        result = normalise_length("3000")
        assert result.value == 3000.0
        assert result.needs_review is True

    def test_a_unit_lookalike_word_is_not_treated_as_a_unit(self):
        """'28 minutes' must not become 28 metres."""
        assert normalise_length("28 minutes").value == 28.0


class TestQuantities:
    @pytest.mark.parametrize(
        "written,kilograms",
        [
            ("5 MT", 5000.0), ("5 tonnes", 5000.0), ("5000 kg", 5000.0),
            ("5000 kgs", 5000.0), ("1 quintal", 100.0),
        ],
    )
    def test_weight_units_convert_to_kilograms(self, written, kilograms):
        assert normalise_quantity(written).quantity_kg == pytest.approx(kilograms)

    def test_pieces_do_not_become_kilograms(self):
        """Pieces cannot be weighed without the size and length as well."""
        result = normalise_quantity("100 pcs")
        assert result.quantity == 100
        assert result.quantity_kg is None
        assert result.needs_review is False

    def test_quantity_without_a_unit_is_flagged(self):
        result = normalise_quantity("5")
        assert result.quantity_kg is None
        assert result.needs_review is True

    def test_thousands_separator_is_handled(self):
        assert normalise_quantity("5,000 kg").quantity_kg == 5000.0


class TestTolerance:
    @pytest.mark.parametrize("written", ["h9", "H9", "h 9", "H-9"])
    def test_iso_grades(self, written):
        assert normalise_tolerance(written).value == "h9"

    def test_non_standard_tolerance_is_kept_but_flagged(self):
        result = normalise_tolerance("+/- 0.05")
        assert result.needs_review is True
