"""An acceptance checker must reject the exact ways partial proof became a whole-flow claim."""

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_learning_host_qualification as gate
from scripts.check_learning_host_qualification import evaluate

CONTRACT = json.loads(
    (Path(__file__).parents[2] / "scripts/learning_host_qualification.json").read_text()
)
UNIT_WORKLOAD = {"snapshot": "frozen", "inputs": [1, 2, 3]}
UNIT_OUTCOME = {"effect": "same supported research"}


def unit_contract():
    # Unit mechanics use tiny explicit case pins. The actual command always reads
    # its fixed retained-Alpen contract and cannot accept these substitute inputs.
    return {
        **CONTRACT,
        "expected_workload_sha256": hashlib.sha256(json.dumps(UNIT_WORKLOAD).encode()).hexdigest(),
        "expected_outcome_sha256": hashlib.sha256(json.dumps(UNIT_OUTCOME).encode()).hexdigest(),
    }


def pinned(tmp_path, name, value):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


@pytest.fixture
def complete(tmp_path):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "native.py").write_text("# pinned candidate implementation\n")
    manifest = pinned(
        tmp_path,
        "runtime-manifest.json",
        {"files": {"native.py": hashlib.sha256((runtime / "native.py").read_bytes()).hexdigest()}},
    )
    workload = pinned(tmp_path, "workload.json", UNIT_WORKLOAD)
    outcome = pinned(tmp_path, "outcome.json", UNIT_OUTCOME)

    def run(name, seconds):
        return {
            "scope": CONTRACT["scope"],
            "operation_id": CONTRACT["operation_id"],
            "boundary": CONTRACT["boundary"],
            "transaction_semantics": "committed",
            "runtime_manifest": manifest,
            "workload": workload,
            "outcome": outcome,
            "timing": pinned(
                tmp_path,
                name + "-timing.json",
                {
                    "total_app_and_native_wall_seconds": seconds + 30,
                    "full_host_wall_seconds": seconds,
                },
            ),
            "stages": {stage: seconds / 6 for stage in CONTRACT["required_stages"]},
            "unattributed_host_seconds": 0.0,
            "completion": pinned(
                tmp_path,
                name + "-completion.json",
                {
                    "target_completed": True,
                    "first_and_later_exact": True,
                    "original_publications_exact": True,
                },
            ),
        }

    runs = {
        "baseline": run("baseline", 65),
        "candidate": run("candidate", 40),
        "control": run("control", 64),
    }
    binding = {"runtime_manifest_sha256": manifest["sha256"], "workload_sha256": workload["sha256"]}
    checks = {
        name: pinned(tmp_path, name + ".json", {"passed": True, **binding})
        for name in CONTRACT["required_checks"]
    }
    return {"version": 1, "runs": runs, "checks": checks}, runtime


def failures(proof, runtime):
    return evaluate(unit_contract(), proof, runtime)


def test_complete_matched_success_can_qualify(complete):
    proof, runtime = complete
    assert failures(proof, runtime) == []


@pytest.mark.parametrize("stage", ["publication", "submission_save", "handoff_finalization"])
def test_omitting_a_native_stage_cannot_qualify(complete, stage):
    proof, runtime = complete
    del proof["runs"]["candidate"]["stages"][stage]
    assert any("missing stage" in e for e in failures(proof, runtime))


def test_zero_time_cannot_stand_in_for_a_committed_publication(complete):
    proof, runtime = complete
    proof["runs"]["candidate"]["stages"]["publication"] = 0
    assert any("missing stage work" in e for e in failures(proof, runtime))


