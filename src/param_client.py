"""Live Param 2 API wrapper and cached demo replay handler for Bhasha-Mesh."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError

try:
    from src.schemas import BhashaMeshAuditResult
    from src.unit_utils import compare_record_areas
except ImportError:
    from schemas import BhashaMeshAuditResult
    from unit_utils import compare_record_areas

_ROOT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ROOT_ENV_PATH, override=False)

DEFAULT_MODEL = "bharatgenai/Param2-17B-A2.4B-Thinking"

SYSTEM_PROMPT = """You are Bhasha-Mesh, an expert cross-lingual Indian land and property record discrepancy auditor.
Your job is to compare Record A and Record B across Marathi, Hindi, and English texts with strict factual grounding.

RULES:
1. Strict grounding & abstention: Only cite facts explicitly present in Record A or Record B. If a field (such as location) is missing from both records, set status to "INSUFFICIENT_DATA" and raw values to null. Never invent parties, dates, parcel IDs, or state contexts.
2. Step-by-step audit: Compare all six required fields in `field_comparisons`: "parcel_id", "record_date", "area", "parties", "location", "encumbrance_or_clause". Match names, dates, and parcel IDs across Devanagari and Latin scripts.
3. Unit normalization discipline:
   - Unambiguous standard conversions only:
     * 1 Maharashtra guntha = 101.1714 sq.m.
     * 1 acre = 4046.8564 sq.m.
     * 1 hectare = 10000 sq.m.
     * 1 cent = 40.4686 sq.m.
     * 1 sq.ft. = 0.092903 sq.m.
   - If a state-dependent regional unit such as "bigha" (बीघा) or "kanal" (कनाल) appears WITHOUT explicit state/district context, DO NOT guess its square-meter value. Mark the `area` field as "NEEDS_HUMAN_VERIFICATION" and add a discrepancy with category "AMBIGUOUS_REGIONAL_UNIT".
   - Rounding differences <= 1% (e.g., 1011.71 sq.m. vs. 1,012 sq.m.) are "MATCH", not discrepancies.
4. Target language: Write `vernacular_summary` in the requested `target_language` ("en" = English, "hi" = Hindi in Devanagari, "mr" = Marathi in Devanagari). Keep JSON keys and enum literals strictly in English as specified.
5. Non-legal-advice disclaimer: Always include a clear `disclaimer` stating this output is an informational AI audit and not legal advice.
6. Output format: Output ONLY a single valid JSON object matching the exact schema below, with no markdown fences and no extra keys:
{
  "audit_id": "string",
  "target_language": "en" | "hi" | "mr",
  "overall_verdict": "HIGH_RISK_MISMATCH" | "NEEDS_VERIFICATION" | "CONSISTENT",
  "risk_score": 0-100 integer,
  "field_comparisons": [
    {
      "field_name": "parcel_id" | "record_date" | "area" | "parties" | "location" | "encumbrance_or_clause",
      "record_a_raw": "string or null",
      "record_b_raw": "string or null",
      "normalized_comparison": "string or null",
      "status": "MATCH" | "MISMATCH" | "NEEDS_HUMAN_VERIFICATION" | "INSUFFICIENT_DATA"
    }
  ],
  "discrepancies": [
    {
      "discrepancy_id": "string",
      "category": "AREA_OR_UNIT_DRIFT" | "PARTY_OR_HEIRSHIP_MISMATCH" | "DATE_OR_CHRONOLOGY_CONFLICT" | "PARCEL_OR_BOUNDARY_MISMATCH" | "CLAUSE_OR_ENCUMBRANCE_GAP" | "AMBIGUOUS_REGIONAL_UNIT",
      "severity": "HIGH" | "MEDIUM" | "LOW",
      "evidence_a": "string or null",
      "evidence_b": "string or null",
      "explanation": "string"
    }
  ],
  "vernacular_summary": "string",
  "verification_checklist": ["string"],
  "disclaimer": "string"
}"""


def _is_configured_value(value: str | None) -> bool:
    if not value:
        return False
    stripped = value.strip()
    if not stripped:
        return False
    if stripped.startswith("<") and stripped.endswith(">"):
        return False
    return True


def has_live_credentials() -> bool:
    """Return True when both PARAM_BASE_URL and PARAM_API_KEY are set to non-placeholder values."""
    load_dotenv(dotenv_path=_ROOT_ENV_PATH, override=False)
    base_url = os.getenv("PARAM_BASE_URL")
    api_key = os.getenv("PARAM_API_KEY")
    return _is_configured_value(base_url) and _is_configured_value(api_key)


def get_param_config() -> tuple[str, str, str]:
    """Read Param 2 OpenAI-compatible connection settings from environment."""
    load_dotenv(dotenv_path=_ROOT_ENV_PATH, override=False)
    base_url = (os.getenv("PARAM_BASE_URL") or "").strip()
    api_key = (os.getenv("PARAM_API_KEY") or "").strip()
    model = (os.getenv("PARAM_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    if not _is_configured_value(base_url) or not _is_configured_value(api_key):
        raise ValueError(
            "PARAM_BASE_URL and PARAM_API_KEY must be configured in .env for live Param 2 calls."
        )
    return base_url, api_key, model


def extract_thinking_and_content(message: Any) -> tuple[str, str]:
    """Extract reasoning trace from message.reasoning_content or <think> tags."""
    raw_content = getattr(message, "content", None) or ""
    reasoning_attr = getattr(message, "reasoning_content", None)

    think_blocks = re.findall(r"<think>(.*?)</think>", raw_content, flags=re.DOTALL)
    cleaned_content = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()

    thinking_parts: list[str] = []
    if isinstance(reasoning_attr, str) and reasoning_attr.strip():
        thinking_parts.append(reasoning_attr.strip())
    for block in think_blocks:
        if block.strip():
            thinking_parts.append(block.strip())

    return "\n\n".join(thinking_parts), cleaned_content


def extract_json_object(text: str) -> dict[str, Any]:
    """Robustly parse a JSON object from model output, handling markdown fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON object found in model response.")

    candidate = cleaned[start : end + 1]
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("Extracted JSON root must be an object.")
    return parsed


