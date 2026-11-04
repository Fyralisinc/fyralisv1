import json
from datetime import timedelta

import pytest

from fyralis.app import ReviewEvidenceObserver, ReviewSource
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.execution import MaintainedOutcome, ReviewObservation, WorkDecision, WorkWorker
from fyralis.foundation import FrozenClock, SourceInstanceId
from fyralis.tools import ToolResource
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.retrieval.conftest import commit_evidence
from tests.tools.test_dispatch import NOW, P, request


def test_native_source_head_changed_revision_replay_private_flow_and_missing_data(
    connection_factory,
):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    svc, state, _ = service(
        connection_factory,
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="wide")
            ),
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="corrected"),
            ),
            WorkDecision(kind="complete", evidence_commands=("corrected",)),
        ],
        effect="write",
    )
    observer = ReviewEvidenceObserver(ledger, svc)
    svc.authorize_input = observer.authorize_input
    svc.input_is_current = observer.input_is_current
    mandate = MaintainedOutcome(
        release="audit",
        finding_ids=("F-1",),
        desired="review_ready",
        fresh_for_seconds=60,
        ends_at=NOW + timedelta(hours=1),
        max_repairs=4,
    )
    req = frame(command_id="source-watch").request
    req = req.model_copy(
        update={
            "maintenance": mandate,
            "checks": tuple(
                c.model_copy(update={"depends_on_resource_ids": frozenset({"F-1"})})
                for c in req.checks
            ),
        }
    )
    svc.submit(P, req)

    def publish(revision, order, **fields):
        data = {
            "finding_id": "F-1",
            "repository": "bridge",
            "fix_revision": revision,
            "executed_revision": revision,
            "test_artifact_id": "tests-" + revision,
            **fields,
        }
        return commit_evidence(
            ledger,
            P.tenant_id,
            source="review-source",
            item="F-1",
            content=json.dumps(data),
            revision=revision,
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            compartments=frozenset({"security"}),
        )

    def decode(ev):
        return ReviewObservation(
            cursor=1, observed_at=ev.recorded_at, complete=True, **json.loads(ev.candidate.content)
        )

    source = ReviewSource("F-1", SourceInstanceId("review-source"), "F-1", decode)
    first = publish("R2", 1)
    observed = observer.poll(P, req.command_id, (source,))
    assert (
        observed.outcome.condition == "ready"
        and observed.outcome.observations[0].fix_revision == "R2"
    )
    assert observed.labels[0].required_compartments == frozenset({"security"})
    assert observed.inputs[0].reference == first.evidence_id
    rejected = svc.tick(P, req.command_id)
    assert rejected.results[0].feedback.code == "destination_denied" and not state["calls"]
    state["resources"] = (
        ToolResource(
            connection_id="jira", resource_id="F-1", role="target", label=first.candidate.access
        ),
    )
    svc.tick(P, req.command_id)
    observed = svc.tick(P, req.command_id)
    assert observed.status == "waiting" and len(state["calls"]) == 1
    assert observer.poll(P, req.command_id, (source,)) == observed
    second = publish("R3", 2)
    with pytest.raises(PermissionError, match="Refresh current"):
        svc.tick(P, req.command_id)
    assert len(state["calls"]) == 1
    changed = observer.poll(P, req.command_id, (source,))
    assert changed.outcome.observations[0].cursor == 2
    assert changed.status == "queued" and changed.invalidated_commands
    assert changed.inputs[0].reference == second.evidence_id and len(changed.inputs) == 2
    assert changed.inputs[1].key.startswith("history:observation:")
    assert changed.inputs[1].reference == first.evidence_id
    missing = publish("R4", 3, executed_revision=None)
    unknown = observer.poll(P, req.command_id, (source,))
    assert unknown.outcome.condition == "unknown"
    assert unknown.inputs[0].reference == missing.evidence_id
    # A foreign finding in the installed source must not be relabelled into this case.
    publish("R5", 4, finding_id="other")
    mismatch = observer.poll(P, req.command_id, (source,))
    assert mismatch.outcome.condition == "unknown" and not mismatch.outcome.observations[0].complete
    stopped = svc.control(
        P, req.command_id, command_id="stop", expected_version=mismatch.version, kind="cancel"
    )
    publish("R6", 5)
    assert observer.poll(P, req.command_id, (source,)) == stopped
    native_get = ledger.get

    def withdrawn_source(tenant, evidence_id, principal):
        return (
            None if evidence_id == first.evidence_id else native_get(tenant, evidence_id, principal)
        )

    ledger.get = withdrawn_source
    with pytest.raises(PermissionError, match="no longer authorized"):
        svc.read(P, req.command_id)
    ledger.get = native_get
    assert svc.read(P, req.command_id) == stopped