def test_command_exit_status_enforces_qualification(complete, tmp_path, monkeypatch, capsys):
    proof, runtime = complete
    path = tmp_path / "qualification.json"
    path.write_text(json.dumps(proof))
    command = [
        "scripts/check_learning_host_qualification.py",
        "--evidence",
        str(path),
        "--runtime-root",
        str(runtime),
    ]
    # Exercise the real CLI with its fixed production pins: even a plausible
    # complete tiny fixture must fail retained-data performance qualification.
    refused = subprocess.run(
        [sys.executable, *command], capture_output=True, text=True, check=False
    )
    assert refused.returncode == 1
    assert any("pinned retained case" in e for e in json.loads(refused.stdout)["failures"])
    contract_file = tmp_path / "unit-contract.json"
    contract_file.write_text(json.dumps(unit_contract()))
    monkeypatch.setattr(gate, "CONTRACT", contract_file)
    monkeypatch.setattr(sys, "argv", command)
    assert gate.main() == 0
    assert json.loads(capsys.readouterr().out)["performance_qualified"] is True
    (runtime / "native.py").write_text("# drift after qualification\n")
    assert gate.main() == 1
    assert json.loads(capsys.readouterr().out)["performance_qualified"] is False


@pytest.mark.parametrize("key", ["workload", "outcome"])
def test_three_matching_substitutes_cannot_replace_the_declared_retained_case(
    complete, tmp_path, key
):
    proof, runtime = complete
    substitute = pinned(tmp_path, "substitute.json", {"tiny": True})
    for run in proof["runs"].values():
        run[key] = substitute
    errors = failures(proof, runtime)
    assert sum("not the pinned retained case" in e for e in errors) == 3


def test_faster_helpers_cannot_hide_over_budget_complete_operation(complete, tmp_path):
    proof, runtime = complete
    run = proof["runs"]["candidate"]
    run["timing"] = pinned(
        tmp_path,
        "slow-timing.json",
        {
            "total_app_and_native_wall_seconds": 204.37,
            "full_host_wall_seconds": 65.075,
        },
    )
    run["stages"] = {stage: 65.075 / 6 for stage in CONTRACT["required_stages"]}
    errors = failures(proof, runtime)
    assert any("host budget" in e for e in errors)
    assert any("not faster" in e for e in errors)


@pytest.mark.parametrize(
    "fault",
    [
        "synthetic",
        "rollback",
        "unknown",
        "workload",
        "outcome",
        "runtime",
        "missing_comparison",
        "missing_check",
        "stale_check",
    ],
)
def test_partial_or_unmatched_evidence_cannot_qualify(complete, tmp_path, fault):
    proof, runtime = complete
    run = proof["runs"]["candidate"]
    if fault == "synthetic":
        run["scope"] = "synthetic_saved_model_native_pass"
    elif fault == "rollback":
        run["transaction_semantics"] = "forced_rollback"
    elif fault == "unknown":
        run["unattributed_host_seconds"] = 15.1
    elif fault in {"workload", "outcome"}:
        run[fault] = pinned(tmp_path, "changed-" + fault + ".json", {"changed": True})
    elif fault == "runtime":
        (runtime / "native.py").write_text("# unqualified new code\n")
    elif fault == "missing_comparison":
        del proof["runs"]["control"]
    elif fault == "missing_check":
        del proof["checks"]["fault_recovery"]
    else:
        proof["checks"]["fault_recovery"] = pinned(
            tmp_path,
            "stale.json",
            {
                "passed": True,
                "runtime_manifest_sha256": "0" * 64,
                "workload_sha256": run["workload"]["sha256"],
            },
        )
    assert failures(proof, runtime), fault


def test_failed_or_modified_receipt_cannot_be_relabelled_as_pass(complete, tmp_path):
    proof, runtime = complete
    ref = proof["checks"]["provider_forbidden_cold_replay"]
    Path(ref["path"]).write_text('{"passed":true}')
    assert any("digest" in e for e in failures(proof, runtime))
    proof = copy.deepcopy(proof)
    proof["checks"]["provider_forbidden_cold_replay"] = pinned(
        tmp_path,
        "failed.json",
        {
            "passed": False,
            "runtime_manifest_sha256": proof["runs"]["candidate"]["runtime_manifest"]["sha256"],
            "workload_sha256": proof["runs"]["candidate"]["workload"]["sha256"],
        },
    )
    assert any("did not pass" in e for e in failures(proof, runtime))
