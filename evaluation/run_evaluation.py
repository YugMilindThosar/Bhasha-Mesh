"""Evaluation runner for Bhasha-Mesh test queries.

Runs all benchmark queries in evaluation/test_queries.json against src/sample_cases.json
(or live Param 2 API when --live is passed and .env credentials are configured),
validates deterministic unit checks and strict Pydantic outputs, and writes:
  - evaluation/results.json
  - evaluation/evaluation_report.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
EVAL_DIR = Path(__file__).resolve().parent

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from param_client import has_live_credentials, run_audit  # noqa: E402
from unit_utils import compare_record_areas  # noqa: E402


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def evaluate(live: bool = False) -> dict[str, Any]:
    queries = load_json(EVAL_DIR / "test_queries.json")
    cases = {c["id"]: c for c in load_json(SRC_DIR / "sample_cases.json")}

    use_cache = not live
    if live and not has_live_credentials():
        raise RuntimeError("Live evaluation requested (--live) but .env credentials are not configured.")

    records: list[dict[str, Any]] = []
    verdict_matches = 0
    category_matches = 0
    unit_ambiguity_matches = 0

    for q in queries:
        case = cases[q["case_ref"]]
        t0 = time.perf_counter()
        result, thinking, used_cache = run_audit(
            record_a=case["record_a"],
            record_b=case["record_b"],
            target_language=q["target_language"],
            use_cache=use_cache,
            cached_case=case,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        area_check = compare_record_areas(case["record_a"], case["record_b"])
        actual_categories = sorted({d.category for d in result.discrepancies})
        expected_categories = sorted(q["expected_categories"])

        verdict_ok = result.overall_verdict == q["expected_verdict"]
        cats_ok = set(expected_categories).issubset(set(actual_categories)) if expected_categories else (actual_categories == [])
        ambig_ok = area_check["has_ambiguous_unit"] == q["expected_area_ambiguous"]

        verdict_matches += int(verdict_ok)
        category_matches += int(cats_ok)
        unit_ambiguity_matches += int(ambig_ok)

        records.append(
            {
                "query_id": q["query_id"],
                "case_ref": q["case_ref"],
                "languages": q["languages"],
                "used_cache": used_cache,
                "elapsed_ms": elapsed_ms,
                "expected_verdict": q["expected_verdict"],
                "actual_verdict": result.overall_verdict,
                "verdict_pass": verdict_ok,
                "risk_score": result.risk_score,
                "expected_categories": expected_categories,
                "actual_categories": actual_categories,
                "categories_pass": cats_ok,
                "unit_ambiguity_pass": ambig_ok,
                "unit_check_note": area_check["summary_note"],
                "thinking_preview": thinking[:240] + ("..." if len(thinking) > 240 else ""),
                "audit_result": result.model_dump(),
            }
        )

    total = len(queries)
    summary = {
        "mode": "live_param2" if not use_cache else "cached_deterministic_replay",
        "total_queries": total,
        "verdict_accuracy": f"{verdict_matches}/{total}",
        "category_recall": f"{category_matches}/{total}",
        "unit_ambiguity_accuracy": f"{unit_ambiguity_matches}/{total}",
        "all_passed": (verdict_matches == total and category_matches == total and unit_ambiguity_matches == total),
        "results": records,
    }
    return summary


def write_markdown_report(summary: dict[str, Any], out_path: Path) -> None:
    lines = [
        "# Bhasha-Mesh Evaluation Report",
        "",
        f"- **Execution Mode:** `{summary['mode']}`",
        f"- **Total Queries:** {summary['total_queries']}",
        f"- **Verdict Accuracy:** {summary['verdict_accuracy']}",
        f"- **Discrepancy Category Match:** {summary['category_recall']}",
        f"- **Unit Ambiguity Detection:** {summary['unit_ambiguity_accuracy']}",
        f"- **Overall Pass:** `{summary['all_passed']}`",
        "",
        "| Query ID | Languages | Expected Verdict | Actual Verdict | Risk Score | Unit Check | Pass |",
        "| --- | --- | --- | --- | ---: | --- | --- |",
    ]
    for r in summary["results"]:
        passed = r["verdict_pass"] and r["categories_pass"] and r["unit_ambiguity_pass"]
        lines.append(
            f"| `{r['query_id']}` | `{'/'.join(r['languages'])}` | "
            f"`{r['expected_verdict']}` | `{r['actual_verdict']}` | {r['risk_score']} | "
            f"{r['unit_check_note']} | {'PASS' if passed else 'FAIL'} |"
        )
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Bhasha-Mesh evaluation suite.")
    parser.add_argument("--live", action="store_true", help="Call live Param 2 API using .env credentials.")
    args = parser.parse_args()

    summary = evaluate(live=args.live)
    results_path = EVAL_DIR / "results.json"
    report_path = EVAL_DIR / "evaluation_report.md"
    results_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown_report(summary, report_path)
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
