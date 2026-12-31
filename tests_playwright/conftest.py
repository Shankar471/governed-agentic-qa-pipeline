"""Shared pytest + Playwright fixtures and governance markers."""

from __future__ import annotations

import os
from pathlib import Path
import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "quarantine: newly generated tests pending soak graduation")
    config.addinivalue_line("markers", "nightly: graduated regression tests for scheduled runs")


@pytest.fixture(scope="session")
def base_url() -> str:
    return os.getenv("BASE_URL", "http://localhost:8000")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(autouse=True)
def capture_trace_on_failure(request: pytest.FixtureRequest):
    """Save Playwright trace artifacts when a test fails, if a context fixture is active."""
    context = request.node.funcargs.get("context") if hasattr(request.node, "funcargs") else None
    tracing_started = False

    if context is not None:
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        tracing_started = True

    yield

    if tracing_started:
        failed = hasattr(request.node, "rep_call") and request.node.rep_call.failed
        if failed:
            out_dir = Path("test-results/traces")
            out_dir.mkdir(parents=True, exist_ok=True)
            context.tracing.stop(path=str(out_dir / f"{request.node.name}.zip"))
        else:
            context.tracing.stop()
