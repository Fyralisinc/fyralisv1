"""Fresh maintenance proof ends at its deadline, including around a model decision or restart."""

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.app import ReviewEvidenceObserver, ReviewSource
from fyralis.app.condition_observer import (
    ConditionEvidenceObserver,
    ConditionProbe,
    ConditionReading,
    ConditionSource,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.execution import (
    MaintainedCondition,
    MaintainedOutcome,
    ReviewObservation,
    WorkDecision,
)
from fyralis.foundation import FrozenClock, SourceInstanceId
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.retrieval.conftest import commit_evidence
from tests.tools.test_dispatch import NOW, REF, P, request

SOURCE = SourceInstanceId("maintenance-proof")


def _observe_revisions(ledger, work, work_id, kind):
    if kind == "condition":
        probe = ConditionProbe(
            "F-1",
            "finding",
            REF,
            (ConditionSource(SOURCE, "F-1"),),
            lambda items: ConditionReading(
                "satisfied"
                if json.loads(items[0].candidate.content)["test_artifact_id"]
                else "unknown",
                "native_test_record",
            ),
        )
        observer = ConditionEvidenceObserver(ledger, probes=(probe,))

        def poll(revision):
            saved = work.store.read(P, work_id)
            previous = saved.outcome.observations if saved.outcome else ()
            observed = observer.read(P, probe, previous[0] if previous else None)
            return work.observe(
                P,
                work_id,
                command_id=f"observe-{revision}",
                expected_version=saved.version,
                observations=(observed,),
                authorize_observation=observer.authorize_observation,
                inputs=(observer.work_input(observed),),
            )
    else:
        observer = ReviewEvidenceObserver(ledger, work)
        source = ReviewSource(
            "F-1",
            SOURCE,
            "F-1",
            lambda evidence: ReviewObservation(
                cursor=1,
                observed_at=evidence.recorded_at,
                complete=True,
                **json.loads(evidence.candidate.content),
            ),
        )

        def poll(revision):
            return observer.poll(P, work_id, (source,))

    work.authorize_input = observer.authorize_input
    work.input_is_current = observer.input_is_current
    return poll


@pytest.mark.parametrize("kind", ["condition", "review"])
@pytest.mark.parametrize("cut", ["cold-wait", "during-decision"])
def test_original_mandate_renews_only_from_fresh_proof(connection_factory, kind, cut):
    clock = FrozenClock(NOW)
    expiry = NOW + timedelta(minutes=1)
    work_id = f"maintenance-proof-{kind}-{cut}"
    original = frame(command_id=work_id).request
    terms = dict(fresh_for_seconds=60, ends_at=original.deadline, max_repairs=2)
    mandate = (
        MaintainedCondition(subject_ids=("F-1",), **terms)
        if kind == "condition"
        else MaintainedOutcome(
            release="bridge", finding_ids=("F-1",), desired="review_ready", **terms
        )
    )
    checks = tuple(
        check.model_copy(update={"depends_on_resource_ids": frozenset({"F-1"})})
        for check in original.checks
    )
    req = original.model_copy(update={"maintenance": mandate, "checks": checks})
    ledger = EvidenceLedger(connection_factory, clock=clock)

    def publish(revision):
        return commit_evidence(
            ledger,
            P.tenant_id,
            source=str(SOURCE),
            item="F-1",
            revision=f"R{revision}",
            order=revision,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps(
                {
                    "finding_id": "F-1",
                    "repository": "bridge",
                    "fix_revision": f"R{revision}",
                    "executed_revision": f"R{revision}",
                    "test_artifact_id": f"test:{revision}",
                }
            ),
        )

    def decisions(name):
        return [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command=name)
            ),
            WorkDecision(kind="complete", evidence_commands=(name,)),
        ]

    work, provider, script = service(connection_factory, decisions("first"), clock=clock)
    deliveries = [provider["calls"]]
    if cut == "during-decision":

        def next_decision(context):
            decision = script.next(context)
            if decision.kind == "complete":
                clock._instant = expiry
            return decision

        work.runner.model = SimpleNamespace(next=next_decision)
    poll = _observe_revisions(ledger, work, work_id, kind)
    work.submit(P, req)
    first = publish(1)
    assert poll(1).outcome.condition == "ready"
    checked = work.tick(P, work_id)
    finished = work.tick(P, work_id)
    assert checked.results[0].status == "completed"
    if cut == "cold-wait":
        assert finished.status == "waiting" and finished.wait.expires_at == expiry
        clock._instant = expiry - timedelta(microseconds=1)
        assert work.read(P, work_id) == finished
        clock._instant = expiry
    else:
        assert (finished.status, finished.outcome.condition) == ("needs_attention", "unknown")
        assert not finished.completion_commands and not finished.verified_checks

    work, fresh_provider, _ = service(connection_factory, decisions("second"), clock=clock)
    deliveries.append(fresh_provider["calls"])
    poll = _observe_revisions(ledger, work, work_id, kind)
    due = work.read(P, work_id)
    if cut == "cold-wait":
        assert (due.status, due.outcome.condition) == ("queued", "unknown")
    else:
        assert due == finished
        work.control(P, work_id, command_id="resume", expected_version=due.version, kind="resume")
    assert due.results == checked.results
    assert (due.model_calls, due.tool_calls) == (2, 1)
    second = publish(2)
    renewed = poll(2)
    assert renewed.outcome.condition == "ready"
    assert renewed.invalidated_commands == (checked.results[0].command_id,)

    work.tick(P, work_id)
    result = work.tick(P, work_id)
    assert result.request == req and result.status == "waiting"
    assert result.wait.expires_at == expiry + timedelta(minutes=1)
    assert result.completion_commands == (result.results[-1].command_id,)
    assert result.results[0] == checked.results[0]
    assert [command for account in deliveries for command in account] == [
        r.command_id for r in result.results
    ]
    assert {item.reference for item in result.inputs} == {
        str(first.evidence_id),
        str(second.evidence_id),
    }
