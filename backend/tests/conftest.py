"""Shared fixtures. Tests run against a throw-away SQLite file with no API keys (demo mode)."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Must happen before the app's settings are first read.
_TMP = Path(tempfile.mkdtemp(prefix="salesrevive-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["GROQ_API_KEY"] = ""
os.environ["APP_MODE"] = "demo"

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "data"))

import generate as gen  # noqa: E402


@pytest.fixture(scope="session")
def tables():
    """The full synthetic dataset for seed 42, generated once per test session."""
    return gen.generate(42)


@pytest.fixture(scope="session")
def seeded_db(tables):
    from app.db.seed import seed
    seed(reset=True, tables=tables)
    return os.environ["DATABASE_URL"]
