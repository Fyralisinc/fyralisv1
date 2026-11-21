"""Scoped proof changes admission only; native lifecycle evidence remains mandatory."""

import json
from xml.etree import ElementTree as ET

import pytest


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def results(path, nodes):
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", failures="0", errors="0", skipped="0")
    for node in nodes:
        file, name = node.split("::", 1)
        ET.SubElement(suite, "testcase", classname=file[:-3].replace("/", "."), name=name)
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path)


@pytest.fixture
def native_proof(tmp_path, monkeypatch):
    from scripts import goal_work_trial_admission as gate

    monkeypatch.setattr(gate, "ROOT", tmp_path)
    current = {"src/runtime.py": "unchanged", **dict.fromkeys(gate.ADMISSION_ADDITIONS, "new")}
    monkeypatch.setattr(gate, "source_manifest", lambda: dict(current))
    nodes = sorted(set(gate.FAST_NODE_IDS) | set(gate.REQUIRED_NATIVE_CASES))
    basis = tmp_path / "native/focused/proof.json"
    xml = tmp_path / "native/core/shard-screen-0.xml"
    results(xml, nodes)
    save(
        basis,
        dict(
            version="goal-work-limits-focused-v1",
            native_affected_lifecycle_passed=True,
            source_manifest={"src/runtime.py": "unchanged"},
            runtime_versions=gate.runtime_versions(),
            critical_cases=nodes,
            model_contacts=0,
            company_contacts=0,
            receipts_sha256={"core/shard-screen-0.xml": gate.digest(xml)},
        ),
    )
    controls = tmp_path / "controls/receipt.json"
    results(controls.parent / "junit.xml", gate.REQUIRED_CONTROL_NODES)
    (controls.parent / "pytest.log").write_text("native admission controls passed")
    save(
        controls,
        dict(
            checkout=str(tmp_path),
            manifest=current,
            runtime=gate.runtime_versions(),
            nodes=list(gate.REQUIRED_CONTROL_NODES),
            pytest_exit=0,
            junit_sha256=gate.digest(controls.parent / "junit.xml"),
            log_sha256=gate.digest(controls.parent / "pytest.log"),
        ),
    )
    proof = tmp_path / "admission/proof.json"
    return gate, basis, controls, proof, current


def test_scoped_proof_reuses_native_success_and_remains_distinct(native_proof):
    gate, basis, controls, proof, _ = native_proof
    gate.issue_proof(basis, controls, proof)
    assert gate.require_trial_proof(proof)["scenario"] == gate.SCENARIO
    from scripts.qualify_goal_work_loop import require_goal_loop_proof

    with pytest.raises(PermissionError):
        require_goal_loop_proof(proof)


def test_owned_host_source_requires_its_lifecycle_controls(native_proof):
    gate, basis, controls, proof, current = native_proof
    assert "scripts/goal_work_trial_host.py" in current
    value = json.loads(controls.read_text())
    nodes = [n for n in value["nodes"] if not n.startswith(gate.HOST_TEST_FILE + "::")]
    results(controls.parent / "junit.xml", nodes)
    value.update(nodes=nodes, junit_sha256=gate.digest(controls.parent / "junit.xml"))
    save(controls, value)
    with pytest.raises(PermissionError, match="Incomplete admission controls"):
        gate.issue_proof(basis, controls, proof)
    assert not proof.exists()


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "failed",
        "stale",
        "foreign",
        "scope",
        "tampered",
        "new_source",
        "missing_case",
        "bad_native",
        "bad_controls",
    ],
)
def test_scoped_proof_blocks_before_runner(native_proof, monkeypatch, fault):
    gate, basis, controls, proof, current = native_proof
    gate.issue_proof(basis, controls, proof)
    value = json.loads(proof.read_text())
    if fault == "missing":
        proof.unlink()
    elif fault in {"failed", "foreign", "scope"}:
        value[{"failed": "passed", "foreign": "checkout", "scope": "scenario"}[fault]] = (
            False if fault == "failed" else "other"
        )
        save(proof, value)
    elif fault == "stale":
        current["src/runtime.py"] = "changed"
    elif fault == "new_source":
        current["src/unqualified.py"] = "added"
    elif fault == "tampered":
        basis.write_text("tampered")
    elif fault in {"missing_case", "bad_native"}:
        xml = basis.parent.parent / "core/shard-screen-0.xml"
        if fault == "missing_case":
            results(xml, [])
        else:
            xml.write_text(
                "<testsuites><testsuite><testcase><failure/></testcase></testsuite></testsuites>"
            )
    else:
        (controls.parent / "pytest.log").write_text("changed")
    executed, closed = [], []
    monkeypatch.setattr("scripts.goal_work_trial.run_trial", lambda *a, **k: executed.append(True))
    with pytest.raises(PermissionError):
        gate.run_synthetic_trial(
            None,
            None,
            proof=proof,
            authorize_contact=lambda: executed.append("authority"),
            close_egress=lambda: closed.append(True),
        )
    assert executed == [] and closed == [True]


@pytest.mark.parametrize("fault", ["failed", "skipped", "missing", "source", "runtime"])
def test_invalid_native_evidence_cannot_issue(native_proof, fault):
    gate, basis, controls, proof, current = native_proof
    value = json.loads(basis.read_text())
    if fault == "source":
        current["src/runtime.py"] = "changed"
    elif fault == "runtime":
        value["runtime_versions"] = {}
    elif fault == "failed":
        value["native_affected_lifecycle_passed"] = False
    else:
        xml = basis.parent.parent / "core/shard-screen-0.xml"
        if fault == "missing":
            results(xml, [])
        else:
            tree = ET.parse(xml)
            ET.SubElement(next(tree.getroot().iter("testcase")), "skipped")
            tree.write(xml)
        value["receipts_sha256"]["core/shard-screen-0.xml"] = gate.digest(xml)
    save(basis, value)
    with pytest.raises(PermissionError):
        gate.issue_proof(basis, controls, proof)
    assert not proof.exists()


@pytest.mark.parametrize("denied", [None, "entry", "phase"])
def test_scope_and_authority_are_checked_at_each_phase(native_proof, monkeypatch, denied):
    gate, basis, controls, proof, _ = native_proof
    gate.issue_proof(basis, controls, proof)
    checks, effects, closed = [], [], []

    def authority():
        checks.append(True)
        if denied == "entry" or (denied == "phase" and len(checks) == 2):
            raise PermissionError("Paused or closed allowance")

    def native(*args, before_tick, **kwargs):
        before_tick()
        effects.append("native phase")
        return "completed"

    monkeypatch.setattr("scripts.goal_work_trial.run_trial", native)
    if denied:
        with pytest.raises(PermissionError):
            gate.run_synthetic_trial(
                None,
                None,
                proof=proof,
                authorize_contact=authority,
                close_egress=lambda: closed.append(True),
            )
        assert effects == []
    else:
        assert (
            gate.run_synthetic_trial(None, None, proof=proof, authorize_contact=authority)
            == "completed"
        )
        assert len(checks) == 2 and effects == ["native phase"]
