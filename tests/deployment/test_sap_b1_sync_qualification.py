"""Continuous sync qualification must pin sources/runtime and exclude Think work."""

import json
import sys
from types import SimpleNamespace

import pytest

from scripts import qualify_sap_b1_sync as qualification


def setup_qualification(monkeypatch, tmp_path):
    evidence = tmp_path / "runtime.json"
    evidence.write_text('{"actual":"pinned"}')
    output = tmp_path / "proof"
    monkeypatch.setattr(
        sys,
        "argv",
        ["qualify-sync", "--output-dir", str(output), "--runtime-evidence", str(evidence)],
    )
    monkeypatch.setattr(qualification, "preflight", lambda: {"migration_set_digest": "a" * 64})
    monkeypatch.setattr(qualification, "source_pins", lambda: {"src/pinned.py": "b" * 64})
    monkeypatch.setattr(
        qualification, "runtime_facts", lambda _: [{"model": "gpt-6.1-sol", "effort": "medium"}]
    )
    monkeypatch.setattr(
        qualification,
        "read_junit",
        lambda _: {"tests": 1, "failures": 0, "errors": 0, "skipped": 0},
    )
    return evidence, output


def test_sync_qualification_runs_serial_native_scope_with_Think_disabled(monkeypatch, tmp_path):
    _, output = setup_qualification(monkeypatch, tmp_path)
    commands = []

    def run(command, **kwargs):
        assert kwargs["env"]["FYRALIS_THINK_ENABLED"] == "false"
        assert kwargs["env"]["FYRALIS_ROUTE_RELEASE_ENABLED"] == "false"
        assert not any(
            "semantic" in str(argument).lower() or "reconciliation" in str(argument).lower()
            for argument in command
        )
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(qualification.subprocess, "run", run)
    assert qualification.main() == 0
    assert len(commands) == 2
    assert str(qualification.ROOT / "deploy/local/erp-core/run.py") in commands[1]
    assert "tests/e2e/test_sap_b1_sync.py" in commands[1]
    receipt = json.loads((output / "qualification.json").read_text())
    assert receipt["think_execution"] is False
    assert receipt["status"] == "passed-local-continuous-native-sync-no-Think"
    assert "deferred" in receipt["core_capacity_gate"]


@pytest.mark.parametrize("drift", ["source", "runtime"])
def test_sync_qualification_stops_before_next_stage_on_pin_drift(monkeypatch, tmp_path, drift):
    evidence, output = setup_qualification(monkeypatch, tmp_path)
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if drift == "source":
            monkeypatch.setattr(qualification, "source_pins", lambda: {"changed": "c" * 64})
        else:
            evidence.write_text('{"actual":"changed"}')
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(qualification.subprocess, "run", run)
    with pytest.raises(ValueError, match=r"SAP sync .*changed"):
        qualification.main()
    assert len(commands) == 1
    assert json.loads((output / "qualification.json").read_text())["status"] == "failed"


def test_sync_sources_are_pinned_and_original_provenance_schemas_remain():
    from scripts.qualify_sap_b1 import EXPECTED_TEAMS, source_pins

    pins = source_pins()
    assert {
        "src/fyralis/app/sap_b1_sync.py",
        "tests/e2e/test_sap_b1_sync.py",
        "scripts/qualify_sap_b1_sync.py",
        "tests/support/sap_b1_simulator.py",
    } <= pins.keys()
    assert {
        "sap-b1-agent-runtime-evidence-v1",
        "sap-b1-agent-runtime-evidence-v2",
        "sap-b1-agent-runtime-evidence-v3",
        "sap-b1-agent-runtime-evidence-v4",
    } <= EXPECTED_TEAMS.keys()
