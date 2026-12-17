"""Pydantic v2 schemas for Bhasha-Mesh cross-lingual land record audits."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FieldName = Literal[
    "parcel_id",
    "record_date",
    "area",
    "parties",
    "location",
    "encumbrance_or_clause",
]

FieldStatus = Literal[
    "MATCH",
    "MISMATCH",
    "NEEDS_HUMAN_VERIFICATION",
    "INSUFFICIENT_DATA",
]

OverallVerdict = Literal[
    "HIGH_RISK_MISMATCH",
    "NEEDS_VERIFICATION",
    "CONSISTENT",
]

DiscrepancyCategory = Literal[
    "AREA_OR_UNIT_DRIFT",
    "PARTY_OR_HEIRSHIP_MISMATCH",
    "DATE_OR_CHRONOLOGY_CONFLICT",
    "PARCEL_OR_BOUNDARY_MISMATCH",
    "CLAUSE_OR_ENCUMBRANCE_GAP",
    "AMBIGUOUS_REGIONAL_UNIT",
]

Severity = Literal["HIGH", "MEDIUM", "LOW"]


class FieldComparison(BaseModel):
    """Side-by-side comparison of a single normalized property record field."""

    model_config = ConfigDict(extra="forbid")

    field_name: FieldName
    record_a_raw: str | None
    record_b_raw: str | None
    normalized_comparison: str | None
    status: FieldStatus


class Discrepancy(BaseModel):
    """Structured mismatch or ambiguity detected between Record A and Record B."""

    model_config = ConfigDict(extra="forbid")

    discrepancy_id: str
    category: DiscrepancyCategory
    severity: Severity
    evidence_a: str | None
    evidence_b: str | None
    explanation: str


class BhashaMeshAuditResult(BaseModel):
    """Strict audit output schema returned by Param 2 or cached demo replay."""

    model_config = ConfigDict(extra="forbid")

    audit_id: str
    target_language: Literal["en", "hi", "mr"]
    overall_verdict: OverallVerdict
    risk_score: int = Field(ge=0, le=100)
    field_comparisons: list[FieldComparison]
    discrepancies: list[Discrepancy]
    vernacular_summary: str
    verification_checklist: list[str]
    disclaimer: str
