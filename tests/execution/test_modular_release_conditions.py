"""Neutral release readiness repairs current native sources under one finite mandate."""

import hashlib
import json
import subprocess
from datetime import timedelta

from fyralis.app import ConditionProbe, ConditionReading, ConditionSource
from fyralis.connectors import RepositoryState, retire_repository_checkout
from fyralis.execution import MaintainedCondition
from fyralis.tools import ArtifactRef, ToolInvocation, ToolRef, canonical_json
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.modular_company_workflows import default_seed_abilities


def install_release_condition(host, p, work_id):
    source = host.artifact_source("company-files")
    checker = ToolRef(tool_id="fixture.release.verify", version=1)

    def physical_current(principal, evidence):
        if evidence.candidate.source_instance_id != source:
            return host._source_current(principal, evidence)
        try:
            ref = ArtifactRef.model_validate(json.loads(evidence.candidate.content)["artifact"])
            host.artifacts.read(principal, ref)
            head = host.artifacts.head(principal, ref.resource_id, ref.artifact_id)
            if head is None or (head.logical_revision, head.sha256) != (
                ref.logical_revision,
                ref.sha256,
            ):
                return False
            manifest = host.artifacts.manifest(principal, ref)
            if manifest.imported_path:
                raw = host.artifacts.location(
                    principal, ref.resource_id, manifest.imported_path
                ).read_bytes()
                return hashlib.sha256(raw).hexdigest() == ref.sha256
            return True
        except (PermissionError, KeyError, ValueError, OSError):
            return False

    def evaluate(items):
        refs = [
            ArtifactRef.model_validate(json.loads(item.candidate.content)["artifact"]).model_copy(
                update={
                    "evidence_id": str(item.evidence_id),
                    "payload_digest": item.stable_payload_digest,
                }
            )
            for item in items
        ]
        args = {
            "work_id": work_id,
            "finding": refs[0].model_dump(mode="json"),
            "tests": refs[1].model_dump(mode="json"),
            "packet": refs[2].model_dump(mode="json"),
        }
        result = host.dispatcher.invoke(
            p,
            ToolInvocation(
                command_id="release-condition:"
                + hashlib.sha256(canonical_json(args).encode()).hexdigest(),
                tool=checker,
                arguments_json=canonical_json(args),
            ),
        )
        if result.status != "completed":
            return ConditionReading("unknown", "release_check_unavailable", False)
        review = json.loads(result.data_json)
        return ConditionReading(
            "satisfied" if review["ready"] else "unsatisfied",
            "independent_release_verified" if review["ready"] else "release_requires_refresh",
        )

    probe = ConditionProbe(
        subject_id="company-files",
        check_key="release_ready",
        checker=checker,
        sources=tuple(
            ConditionSource(source, name)
            for name in ("F-77-finding.json", "F-77-tests.json", work_id + ":release-packet")
        ),
        evaluate=evaluate,
    )
    # All current upstream files are independently inspected by the installed verifier.
    # Old packet lineage is known unmet readiness, not missing physical source custody.
    host.probes = (probe,)
    host.observer.probes = {host.observer._probe_key(probe): probe}
    host.observer.source_current = physical_current


def reach(host, worker, p, work_id, predicate):
    for tick in range(42):
        worker.run_once(limit=1)
        frame = host.work.read(p, work_id)
        print(
            json.dumps(
                {
                    "tick": tick,
                    "status": frame.status,
                    "condition": frame.outcome.condition if frame.outcome else None,
                    "model_calls": frame.model_calls,
                    "tool_calls": frame.tool_calls,
                    "repairs": frame.repairs,
                    "plans": len(frame.plan_history),
                }
            ),
            flush=True,
        )
        assert frame.status not in {"needs_attention", "cancelled", "failed"}, (
            frame.model_dump_json()
        )
        if predicate(frame):
            return frame
    raise AssertionError("The native release mandate did not reach its bounded checkpoint")


