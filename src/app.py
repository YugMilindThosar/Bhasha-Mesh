"""Bhasha-Mesh: Cross-lingual Indian property/land record discrepancy auditor."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st

try:
    from src.param_client import has_live_credentials, run_audit
    from src.schemas import BhashaMeshAuditResult
    from src.unit_utils import compare_record_areas
except ImportError:
    from param_client import has_live_credentials, run_audit
    from schemas import BhashaMeshAuditResult
    from unit_utils import compare_record_areas

CASES_PATH = Path(__file__).resolve().parent / "sample_cases.json"

VERDICT_STYLES = {
    "HIGH_RISK_MISMATCH": ("#B91C1C", "#FEE2E2", "HIGH RISK MISMATCH"),
    "NEEDS_VERIFICATION": ("#B45309", "#FEF3C7", "NEEDS VERIFICATION"),
    "CONSISTENT": ("#15803D", "#DCFCE7", "CONSISTENT"),
}

SEVERITY_COLORS = {
    "HIGH": ("#B91C1C", "#FEF2F2"),
    "MEDIUM": ("#B45309", "#FFFBEB"),
    "LOW": ("#1D4ED8", "#EFF6FF"),
}


@st.cache_data
def load_sample_cases() -> list[dict[str, Any]]:
    """Load preset synthetic land record pairs from sample_cases.json."""
    with CASES_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _render_verdict_badge(verdict: str, risk_score: int) -> None:
    fg, bg, label = VERDICT_STYLES.get(verdict, ("#374151", "#F3F4F6", verdict))
    st.markdown(
        f"""
        <div style="background:{bg};border-left:6px solid {fg};padding:12px 16px;border-radius:6px;margin-bottom:12px;">
            <div style="color:{fg};font-weight:700;font-size:1.05rem;">{label}</div>
            <div style="color:#111827;font-size:0.9rem;margin-top:2px;">Audit Risk Score: <strong>{risk_score}/100</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_discrepancy_card(disc: Any) -> None:
    fg, bg = SEVERITY_COLORS.get(disc.severity, ("#374151", "#F9FAFB"))
    st.markdown(
        f"""
        <div style="background:{bg};border-left:4px solid {fg};padding:10px 12px;border-radius:6px;margin-bottom:8px;">
            <div style="font-weight:700;color:{fg};font-size:0.88rem;">
                [{disc.severity}] {disc.discrepancy_id} — {disc.category}
            </div>
            <div style="font-size:0.85rem;margin-top:4px;color:#111827;">
                <strong>Record A:</strong> {disc.evidence_a or '—'}<br/>
                <strong>Record B:</strong> {disc.evidence_b or '—'}
            </div>
            <div style="font-size:0.88rem;margin-top:6px;color:#1F2937;">{disc.explanation}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(
        page_title="Bhasha-Mesh | Land Record Auditor",
        page_icon="⚖️",
        layout="wide",
    )

    st.title("Bhasha-Mesh: Cross-Lingual Land Record Discrepancy Auditor")
    st.caption(
        "Powered by BharatGen Param2-17B-A2.4B-Thinking with deterministic Indian land-unit verification."
    )

    cases = load_sample_cases()
    case_by_id = {c["id"]: c for c in cases}
    case_by_title = {c["title"]: c for c in cases}
    titles = list(case_by_title.keys())

    query_case_id = st.query_params.get("case")
    default_index = 0
    if query_case_id and query_case_id in case_by_id:
        default_index = titles.index(case_by_id[query_case_id]["title"])

    live_ready = has_live_credentials()

    with st.sidebar:
        st.header("Audit Controls")
        selected_title = st.selectbox(
            "Preset Record Pair",
            options=titles,
            index=default_index,
        )
        selected_case = case_by_title[selected_title]
        st.caption(selected_case["description"])

        target_language = st.selectbox(
            "Summary Language (target_language)",
            options=["en", "hi", "mr"],
            format_func=lambda code: {
                "en": "English (en)",
                "hi": "Hindi / हिन्दी (hi)",
                "mr": "Marathi / मराठी (mr)",
            }[code],
        )

        use_cache = st.toggle(
            "Demo Replay (Use Cached Result)",
            value=not live_ready,
            help="Defaults OFF when PARAM_BASE_URL and PARAM_API_KEY are configured in .env.",
        )

        if not live_ready and not use_cache:
            st.warning("Live credentials are not configured in .env; live execution will fail.")

        run_clicked = st.button("Run Audit", type="primary", use_container_width=True)

    col_left, col_center, col_right = st.columns([1.05, 1.0, 1.25], gap="medium")

    with col_left:
        st.subheader("Source Records Viewer")
        tab_a, tab_b = st.tabs(["Record A (Primary / Vernacular)", "Record B (Counterpart / English)"])
        with tab_a:
            record_a_text = st.text_area(
                "Record A",
                value=selected_case["record_a"],
                height=280,
                key=f"record_a_{selected_case['id']}",
                label_visibility="collapsed",
            )
        with tab_b:
            record_b_text = st.text_area(
                "Record B",
                value=selected_case["record_b"],
                height=280,
                key=f"record_b_{selected_case['id']}",
                label_visibility="collapsed",
            )

    demo_autorun = st.query_params.get("demo") == "1" and use_cache
    if run_clicked or (demo_autorun and st.session_state.get("last_audit", {}).get("case_id") != selected_case["id"]):
        with st.spinner("Running cross-lingual Bhasha-Mesh audit..."):
            try:
                result, thinking, used_cache = run_audit(
                    record_a=record_a_text,
                    record_b=record_b_text,
                    target_language=target_language,
                    use_cache=use_cache,
                    cached_case=selected_case,
                )
                st.session_state["last_audit"] = {
                    "case_id": selected_case["id"],
                    "result": result,
                    "thinking": thinking,
                    "used_cache": used_cache,
                }
            except Exception as exc:
                st.error(f"Audit failed: {exc}")

    audit_state = st.session_state.get("last_audit")
    active_result: BhashaMeshAuditResult | None = None
    active_thinking = ""
    active_used_cache: bool | None = None

    if audit_state and audit_state.get("case_id") == selected_case["id"]:
        active_result = audit_state["result"]
        active_thinking = audit_state["thinking"]
        active_used_cache = audit_state["used_cache"]

    with col_center:
        st.subheader("Reasoning & Audit Trail")
        area_check = compare_record_areas(record_a_text, record_b_text)
        if area_check["has_ambiguous_unit"]:
            st.warning(f"**Deterministic Unit Check:** {area_check['summary_note']}")
        else:
            st.info(f"**Deterministic Unit Check:** {area_check['summary_note']}")

        with st.expander("Extracted Area Measurements (unit_utils.py)", expanded=False):
            st.json(
                {
                    "record_a": area_check["record_a_areas"],
                    "record_b": area_check["record_b_areas"],
                    "difference_sqm": area_check["difference_sqm"],
                    "pct_diff": area_check["pct_diff"],
                }
            )

        st.markdown("**Param 2 Thinking Trace**")
        if active_thinking:
            st.text_area(
                "Thinking Trace",
                value=active_thinking,
                height=260,
                disabled=True,
                label_visibility="collapsed",
            )
        else:
            st.caption("Click **Run Audit** in the sidebar to inspect the reasoning trace.")

    with col_right:
        st.subheader("Verdict & Vernacular Brief")
        if active_result is None:
            st.info("Select a case and click **Run Audit** to view the structured discrepancy report.")
        else:
            _render_verdict_badge(active_result.overall_verdict, active_result.risk_score)
            st.metric("Risk Score", f"{active_result.risk_score} / 100")

            st.markdown("**Field Comparisons**")
            table_rows = [
                {
                    "Field": fc.field_name,
                    "Record A": fc.record_a_raw or "—",
                    "Record B": fc.record_b_raw or "—",
                    "Normalized Comparison": fc.normalized_comparison or "—",
                    "Status": fc.status,
                }
                for fc in active_result.field_comparisons
            ]
            st.dataframe(table_rows, use_container_width=True, hide_index=True)

            st.markdown("**Detected Discrepancies**")
            if not active_result.discrepancies:
                st.success("No material discrepancies detected.")
            else:
                for disc in active_result.discrepancies:
                    _render_discrepancy_card(disc)

            st.markdown(f"**Citizen Summary (`{active_result.target_language}`)**")
            st.write(active_result.vernacular_summary)

            st.markdown("**Verification Checklist**")
            for item in active_result.verification_checklist:
                st.markdown(f"- {item}")

            st.caption(f"Disclaimer: {active_result.disclaimer}")

    st.divider()
    if active_used_cache is False:
        st.caption("Output Source: **Live Param 2 API** (`bharatgenai/Param2-17B-A2.4B-Thinking`)")
    elif active_used_cache is True:
        st.caption("Output Source: **Cached Demo Replay** (offline deterministic fixture)")
    else:
        mode_hint = "Live Param 2 API" if not use_cache else "Cached Demo Replay"
        st.caption(f"Ready — Active Mode: **{mode_hint}**")


if __name__ == "__main__":
    main()
