"""Source-bound admission and the new one-use Learning allowance."""

import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliExecutionError
from tests.support import shaurya_tamarind_learning_live as live
from tests.support.shaurya_tamarind_models import sha, write_json


def test_audit_and_native_proofs_gate_learning_transport(tmp_path, monkeypatch):
    current = {"source": {"source_sha256": "native"}, "executable": "/synthetic/codex"}
    monkeypatch.setattr(live, "audit_tools", lambda: {})
    monkeypatch.setattr(live, "allowance_claim", lambda name: tmp_path / (name + ".json"))
    v1 = "shaurya-tamarind-blind-learning-v1"
    v2 = "shaurya-tamarind-blind-learning-v2"
    old_claim = live.allowance_claim(v1)
    old_claim.write_text("prior settled run")
    second_claim = live.allowance_claim(v2)
    second_claim.write_text("second settled run")
    claim = live.allowance_claim(live.ALLOWANCE)
    checkpoint = tmp_path / "evidence.json"
    write_json(checkpoint, {"checks": {"signed_learning": True}})
    native = tmp_path / "result.json"
    write_json(
        native,
        {
            "kind": live.KIND,
            "status": "passed",
            "physical_calls": 0,
            "scope": current,
            "evidence_sha256": sha(checkpoint),
        },
    )
    audit = tmp_path / "audit-result.json"
    log = tmp_path / "learning-audit.log"
    log.write_text("400 passed in 10.00s\n")

    def write_audit(exit_code=0):
        write_json(
            audit,
            {
                "kind": live.AUDIT_KIND,
                "command": list(live.AUDIT_COMMAND),
                "exit_code": exit_code,
                "status": "passed" if exit_code == 0 else "failed",
                "before": current["source"],
                "after": current["source"],
                "tools": {},
                "passed_tests": 400,
                "log_sha256": sha(log),
            },
        )

    def provider(output, *, allowance=live.ALLOWANCE):
        return live.LiveLearning(
            output,
            native,
            audit,
            lambda: current,
            {"signed_learning"},
            allowance=allowance,
        )

    output = tmp_path / "live"
    with pytest.raises(PermissionError):
        provider(output)
    write_audit(exit_code=2)
    with pytest.raises(PermissionError):
        provider(output)
    write_audit()
    with pytest.raises(PermissionError):
        provider(output, allowance=v1)
    with pytest.raises(PermissionError):
        provider(output, allowance=v2)
    v3_proof = json.loads(native.read_text())
    for used_kind in (v1, v2):
        write_json(native, {**v3_proof, "kind": used_kind})
        with pytest.raises(PermissionError):
            provider(output)
    write_json(native, v3_proof)
    assert not output.exists() and not claim.exists()

    model = provider(output)
    contacted = []

    def fake_contact(command, prompt, workspace, timeout, **options):
        contacted.append(prompt)
        options["diagnostic_sink"](
            {
                "event": "cli_progress",
                "cli_event": "turn.completed",
                "usage": {"input_tokens": 123, "output_tokens": 9},
            }
        )
        Path(command[command.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(model.calls, "runner", fake_contact)

    def execute(stage="learning-host-discovery"):
        return model._run_structured_stage(
            prompt="Unmodified request",
            schema={"type": "object"},
            stage_slug=stage,
            response_label="Synthetic gate test",
        )

    try:
        log.write_text("399 passed, 1 deselected in 10.00s\n")
        with pytest.raises(CodexCliExecutionError) as stale_log:
            execute()
        assert isinstance(stale_log.value.__cause__, PermissionError)
        assert not contacted and not claim.exists()
        log.write_text("400 passed in 10.00s\n")
        current["source"]["source_sha256"] = "foreign"
        with pytest.raises(CodexCliExecutionError) as stale_source:
            execute()
        assert isinstance(stale_source.value.__cause__, PermissionError)
        assert not contacted and not claim.exists()
        current["source"]["source_sha256"] = "native"
        with pytest.raises(PermissionError):
            execute(stage="ask")
        assert execute() == b"{}"
        assert contacted == ["Unmodified request"]
        assert execute(stage="learning-host-settlement") == b"{}"
        assert model.usage()["physical_calls"] == model.usage()["reported_input_calls"] == 2
        assert model.usage()["contacts_by_stage"] == {"discovery": 1, "settlement": 1}
    finally:
        model.close()
    assert json.loads(claim.read_text())["allowance"] == live.ALLOWANCE
    assert old_claim.read_text() == "prior settled run"
    assert second_claim.read_text() == "second settled run"
    with pytest.raises(PermissionError):
        provider(tmp_path / "new-output")


@pytest.mark.parametrize(
    "summary,expected",
    [
        ("400 passed in 10.00s", "passed"),
        ("399 passed, 1 deselected in 10.00s", "failed"),
    ],
)
def test_audit_receipt_rejects_reduced_selection(tmp_path, monkeypatch, summary, expected):
    identity = {"source_sha256": "fixture"}
    tools = {"make": {"path": "/synthetic/make", "sha256": "tool"}}
    monkeypatch.setattr(live, "_source_identity", lambda: identity)
    monkeypatch.setattr(live, "audit_tools", lambda: tools)
    monkeypatch.setenv("PYTEST_ADDOPTS", "-k partial")
    monkeypatch.setenv("MAKEFLAGS", "-n")

    def controlled_make(command, *, cwd, env, stdout, stderr, check):
        assert command == ("/synthetic/make", "test-learning-audit")
        assert "PYTEST_ADDOPTS" not in env and "MAKEFLAGS" not in env
        assert env["UV_OFFLINE"] == env["UV_FROZEN"] == "1"
        stdout.write(f"{summary}\n".encode())
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(live.subprocess, "run", controlled_make)
    directory = tmp_path / "audit"
    assert live.record_learning_audit(directory) == (0 if expected == "passed" else 1)
    proof = json.loads((directory / "audit-result.json").read_text())
    assert proof["before"] == proof["after"] == identity
    assert proof["status"] == expected and proof["exit_code"] == 0
    assert proof["log_sha256"] == sha(directory / "learning-audit.log")
