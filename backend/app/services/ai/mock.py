"""Offline extraction provider.

BE CLEAR ABOUT WHAT THIS IS
---------------------------
This is **not** AI. It is a deterministic parser built from regular expressions
and the normalisation rules in ``app.domain.normalisation``. It exists so that:

- the entire product works with no API key and no network;
- the test suite is fast and never flaky;
- a demo cannot fail because of hotel wifi.

It reads tidy, conventionally-written enquiries well ("EN8 round bar 28mm dia x
3 mtr, h9, 5 MT"). It will do noticeably worse than a real model on a
photographed handwritten note or a rambling email, because it has no
understanding of language at all - only patterns. That gap is exactly what live
mode is for, and it is why accuracy measured in mock mode must never be
reported as the product's accuracy.
"""

from __future__ import annotations

import re
import time
from datetime import date, timedelta

from app.domain.materials import REFERENCE_MATERIALS
from app.domain.normalisation import (
    normalise_length,
    normalise_quantity,
    normalise_shape,
    normalise_tolerance,
)
from app.services.ai.base import (
    ExtractedItem,
    ExtractionOutput,
    ExtractionResultBundle,
    FieldValue,
    compute_missing_fields,
    compute_overall_confidence,
)


def _grade_pattern(code: str) -> str:
    """Build a regex that matches a grade however it is punctuated.

    ``EN8`` becomes ``EN[\\s\\-]?8``, so EN8, EN-8 and EN 8 all match.
    """
    parts = re.findall(r"[A-Za-z]+|\d+", code)
    return r"[\s\-]?".join(re.escape(part) for part in parts)


#: Every known grade and alias, longest first so SS304 wins over any shorter
#: fragment of itself.
_GRADE_PATTERNS: list[tuple[str, re.Pattern[str]]] = sorted(
    (
        (material.code, re.compile(rf"\b{_grade_pattern(name)}\b", re.IGNORECASE))
        for material in REFERENCE_MATERIALS.values()
        for name in (material.code, *material.aliases)
    ),
    key=lambda pair: -len(pair[1].pattern),
)

