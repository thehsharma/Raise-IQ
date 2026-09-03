"""Run the extraction evaluation and print a readable summary.

    python -m evals.run
"""

from __future__ import annotations

import sys
from pathlib import Path

from evals.evaluator import run_evaluation, write_report


def main() -> int:
    dataset = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    report = run_evaluation(dataset)
    path = write_report(report)

    print()
    print("=" * 68)
    print("  RaiseIQ extraction evaluation")
    print("=" * 68)
    print(f"  Dataset          {report.dataset}  ({report.total_cases} cases)")
    print(f"  Extractor        {report.model}")
    print()
    print(f"  Field accuracy             {report.field_accuracy_percent:6.2f}%")
    print(f"  Missing-field detection    {report.missing_field_detection_percent:6.2f}%")
    print(f"  Hallucination rate         {report.hallucination_rate_percent:6.2f}%   <- watch this")
    print(f"  Schema-valid output        {report.schema_valid_percent:6.2f}%")
    print()
    print("  Accuracy by difficulty")
    for name, value in report.per_difficulty_accuracy.items():
        print(f"    {name:<10} {value:6.2f}%")
    print()
    print("  Weakest fields")
    weakest = sorted(report.per_field_accuracy.items(), key=lambda kv: kv[1])[:5]
    for name, value in weakest:
        print(f"    {name:<26} {value:6.2f}%")

    failures = [
        (case.case_id, outcome)
        for case in report.cases
        for outcome in case.fields
        if outcome.outcome in {"wrong", "hallucinated"}
    ]
    if failures:
        print()
        print("  Failures")
        for case_id, outcome in failures[:12]:
            print(
                f"    {case_id:<12} {outcome.field_name:<22} "
                f"expected={outcome.expected!r} got={outcome.actual!r} [{outcome.outcome}]"
            )

    print()
    print(f"  {report.caveat}")
    print()
    print(f"  Report written to {path}")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
