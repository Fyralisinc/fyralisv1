"""Controlled metric originals cross actual native work identity and Evidence read boundaries."""

from datetime import timedelta

import pytest

from fyralis.app.condition_observer import ConditionSource
from fyralis.app.improvement import (
    AdoptionFact,
    EvaluationManifest,
    EvaluationSources,
    ImprovementService,
    NativeMeasurement,
    ProgramVersion,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.execution import WorkDecision, WorkRunner, WorkService
from fyralis.execution.store import PostgresWorkStore
from fyralis.foundation import FrozenClock, SourceInstanceId
from tests.execution.test_runner import frame
from tests.retrieval.conftest import commit_evidence
from tests.tools.test_dispatch import NOW, P, request, setup


def test_native_matched_later_cases_adoption_correction_regression_and_withdrawal(
    connection_factory,
):
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    baseline = ProgramVersion(
        capability_id="supplier-reconcile", capability_version=1, binding_version=1
    )
    candidate = baseline.model_copy(update={"capability_version": 2})
    manifest = EvaluationManifest(
        evaluation_id="supplier-later",
        proposal_reference="corrected-split-delivery",
        baseline=baseline,
        candidate=candidate,
        case_ids=("PO700", "PO800"),
        excluded_case_ids=("PO100", "PO500", "PO600"),
        primary_metric="manual_actions",
        frozen_at=NOW - timedelta(hours=3),
        window_start=NOW - timedelta(hours=2),
        window_end=NOW + timedelta(hours=1),
        max_elapsed_seconds_increase=0.0,
    )

    class Model:
        def next(self, context):
            if not context.frame.results:
                return WorkDecision(
                    kind="invoke",
                    invocation=request(raw='{"resource_id":"F-1","count":2}', command="read"),
                )
            return WorkDecision(kind="complete", evidence_commands=("read",))

    dispatcher, _, _ = setup()
    work = WorkService(
        PostgresWorkStore(connection_factory),
        WorkRunner(dispatcher, Model(), clock=FrozenClock(NOW)),
        authorize=lambda p, r: p == P,
    )
    metrics = {}
    for side, version in (("before", baseline), ("after", candidate)):
        for case in manifest.case_ids:
            identity = side + ":" + case
            req = frame(
                command_id=identity,
                capability_id=version.capability_id,
                capability_version=version.capability_version,
                execution_binding_version=version.binding_version,
            ).request
            work.submit(P, req)
            for _ in range(5):
                completed = work.tick(P, identity)
                if completed.status == "completed":
                    break
            assert completed.status == "completed"
            metrics[identity] = NativeMeasurement(
                work_id=identity,
                case_id=case,
                version=version,
                correct=True,
                manual_actions=4 if side == "before" else 1,
                elapsed_seconds=120.0 if side == "before" else 30.0,
                measured_at=NOW,
            )

    def publish(key, fact, rev="r1", order=1):
        return commit_evidence(
            evidence,
            P.tenant_id,
            source="native-evaluation",
            item=key,
            content=fact.model_dump_json(),
            revision=rev,
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            source_created_at=NOW,
        )

    adoption = AdoptionFact(version=baseline, adopted=True, adopted_at=NOW - timedelta(hours=1))
    publish("adoption", adoption)
    for identity, fact in metrics.items():
        publish(identity, fact)
    sources = EvaluationSources(
        adoption=ConditionSource(SourceInstanceId("native-evaluation"), "adoption"),
        before={
            c: ConditionSource(SourceInstanceId("native-evaluation"), "before:" + c)
            for c in manifest.case_ids
        },
        after={
            c: ConditionSource(SourceInstanceId("native-evaluation"), "after:" + c)
            for c in manifest.case_ids
        },
    )

    def read_native(p, identity):
        native = work.read(p, identity)
        fact = metrics[identity]
        assert native.status == "completed"
        assert native.request.capability_id == fact.version.capability_id
        assert native.request.capability_version == fact.version.capability_version
        assert native.request.execution_binding_version == fact.version.binding_version
        return fact

    active = [True]
    source_allowed = [True]
    service = ImprovementService(
        evidence,
        evaluations={manifest.evaluation_id: (manifest, sources)},
        read_adoption=lambda p, v: active[0] and p == P and v == candidate,
        read_measurement=read_native,
        source_current=lambda p, e: source_allowed[0],
        clock=FrozenClock(NOW),
    )
    assert service.read(P, manifest.evaluation_id).status == "unknown"
    publish("adoption", adoption.model_copy(update={"version": candidate}), "r2", 2)
    result = service.read(P, manifest.evaluation_id)
    assert result.status == "observed_on_cases" and len(result.sources) == 5
    source_allowed[0] = False
    assert service.read(P, manifest.evaluation_id).status == "unknown"
    source_allowed[0] = True
    assert service.read(P, manifest.evaluation_id).status == "observed_on_cases"
    active[0] = False
    assert service.read(P, manifest.evaluation_id).status == "proposal"
    active[0] = True
    bad = metrics["after:PO700"].model_copy(update={"correct": False})
    metrics["after:PO700"] = bad
    publish("after:PO700", bad, "r2", 2)
    assert service.read(P, manifest.evaluation_id).status == "no_observed_improvement"
    spoof = bad.model_copy(update={"version": baseline})
    publish("after:PO700", spoof, "r3", 3)
    assert service.read(P, manifest.evaluation_id).status == "unknown"
    with pytest.raises(ValueError, match="held-out"):
        EvaluationManifest.model_validate(
            {**manifest.model_dump(), "excluded_case_ids": ("PO700",)}
        )
