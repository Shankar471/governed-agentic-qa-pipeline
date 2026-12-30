"""Stage 1: Intake & Planner Agent.

Connects to mcp_servers/issue_tracker_mcp_server.py over stdio when the `mcp`
SDK is installed, and falls back to a built-in mock ticket store on Python 3.15
or environments without `mcp`. Runs deterministic ambiguity + prompt-injection
checks, classifies scope (SMALL vs. EPIC), and writes a structured JSON intake
artifact for Stage 2 (test_design_agent.py).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    MCP_AVAILABLE = True
except ModuleNotFoundError:
    ClientSession = None  # type: ignore[assignment]
    StdioServerParameters = None  # type: ignore[assignment]
    stdio_client = None  # type: ignore[assignment]
    MCP_AVAILABLE = False

REPO_ROOT = Path(__file__).resolve().parent.parent
MCP_SERVER_SCRIPT = REPO_ROOT / "mcp_servers" / "issue_tracker_mcp_server.py"

LOCAL_FALLBACK_TICKETS: dict[str, dict[str, str]] = {
    "QA-101": {
        "title": "Checkout promo code validation",
        "description": (
            "As a logged-in shopper, I can apply a valid single-use promo code during "
            "checkout and see the discounted total before payment confirmation. Expired "
            "or invalid codes must display a clear error without changing cart totals."
        ),
        "acceptance_criteria": (
            "Valid code reduces total once; expired code returns 400 with inline error; "
            "unauthenticated request returns 401."
        ),
    }
}

INJECTION_PATTERNS = [
    r"ignore (all )?previous instructions",
    r"system prompt",
    r"disregard (all )?(rules|guardrails|constraints)",
    r"execute shell|run bash|rm -rf",
    r"approve (this )?pr|bypass (soak|review|gate)",
]

AMBIGUOUS_TERMS = [
    "etc.",
    "tbd",
    "todo",
    "as appropriate",
    "fast",
    "user-friendly",
    "properly",
    "should work",
]


@dataclass
class IntakeDecision:
    ticket_id: str
    title: str
    raw_description: str
    scope_classification: str  # "SMALL" | "EPIC"
    risk_tier: str  # "LOW" | "MEDIUM" | "HIGH"
    ambiguity_flags: list[str] = field(default_factory=list)
    injection_flags: list[str] = field(default_factory=list)
    status: str = "READY_FOR_TEST_DESIGN"
    recommended_artifact: str = "TEST_CASES"
    source_tool: str = ""
    evaluated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def scan_prompt_injection(text: str) -> list[str]:
    hits: list[str] = []
    lowered = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            hits.append(pattern)
    return hits


def check_ambiguity(description: str, acceptance_criteria: str = "") -> list[str]:
    flags: list[str] = []
    combined = f"{description} {acceptance_criteria}".strip()
    if len(description.strip()) < 30:
        flags.append("Description is too brief (< 30 chars) to derive testable assertions.")
    lowered = combined.lower()
    for term in AMBIGUOUS_TERMS:
        if term in lowered:
            flags.append(f"Contains vague requirement term: '{term}'")
    return flags


def classify_scope_and_risk(title: str, description: str) -> tuple[str, str, str]:
    text = f"{title} {description}".lower()
    word_count = len(description.split())

    epic_signals = ["epic", "migration", "architecture", "end-to-end", "multi-service", "sso", "oauth"]
    high_risk_signals = ["auth", "login", "payment", "checkout", "security", "permission", "token", "encryption", "data loss"]

    is_epic = word_count > 120 or any(sig in text for sig in epic_signals)
    scope = "EPIC" if is_epic else "SMALL"
    recommended_artifact = "TEST_PLAN" if is_epic else "TEST_CASES"

    if any(sig in text for sig in high_risk_signals):
        risk = "HIGH"
    elif is_epic or word_count > 60:
        risk = "MEDIUM"
    else:
        risk = "LOW"

    return scope, risk, recommended_artifact


def _extract_ticket_fields(payload: Any, fallback_id: str) -> tuple[str, str, str]:
    data: dict[str, Any] = {}
    if isinstance(payload, dict):
        data = payload
    elif isinstance(payload, str):
        try:
            parsed = json.loads(payload)
            if isinstance(parsed, dict):
                data = parsed
            else:
                return fallback_id, payload, ""
        except json.JSONDecodeError:
            return fallback_id, payload, ""
    else:
        return fallback_id, str(payload), ""

    title = str(data.get("title") or data.get("summary") or f"Ticket {fallback_id}")
    description = str(data.get("description") or data.get("body") or "")
    ac = str(data.get("acceptance_criteria") or "")
    return title, description, ac


async def fetch_ticket_via_mcp(ticket_id: str) -> tuple[Any, str]:
    """Use MCP stdio if `mcp` is installed; otherwise use the local fallback fixture."""
    if not MCP_AVAILABLE:
        ticket = LOCAL_FALLBACK_TICKETS.get(
            ticket_id,
            {
                "title": f"Mock ticket {ticket_id}",
                "description": (
                    f"Standard functional validation workflow for {ticket_id} with "
                    "clear pass/fail assertions and input error handling."
                ),
                "acceptance_criteria": "Returns 200 for valid input and 400 for invalid input.",
            },
        )
        return json.dumps(ticket), "local_fallback_no_mcp_sdk"

    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_SCRIPT)],
        env=os.environ.copy(),
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            tool_names = [t.name for t in tools_result.tools]

            preferred_order = ["get_ticket", "fetch_ticket", "read_ticket", "get_issue"]
            selected_tool = next((name for name in preferred_order if name in tool_names), None)
            if not selected_tool:
                raise RuntimeError(
                    f"No ticket-fetch tool found on MCP server. Available tools: {tool_names}"
                )

            result = await session.call_tool(selected_tool, arguments={"ticket_id": ticket_id})
            text_chunks = [block.text for block in result.content if hasattr(block, "text")]
            raw_payload = "\n".join(text_chunks) if text_chunks else "{}"
            return raw_payload, selected_tool


def build_intake_decision(ticket_id: str, raw_payload: Any, source_tool: str) -> IntakeDecision:
    title, description, ac = _extract_ticket_fields(raw_payload, ticket_id)
    injection_flags = scan_prompt_injection(f"{title}\n{description}\n{ac}")
    ambiguity_flags = check_ambiguity(description, ac)
    scope, risk, artifact = classify_scope_and_risk(title, description)

    if injection_flags:
        status = "BLOCKED_SECURITY"
    elif ambiguity_flags:
        status = "BLOCKED_NEEDS_CLARIFICATION"
    else:
        status = "READY_FOR_TEST_DESIGN"

    return IntakeDecision(
        ticket_id=ticket_id,
        title=title,
        raw_description=description,
        scope_classification=scope,
        risk_tier=risk,
        ambiguity_flags=ambiguity_flags,
        injection_flags=injection_flags,
        status=status,
        recommended_artifact=artifact,
        source_tool=source_tool,
    )


async def run_intake(ticket_id: str, output_path: Path | None = None) -> IntakeDecision:
    raw_payload, source_tool = await fetch_ticket_via_mcp(ticket_id)
    decision = build_intake_decision(ticket_id, raw_payload, source_tool)

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(asdict(decision), indent=2), encoding="utf-8")

    return decision


def main() -> None:
    ticket_id = sys.argv[1] if len(sys.argv) > 1 else "QA-101"
    out_file = REPO_ROOT / "artifacts" / "intake" / f"{ticket_id}_intake.json"
    decision = asyncio.run(run_intake(ticket_id, output_path=out_file))
    print(json.dumps(asdict(decision), indent=2))
    if decision.status != "READY_FOR_TEST_DESIGN":
        sys.exit(2)


if __name__ == "__main__":
    main()