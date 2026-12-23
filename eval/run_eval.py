"""End-to-end regression runner for BANT grading & 4-layer production guardrails."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bant_scorer import evaluate_lead  # noqa: E402


def main() -> None:
    cases_path = Path(__file__).resolve().parent / "benchmark_sample_cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))

    passed = 0
    print("=" * 78)
    print("EnterpriseCopilot Guardrail & BANT Grading Regression Suite")
    print("=" * 78)
    for c in cases:
        decision = evaluate_lead(c["lead"], raw_text=c["raw_text"])
        ok_grade = decision.lead_grade == c["expected_grade"]
        ok_handoff = decision.needs_human_handoff == c["expected_handoff"]
        ok = ok_grade and ok_handoff
        passed += int(ok)
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] {c['case_id']} | {c['scenario']:<26} | "
            f"grade={decision.lead_grade:<21} | handoff={str(decision.needs_human_handoff):<5}"
        )
        if decision.handoff_reasons:
            print(f"       -> guardrail_triggers={decision.handoff_reasons}")

    print("-" * 78)
    print(f"Summary: {passed}/{len(cases)} benchmark sample cases passed ({passed / len(cases) * 100:.1f}%)")
    if passed != len(cases):
        sys.exit(1)


if __name__ == "__main__":
    main()
