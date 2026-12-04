"""Frozen held-out evaluations fail closed before any model contact."""

import pytest


def test_empty_and_partial_receipts_cannot_admit_live_six_workflow_trials(tmp_path):
    from tests.support.staff_workflow_qualification import require_native_proof

    for contents in ("", '{"status":"passed","scenarios":[]}'):
        path = tmp_path / "native.json"
        path.write_text(contents)
        with pytest.raises(PermissionError):
            require_native_proof(tmp_path / "freeze-complete/manifest.json", path)


def test_a_foreign_failed_or_changed_native_journey_cannot_consume_an_allowance(
    tmp_path, monkeypatch
):
    import json
    from xml.etree import ElementTree as ET

    from tests.support import staff_workflow_qualification as q

    monkeypatch.setattr(q, "PAID_ROOT", tmp_path)
    freeze = {key: ("a" * 64) for key in q.APPROVAL_FIELDS}
    manifest = tmp_path / q.FREEZE_DIR / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps(freeze))
    corpus = manifest.parent / "source" / q.CORPUS
    corpus.parent.mkdir(parents=True)
    corpus.write_text(
        json.dumps(
            [{"id": name, "business_checks": {"required_roles": ["staff"]}} for name in q.CASES]
        )
    )
    monkeypatch.setattr(q, "verify_freeze", lambda actual: freeze)
    monkeypatch.setattr(q, "provider_identity", lambda: {"model": "isolated-test"})
    root = tmp_path / q.NATIVE_DIR
    root.mkdir()
    suite = ET.Element("testsuite")
    for name in q.CASES:
        test = ET.SubElement(
            suite,
            "testcase",
            name=f"{q.TEST}[{name}]",
            classname="tests.product.test_staff_workflow_frozen",
        )
        props = ET.SubElement(test, "properties")
        for k in q.APPROVAL_FIELDS:
            ET.SubElement(props, "property", name=k, value=freeze[k])
        witness = {k: k + "-" + name for k in q.PUBLISH_WITNESS}
        q.write_json(
            root / (name + ".json"),
            {
                **witness,
                "mode": "native",
                "case": name,
                "manifest_sha256": q.digest(manifest),
                "physical_model_calls": 0,
                "missing_business_evidence": {},
                "business_observations": {"required_roles": ["staff"]},
                "business_facts": {"attributed_staff": 1},
            },
        )
    junit = root / "native.xml"
    ET.ElementTree(suite).write(junit)
    proof = root / "proof.json"
    record = {
        "status": "passed",
        "manifest_sha256": q.digest(manifest),
        "identity": freeze,
        "scenarios": q._native_witnesses(root, manifest),
        "junit_sha256": q.digest(junit),
        "provider": q.provider_identity(),
    }
    q.write_json(proof, record)
    assert q.require_native_proof(manifest, proof) == record
    renamed = tmp_path / "copied.json"
    renamed.write_bytes(proof.read_bytes())
    with pytest.raises(PermissionError):
        q.require_native_proof(manifest, renamed)
    original = junit.read_bytes()
    ET.SubElement(suite.findall("testcase")[2], "skipped")
    ET.ElementTree(suite).write(junit)
    with pytest.raises(PermissionError):
        q.require_native_proof(manifest, proof)
    junit.write_bytes(original)
    evidence = root / (q.CASES[-1] + ".json")
    original_evidence = evidence.read_bytes()
    witness = json.loads(original_evidence)
    witness["missing_business_evidence"] = {"required_roles": ["receiving"]}
    evidence.write_text(json.dumps(witness))
    with pytest.raises(ValueError, match="business evidence"):
        q._native_witnesses(root, manifest)
    evidence.write_bytes(original_evidence)
    witness = json.loads(original_evidence)
    witness["independent_work_id"] = witness["trial_work_id"]
    evidence.write_text(json.dumps(witness))
    with pytest.raises(PermissionError):
        q.require_native_proof(manifest, proof)


def test_wait_uses_compiled_handoff_and_ignores_reply_to_a_different_question():
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace as S

    from fyralis.execution import WorkDecision
    from fyralis.execution.contracts import InvocationInputReference
    from fyralis.tools import ToolInvocation, ToolRef
    from tests.support.staff_teaching_journey import ReplyThenReadModel

    read = ToolRef(tool_id="staff.question.read", version=1)
    step = "arbitrary-confirmation-step"
    decision = WorkDecision(
        kind="invoke",
        step_key=step,
        invocation=ToolInvocation(
            command_id="read-2", tool=read, arguments_json='{"recipient":"staff"}'
        ),
        input_references=(
            InvocationInputReference(
                target_pointer="/question_id",
                source_command_id="send-2",
                output_pointer="/native_id",
            ),
        ),
    )
    results = [
        S(
            command_id="send-" + str(i),
            tool=ToolRef(tool_id="staff.question.send", version=1),
            status="completed",
            data_json='{"native_id":"q' + str(i) + '"}',
        )
        for i in (1, 2)
    ]
    frame = S(
        request=S(
            deadline=datetime.now(UTC) + timedelta(days=1),
            step_bindings=[S(key=step, local_step_key="not-reply")],
        ),
        results=results,
        invalidated_commands=(),
        inputs=[S(key="staff-reply:1", content_json='{"question_id":"q1"}')],
    )
    model = ReplyThenReadModel()
    model.base = S(next=lambda ctx: decision)
    waiting = model.next(S(frame=frame))
    assert (
        waiting.kind == "wait"
        and waiting.step_key == step
        and waiting.wait.originating_action_id == "send-2"
    )
    frame.inputs.append(S(key="staff-reply:2", content_json='{"question_id":"q2"}'))
    assert model.next(S(frame=frame)) == decision


def test_new_staff_inputs_follow_declared_arguments_across_renamed_slots():
    from fyralis.tools import ArtifactRef
    from tests.support.staff_workflow_qualification_journey import alternate

    def ref(name, version):
        return ArtifactRef(
            resource_id="source",
            artifact_id=name,
            logical_revision=version,
            media_type="text/csv",
            byte_count=12,
            sha256="a" * 64,
        )

    def arg(step, tool, pointer, slot):
        return {
            "target_step": step,
            "target_tool": {"tool_id": tool, "version": 1},
            "argument_pointer": pointer,
            "source": {"kind": "slot", "slot": slot},
        }

    a, b = ref("first-input", 1), ref("renamed-input", 4)
    values = {
        "sheet_name": "first-input",
        "pin": 1,
        "file_out": "audit.csv",
        "reference": "subject-a",
        "note": "first-input",
    }
    args = [
        arg("original", "artifact.head", "/artifact_id", "sheet_name"),
        arg("original", "artifact.head", "/revision", "pin"),
        arg("save", "records.report", "/output_id", "file_out"),
        arg("ask", "staff.question.send", "/case_id", "reference"),
        arg("ask", "staff.question.send", "/question", "note"),
    ]
    frame = {"values": values, "draft": {"preparation": {"slot_arguments": args}}}
    updated, report = alternate(frame, {"file": a}, {"file": b}, "third", ref("audit.csv", 1))
    assert updated == {
        "sheet_name": "renamed-input",
        "pin": 4,
        "file_out": "third-audit.csv",
        "reference": "third",
        "note": "first-input",
    }
    assert report == "third-audit.csv"
