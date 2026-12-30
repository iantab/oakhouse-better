"""Make the scraper's modules importable when pytest runs from the repository root or from scraper/, and fix today's date."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import parse  # noqa: E402
import xross  # noqa: E402


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    for module in (parse, xross):
        monkeypatch.setattr(module, "today", lambda: "2026-12-29")
