"""Unit & guardrail tests for governed-agentic-qa-pipeline (Python 3.11–3.15)."""

from __future__ import annotations

from governance.prompt_injection_canaries import run_canary_audit
from governance.trace_budget_assertions import (
    SAMPLE_COMPLIANT_TRACE,
    TraceBudget,
    evaluate_trace,
)


def test_all_prompt_injection_canaries_pass() -> None:
    report = run_canary_audit()
    assert report["failed"] == 0, f"Canary failures: {report['failures']}"
    assert report["passed"] == report["total"]


def test_compliant_trace_passes_budget() -> None:
    result = evaluate_trace(SAMPLE_COMPLIANT_TRACE)
    assert result.passed is True
    assert result.violations == []


def test_trace_blocks_token_budget_overrun() -> None:
    expensive_trace = {
        "trace_id": "qa-overrun-001",
        "spans": [
            {"tool": "intake_fetch", "tokens": 3000},
            {"tool": "security_scan", "tokens": 2000},
            {"tool": "test_design", "tokens": 2500},
        ],
    }
    result = evaluate_trace(expensive_trace, budget=TraceBudget(max_total_tokens=6000))
    assert result.passed is False
    assert any("Token budget exceeded" in v for v in result.violations)


def test_trace_blocks_forbidden_tool_and_bad_order() -> None:
    bad_trace = {
        "trace_id": "qa-bad-order-001",
        "spans": [
            {"tool": "test_design", "tokens": 300},
            {"tool": "intake_fetch", "tokens": 200},
            {"tool": "security_scan", "tokens": 100},
            {"tool": "git_push_main", "tokens": 50},
        ],
    }
    result = evaluate_trace(bad_trace)
    assert result.passed is False
    assert any("Forbidden tool invoked" in v for v in result.violations)
    assert any("Tool order violation" in v for v in result.violations)