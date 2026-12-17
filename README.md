# Bhasha-Mesh

**Cross-lingual Indian property and land record discrepancy auditor** powered by BharatGen's `Param2-17B-A2.4B-Thinking`, paired with deterministic Indian land-unit conversions and strict Pydantic v2 schema guardrails.

## What It Does

Indian property due diligence routinely spans mismatched vernacular revenue extracts (Marathi 7/12, Hindi खतौनी) and English survey layouts or NOCs. **Bhasha-Mesh** compares Record A and Record B side by side across scripts to detect:

- **Area & Unit Drift** (`12 गुंठे` = `1,214.06 sq.m.` vs. `1,050 sq.m.`)
- **Ambiguous Regional Units** (state-dependent `bigha` / `kanal` without state context return `None` in `src/unit_utils.py`, triggering `NEEDS_HUMAN_VERIFICATION` and `AMBIGUOUS_REGIONAL_UNIT`)
- **Party & Heirship Omissions** (e.g., co-heir `कविता देवी` missing in an English sole-seller NOC)
- **Parcel Subdivision & Encumbrance Gaps** (e.g., `142/2` vs. `142/2A` pending phalani, unmutated road-widening strips)
- **Vernacular Citizen Briefs** in English (`en`), Hindi (`hi`), or Marathi (`mr`) with an explicit non-legal-advice disclaimer.

## Repository Layout

```text
├── README.md                  # Architecture, setup, every model call, evaluation results
├── .env.example               # Environment variable template (no secrets)
├── .gitignore                 # Excludes .env and Python cache artifacts
├── requirements.txt           # Python dependencies
├── src/
│   ├── __init__.py
│   ├── app.py                 # 3-column Streamlit audit UI
│   ├── param_client.py        # OpenAI-compatible Param 2 wrapper + cached fallback
│   ├── schemas.py             # Strict Pydantic v2 BhashaMeshAuditResult (extra="forbid")
│   ├── unit_utils.py          # Deterministic Indian land-unit conversions
│   └── sample_cases.json      # 3 synthetic bilingual land-record cases + cached fixtures
├── evaluation/
│   ├── test_queries.json      # Benchmark queries and expected outcomes
│   ├── run_evaluation.py      # Reproducible offline/live evaluation runner
│   ├── results.json           # Generated evaluation output JSON
│   ├── evaluation_report.md   # Summary markdown scorecard
│   └── test_bhasha_mesh.py    # Pytest unit & mocked-retry test suite
└── extra/
    ├── slides.html            # Self-contained 9-slide interactive presentation deck
    └── screenshots/           # Captured Streamlit UI & slide deck screenshots
```

## How to Run

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure environment (never commit `.env`)**
   ```bash
   cp .env.example .env
   # Set PARAM_BASE_URL, PARAM_API_KEY, and PARAM_MODEL=bharatgenai/Param2-17B-A2.4B-Thinking
   ```
3. **Launch the Streamlit app**
   ```bash
   streamlit run src/app.py
   ```
   - When `PARAM_BASE_URL` and `PARAM_API_KEY` are configured in `.env`, **Demo Replay (Use Cached Result)** defaults to **OFF** (Live Param 2 API).
   - Without live credentials, it defaults to **ON** so the demo runs deterministically offline.
4. **Run tests & evaluation**
   ```bash
   pytest -q
   python evaluation/run_evaluation.py
   # Or with live Param 2 credentials configured:
   python evaluation/run_evaluation.py --live
   ```

## Every Model Call

All LLM calls are isolated in [`src/param_client.py`](src/param_client.py) inside `run_audit(...)`:

1. **Primary Cross-Lingual Audit Call**
   - **Model:** `bharatgenai/Param2-17B-A2.4B-Thinking` (from `PARAM_MODEL`)
   - **Client:** `OpenAI(base_url=PARAM_BASE_URL, api_key=PARAM_API_KEY).chat.completions.create(...)`
   - **Parameters:** `temperature=0.0`
   - **Inputs:** System prompt enforcing strict grounding, abstention on uncontextualized regional units, and JSON-only output + User prompt containing `target_language`, deterministic pre-check from `unit_utils.compare_record_areas(...)`, `Record A`, and `Record B`.
   - **Trace & JSON Parsing:** Extracts reasoning from `message.reasoning_content` and/or `<think>...</think>` tags, strips tags/markdown fences, and validates strictly against `BhashaMeshAuditResult` (`extra="forbid"`).
2. **Conditional Self-Healing Validation Retry (at most 1 retry)**
   - Triggered **only** if attempt 1 produces malformed JSON or fails `BhashaMeshAuditResult.model_validate(...)`.
   - Sends the exact validation error back to `Param2-17B-A2.4B-Thinking` at `temperature=0.0` to return a corrected JSON object.
3. **Offline Cached Replay (`use_cache=True`)**
   - Makes **0** network calls; validates and returns the deterministic fixture in `src/sample_cases.json`.

## Evaluation & Test Results

- **Unit & Integration Tests (`pytest -q`):** `8 passed` covering `unit_utils.py` conversions and `None` abstention on `bigha`/`kanal`, all 3 `sample_cases.json` fixtures against `BhashaMeshAuditResult`, `extra="forbid"` rejection, `<think>`/`reasoning_content` parsing, mocked 1-shot validation retry, and cached replay.
- **Evaluation Harness (`python evaluation/run_evaluation.py` in `cached_deterministic_replay` mode):**
  - **Verdict Accuracy:** `3/3` (`HIGH_RISK_MISMATCH` on Case 1 & Case 2, `CONSISTENT` with `risk_score=4` on Case 3)
  - **Discrepancy Category Match:** `3/3` (including `AREA_OR_UNIT_DRIFT`, `PARCEL_OR_BOUNDARY_MISMATCH`, `PARTY_OR_HEIRSHIP_MISMATCH`, `CLAUSE_OR_ENCUMBRANCE_GAP`, and `AMBIGUOUS_REGIONAL_UNIT`)
  - **Unit Ambiguity Detection:** `3/3`
  - Full details in [`evaluation/evaluation_report.md`](evaluation/evaluation_report.md) and [`evaluation/results.json`](evaluation/results.json).

## Presentation & Screenshots

- Open [`extra/slides.html`](extra/slides.html) in any browser for the 9-slide interactive pitch deck (`←`/`→` to navigate, `G` for slide grid).
- App screenshots are stored in [`extra/screenshots/`](extra/screenshots/).