#: Two forms, tried in this order and never as one alternation.
#:
#: The prefixed form ("Ø32", "dia 32") is unambiguous, so it is searched for
#: across the whole string first. Mixing both into one regex meant an earlier
#: *suffix* match won on position: in "EN-9 Ø32" the "9" of the grade EN-9,
#: followed by "Ø", matched the suffix form and the bar was costed as 9 mm
#: instead of 32 mm. Found by the evaluation harness on case medium-01.
#: The negative lookahead rejects a number followed by a LENGTH unit. In the
#: shorthand "en8 28 dia 3mtr", the prefixed form would otherwise read
#: "dia 3" and quote a 3 mm bar instead of a 28 mm one - the "dia" belongs to
#: the 28 before it, not the 3 after it. Found by the evaluation harness on
#: case hard-01.
_DIAMETER_PREFIXED_RE = re.compile(
    r"(?:ø|dia\.?|diameter)\s*[:=]?\s*(\d+(?:\.\d+)?)"
    r"(?!\s*(?:mtrs?|metres?|meters?|m|ft|feet)\b)"
    r"\s*(mm|cm|inch|in|\")?",
    re.IGNORECASE,
)
#: The suffix form ("32 mm dia"). The lookbehind stops a digit that is part of
#: a grade name (the 9 in EN-9) from being read as a dimension.
_DIAMETER_SUFFIXED_RE = re.compile(
    r"(?<![A-Za-z0-9\-])(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:ø|dia\b|diameter)",
    re.IGNORECASE,
)
_ACROSS_FLATS_RE = re.compile(
    r"(?:af|across\s+flats)\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(mm)?", re.IGNORECASE
)
_FLAT_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:mm)?", re.IGNORECASE
)
_LENGTH_RE = re.compile(
    r"(?:length\s*[:=]?\s*)?(\d+(?:\.\d+)?)\s*"
    r"(mtrs?|metres?|meters?|m|feet|ft|mm)\b(?!\s*(?:dia|ø))",
    re.IGNORECASE,
)
#: The lookbehind stops a digit that is part of a grade name from being read as
#: a quantity. Without it, "need EN19 bars" was extracted as "19 bars" and
#: "EN31 bars 500 kg" as "31 bars" - the grade's own digits became the order
#: quantity, and the real quantity was ignored. Same failure family as the
#: EN-9 / diameter bug: a number next to a unit word is not automatically a
#: measurement of that unit.
_QUANTITY_RE = re.compile(
    r"(?<![A-Za-z0-9\-])(\d+(?:[.,]\d+)?)\s*"
    # No word boundary before the unit: customers write "5000kgs" as often as
    # "5000 kgs", and requiring one silently missed every unspaced quantity.
    # The trailing boundary still prevents "3mtr" matching the unit "mt".
    r"(mt|tonnes?|tons?|kgs?|kilograms?|kilos?|quintals?|qtl|pcs?|pieces?|nos?|bars?)\b",
    re.IGNORECASE,
)
_DELIVERY_DAYS_RE = re.compile(r"(?:with?in|delivery\s+in|deliver\s+in)\s+(\d+)\s*days?", re.IGNORECASE)
_LOCATION_RE = re.compile(r"(?:deliver(?:y)?\s+(?:to|at)|ship\s+to|dispatch\s+to)\s+([A-Za-z][A-Za-z\s,.-]{2,40})", re.IGNORECASE)
_SURFACE_RE = re.compile(r"\b(bright|polished|peeled|ground|turned|centreless\s+ground|black)\b(?:\s+finish)?", re.IGNORECASE)
_HARDNESS_RE = re.compile(r"(\d{2,3})\s*[-–]?\s*(\d{2,3})?\s*(hb|hrc|hrb|bhn)\b", re.IGNORECASE)
_HEAT_TREATMENT_RE = re.compile(r"\b(annealed|normalised|normalized|hardened\s+and\s+tempered|quenched\s+and\s+tempered|q\s*&\s*t|spheroidised)\b", re.IGNORECASE)
_TESTING_RE = re.compile(r"\b(ultrasonic\s+test(?:ing)?|ut\b|mpi\b|magnetic\s+particle|chemical\s+analysis|mechanical\s+test(?:ing)?|hardness\s+test)", re.IGNORECASE)
_CERTIFICATION_RE = re.compile(r"\b(en\s*10204[\s-]*3\.[12]|3\.[12]\s*certificate|mill\s+test\s+certificate|mtc|tc\s+required|test\s+certificate)\b", re.IGNORECASE)
_PACKAGING_RE = re.compile(r"\b(wooden\s+box(?:es)?|bundle[sd]?|hessian|vci\s+paper|shrink\s+wrap|palletis?ed|loose)\b", re.IGNORECASE)
_STANDARD_RE = re.compile(r"\b(is\s*\d{3,4}|astm\s*a\d{2,3}|din\s*\d{3,5}|bs\s*\d{3,4}|jis\s*g?\d{3,4}|en\s*10083)\b", re.IGNORECASE)
_STRAIGHTNESS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*mm\s*(?:/|per\s*)\s*(?:m|metre|meter|mtr)\b", re.IGNORECASE)


