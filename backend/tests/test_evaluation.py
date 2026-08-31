"""Tests for the evaluation harness itself (Module R).

A broken evaluator is worse than none: it produces numbers that look like
evidence.
"""

import json
from pathlib import Path

import pytest

from evals.evaluator import evaluate_case, run_evaluation, write_report
from app.services.ai.mock import MockExtractionProvider


class TestScoring:
    def test_a_correct_reading_scores_correct(self):
        case = {
            "id": "t1", "difficulty": "easy",
            "text": "EN8 round bar 28mm dia x 3 mtr, 5 MT",
            "expected": {"material_grade": "EN8", "diameter_mm": "28.0"},
            "expected_absent": [],
        }
        result = evaluate_case(case, MockExtractionProvider().extract(case["text"]))
        assert result.correct == 2
        assert result.hallucinated == 0

    def test_numeric_comparison_tolerates_formatting(self):
        """3000 and 3000.0 are the same length."""
        case = {
            "id": "t2", "difficulty": "easy",
            "text": "EN8 round 28mm dia x 3 mtr",
            "expected": {"length_mm": "3000"},
            "expected_absent": [],
        }
        result = evaluate_case(case, MockExtractionProvider().extract(case["text"]))
        assert result.correct == 1

    def test_an_invented_field_is_counted_as_a_hallucination(self):
        case = {
            "id": "t3", "difficulty": "easy",
            "text": "EN8 round bar 28mm dia",
            "expected": {},
            # The enquiry says nothing about hardness, so anything returned
            # for it is invented.
            "expected_absent": ["hardness", "material_grade"],
        }
        result = evaluate_case(case, MockExtractionProvider().extract(case["text"]))
        # material_grade IS present, so it counts as a hallucination against
        # this (deliberately wrong) label - proving the detector works.
        assert result.hallucinated == 1

    def test_a_missed_field_is_not_counted_as_a_hallucination(self):
        """The two failure modes must never be confused: a miss is safe, an
        invention is not."""
        case = {
            "id": "t4", "difficulty": "hard",
            "text": "please quote something",
            "expected": {"material_grade": "EN8"},
            "expected_absent": ["hardness"],
        }
        result = evaluate_case(case, MockExtractionProvider().extract(case["text"]))
        assert result.hallucinated == 0
        assert any(f.outcome == "missed" for f in result.fields)


@pytest.fixture(scope="module")
def report():
    """Run the whole evaluation once and share it across these tests."""
    return run_evaluation()


class TestFullRun:
    def test_the_dataset_runs_end_to_end(self, report):
        assert report.total_cases >= 15
        assert report.schema_valid_percent == 100.0

    def test_the_extractor_invents_nothing_on_the_dataset(self, report):
        """The number that matters most. A missed field gets reviewed;
        an invented one reaches a customer."""
        assert report.hallucination_rate_percent == 0.0

    def test_accuracy_has_not_regressed(self, report):
        """A floor, not a target. If a change drops accuracy below this,
        the change needs justifying."""
        assert report.field_accuracy_percent >= 90.0

    def test_metrics_are_reported_separately_not_averaged(self, report):
        assert report.field_accuracy_percent is not None
        assert report.missing_field_detection_percent is not None
        assert report.hallucination_rate_percent is not None
        assert report.schema_valid_percent is not None

    def test_synthetic_results_carry_a_caveat(self, report):
        """The figure must never be quotable as the product's accuracy."""
        assert report.dataset_is_synthetic is True
        assert "NOT the product's accuracy" in report.caveat

    def test_report_is_written_as_json(self, report, tmp_path):
        path = write_report(report, tmp_path)
        data = json.loads(Path(path).read_text())
        assert data["total_cases"] == report.total_cases
        assert "caveat" in data
