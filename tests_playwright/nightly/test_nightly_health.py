"""Graduated nightly smoke check."""

from pathlib import Path
import pytest


@pytest.mark.nightly
def test_quarantine_directory_exists():
    quarantine_dir = Path("tests_playwright/quarantine")
    assert quarantine_dir.is_dir(), "Quarantine directory must exist for soak graduation"
