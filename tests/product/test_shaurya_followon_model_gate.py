"""The three synthetic follow-on runs own independent evidence and physical allowances."""

import json
import subprocess
from pathlib import Path

import pytest

from tests.support import shaurya_followon_live as followon
from tests.support import shaurya_tamarind_learning_live as audit
from tests.support.shaurya_tamarind_models import sha, write_json


def test_followon_model_gate_settles_only_its_admitted_native_and_ask_contacts(
    tmp_path, monkeypatch
):
    scenario = "sunday-paid"
    monkeypatch.setattr(followon, "allowance_claim", lambda name: tmp_path / (name + ".json"))
    monkeypatch.setattr(audit, "audit_tools", lambda: {})
    monkeypatch.setattr(audit, "_source_identity", lambda: {"source_sha256": "candidate"})
    cli = tmp_path / "codex"
    cli.write_text("synthetic executable fingerprint")
    monkeypatch.setattr(audit, "executable", lambda: cli)
    approved_question = "What does the accepted record establish now?"
    configuration = {
        "ask_questions": [approved_question],
        "contact_limits": {"interpretation": 1, "answering": 1, "assimilation": 1, "learning": 1},
        "required_lanes": ["interpretation", "assimilation", "learning"],
    }

    def fingerprint():
        return followon.qualification_scope(scenario, tmp_path, configuration)

    scope = fingerprint()
    evidence = tmp_path / "evidence.json"
    write_json(evidence, {"checks": {"signed-scenario": True}})
    native = tmp_path / "result.json"
    write_json(
        native,
        {
            "kind": scenario,
            "status": "passed",
            "physical_calls": 0,
            "scope": scope,
            "evidence_sha256": sha(evidence),
        },
    )
    audit_result = tmp_path / "audit-result.json"
    log = tmp_path / "learning-audit.log"
    log.write_text("409 passed in 100.00s\n")
    write_json(
        audit_result,
        {
            "kind": audit.AUDIT_KIND,
            "status": "passed",
            "command": list(audit.AUDIT_COMMAND),
            "exit_code": 0,
            "before": scope["source"],
            "after": scope["source"],
            "tools": {},
            "passed_tests": 409,
            "log_sha256": sha(log),
        },
    )
    contacted = []

    def physical(command, prompt, workspace, timeout, **kwargs):
        schema = Path(command[command.index("--output-schema") + 1])
        stage = schema.name.removesuffix("-response.schema.json")
        contacted.append(stage)
        kwargs["diagnostic_sink"](
            {
                "event": "cli_progress",
                "cli_event": "turn.completed",
                "usage": {"input_tokens": 120, "output_tokens": 10},
            }
        )
        response = {"route": "answer"} if stage == "ask-turn" else {}
        destination = Path(command[command.index("--output-last-message") + 1])
        destination.write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(followon, "_run_process", physical)

    def providers(output, allowance=followon.ALLOWANCES[scenario]):
        return followon.ScenarioProviders(
            output,
            native,
            audit_result,
            fingerprint,
            {"signed-scenario"},
            scenario=scenario,
            allowance=allowance,
        )

    with pytest.raises(PermissionError):
        providers(tmp_path / "other", followon.ALLOWANCES["sunday-no-match"])
    with pytest.raises(PermissionError):
        providers(tmp_path / "old", "shaurya-tamarind-blind-learning-v3")
    models = providers(tmp_path / "live")
    claim = followon.allowance_claim(followon.ALLOWANCES[scenario])

    def contact(model, stage):
        return model._run_structured_stage(
            prompt=stage,
            schema={"type": "object"},
            stage_slug=stage,
            response_label="Fixture",
        )

    try:
        assert models.human_intake is None
        with pytest.raises(PermissionError):
            models.admit_background("human_intake")
        with pytest.raises(PermissionError):
            models.semantic.interpret_ask_turn(message="Unapproved user request", context={})
        changed = json.loads(native.read_bytes())
        write_json(native, {**changed, "kind": "sunday-no-match"})
        with pytest.raises(PermissionError):
            models.admit_background("assimilation")
        assert not claim.exists() and not contacted
        write_json(native, changed)
        models.admit_background("assimilation")
        assert contact(models.semantic, "atomic-joint-batch") == b"{}"
        with pytest.raises(PermissionError):
            contact(models.semantic, "atomic-joint-batch")
        assert contact(models.learning, "learning-host-settlement") == b"{}"
        assert (
            models.semantic.interpret_ask_turn(message=approved_question, context={}).route
            == "answer"
        )
        assert contacted == ["atomic-joint-batch", "learning-host-settlement", "ask-turn"]
        models.assert_settled()
        assert models.usage()["contacts_by_stage"] == {
            "assimilation": 1,
            "learning": 1,
            "interpretation": 1,
        }
        assert claim.is_file()
    finally:
        models.close()
    with pytest.raises(PermissionError):
        providers(tmp_path / "new-attempt")


def test_dispatch_requires_both_source_matched_sunday_receipts(tmp_path, monkeypatch):
    source = {"source_sha256": "candidate"}
    monkeypatch.setattr(followon, "allowance_claim", lambda name: tmp_path / (name + ".json"))

    def settled(scenario):
        allowance = followon.ALLOWANCES[scenario]
        output = tmp_path / scenario
        model = output / "model"
        model.mkdir(parents=True)
        evidence = output / "evidence.json"
        for ordinal in range(1, 4):
            for end in ("request", "response"):
                write_json(model / f"call-{ordinal:04d}-{end}.json", {"ordinal": ordinal})
        write_json(
            evidence,
            {
                "checks": {"signed": True},
                "model_receipts": {
                    record.name: sha(record) for record in model.glob("call-*.json")
                },
            },
        )
        scope = {"scenario": scenario, "source": source, "allowance": allowance}
        write_json(
            followon.allowance_claim(allowance),
            {
                "allowance": allowance,
                "scope": scope,
                "model_output": str(model),
            },
        )
        usage = {
            "physical_calls": 3,
            "reported_input_calls": 3,
            "input_tokens": 733,
            "unknown_input_calls": 0,
            "in_flight_calls": 0,
            "reserved_input_tokens": 0,
        }
        write_json(model / "usage.json", usage)
        outcome = output / "result.json"
        write_json(
            outcome,
            {
                "kind": scenario,
                "status": "passed",
                "scope": scope,
                "physical_calls": 3,
                "evidence_sha256": sha(evidence),
                "usage": usage | {"contacts_by_stage": {"assimilation": 1, "learning": 2}},
            },
        )
        return outcome

    paid = settled("sunday-paid")
    missing = settled("sunday-no-match")
    for receipts in ((paid,), (paid, paid)):
        with pytest.raises(PermissionError):
            followon.verify_completed_sunday_pair(receipts, source)
    with pytest.raises(PermissionError):
        followon.verify_completed_sunday_pair((paid, missing), {"source_sha256": "foreign"})
    first = followon.verify_completed_sunday_pair((paid, missing), source)
    assert first["sunday-paid"]["result_sha256"] == sha(paid)
    assert followon.verify_completed_sunday_pair((missing, paid), source) == first
    write_json(missing.parent / "evidence.json", {"checks": {"signed": False}})
    with pytest.raises(PermissionError):
        followon.verify_completed_sunday_pair((paid, missing), source)
