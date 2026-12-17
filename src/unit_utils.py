"""Deterministic Indian land-unit conversion helpers.

Only unambiguous standard conversions are evaluated numerically. State-dependent
or context-free regional units (such as bigha or kanal without state context)
return None so callers flag NEEDS_HUMAN_VERIFICATION.
"""

from __future__ import annotations

import re
from typing import Any

SQM_PER_MAHARASHTRA_GUNTHA = 101.1714
SQM_PER_ACRE = 4046.8564
SQM_PER_HECTARE = 10000.0
SQM_PER_CENT = 40.4686
SQM_PER_SQFT = 0.092903

_UNIT_FACTORS: dict[str, float] = {
    "guntha": SQM_PER_MAHARASHTRA_GUNTHA,
    "gunthe": SQM_PER_MAHARASHTRA_GUNTHA,
    "gunta": SQM_PER_MAHARASHTRA_GUNTHA,
    "गुंठे": SQM_PER_MAHARASHTRA_GUNTHA,
    "गुंठा": SQM_PER_MAHARASHTRA_GUNTHA,
    "acre": SQM_PER_ACRE,
    "acres": SQM_PER_ACRE,
    "एकर": SQM_PER_ACRE,
    "एकड़": SQM_PER_ACRE,
    "hectare": SQM_PER_HECTARE,
    "hectares": SQM_PER_HECTARE,
    "ha": SQM_PER_HECTARE,
    "हेक्टर": SQM_PER_HECTARE,
    "हेक्टेयर": SQM_PER_HECTARE,
    "cent": SQM_PER_CENT,
    "cents": SQM_PER_CENT,
    "sqft": SQM_PER_SQFT,
    "sq.ft": SQM_PER_SQFT,
    "sq.ft.": SQM_PER_SQFT,
    "sq ft": SQM_PER_SQFT,
    "square feet": SQM_PER_SQFT,
    "square foot": SQM_PER_SQFT,
    "sqm": 1.0,
    "sq.m": 1.0,
    "sq.m.": 1.0,
    "sq m": 1.0,
    "square meter": 1.0,
    "square meters": 1.0,
    "square metre": 1.0,
    "square metres": 1.0,
    "चौ.मी.": 1.0,
    "चौ.मी": 1.0,
}

STATE_DEPENDENT_UNITS: frozenset[str] = frozenset(
    {
        "bigha",
        "bighas",
        "बीघा",
        "बीघे",
        "kanal",
        "kanals",
        "कनाल",
        "marla",
        "marlas",
        "मरला",
        "biswa",
        "biswas",
        "बिस्वा",
        "katha",
        "kathas",
        "कट्ठा",
        "ground",
        "grounds",
    }
)

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_AREA_PATTERN = re.compile(
    r"(?P<num>[0-9०-९][0-9०-९,]*(?:\.[0-9०-९]+)?)\s*"
    r"(?P<unit>"
    r"square\s+met(?:er|re)s?|square\s+f(?:ee|oo)t|"
    r"sq\.?\s*m\.?|sq\.?\s*ft\.?|sqm|sqft|"
    r"चौ\.?\s*मी\.?|"
    r"hectares?|ha|हेक्टेयर|हेक्टर|"
    r"acres?|एकर|एकड़|"
    r"gunth(?:a|e)|gunta|गुंठे|गुंठा|"
    r"cents?|"
    r"bighas?|बीघा|बीघे|"
    r"kanals?|कनाल|"
    r"marlas?|मरला|"
    r"biswas?|बिस्वा|"
    r"kathas?|कट्ठा|"
    r"grounds?"
    r")(?=$|[\s,;.)\]।])",
    re.IGNORECASE,
)


def _normalize_unit_key(unit: str) -> str:
    return re.sub(r"\s+", " ", unit.strip().lower())


def _parse_number(raw_num: str) -> float:
    cleaned = raw_num.translate(_DEVANAGARI_DIGITS).replace(",", "").strip()
    return float(cleaned)


def convert_area_to_sqm(value: float, unit: str) -> float | None:
    """Convert an unambiguous land-area value and unit into square meters.

    Returns None for state-dependent units (e.g. bigha, kanal) or unknown units.
    """
    if value < 0:
        raise ValueError("Area value must be non-negative")
    key = _normalize_unit_key(unit)
    if key in STATE_DEPENDENT_UNITS:
        return None
    factor = _UNIT_FACTORS.get(key)
    if factor is None:
        return None
    return round(value * factor, 4)


def extract_area_measurements(text: str) -> list[dict[str, Any]]:
    """Extract all area expressions from a land record snippet."""
    results: list[dict[str, Any]] = []
    for match in _AREA_PATTERN.finditer(text):
        raw_num = match.group("num")
        raw_unit = match.group("unit").strip()
        value = _parse_number(raw_num)
        unit_key = _normalize_unit_key(raw_unit)
        sqm = convert_area_to_sqm(value, unit_key)
        results.append(
            {
                "raw": match.group(0).strip(),
                "value": value,
                "unit": raw_unit,
                "unit_key": unit_key,
                "sqm": sqm,
                "ambiguous": unit_key in STATE_DEPENDENT_UNITS,
            }
        )
    return results


def compare_record_areas(record_a: str, record_b: str) -> dict[str, Any]:
    """Deterministically compare area values extracted from Record A and Record B."""
    areas_a = extract_area_measurements(record_a)
    areas_b = extract_area_measurements(record_b)

    primary_a = areas_a[0] if areas_a else None
    primary_b = areas_b[0] if areas_b else None
    has_ambiguous = any(item["ambiguous"] for item in areas_a + areas_b)

    diff_sqm: float | None = None
    pct_diff: float | None = None
    if (
        primary_a is not None
        and primary_b is not None
        and primary_a["sqm"] is not None
        and primary_b["sqm"] is not None
    ):
        diff_sqm = round(abs(primary_a["sqm"] - primary_b["sqm"]), 2)
        baseline = max(primary_a["sqm"], primary_b["sqm"])
        pct_diff = round((diff_sqm / baseline) * 100.0, 2) if baseline > 0 else 0.0

    if has_ambiguous:
        note = (
            "State-dependent regional unit detected (e.g., bigha/kanal) without "
            "deterministic state conversion; flagged for human verification."
        )
    elif primary_a is None or primary_b is None:
        note = "Could not deterministically extract comparable area units from both records."
    elif diff_sqm is not None and pct_diff is not None:
        if pct_diff <= 1.0:
            note = (
                f"Areas align within rounding tolerance ({primary_a['sqm']:.2f} sq.m. vs. "
                f"{primary_b['sqm']:.2f} sq.m.; delta {diff_sqm:.2f} sq.m., {pct_diff:.2f}%)."
            )
        else:
            note = (
                f"Area drift detected: {primary_a['sqm']:.2f} sq.m. vs. "
                f"{primary_b['sqm']:.2f} sq.m. (delta {diff_sqm:.2f} sq.m., {pct_diff:.2f}%)."
            )
    else:
        note = "Area comparison requires manual unit verification."

    return {
        "record_a_areas": areas_a,
        "record_b_areas": areas_b,
        "difference_sqm": diff_sqm,
        "pct_diff": pct_diff,
        "has_ambiguous_unit": has_ambiguous,
        "summary_note": note,
    }