def _snippet(text: str, match: re.Match[str] | None, width: int = 40) -> str | None:
    """A short window of the original text around a match, for the reviewer."""
    if match is None:
        return None
    start = max(0, match.start() - width // 2)
    end = min(len(text), match.end() + width // 2)
    return text[start:end].strip()


def _found(value: object, snippet: str | None, confidence: float) -> FieldValue:
    return FieldValue(value=None if value is None else str(value), confidence=confidence,
                      source_snippet=snippet)


def _empty() -> FieldValue:
    return FieldValue()


class MockExtractionProvider:
    """Deterministic offline extraction."""

    name = "mock-rule-based"

    def extract(self, text: str) -> ExtractionResultBundle:
        started = time.perf_counter()
        text = text or ""

        output = ExtractionOutput(
            customer_name=_empty(),
            items=[self._extract_item(text)] if text.strip() else [],
            ambiguities=[],
        )
        output.ambiguities = self._find_ambiguities(text, output)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return ExtractionResultBundle(
            output=output,
            mode="mock",
            model_used=self.name,
            processing_ms=elapsed_ms,
            missing_fields=compute_missing_fields(output),
            overall_confidence=compute_overall_confidence(output),
        )

    # -- individual field readers -------------------------------------------

    def _extract_item(self, text: str) -> ExtractedItem:
        item = ExtractedItem()

        item.material_grade = self._read_grade(text)
        item.shape = self._read_shape(text)
        item.length_mm = self._read_length(text)
        item.tolerance = self._read_tolerance(text)
        self._read_cross_section(text, item)
        self._read_quantity(text, item)
        item.standard = self._read_simple(text, _STANDARD_RE, 0.9)
        item.surface_finish = self._read_simple(text, _SURFACE_RE, 0.8)
        item.heat_treatment = self._read_simple(text, _HEAT_TREATMENT_RE, 0.85)
        item.testing_requirements = self._read_simple(text, _TESTING_RE, 0.85)
        item.certification_requirements = self._read_simple(text, _CERTIFICATION_RE, 0.85)
        item.packaging_requirements = self._read_simple(text, _PACKAGING_RE, 0.8)
        item.hardness = self._read_hardness(text)
        item.straightness = self._read_straightness(text)
        item.delivery_location = self._read_location(text)
        item.requested_delivery_date = self._read_delivery_date(text)
        return item

    def _read_grade(self, text: str) -> FieldValue:
        """Find the material grade named earliest in the enquiry.

        Trying patterns in order of pattern length meant that in
        "(1) EN8 ... (2) EN19 ...", EN19 was returned because its pattern is
        longer - even though EN8 is the first product mentioned. Position in
        the text is what a reader would use, so that is what is used here.
        Ties (EN8 vs EN80 at the same position) go to the longer match.
        Found by the evaluation harness on case hard-04.
        """
        best: tuple[int, int, str, re.Match[str]] | None = None
        for code, pattern in _GRADE_PATTERNS:
            match = pattern.search(text)
            if match is None:
                continue
            candidate = (match.start(), -len(match.group(0)), code, match)
            if best is None or candidate[:2] < best[:2]:
                best = candidate
        if best is None:
            return _empty()
        return _found(best[2], _snippet(text, best[3]), 0.95)

    def _read_shape(self, text: str) -> FieldValue:
        result = normalise_shape(text)
        if result.value is None:
            return _empty()
        match = re.search(rf"\b\w*{re.escape(str(result.value))}\w*\b", text, re.IGNORECASE)
        return _found(result.value, _snippet(text, match), 0.9)

    def _read_length(self, text: str) -> FieldValue:
        """Read the bar length.

        Metres, feet and 4-digit millimetre values are treated as lengths. A
        small bare millimetre number is far more likely to be a diameter, so it
        is deliberately not read as a length here.
        """
        for match in _LENGTH_RE.finditer(text):
            number, unit = match.group(1), match.group(2).lower()
            if unit == "mm" and float(number) < 500:
                continue  # too short to be a bar length; probably a diameter
            result = normalise_length(f"{number} {unit}")
            if result.value is not None:
                return _found(result.value, _snippet(text, match), result.confidence)
        return _empty()

    def _read_tolerance(self, text: str) -> FieldValue:
        match = re.search(r"\b[hjk]\s?\d{1,2}\b", text, re.IGNORECASE)
        if not match:
            return _empty()
        result = normalise_tolerance(match.group(0))
        return _found(result.value, _snippet(text, match), result.confidence)

    def _read_cross_section(self, text: str, item: ExtractedItem) -> None:
        """Diameter, across-flats, or width x thickness, depending on shape."""
        shape = item.shape.value

        af_match = _ACROSS_FLATS_RE.search(text)
        if af_match:
            item.across_flats_mm = _found(float(af_match.group(1)), _snippet(text, af_match), 0.95)
            return

        dia_match = _DIAMETER_PREFIXED_RE.search(text) or _DIAMETER_SUFFIXED_RE.search(text)
        if dia_match:
            item.diameter_mm = _found(
                float(dia_match.group(1)), _snippet(text, dia_match), 0.95
            )
            return

        flat_match = _FLAT_RE.search(text)
        if flat_match and shape == "flat":
            item.width_mm = _found(float(flat_match.group(1)), _snippet(text, flat_match), 0.85)
            item.thickness_mm = _found(float(flat_match.group(2)), _snippet(text, flat_match), 0.85)
            return

        # A bare "28 mm" with a round shape is very likely the diameter.
        if shape == "round":
            bare = re.search(r"\b(\d+(?:\.\d+)?)\s*mm\b", text, re.IGNORECASE)
            if bare and float(bare.group(1)) < 500:
                item.diameter_mm = _found(float(bare.group(1)), _snippet(text, bare), 0.7)

    def _read_quantity(self, text: str, item: ExtractedItem) -> None:
        match = _QUANTITY_RE.search(text)
        if not match:
            return
        result = normalise_quantity(match.group(0))
        if result.quantity is None:
            return
        snippet = _snippet(text, match)
        item.quantity = _found(result.quantity, snippet, result.confidence)
        item.quantity_unit = _found(result.unit, snippet, result.confidence)

    def _read_simple(self, text: str, pattern: re.Pattern[str], confidence: float) -> FieldValue:
        match = pattern.search(text)
        if not match:
            return _empty()
        return _found(match.group(0).strip(), _snippet(text, match), confidence)

    def _read_hardness(self, text: str) -> FieldValue:
        match = _HARDNESS_RE.search(text)
        if not match:
            return _empty()
        return _found(match.group(0).strip().upper(), _snippet(text, match), 0.85)

    def _read_straightness(self, text: str) -> FieldValue:
        match = _STRAIGHTNESS_RE.search(text)
        if not match:
            return _empty()
        return _found(match.group(0).strip(), _snippet(text, match), 0.85)

    def _read_location(self, text: str) -> FieldValue:
        """Find the delivery place.

        The direct form ("deliver to Faridabad") is tried first. Real enquiries
        often split the verb from the place - "delivery in 15 days to
        Faridabad" - so the fallback looks for a place name anywhere in the
        same sentence as a delivery word, at lower confidence because the link
        between the two is inferred rather than stated.
        """
        match = _LOCATION_RE.search(text)
        if match:
            return _found(match.group(1).strip().rstrip(".,"), _snippet(text, match), 0.8)

        for sentence in re.split(r"[.\n;]", text):
            if not re.search(r"deliver|dispatch|ship|consign", sentence, re.IGNORECASE):
                continue
            place = re.search(
                r"\b(?:to|at)\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)", sentence
            )
            if place:
                return _found(place.group(1).strip(), sentence.strip(), 0.6)
        return _empty()

    def _read_delivery_date(self, text: str) -> FieldValue:
        """Turn "delivery in 15 days" into an actual date.

        The confidence is deliberately below 1.0: the customer said a duration,
        and turning that into a calendar date assumes it is counted from today.
        """
        match = _DELIVERY_DAYS_RE.search(text)
        if not match:
            return _empty()
        days = int(match.group(1))
        target = date.today() + timedelta(days=days)
        return _found(target.isoformat(), _snippet(text, match), 0.75)

    # -- ambiguity detection -------------------------------------------------

    def _find_ambiguities(self, text: str, output: ExtractionOutput) -> list[str]:
        """Things a human should settle before this is priced."""
        notes: list[str] = []
        if not output.items:
            return ["The enquiry contained no readable text."]

        item = output.items[0]

        if item.shape.value == "round" and item.diameter_mm.value is None:
            notes.append("A round bar was mentioned but no diameter could be read.")
        if item.shape.value == "flat" and item.width_mm.value is None:
            notes.append("A flat bar was mentioned but no width and thickness could be read.")
        if item.quantity.value and not item.quantity_unit.value:
            notes.append("A quantity was found without a unit - confirm kg, tonnes or pieces.")
        if item.material_grade.value is None:
            notes.append("No recognised material grade was found in this enquiry.")

        # More than one grade in the text usually means more than one line item,
        # which this parser does not split.
        distinct = {code for code, pattern in _GRADE_PATTERNS if pattern.search(text)}
        if len(distinct) > 1:
            notes.append(
                f"Several grades appear in this enquiry ({', '.join(sorted(distinct))}). "
                "It may contain more than one line item - please check."
            )
        return notes
