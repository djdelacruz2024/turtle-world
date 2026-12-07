"""Shared test setup."""

import pytest

from app.brain import settings


@pytest.fixture(autouse=True)
def no_real_brain(tmp_path, monkeypatch):
    """Point brain settings at an empty, nonexistent .env so no test can call the real API."""
    monkeypatch.setattr(settings, "ENV_FILE", tmp_path / "no-such.env")
    monkeypatch.delenv("TURTLE_KILL_SWITCH", raising=False)
