"""Actual source-proof guard runs before opening or spending the shared model allowance."""

import json

import pytest

from scripts.serve_company_preview import AskCalls
from scripts.work_system_gate import LEGACY_REQUIRED, REQUIRED, NativeWorkProof, require_work_proof


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "foreign",
        "stale",
        "configuration",
        "failed",
        "incomplete",
        "goal_failed",
        "legacy",
    ],
)
def test_invalid_native_proof_opens_no_allowance_or_contact(tmp_path, fault):
    path = tmp_path / "gate.json"
    raw = NativeWorkProof(
        run_id="native",
        source_manifest={"source": "sha"},
        configuration_sha256=frozenset({"a" * 64}),
        checks={k: True for k in REQUIRED},
        evidence={k: "native-case-log" for k in REQUIRED},
    ).model_dump(mode="json")
    if fault == "foreign":
        raw["run_id"] = "foreign"
    if fault == "stale":
        raw["source_manifest"] = {"old": "sha"}
    if fault == "configuration":
        raw["configuration_sha256"] = ["b" * 64]
    if fault == "failed":
        raw["checks"]["authority"] = False
    if fault == "incomplete":
        raw["checks"].pop("authority")
    if fault == "goal_failed":
        raw["checks"]["goal_completion"] = False
    if fault == "legacy":
        raw["version"] = "work-native-g14-v1"
        raw["checks"] = {k: True for k in LEGACY_REQUIRED}
        raw["evidence"] = {k: "historical" for k in LEGACY_REQUIRED}
        assert NativeWorkProof.model_validate_json(json.dumps(raw)).version == "work-native-g14-v1"
    if fault != "missing":
        path.write_text(json.dumps(raw))

    def guard():
        require_work_proof(
            path,
            run_id="native",
            configuration_sha256=frozenset({"a" * 64}),
            manifest={"source": "sha"},
        )

    with pytest.raises((OSError, ValueError, PermissionError)):
        AskCalls(tmp_path / "unopened", calls=1, before_contact=guard)
    assert not (tmp_path / "unopened").exists()


def test_proof_rechecked_before_spend_then_explicit_restoration_completes(tmp_path):
    path = tmp_path / "gate.json"
    proof = NativeWorkProof(
        run_id="native",
        source_manifest={"source": "sha"},
        configuration_sha256=frozenset({"a" * 64}),
        checks={k: True for k in REQUIRED},
        evidence={k: "native-case-log" for k in REQUIRED},
    )
    path.write_text(proof.model_dump_json())

    def guard():
        require_work_proof(
            path,
            run_id="native",
            configuration_sha256=frozenset({"a" * 64}),
            manifest={"source": "sha"},
        )

    calls = AskCalls(tmp_path / "allowance", calls=1, before_contact=guard)
    contacts = []

    def send(body):
        contacts.append(body)
        return {"usage": {"input_tokens": 1, "output_tokens": 1}}

    body = {
        "input": "original request",
        "text": {"format": {"schema": {}}},
        "reasoning": {"effort": "low"},
    }
    path.write_text(
        proof.model_copy(update={"source_manifest": {"moved": "sha"}}).model_dump_json()
    )
    try:
        with pytest.raises(PermissionError):
            calls.invoke_response(body, send)
        assert calls.budget.snapshot()["physical_calls"] == 0 and not contacts
        path.write_text(proof.model_dump_json())
        assert calls.invoke_response(body, send)["usage"]["output_tokens"] == 1
        assert len(contacts) == 1 and calls.budget.snapshot()["physical_calls"] == 1
    finally:
        calls.close()


def test_failed_publication_screen_preserves_receipt_and_stops_work_groups(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace

    from scripts import verify_work_system as gate

    calls = []

    def invoke(command, **kwargs):
        calls.append(command)
        report = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--junitxml="))
        Path(report).write_text(
            '<testsuite><testcase name="publication"><failure/></testcase></testsuite>'
        )
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(gate, "source_manifest", lambda: {"src/fyralis/": "frozen"})
    monkeypatch.setattr(gate, "require_defined_runtime_names", lambda _: None)
    monkeypatch.setattr(gate.subprocess, "run", invoke)
    output = tmp_path / "native"
    assert gate.run_native(output) is False
    assert (
        len(calls) == 1
        and tuple(calls[0][-len(gate.PUBLICATION_SCREEN) :]) == gate.PUBLICATION_SCREEN
    )
    receipt = json.loads((output / "native-result.json").read_text())
    assert receipt["passed"] is False
    assert set(receipt["groups"]) == {"publication-screen"}
