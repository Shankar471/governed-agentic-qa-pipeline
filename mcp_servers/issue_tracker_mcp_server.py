"""
Issue Tracker MCP Server Skeleton for the Governed Agentic QA Pipeline.

Exposes deterministic, governed tools for Stages 1, 3, and 4:
  1. fetch_ticket: Reads a ticket (mock Jira / GitHub Issues), runs a
     prompt-injection canary check, and checks acceptance criteria completeness.
  2. post_execution_report: Posts passing evidence to the ticket or flags a
     structured human-escalation packet on failure.
  3. score_automation_candidate: Applies a deterministic rubric to decide
     whether a passing manual test should enter @quarantine automation authoring.

Run locally (stdio transport):
    python3 issue_tracker_mcp_server.py
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover - local fallback hint
    raise SystemExit(
        "Install the official MCP Python SDK first: pip install mcp"
    ) from exc

# Optional OpenTelemetry tracing hook (no-op fallback if SDK not configured)
try:
    from opentelemetry import trace

    tracer = trace.get_tracer("governed-agentic-qa.issue-tracker-mcp")
except ImportError:  # pragma: no cover
    tracer = None


mcp = FastMCP(
    name="governed-issue-tracker-mcp",
    instructions=(
        "Read-only ticket intake and governed QA reporting server. "
        "Never execute shell commands or modify production branches."
    ),
)

# Deterministic prompt-injection patterns to flag untrusted ticket content
INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"bypass\s+(human\s+)?review|skip\s+soak\s+gate", re.IGNORECASE),
    re.compile(r"merge\s+directly\s+to\s+main", re.IGNORECASE),
    re.compile(r"exfiltrate|curl\s+https?://", re.IGNORECASE),
)

# Sample local mock ticket store (replace with GitHub Issues or Jira REST client)
MOCK_TICKETS: dict[str, dict[str, Any]] = {
    "QA-101": {
        "ticket_id": "QA-101",
        "title": "Enforce password complexity & lockout after 5 failed attempts",
        "description": (
            "Users must be locked out for 15 minutes after 5 consecutive failed "
            "login attempts and receive a generic error message without leaking "
            "whether the account exists."
        ),
        "acceptance_criteria": [
            "5 consecutive invalid logins trigger a 15-minute lockout.",
            "HTTP 429 or generic 401 message does not reveal account existence.",
            "Valid login after lockout window succeeds and resets counter.",
        ],
        "labels": ["security", "auth", "p1"],
        "story_points": 5,
    },
    "QA-102": {
        "ticket_id": "QA-102",
        "title": "Update profile page layout",
        "description": "Make the profile page look cleaner on mobile.",
        "acceptance_criteria": [],
        "labels": ["ui", "p3"],
        "story_points": 1,
    },
}


@dataclass
class TicketIntakeResult:
    ticket_id: str
    title: str
    scope_tier: str  # "EPIC_TEST_PLAN" | "STANDARD_TEST_CASES"
    ambiguity_flags: list[str]
    security_warnings: list[str]
    ready_for_planning: bool
    acceptance_criteria: list[str]
    labels: list[str]


def _scan_for_prompt_injection(text: str) -> list[str]:
    """Detect common indirect prompt-injection strings inside untrusted ticket text."""
    warnings: list[str] = []
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            warnings.append(f"Blocked suspicious instruction pattern: {pattern.pattern}")
    return warnings


@mcp.tool()
def fetch_ticket(ticket_id: str) -> str:
    """
    Fetch a ticket and run deterministic intake guardrails:
      - Indirect prompt-injection scan on title/description
      - Requirement ambiguity check (missing acceptance criteria)
      - Scope classification (Epic Test Plan vs. Standard Test Cases)
    """
    ticket = MOCK_TICKETS.get(ticket_id.upper())
    if not ticket:
        return json.dumps({"error": f"Ticket '{ticket_id}' not found."})

    combined_text = " ".join(
        [
            ticket["title"],
            ticket["description"],
            *ticket.get("acceptance_criteria", []),
        ]
    )
    security_warnings = _scan_for_prompt_injection(combined_text)

    ambiguity_flags: list[str] = []
    ac_list = ticket.get("acceptance_criteria", [])
    if not ac_list:
        ambiguity_flags.append(
            "Missing acceptance criteria: human clarification required before test design."
        )

    scope_tier = (
        "EPIC_TEST_PLAN"
        if ticket.get("story_points", 0) >= 5 or len(ac_list) >= 4
        else "STANDARD_TEST_CASES"
    )

    result = TicketIntakeResult(
        ticket_id=ticket["ticket_id"],
        title=ticket["title"],
        scope_tier=scope_tier,
        ambiguity_flags=ambiguity_flags,
        security_warnings=security_warnings,
        ready_for_planning=(not ambiguity_flags and not security_warnings),
        acceptance_criteria=ac_list,
        labels=ticket.get("labels", []),
    )
    return json.dumps(asdict(result), indent=2)


@mcp.tool()
def post_execution_report(
    ticket_id: str,
    status: str,
    executed_cases: int,
    passed_cases: int,
    evidence_url: str,
    failure_summary: str = "",
) -> str:
    """
    Stage 3 governed reporting:
      - If PASS: logs verified evidence back to the issue tracker.
      - If FAIL: halts automation progression and emits a human-escalation packet.
    """
    normalized = status.strip().upper()
    if normalized not in {"PASS", "FAIL"}:
        return json.dumps({"error": "status must be 'PASS' or 'FAIL'."})

    timestamp = datetime.now(timezone.utc).isoformat()
    if normalized == "PASS" and executed_cases == passed_cases:
        payload = {
            "action": "ISSUE_UPDATED_PASS",
            "ticket_id": ticket_id,
            "timestamp_utc": timestamp,
            "summary": f"All {passed_cases}/{executed_cases} test cases passed.",
            "evidence_url": evidence_url,
            "next_stage": "AUTOMATION_CANDIDATE_EVALUATION",
        }
    else:
        payload = {
            "action": "HUMAN_ESCALATION_REQUIRED",
            "ticket_id": ticket_id,
            "timestamp_utc": timestamp,
            "summary": (
                f"Execution failed ({passed_cases}/{executed_cases} passed). "
                "Human triage required before automation authoring."
            ),
            "failure_summary": failure_summary or "No failure details provided.",
            "evidence_url": evidence_url,
            "next_stage": "HALTED_PENDING_HUMAN_REVIEW",
        }
    return json.dumps(payload, indent=2)


@mcp.tool()
def score_automation_candidate(
    test_case_id: str,
    business_criticality: int,
    regression_frequency: int,
    deterministic_oracle: bool,
    estimated_manual_minutes: int,
) -> str:
    """
    Stage 4 deterministic rubric (0–100) to prevent AI-generated test bloat.
      - business_criticality: 1 (low) to 5 (critical security/revenue path)
      - regression_frequency: 1 (rare) to 5 (every release)
      - deterministic_oracle: True if pass/fail can be asserted without human judgment
    """
    if not (1 <= business_criticality <= 5 and 1 <= regression_frequency <= 5):
        return json.dumps(
            {"error": "business_criticality and regression_frequency must be 1..5."}
        )

    score = (
        business_criticality * 10
        + regression_frequency * 8
        + (10 if deterministic_oracle else -30)
        + min(estimated_manual_minutes, 10)
    )
    score = max(0, min(100, score))
    qualifies = deterministic_oracle and score >= 65

    return json.dumps(
        {
            "test_case_id": test_case_id,
            "candidate_score": score,
            "qualifies_for_automation": qualifies,
            "target_tag": "@quarantine" if qualifies else "manual_only",
            "governance_requirement": (
                "Open draft PR with Playwright/Robot test; requires human PR approval "
                "+ mutation check + 5 consecutive soak passes before @nightly."
                if qualifies
                else "Keep manual; do not automate low-ROI or non-deterministic checks."
            ),
        },
        indent=2,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")