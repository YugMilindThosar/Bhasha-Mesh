"""Offline unit tests for Bhasha-Mesh."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from param_client import extract_thinking_and_content, run_audit  # noqa: E402
from schemas import BhashaMeshAuditResult  # noqa: E402
from unit_utils import compare_record_areas, convert_area_to_sqm, extract_area_measurements  # noqa: E402

CASES_PATH = SRC_DIR / "sample_cases.json"


def _load_cases() -> list[dict]:
    with CASES_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def test_standard_unit_conversions() -> None:
    assert convert_area_to_sqm(12, "guntha") == pytest.approx(1214.0568, rel=1e-4)
    assert convert_area_to_sqm(10, "गुंठे") == pytest.approx(1011.714, rel=1e-4)
    assert convert_area_to_sqm(1, "acre") == pytest.approx(4046.8564, rel=1e-6)
    assert convert_area_to_sqm(0.25, "hectare") == pytest.approx(2500.0, rel=1e-6)
    assert convert_area_to_sqm(10, "cent") == pytest.approx(404.686, rel=1e-5)
    assert convert_area_to_sqm(1000, "sq.ft.") == pytest.approx(92.903, rel=1e-5)
    assert convert_area_to_sqm(1050, "sq.m.") == pytest.approx(1050.0, rel=1e-6)


def test_state_dependent_units_return_none() -> None:
    assert convert_area_to_sqm(1, "bigha") is None
    assert convert_area_to_sqm(1, "बीघा") is None
    assert convert_area_to_sqm(4, "kanal") is None
    assert convert_area_to_sqm(2, "कनाल") is None


def test_extract_and_compare_areas() -> None:
    mr_areas = extract_area_measurements("क्षेत्रफळ: १२ गुंठे")
    assert len(mr_areas) == 1
    assert mr_areas[0]["value"] == 12.0
    assert mr_areas[0]["sqm"] == pytest.approx(1214.0568, rel=1e-4)

    ambiguous = compare_record_areas("क्षेत्रफल: 1 बीघा", "Declared Area: 0.25 hectare")
    assert ambiguous["has_ambiguous_unit"] is True
    assert ambiguous["difference_sqm"] is None

    consistent = compare_record_areas("क्षेत्रफळ: १० गुंठे", "Area: 1,012 sq.m.")
    assert consistent["has_ambiguous_unit"] is False
    assert consistent["pct_diff"] < 0.1


def test_sample_cases_validate_against_schema() -> None:
    cases = _load_cases()
    assert len(cases) == 3

    by_id = {c["id"]: c for c in cases}
    assert set(by_id.keys()) == {"unit_drift_mr_en", "heirship_hi_en", "clean_baseline_mr_en"}

    for case in cases:
        model = BhashaMeshAuditResult.model_validate(case["cached_result"])
        assert isinstance(case.get("cached_thinking"), str) and case["cached_thinking"]
        assert model.disclaimer

    c1 = BhashaMeshAuditResult.model_validate(by_id["unit_drift_mr_en"]["cached_result"])
    assert c1.overall_verdict == "HIGH_RISK_MISMATCH"

    c2 = BhashaMeshAuditResult.model_validate(by_id["heirship_hi_en"]["cached_result"])
    assert c2.overall_verdict == "HIGH_RISK_MISMATCH"
    assert any(d.category == "AMBIGUOUS_REGIONAL_UNIT" for d in c2.discrepancies)
    area_fc = next(fc for fc in c2.field_comparisons if fc.field_name == "area")
    assert area_fc.status == "NEEDS_HUMAN_VERIFICATION"

    c3 = BhashaMeshAuditResult.model_validate(by_id["clean_baseline_mr_en"]["cached_result"])
    assert c3.overall_verdict == "CONSISTENT"
    assert c3.risk_score <= 10
    assert c3.discrepancies == []


def test_schema_forbids_extra_fields() -> None:
    cases = _load_cases()
    payload = dict(cases[0]["cached_result"])
    payload["unexpected_extra"] = "nope"
    with pytest.raises(ValidationError):
        BhashaMeshAuditResult.model_validate(payload)


def test_extract_thinking_tags_and_reasoning_content() -> None:
    msg_tags = SimpleNamespace(
        content="<think>Step 1: check units</think>\n```json\n{\"ok\": true}\n```",
        reasoning_content=None,
    )
    thinking, content = extract_thinking_and_content(msg_tags)
    assert thinking == "Step 1: check units"
    assert "<think>" not in content

    msg_attr = SimpleNamespace(
        content='{"ok": true}',
        reasoning_content="Reasoning via attribute",
    )
    thinking2, content2 = extract_thinking_and_content(msg_attr)
    assert thinking2 == "Reasoning via attribute"
    assert content2 == '{"ok": true}'


def test_run_audit_retries_once_on_validation_error() -> None:
    cases = _load_cases()
    valid_json = json.dumps(cases[2]["cached_result"], ensure_ascii=False)

    bad_resp = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content="<think>Draft reasoning</think>{\"audit_id\": \"bad\"}",
                    reasoning_content=None,
                )
            )
        ]
    )
    good_resp = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=f"```json\n{valid_json}\n```",
                    reasoning_content="Corrected reasoning",
                )
            )
        ]
    )

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = [bad_resp, good_resp]

    result, thinking, used_cache = run_audit(
        record_a=cases[2]["record_a"],
        record_b=cases[2]["record_b"],
        target_language="en",
        use_cache=False,
        client=mock_client,
    )

    assert used_cache is False
    assert mock_client.chat.completions.create.call_count == 2
    assert result.overall_verdict == "CONSISTENT"
    assert "Draft reasoning" in thinking
    assert "Corrected reasoning" in thinking


def test_run_audit_cached_replay() -> None:
    cases = _load_cases()
    result, thinking, used_cache = run_audit(
        record_a=cases[0]["record_a"],
        record_b=cases[0]["record_b"],
        target_language="en",
        use_cache=True,
        cached_case=cases[0],
    )
    assert used_cache is True
    assert result.overall_verdict == "HIGH_RISK_MISMATCH"
    assert "Gunthe" in thinking
