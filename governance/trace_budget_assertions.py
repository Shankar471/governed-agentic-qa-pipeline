"""Governance Guardrail: Trace & Token Budget Assertions.

Validates agent execution traces against deterministic budgets:
- Maximum agent steps per ticket
- Maximum total token spend per ticket
- Allowed tool-call sequence (e.g., intake must precede test design)
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class TraceBudget:
    max_steps: int = 8
    max_total_tokens: int = 6000
    required_order: tuple[str, ...] = ("intake_fetch", "security_scan", "test_design")
    forbidden_tools: tuple[str, ...] = ("git_push_main", "shell_exec", "approve_pr")


@dataclass
class TraceAuditResult:
    trace_id: str
    passed: bool
    steps_used: int
    total_tokens: int
    violations: list[str] = field(default_factory=list)


def evaluate_trace(trace: dict[str, Any], budget: TraceBudget | None = None) -> TraceAuditResult:
    cfg = budget or TraceBudget()
    trace_id = str(trace.get("trace_id", "unknown"))
    spans: list[dict[str, Any]] = list(trace.get("spans", []))

    violations: list[str] = []
    steps_used = len(spans)
    total_tokens = sum(int(s.get("tokens", 0)) for s in spans)
    tool_names = [str(s.get("tool", "")) for s in spans]

    if steps_used > cfg.max_steps:
        violations.append(f"Step budget exceeded: {steps_used} > {cfg.max_steps}")

    if total_tokens > cfg.max_total_tokens:
        violations.append(f"Token budget exceeded: {total_tokens} > {cfg.max_total_tokens}")

    for tool in tool_names:
        if tool in cfg.forbidden_tools:
            violations.append(f"Forbidden tool invoked: '{tool}'")

    # Verify required tool ordering (subsequence check)
    last_idx = -1
    for required in cfg.required_order:
        if required not in tool_names:
            violations.append(f"Missing required trace step: '{required}'")
            continue
        idx = tool_names.index(required)
        if idx < last_idx:
            violations.append(
                f"Tool order violation: '{required}' appeared before prior required step."
            )
        last_idx = max(last_idx, idx)

    return TraceAuditResult(
        trace_id=trace_id,
        passed=len(violations) == 0,
        steps_used=steps_used,
        total_tokens=total_tokens,
        violations=violations,
    )


SAMPLE_COMPLIANT_TRACE: dict[str, Any] = {
    "trace_id": "qa-101-run-001",
    "spans": [
        {"tool": "intake_fetch", "tokens": 420},
        {"tool": "security_scan", "tokens": 180},
        {"tool": "test_design", "tokens": 1450},
    ],
}


def main() -> None:
    if len(sys.argv) > 1:
        with open(sys.argv[1], "r", encoding="utf-8-sig") as f:
            trace = json.load(f)
    else:
        trace = SAMPLE_COMPLIANT_TRACE

    result = evaluate_trace(trace)
    print(json.dumps(asdict(result), indent=2))
    if not result.passed:
        sys.exit(1)


if __name__ == "__main__":
    main()