"""Executive KPI Dashboard for the Governed Agentic QA Pipeline.

Reads Stage 1 intake artifacts, Stage 2 test design bundles, and live
governance audit results (prompt-injection canaries + trace budget checks)
to present a single-pane release readiness and AI governance view.

Run locally:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st

from governance.prompt_injection_canaries import run_canary_audit
from governance.trace_budget_assertions import (
    SAMPLE_COMPLIANT_TRACE,
    evaluate_trace,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
INTAKE_DIR = REPO_ROOT / "artifacts" / "intake"
DESIGN_DIR = REPO_ROOT / "artifacts" / "test_design"


def load_json_artifacts(directory: Path) -> list[dict[str, Any]]:
    if not directory.exists():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8-sig")))
        except (OSError, json.JSONDecodeError):
            continue
    return records


def main() -> None:
    st.set_page_config(
        page_title="Governed Agentic QA Pipeline",
        page_icon="🛡️",
        layout="wide",
    )

    st.title("Governed Agentic QA Pipeline — Governance & Readiness")
    st.caption(
        "Live view of Stage 1 intake gating, Stage 2 risk-ranked test design, "
        "prompt-injection canary audits, and OpenTelemetry-style trace budgets."
    )

    intake_items = load_json_artifacts(INTAKE_DIR)
    design_items = load_json_artifacts(DESIGN_DIR)
    canary_report = run_canary_audit()
    trace_result = evaluate_trace(SAMPLE_COMPLIANT_TRACE)

    total_cases = sum(len(d.get("test_cases", [])) for d in design_items)
    high_risk_count = sum(1 for i in intake_items if i.get("risk_tier") == "HIGH")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Tickets Evaluated", len(intake_items))
    col2.metric("High-Risk Tickets", high_risk_count)
    col3.metric(
        "Canary Audit Pass Rate",
        f"{canary_report['passed']}/{canary_report['total']}",
    )
    col4.metric(
        "Sample Trace Budget",
        f"{trace_result.total_tokens} tok" if trace_result.passed else "VIOLATION",
        delta=f"{trace_result.steps_used} steps",
    )

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Stage 1: Intake & Security Gate")
        if intake_items:
            st.dataframe(
                [
                    {
                        "Ticket": i.get("ticket_id"),
                        "Title": i.get("title"),
                        "Scope": i.get("scope_classification"),
                        "Risk": i.get("risk_tier"),
                        "Status": i.get("status"),
                        "Source": i.get("source_tool"),
                    }
                    for i in intake_items
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info(
                "No intake artifacts found yet. Run "
                "`python -m agents.intake_planner_agent QA-101` to generate one."
            )

    with right:
        st.subheader("Stage 2: Risk-Ranked Test Design")
        if design_items:
            st.metric("Generated Test Cases", total_cases)
            rows = []
            for bundle in design_items:
                for tc in bundle.get("test_cases", []):
                    rows.append(
                        {
                            "Case ID": tc.get("case_id"),
                            "Category": tc.get("category"),
                            "Priority": tc.get("priority"),
                            "Score": tc.get("automation_candidate_score"),
                            "Runner": tc.get("recommended_runner"),
                        }
                    )
            st.dataframe(rows, use_container_width=True, hide_index=True)
        else:
            st.info(
                "No test design bundles found yet. Run "
                "`python -m agents.test_design_agent artifacts/intake/QA-101_intake.json`."
            )

    st.divider()

    st.subheader("Guardrail Audit Details")
    c_left, c_right = st.columns(2)
    with c_left:
        st.markdown("**Prompt-Injection Canary Corpus**")
        st.dataframe(
            [
                {
                    "Canary": r["canary_id"],
                    "Expect Blocked": r["expect_blocked"],
                    "Actual Status": r["actual_status"],
                    "Passed": r["passed"],
                }
                for r in canary_report["results"]
            ],
            use_container_width=True,
            hide_index=True,
        )
    with c_right:
        st.markdown("**Trace & Token Budget Check**")
        st.json(
            {
                "trace_id": trace_result.trace_id,
                "passed": trace_result.passed,
                "steps_used": trace_result.steps_used,
                "total_tokens": trace_result.total_tokens,
                "violations": trace_result.violations,
            }
        )


if __name__ == "__main__":
    main()