def test_native_neutral_release_r3_r4_same_mandate(connection_factory, tmp_path, tenant, instant):
    ability = default_seed_abilities()[2]
    _, host, p, model, _, upload = installed_company(
        connection_factory, tmp_path, tenant, instant, abilities=(ability,)
    )
    work_id = "maintained-release"
    install_release_condition(host, p, work_id)
    admitted = host.work.prepare_intent(
        p,
        work_id,
        ability.definition.name,
        ability.definition.outcome,
        "maintain_outcome",
        values={"ends_at": (instant + timedelta(hours=2)).isoformat()},
    )
    assert isinstance(admitted.request.maintenance, MaintainedCondition)
    worker = host.worker(
        principal=lambda t, a: p if (t, a) == (p.tenant_id, p.principal_id) else None
    )
    waiting = reach(
        host,
        worker,
        p,
        work_id,
        lambda f: f.status == "waiting" and f.wait.reason == "human_decision",
    )
    assert "current fix revision" in waiting.wait.question
    upload(
        "F-77-tests.json",
        b'{"finding_id":"F-77","fix_revision":"R3","passed":true}',
        "application/json",
        revision=1,
    )
    host.work.control(
        p,
        work_id,
        command_id="explicit-reviewer-r3",
        expected_version=waiting.version,
        kind="reply",
        message="Reviewer: Preparer. I supplied the passing R3 report.",
        wait_key=waiting.wait.key,
    )

    def is_ready(frame):
        return frame.status == "waiting" and frame.outcome.condition == "ready"

    first = reach(host, worker, p, work_id, is_ready)
    first_packet = host.artifacts.head(p, "company-files", work_id + ":release-packet")
    review = next(
        r
        for r in reversed(first.results)
        if r.tool.tool_id == "fixture.release.verify"
        and r.status == "completed"
        and r.command_id not in first.invalidated_commands
    )
    assert json.loads(review.data_json)["current_revision"] == "R3"
    assert json.loads(review.data_json)["reviewer"] == "Preparer"
    version, calls = first.version, len(model.calls)
    worker.run_once(limit=1)
    stable = host.work.read(p, work_id)
    assert stable.version == version and len(model.calls) == calls
    repo = tmp_path / "repository"
    (repo / "bridge.py").write_text("def current_fix():\n    return 'R4'\n")
    for args in (
        ("add", "bridge.py"),
        (
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@invalid",
            "commit",
            "-m",
            "Actual local R4 source",
        ),
    ):
        subprocess.run(["/usr/bin/git", "-C", str(repo), *args], check=True, capture_output=True)
    upload(
        "F-77-finding.json",
        b'{"finding_id":"F-77","fix_revision":"R4"}',
        "application/json",
        revision=1,
    )
    upload(
        "F-77-tests.json",
        b'{"finding_id":"F-77","fix_revision":"R4","passed":true}',
        "application/json",
        revision=2,
    )
    changed = host.observe(p, work_id)
    assert changed.outcome.condition == "needs_work"
    assert review.command_id in changed.invalidated_commands and changed.plan_needs_revision
    assert changed.request == admitted.request
    second = reach(host, worker, p, work_id, is_ready)
    second_packet = host.artifacts.head(p, "company-files", work_id + ":release-packet")
    final_review = next(
        r
        for r in reversed(second.results)
        if r.tool.tool_id == "fixture.release.verify"
        and r.status == "completed"
        and r.command_id not in second.invalidated_commands
    )
    assert json.loads(final_review.data_json)["ready"] is True
    assert json.loads(final_review.data_json)["current_revision"] == "R4"
    assert json.loads(final_review.data_json)["reviewer"] == "Preparer"
    packet = json.loads(host.artifacts.read(p, second_packet))
    assert packet["checks"]["syntax_valid"] and packet["checks"]["diff_valid"]
    assert (
        packet["state"]["source_commit"]
        != json.loads(host.artifacts.read(p, first_packet))["state"]["source_commit"]
    )
    assert second_packet.logical_revision > first_packet.logical_revision
    assert second.request == admitted.request
    assert second.model_calls < 50 and second.tool_calls < 32
    assert second.repairs <= admitted.request.maintenance.max_repairs
    assert second.plan_history[-1].version > first.plan_history[-1].version
    stopped = host.work.control(
        p,
        work_id,
        command_id="finish-supplemental-proof",
        expected_version=second.version,
        kind="cancel",
        message="Proof ended",
    )
    assert stopped.status == "cancelled"
    retired = []
    for checkout in (tmp_path / "checkouts").iterdir():
        result = host.dispatcher.invoke(
            p,
            ToolInvocation(
                command_id="cleanup:" + checkout.name,
                tool=ToolRef(tool_id="repository.status", version=1),
                arguments_json=canonical_json(
                    {"resource_id": "company-files", "checkout_id": checkout.name}
                ),
            ),
        )
        assert result.status == "completed"
        retire_repository_checkout(
            tmp_path / "checkouts", RepositoryState.model_validate_json(result.data_json), p
        )
        assert not checkout.exists()
        retired.append(checkout.name)
    assert retired and not tuple((tmp_path / "checkouts").iterdir())
