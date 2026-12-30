"""Stage 3: Execution & Triage Agent.

Consumes a Stage 2 TestDesignBundle JSON artifact, evaluates execution
results (real JSON input or deterministic baseline simulation), performs
root-cause triage on failures, and identifies passing high-score cases
eligible for Stage 4 automation authoring.

Run locally:
    python -m agents.execution_triage_agent artifacts/test_design/QA-101_design.json
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class CaseExecutionResult:
    case_id: str
    title: str
    priority: str
    status: str  # "PASS" | "FAIL" | "SKIPPED"
    duration_ms: int
    recommended_runner: str
    automation_candidate_score: float
    triage_category: str = "NONE"  # "NONE" | "PRODUCT_DEFECT" | "ENV_ISSUE" | "FLAKY_CANDIDATE"
    recommended_action: str = "PROMOTE_TO_AUTOMATION_CANDIDATE"
    error_summary: str = ""


@dataclass
class TriageReport:
    ticket_id: str
    evaluated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    total_cases: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    automation_candidates: list[str] = field(default_factory=list)
    escalation_required: bool = False
    issue_tracker_action: str = "AUTO_UPDATE_PASS"  # or "ESCALATE_HITL_REVIEW"
    results: list[CaseExecutionResult] = field(default_factory=list)


def classify_failure(error_summary: str) -> tuple[str, str]:
    """Deterministically categorize failures for faster QA triage."""
    lowered = error_summary.lower()
    if any(tok in lowered for tok in ("timeout", "connection refused", "502", "503", "dns")):
        return "ENV_ISSUE", "RETRY_ON_HEALTHY_ENV"
    if any(tok in lowered for tok in ("stale element", "detached", "race condition", "flaky")):
        return "FLAKY_CANDIDATE", "QUARANTINE_AND_STABILIZE"
    return "PRODUCT_DEFECT", "OPEN_DEFECT_AND_HOLD_RELEASE"


def run_execution_and_triage(
    design_bundle: dict[str, Any],
    results_override: dict[str, dict[str, Any]] | None = None,
    automation_score_threshold: float = 0.85,
) -> TriageReport:
    """Evaluate a Stage 2 design bundle and return a governed TriageReport."""
    ticket_id = str(design_bundle.get("ticket_id", "UNKNOWN"))
    cases: list[dict[str, Any]] = list(design_bundle.get("test_cases", []))
    overrides = results_override or {}

    evaluated: list[CaseExecutionResult] = []
    automation_candidates: list[str] = []
    passed = failed = skipped = 0
    escalation_required = False

    for tc in cases:
        case_id = str(tc.get("case_id", ""))
        title = str(tc.get("title", case_id))
        priority = str(tc.get("priority", "P1"))
        runner = str(tc.get("recommended_runner", "playwright"))
        score = float(tc.get("automation_candidate_score", 0.0))

        override = overrides.get(case_id, {})
        status = str(override.get("status", "PASS")).upper()
        duration_ms = int(override.get("duration_ms", 420))
        error_summary = str(override.get("error_summary", ""))

        triage_category = "NONE"
        recommended_action = "NO_ACTION"

        if status == "PASS":
            passed += 1
            if score >= automation_score_threshold and runner in {"playwright", "robot"}:
                automation_candidates.append(case_id)
                recommended_action = "QUEUE_FOR_STAGE_4_AUTOMATION"
            else:
                recommended_action = "KEEP_MANUAL_REGRESSION"
        elif status == "FAIL":
            failed += 1
            triage_category, recommended_action = classify_failure(error_summary)
            if priority == "P0" or triage_category == "PRODUCT_DEFECT":
                escalation_required = True
        else:
            skipped += 1
            recommended_action = "REVIEW_SKIP_REASON"

        evaluated.append(
            CaseExecutionResult(
                case_id=case_id,
                title=title,
                priority=priority,
                status=status,
                duration_ms=duration_ms,
                recommended_runner=runner,
                automation_candidate_score=score,
                triage_category=triage_category,
                recommended_action=recommended_action,
                error_summary=error_summary,
            )
        )

    issue_action = "ESCALATE_HITL_REVIEW" if escalation_required else "AUTO_UPDATE_PASS"

    return TriageReport(
        ticket_id=ticket_id,
        total_cases=len(evaluated),
        passed=passed,
        failed=failed,
        skipped=skipped,
        automation_candidates=automation_candidates,
        escalation_required=escalation_required,
        issue_tracker_action=issue_action,
        results=evaluated,
    )


def main() -> None:
    if len(sys.argv) < 2:
        print(
            "Usage: python -m agents.execution_triage_agent "
            "<path-to-design.json> [optional-results-override.json]"
        )
        sys.exit(1)

    design_path = Path(sys.argv[1])
    design_bundle = json.loads(design_path.read_text(encoding="utf-8-sig"))

    overrides: dict[str, dict[str, Any]] | None = None
    if len(sys.argv) >= 3:
        override_path = Path(sys.argv[2])
        overrides = json.loads(override_path.read_text(encoding="utf-8-sig"))

    report = run_execution_and_triage(design_bundle, results_override=overrides)

    out_dir = REPO_ROOT / "artifacts" / "triage"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{report.ticket_id}_triage.json"
    out_path.write_text(json.dumps(asdict(report), indent=2), encoding="utf-8")

    print(json.dumps(asdict(report), indent=2))
    if report.escalation_required:
        sys.exit(2)


if __name__ == "__main__":
    main()