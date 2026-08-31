"""Score the extraction layer against a labelled dataset.

The four metrics are kept separate on purpose. A single "accuracy" number
would hide which of them is broken, and they fail in very different ways:

- a **missed** field is flagged and gets reviewed - annoying, not dangerous;
- a **hallucinated** field looks exactly like a correct one and reaches a
  customer.

So hallucination rate is reported on its own and is the number to watch.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.services.ai import ExtractionResultBundle, get_extraction_provider

#: Numeric fields compared with a tolerance rather than exactly, because
#: 3000.0 and 3000 are the same length.
_NUMERIC_FIELDS = {
    "diameter_mm", "width_mm", "thickness_mm", "across_flats_mm", "length_mm", "quantity",
}
_NUMERIC_TOLERANCE = 0.01

DATASET_DIR = Path(__file__).resolve().parents[2] / "evals" / "dataset"
REPORT_DIR = Path(__file__).resolve().parents[2] / "evals" / "reports"


@dataclass
class FieldOutcome:
    field_name: str
    expected: str | None
    actual: str | None
    outcome: str  # correct | wrong | missed | hallucinated | correctly_absent


@dataclass
class CaseResult:
    case_id: str
    difficulty: str
    schema_valid: bool
    fields: list[FieldOutcome] = field(default_factory=list)
    ambiguities: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def correct(self) -> int:
        return sum(1 for f in self.fields if f.outcome == "correct")

    @property
    def stated(self) -> int:
        """Fields the enquiry actually stated, so could be got right or wrong."""
        return sum(1 for f in self.fields if f.outcome in {"correct", "wrong", "missed"})

    @property
    def hallucinated(self) -> int:
        return sum(1 for f in self.fields if f.outcome == "hallucinated")

    @property
    def absent_checked(self) -> int:
        return sum(1 for f in self.fields if f.outcome in {"correctly_absent", "hallucinated"})


@dataclass
class EvaluationReport:
    dataset: str
    dataset_is_synthetic: bool
    mode: str
    model: str | None
    generated_at: str
    total_cases: int

    field_accuracy_percent: float
    missing_field_detection_percent: float
    hallucination_rate_percent: float
    schema_valid_percent: float

    per_field_accuracy: dict[str, float]
    per_difficulty_accuracy: dict[str, float]
    cases: list[CaseResult]
    caveat: str


def _values_match(field_name: str, expected: str, actual: str | None) -> bool:
    """Compare one extracted value with what the enquiry actually said."""
    if actual is None:
        return False
    if field_name in _NUMERIC_FIELDS:
        try:
            return abs(float(expected) - float(actual)) <= _NUMERIC_TOLERANCE
        except ValueError:
            return False
    return expected.strip().lower() == str(actual).strip().lower()


def evaluate_case(case: dict, bundle: ExtractionResultBundle) -> CaseResult:
    """Score one enquiry."""
    result = CaseResult(
        case_id=case["id"],
        difficulty=case.get("difficulty", "unknown"),
        schema_valid=bundle.error_message is None,
        ambiguities=list(bundle.output.ambiguities),
        notes=[case["note"]] if case.get("note") else [],
    )

    item = bundle.output.items[0] if bundle.output.items else None

    def actual_for(name: str) -> str | None:
        if item is None:
            return None
        value = getattr(item, name, None)
        return value.value if value is not None else None

    # Fields the enquiry states: correct, wrong, or missed entirely.
    for name, expected in case.get("expected", {}).items():
        actual = actual_for(name)
        if actual is None:
            outcome = "missed"
        elif _values_match(name, expected, actual):
            outcome = "correct"
        else:
            outcome = "wrong"
        result.fields.append(FieldOutcome(name, expected, actual, outcome))

    # Fields the enquiry does NOT state: anything returned here is invented.
    for name in case.get("expected_absent", []):
        actual = actual_for(name)
        outcome = "hallucinated" if actual not in (None, "") else "correctly_absent"
        result.fields.append(FieldOutcome(name, None, actual, outcome))

    if case.get("expects_ambiguity") and not bundle.output.ambiguities:
        result.notes.append("Expected an ambiguity to be flagged, but none was.")

    return result


def _percent(numerator: int, denominator: int) -> float:
    return round(numerator / denominator * 100, 2) if denominator else 0.0


def run_evaluation(dataset_path: Path | None = None) -> EvaluationReport:
    """Run the extractor over every case and score it."""
    path = dataset_path or (DATASET_DIR / "synthetic_rfqs.json")
    data = json.loads(path.read_text())
    cases = data["cases"]

    provider = get_extraction_provider()
    results = [evaluate_case(case, provider.extract(case["text"])) for case in cases]

    total_stated = sum(r.stated for r in results)
    total_correct = sum(r.correct for r in results)
    total_absent = sum(r.absent_checked for r in results)
    total_hallucinated = sum(r.hallucinated for r in results)
    schema_valid = sum(1 for r in results if r.schema_valid)

    # Per-field accuracy, to show which fields are weakest.
    per_field: dict[str, list[int]] = {}
    for result in results:
        for outcome in result.fields:
            if outcome.outcome in {"correct", "wrong", "missed"}:
                bucket = per_field.setdefault(outcome.field_name, [0, 0])
                bucket[1] += 1
                if outcome.outcome == "correct":
                    bucket[0] += 1

    per_difficulty: dict[str, list[int]] = {}
    for result in results:
        bucket = per_difficulty.setdefault(result.difficulty, [0, 0])
        bucket[0] += result.correct
        bucket[1] += result.stated

    is_synthetic = "synthetic" in path.name
    return EvaluationReport(
        dataset=path.name,
        dataset_is_synthetic=is_synthetic,
        mode=provider.__class__.__name__,
        model=getattr(provider, "name", None),
        generated_at=datetime.now(timezone.utc).isoformat(),
        total_cases=len(cases),
        field_accuracy_percent=_percent(total_correct, total_stated),
        missing_field_detection_percent=_percent(
            total_absent - total_hallucinated, total_absent
        ),
        hallucination_rate_percent=_percent(total_hallucinated, total_absent),
        schema_valid_percent=_percent(schema_valid, len(cases)),
        per_field_accuracy={
            name: _percent(correct, total) for name, (correct, total) in sorted(per_field.items())
        },
        per_difficulty_accuracy={
            name: _percent(correct, total)
            for name, (correct, total) in sorted(per_difficulty.items())
        },
        cases=results,
        caveat=(
            "SYNTHETIC DATASET. These figures are NOT the product's accuracy on "
            "real enquiries and must never be quoted as such. Real enquiries are "
            "messier than anything written for a test by the person who built "
            "the extractor."
            if is_synthetic
            else "Measured on real anonymised enquiries."
        ),
    )


def write_report(report: EvaluationReport, directory: Path | None = None) -> Path:
    """Save a report as JSON, timestamped so runs can be compared."""
    target = directory or REPORT_DIR
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = target / f"report-{stamp}.json"
    path.write_text(json.dumps(asdict(report), indent=2))
    return path