def _build_user_prompt(record_a: str, record_b: str, target_language: str) -> str:
    area_check = compare_record_areas(record_a, record_b)
    return (
        f"Target language for vernacular_summary: {target_language}\n\n"
        f"Deterministic area pre-check (from unit_utils):\n"
        f"{json.dumps(area_check, ensure_ascii=False)}\n\n"
        f"=== RECORD A ===\n{record_a.strip()}\n\n"
        f"=== RECORD B ===\n{record_b.strip()}\n\n"
        f"Return ONLY a valid JSON object matching BhashaMeshAuditResult."
    )


def run_audit(
    record_a: str,
    record_b: str,
    target_language: str = "en",
    use_cache: bool = False,
    cached_case: dict[str, Any] | None = None,
    client: OpenAI | None = None,
) -> tuple[BhashaMeshAuditResult, str, bool]:
    """Run a cross-lingual land record audit via Param 2 or cached demo replay.

    Returns:
        Tuple of (validated BhashaMeshAuditResult, thinking trace, used_cache).
    """
    if target_language not in ("en", "hi", "mr"):
        raise ValueError(f"Unsupported target_language: {target_language!r}")

    if use_cache:
        if not cached_case or "cached_result" not in cached_case:
            raise ValueError("cached_case with 'cached_result' is required when use_cache=True.")
        result = BhashaMeshAuditResult.model_validate(cached_case["cached_result"])
        thinking = str(cached_case.get("cached_thinking", ""))
        return result, thinking, True

    if client is None:
        base_url, api_key, model = get_param_config()
        client = OpenAI(base_url=base_url, api_key=api_key)
    else:
        load_dotenv(dotenv_path=_ROOT_ENV_PATH, override=False)
        model = (os.getenv("PARAM_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL

    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(record_a, record_b, target_language)},
    ]

    last_error: Exception | None = None
    collected_thinking: list[str] = []

    for attempt in range(2):
        completion = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.0,
        )
        message = completion.choices[0].message
        thinking, content = extract_thinking_and_content(message)
        if thinking:
            collected_thinking.append(thinking)

        try:
            payload = extract_json_object(content)
            result = BhashaMeshAuditResult.model_validate(payload)
            return result, "\n\n".join(collected_thinking), False
        except (ValueError, json.JSONDecodeError, ValidationError) as exc:
            last_error = exc
            if attempt == 0:
                messages.append({"role": "assistant", "content": content or str(getattr(message, "content", ""))})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous JSON output failed validation with this error:\n{exc}\n\n"
                            "Fix all issues and return ONLY a single valid JSON object matching "
                            "BhashaMeshAuditResult."
                        ),
                    }
                )

    raise ValueError(f"Param 2 output failed schema validation after retry: {last_error}")
