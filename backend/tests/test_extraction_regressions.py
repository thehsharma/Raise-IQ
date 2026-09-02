"""Regression tests for bugs the evaluation harness found.

Each of these was a real defect that produced a *plausible wrong number* -
the most dangerous kind, because nothing downstream flags it. Each is pinned
here so it cannot come back.
"""

import pytest

from app.domain.normalisation import normalise_shape
from app.services.ai.mock import MockExtractionProvider


@pytest.fixture
def extractor():
    return MockExtractionProvider()


def first_item(extractor, text):
    return extractor.extract(text).output.items[0]


class TestAcrossFlatsIsNotAFlatBar:
    """easy-03: 'across flats' is a hex dimension, not the shape 'flat'.

    Every hex enquiry was being read as a flat bar, which would have used the
    wrong area formula and mis-weighed the entire order.
    """

    def test_hex_with_across_flats_stays_hex(self):
        assert normalise_shape("SS304 hex bar, across flats 25mm").value == "hex"

    def test_af_abbreviation_also_ignored(self):
        assert normalise_shape("SS304 hex AF 25mm").value == "hex"

    def test_a_real_flat_bar_is_still_flat(self):
        assert normalise_shape("EN8 flat bar 50 x 12").value == "flat"
        assert normalise_shape("EN8 flats 50x12").value == "flat"

    def test_end_to_end(self, extractor):
        item = first_item(extractor, "Requirement: SS304 hex bar, across flats 25mm, 4 mtr, 500 kgs")
        assert item.shape.value == "hex"
        assert float(item.across_flats_mm.value) == 25.0


class TestGradeDigitIsNotADimension:
    """medium-01: in 'EN-9 Ø32', the 9 of the grade was read as the diameter.

    The bar would have been costed at 9 mm instead of 32 mm - about a
    twelfth of the correct weight.
    """

    def test_grade_digit_is_not_taken_as_diameter(self, extractor):
        item = first_item(extractor, "bright bar EN-9 Ø32 x 3000mm, tolerance H 9")
        assert item.material_grade.value == "EN9"
        assert float(item.diameter_mm.value) == 32.0

    def test_suffix_form_still_works(self, extractor):
        item = first_item(extractor, "EN8 round bar 28mm dia x 3 mtr")
        assert float(item.diameter_mm.value) == 28.0


class TestEarliestGradeWins:
    """hard-04: a multi-item enquiry returned the second grade, not the first.

    Patterns were tried longest-first, so EN19 beat EN8 regardless of where
    each appeared. A reader would take the first product mentioned.
    """

    def test_first_grade_mentioned_is_returned(self, extractor):
        item = first_item(
            extractor, "(1) EN8 round 28mm x 3mtr, 2 MT (2) EN19 round 40mm x 6mtr, 3 MT"
        )
        assert item.material_grade.value == "EN8"

    def test_multi_grade_enquiry_is_flagged_as_ambiguous(self, extractor):
        bundle = extractor.extract("EN8 round 28mm 3mtr 2MT and EN19 round 40mm 6mtr 3MT")
        assert any("Several grades" in note for note in bundle.output.ambiguities)


class TestDiameterIsNotTheLength:
    """hard-01: in the shorthand 'en8 28 dia 3mtr', 'dia 3' was read as a
    3 mm diameter. The 'dia' belongs to the 28 before it, not the 3 after it."""

    def test_shorthand_reads_the_correct_diameter(self, extractor):
        item = first_item(extractor, "sir pls quote urgent - en8 28 dia 3mtr 5mt h9")
        assert float(item.diameter_mm.value) == 28.0
        assert float(item.length_mm.value) == 3000.0

    @pytest.mark.parametrize(
        "text,diameter",
        [
            ("EN8 dia 28 mm x 3000mm", 28.0),
            ("quote dia 40 x 6 mtr EN19", 40.0),
            ("EN8 Ø32 x 3 mtr", 32.0),
        ],
    )
    def test_other_diameter_forms_are_unaffected(self, extractor, text, diameter):
        assert float(first_item(extractor, text).diameter_mm.value) == diameter


class TestGradeDigitIsNotAQuantity:
    """Found while reading the WhatsApp bot's own replies out loud.

    "need EN19 bars urgently" was acknowledged back to the customer as
    "Quantity: 19 pcs" - the grade's digits became the order quantity, because
    a number sitting next to the word "bars" looked like a piece count. On a
    real enquiry that would have gone to costing as 19 pieces instead of the
    real tonnage.

    Same failure family as the EN-9 diameter bug: a number adjacent to a unit
    word is not automatically a measurement of that unit.
    """

    def test_a_grades_digits_are_not_read_as_a_quantity(self, extractor):
        item = first_item(extractor, "need EN19 bars urgently please quote")
        assert item.material_grade.value == "EN19"
        assert item.quantity.value is None, "the grade's digits became a quantity"

    def test_the_real_quantity_still_wins_over_the_grade(self, extractor):
        item = first_item(extractor, "EN31 bars 500 kg required")
        assert item.material_grade.value == "EN31"
        assert float(item.quantity.value) == 500.0
        assert item.quantity_unit.value == "kg"

    @pytest.mark.parametrize(
        "text,quantity,unit",
        [
            ("5000kgs EN8 round 28mm", 5000.0, "kgs"),
            ("EN8 round 28mm, 5MT", 5.0, "mt"),
            ("SS304 hex 25mm, 200pcs", 200.0, "pcs"),
        ],
    )
    def test_quantities_written_without_a_space_are_read(
        self, extractor, text, quantity, unit
    ):
        """Customers write "5000kgs" as often as "5000 kgs"."""
        item = first_item(extractor, text)
        assert float(item.quantity.value) == quantity
        assert item.quantity_unit.value == unit

    def test_a_length_unit_is_not_mistaken_for_a_quantity(self, extractor):
        """"3mtr" contains "mt". It is a length, not three tonnes."""
        item = first_item(extractor, "EN8 28mm dia x 3mtr")
        assert float(item.length_mm.value) == 3000.0
        assert item.quantity.value is None


class TestNeverInvents:
    """The behaviour that matters more than any accuracy figure."""

    def test_a_vague_enquiry_returns_nothing_rather_than_guessing(self, extractor):
        item = first_item(extractor, "Please quote for some steel bars urgently.")
        for name in ("material_grade", "diameter_mm", "length_mm", "tolerance", "quantity"):
            assert getattr(item, name).value is None, f"{name} was invented"

    def test_an_unknown_grade_is_not_mapped_to_a_similar_one(self, extractor):
        """SAE 1040 is close to EN8 in composition. Close is not the same."""
        item = first_item(extractor, "Quote for SAE 1040 round bar 30mm dia, 3 mtr, 5 MT")
        assert item.material_grade.value != "EN8"
        assert item.material_grade.value != "C45"
