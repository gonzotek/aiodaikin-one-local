"""Basic package and fixture smoke tests."""

from __future__ import annotations

import json
from pathlib import Path

import aiodaikin_one_local

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_version_defined() -> None:
    """Verify package exposes a version string."""
    assert isinstance(aiodaikin_one_local.__version__, str)
    assert aiodaikin_one_local.__version__


def test_sanitized_fixtures_valid_json() -> None:
    """Verify all bundled sanitized fixtures parse as valid JSON."""
    fixture_files = sorted(FIXTURES_DIR.glob("*.json"))
    assert fixture_files, "Expected sanitized fixtures in tests/fixtures/"
    for path in fixture_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict)