def test_explicit_worker_poll_observes_current_head_before_native_repair(connection_factory):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    svc, state, model = service(
        connection_factory,
        [
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="first"),
            ),
            WorkDecision(kind="complete", evidence_commands=("first",)),
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="refreshed"),
            ),
            WorkDecision(kind="complete", evidence_commands=("refreshed",)),
        ],
    )
    observer = ReviewEvidenceObserver(ledger, svc)
    svc.authorize_input = observer.authorize_input
    svc.input_is_current = observer.input_is_current
    initial = frame(command_id="worker-source").request
    req = initial.model_copy(
        update={
            "checks": tuple(
                c.model_copy(update={"depends_on_resource_ids": frozenset({"F-1"})})
                for c in initial.checks
            ),
            "maintenance": MaintainedOutcome(
                release="worker-release",
                finding_ids=("F-1",),
                desired="review_ready",
                fresh_for_seconds=60,
                ends_at=initial.deadline,
                max_repairs=2,
            ),
        }
    )
    svc.submit(P, req)

    def publish(revision, order):
        return commit_evidence(
            ledger,
            P.tenant_id,
            source="worker-source",
            item="F-1",
            revision=revision,
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps(
                {
                    "finding_id": "F-1",
                    "repository": "bridge",
                    "fix_revision": revision,
                    "executed_revision": revision,
                    "test_artifact_id": "t:" + revision,
                }
            ),
        )

    source = ReviewSource(
        "F-1",
        SourceInstanceId("worker-source"),
        "F-1",
        lambda ev: ReviewObservation(
            cursor=1, observed_at=ev.recorded_at, complete=True, **json.loads(ev.candidate.content)
        ),
    )
    publish("R2", 1)
    observer.poll(P, req.command_id, (source,))
    svc.tick(P, req.command_id)
    assert svc.tick(P, req.command_id).status == "waiting"
    polls = []

    def observe(principal, work_id):
        polls.append(work_id)
        return observer.poll(principal, work_id, (source,))

    worker = WorkWorker(svc, principal=lambda t, a: P, observe=observe)
    assert worker.run_once() == () and not polls and len(model.contexts) == 2
    current = FrozenClock(NOW + timedelta(seconds=61))
    svc.runner.clock = current
    ledger._clock = current
    publish("R3", 2)
    updated = worker.run_once()[0]
    assert updated.repairs == 1 and updated.invalidated_commands
    assert updated.outcome.observations[0].fix_revision == "R3"
    assert len(state["calls"]) == 2 and len(model.contexts) == 3
    maintained = worker.run_once()[0]
    assert maintained.status == "waiting" and maintained.outcome.condition == "ready"
    svc.control(
        P,
        req.command_id,
        command_id="stop-worker",
        expected_version=maintained.version,
        kind="cancel",
    )
    assert worker.run_once() == () and len(model.contexts) == 4


def test_source_advances_during_model_step_then_explicit_correction_completes(connection_factory):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    svc, state, model = service(
        connection_factory,
        [
            WorkDecision(
                kind="invoke",
                invocation=request('{"resource_id":"F-1","count":2}', command="raced"),
            ),
            WorkDecision(
                kind="invoke",
                invocation=request(
                    '{"resource_id":"F-1","count":2}', command="corrected"
                ).model_copy(update={"corrects_command_id": "raced"}),
            ),
            WorkDecision(kind="complete", evidence_commands=("corrected",)),
        ],
        effect="write",
    )
    observer = ReviewEvidenceObserver(ledger, svc)
    svc.authorize_input, svc.input_is_current = (
        observer.authorize_input,
        observer.input_is_current,
    )
    initial = frame(command_id="source-race").request
    req = initial.model_copy(
        update={
            "checks": tuple(
                c.model_copy(update={"depends_on_resource_ids": frozenset({"F-1"})})
                for c in initial.checks
            ),
            "maintenance": MaintainedOutcome(
                release="race",
                finding_ids=("F-1",),
                desired="review_ready",
                fresh_for_seconds=60,
                ends_at=initial.deadline,
                max_repairs=2,
            ),
        }
    )
    svc.submit(P, req)

    def publish(revision, order):
        return commit_evidence(
            ledger,
            P.tenant_id,
            source="race-source",
            item="F-1",
            revision=revision,
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps(
                {
                    "finding_id": "F-1",
                    "repository": "bridge",
                    "fix_revision": revision,
                    "executed_revision": revision,
                    "test_artifact_id": "t:" + revision,
                }
            ),
        )

    source = ReviewSource(
        "F-1",
        SourceInstanceId("race-source"),
        "F-1",
        lambda ev: ReviewObservation(
            cursor=1, observed_at=ev.recorded_at, complete=True, **json.loads(ev.candidate.content)
        ),
    )
    publish("R2", 1)
    observer.poll(P, req.command_id, (source,))
    original = model.next

    def next_step(context):
        decision = original(context)
        if len(model.contexts) == 1:
            publish("R3", 2)
        return decision

    model.next = next_step
    raced = svc.tick(P, req.command_id)
    assert raced.results[0].feedback.code == "work_stopped" and not state["calls"]
    assert svc.read(P, req.command_id) == raced  # Historical source custody remains readable.
    observer.poll(P, req.command_id, (source,))
    corrected = svc.tick(P, req.command_id)
    assert corrected.results[-1].status == "completed" and len(state["calls"]) == 1
    assert svc.tick(P, req.command_id).status == "waiting"
