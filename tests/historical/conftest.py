"""Explicit preflight for the retained company-year receipt check."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def pytest_runtest_setup(item):
    if item.path.name != "test_companyyear_v6_fixture_manifest.py":
        return
    manifest = json.loads(
        (ROOT / "tests/semantic_loop/fixtures/companyyear_v6/manifest.json").read_text()
    )
    missing = [
        name
        for name in manifest["source_artifacts"]
        if not (ROOT / manifest["source_bundle"] / name).is_file()
    ]
    if missing:
        pytest.fail(
            "Historical bundle unavailable: "
            + manifest["source_bundle"]
            + "; retrieve original files matching the fixture manifest checksums: "
            + ", ".join(missing),
            pytrace=False,
        )
