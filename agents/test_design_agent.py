"""Stage 2: Test Design Agent.

Reads a Stage 1 IntakeDecision JSON artifact and generates either:
- A risk-ranked TEST_CASES bundle (for SMALL tickets), or
- A structured TEST_PLAN (for EPIC tickets)

Every generated case carries an automation candidacy score and explicit
Playwright/Robot Framework mapping so Stage 4 (automation_author_agent.py)
only drafts high-value, deterministic checks.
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
class TestCase:
    case_id: str
    title: str
    category: str  # "HAPPY_PATH" | "NEGATIVE" | "BOUNDARY" | "SECURITY"
    priority: str  # "P0" | "P1" | "P2"
    steps: list[str]
    expected_result: str
    automation_candidate_score: float  # 0.0 to 1.0
    recommended_runner: str  # "playwright" | "robot" | "manual"


@dataclass
class TestDesignBundle:
    ticket_id: str
    title: str
    artifact_type: str  # "TEST_CASES" | "TEST_PLAN"
    risk_tier: str
    scope_classification: str
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    governance_note: str = (
        "Draft generated deterministically from validated intake. "
        "Human review required before promoting automated tests past @quarantine."
    )
    test_cases: list[TestCase] = field(default_factory=list)
    test_plan_sections: dict[str, Any] = field(default_factory=dict)


def _priority_for_risk(risk_tier: str, category: str) -> str:
    if category == "HAPPY_PATH":
        return "P0"
    if risk_tier == "HIGH" and category in {"SECURITY", "NEGATIVE"}:
        return "P0"
    if category in {"NEGATIVE", "SECURITY"}:
        return "P1"
    return "P2"


def generate_test_design(intake: dict[str, Any]) -> TestDesignBundle:
    status = intake.get("status")
    if status != "READY_FOR_TEST_DESIGN":
        raise ValueError(
            f"Refusing test design for {intake.get('ticket_id')}: "
            f"intake status is '{status}' (must be READY_FOR_TEST_DESIGN)."
        )

    ticket_id = str(intake["ticket_id"])
    title = str(intake.get("title", ticket_id))
    risk = str(intake.get("risk_tier", "MEDIUM"))
    scope = str(intake.get("scope_classification", "SMALL"))
    artifact_type = str(intake.get("recommended_artifact", "TEST_CASES"))

    cases = [
        TestCase(
            case_id=f"{ticket_id}-TC-01",
            title=f"Happy path: {title}",
            category="HAPPY_PATH",
            priority=_priority_for_risk(risk, "HAPPY_PATH"),
            steps=[
                "Navigate to target feature with a valid authenticated session.",
                "Execute primary user workflow using valid baseline inputs.",
                "Verify confirmation state, API status 200/201, and persisted state.",
            ],
            expected_result="Workflow completes without errors and persisted state matches input.",
            automation_candidate_score=0.95,
            recommended_runner="playwright",
        ),
        TestCase(
            case_id=f"{ticket_id}-TC-02",
            title=f"Negative validation: {title}",
            category="NEGATIVE",
            priority=_priority_for_risk(risk, "NEGATIVE"),
            steps=[
                "Open target workflow with missing or malformed required fields.",
                "Submit request and inspect UI error message and HTTP response.",
                "Confirm no partial or corrupted state was persisted.",
            ],
            expected_result="Clear validation error returned (4xx); backend state remains unchanged.",
            automation_candidate_score=0.90,
            recommended_runner="playwright",
        ),
        TestCase(
            case_id=f"{ticket_id}-TC-03",
            title=f"Boundary & idempotency check: {title}",
            category="BOUNDARY",
            priority=_priority_for_risk(risk, "BOUNDARY"),
            steps=[
                "Submit boundary-length input values and repeat the same submission twice.",
                "Verify graceful handling and absence of duplicate records.",
            ],
            expected_result="System handles limits cleanly without 5xx errors or duplicates.",
            automation_candidate_score=0.80,
            recommended_runner="robot",
        ),
    ]

    if risk in {"MEDIUM", "HIGH"}:
        cases.append(
            TestCase(
                case_id=f"{ticket_id}-TC-04",
                title=f"Security & access control check: {title}",
                category="SECURITY",
                priority=_priority_for_risk(risk, "SECURITY"),
                steps=[
                    "Attempt action using an unauthenticated or lower-privilege session.",
                    "Inspect response for 401/403 enforcement and confirm no sensitive data leaks.",
                ],
                expected_result="Access denied with 401/403; audit log records the attempt.",
                automation_candidate_score=0.88,
                recommended_runner="playwright",
            )
        )

    plan_sections: dict[str, Any] = {}
    if artifact_type == "TEST_PLAN":
        plan_sections = {
            "in_scope": [title, "Core API contracts", "UI happy/negative paths", "Access control"],
            "out_of_scope": ["Full load/soak performance benchmarking (handled by k6 suite)"],
            "entry_criteria": [
                "Intake passed ambiguity and prompt-injection canary checks",
                "Feature deployed to staging environment with test seed data",
            ],
            "exit_criteria": [
                "100% P0 test cases executed and passing",
                "Zero open critical/high defects",
                "New automated candidates merged under @quarantine for 5-run soak gate",
            ],
        }

    return TestDesignBundle(
        ticket_id=ticket_id,
        title=title,
        artifact_type=artifact_type,
        risk_tier=risk,
        scope_classification=scope,
        test_cases=cases,
        test_plan_sections=plan_sections,
    )


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python -m agents.test_design_agent <path-to-intake.json>")
        sys.exit(1)

    intake_path = Path(sys.argv[1])
    intake_data = json.loads(intake_path.read_text(encoding="utf-8"))
    bundle = generate_test_design(intake_data)

    out_dir = REPO_ROOT / "artifacts" / "test_design"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{bundle.ticket_id}_design.json"
    out_path.write_text(json.dumps(asdict(bundle), indent=2), encoding="utf-8")

    print(json.dumps(asdict(bundle), indent=2))


if __name__ == "__main__":
    main()