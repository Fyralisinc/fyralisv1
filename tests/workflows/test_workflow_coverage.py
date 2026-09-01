import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger, RevisionCapability, SemanticRoute
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.workflows import (
    PostgresAssimilationBatches,
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationImpactSelector,
    ReconciliationScope,
    ReconciliationScopeConflict,
    ReconciliationWorker,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    register_object,
    remember,
)


class NeverRunner:
    def run(self, request: Any) -> Any:
        raise AssertionError("routing coverage fixtures must not run Semantic")


def _principal(tenant: TenantId, *compartments: str) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId(f"coverage-{'-'.join(compartments) or 'public'}"),
        compartments=frozenset(compartments),
        policy_version=1,
    )


def _store(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    ledger: EvidenceLedger,
    memory: MemoryLedger,
    registry: ObjectRegistry,
    instant: datetime,
) -> PostgresReconciliationStore:
    return PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )


@pytest.mark.postgres
def test_reconciliation_scope_filters_private_targets_from_same_tenant_viewers(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    store = _store(connection_factory, ledger, memory, registry, instant)
    worker_principal = _principal(tenant, "legal")
    public_principal = _principal(tenant)
    atlas = register_object(registry, tenant, "Atlas", "coverage-register-atlas")
    old = commit_evidence(
        ledger,
        tenant,
        source="coverage-public-revision",
        item="atlas-status",
        revision="r1",
        order=1,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas status is under review.",
    )
    private_basis = commit_evidence(
        ledger,
        tenant,
        source="coverage-private-basis",
        item="atlas-legal-detail",
        content="Atlas has a private Legal concern.",
        compartments=frozenset({"legal"}),
    )
    bind_objects(registry, old, (atlas,), worker_principal)
    bind_objects(registry, private_basis, (atlas,), worker_principal)
    public_commit = remember(
        memory,
        registry,
        tenant,
        worker_principal,
        meaning="Atlas status is under review.",
        objects=(atlas,),
        evidence=(old,),
        run="coverage-public-memory",
    )
    private_commit = remember(
        memory,
        registry,
        tenant,
        worker_principal,
        meaning="Atlas has a private Legal concern affecting review.",
        objects=(atlas,),
        evidence=(old, private_basis),
        run="coverage-private-memory",
    )
    commit_evidence(
        ledger,
        tenant,
        source="coverage-public-revision",
        item="atlas-status",
        revision="r2",
        predecessor="r1",
        order=2,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas status review has changed.",
    )
    worker = ReconciliationWorker(
        ledger,
        registry,
        ledger,
        registry,
        ReconciliationImpactSelector(memory),
        retrieval,
        NeverRunner(),
        store,
        clock=FrozenClock(instant),
    )
    scope = worker.route_evidence_once(tenant, worker_principal, "coverage-route-public")
    assert scope is not None and len(scope.targets) == 2

    visible = store.get_scope(tenant, scope.scope_id, public_principal)
    assert visible is not None
    ReconciliationScope.model_validate(visible.model_dump())
    assert tuple(target.proposition_id for target in visible.targets) == (
        public_commit.created_proposition_ids[0],
    )
    coverage = store.coverage_for_scope(tenant, scope.scope_id, public_principal)
    assert coverage.pending_target_ids == (public_commit.created_proposition_ids[0],)
    rendered = json.dumps(coverage.model_dump(mode="json"), sort_keys=True)
    assert str(private_commit.created_proposition_ids[0]) not in rendered
    assert "private Legal concern" not in rendered
    aggregate = next(
        item
        for item in store.coverage(tenant, public_principal)
        if item.scope_id.startswith("reconciliation-coverage-")
    )
    assert aggregate.pending_target_ids == (public_commit.created_proposition_ids[0],)
    assert "1 unsettled target(s)" in aggregate.note
    assert str(private_commit.created_proposition_ids[0]) not in json.dumps(
        aggregate.model_dump(mode="json"), sort_keys=True
    )
    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE workflow_reconciliation.targets
            SET updated_at = updated_at + interval '1 second'
            WHERE tenant_id = %s AND scope_id = %s AND proposition_id = %s
            """,
            (
                str(tenant),
                scope.scope_id,
                str(private_commit.created_proposition_ids[0]),
            ),
        )
        connection.execute(
            """
            UPDATE workflow_reconciliation.scopes
            SET updated_at = updated_at + interval '1 second'
            WHERE tenant_id = %s AND scope_id = %s
            """,
            (str(tenant), scope.scope_id),
        )
    assert (
        next(
            item
            for item in store.coverage(tenant, public_principal)
            if item.scope_id.startswith("reconciliation-coverage-")
        )
        == aggregate
    )


@pytest.mark.postgres
def test_reconciliation_scope_hides_private_trigger_and_instruction_entirely(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    store = _store(connection_factory, ledger, memory, registry, instant)
    worker_principal = _principal(tenant, "legal")
    public_principal = _principal(tenant)
    atlas = register_object(registry, tenant, "Atlas", "coverage-private-register-atlas")
    old = commit_evidence(
        ledger,
        tenant,
        source="coverage-private-revision",
        item="atlas-secret-status",
        revision="r1",
        order=1,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas has a private Legal status.",
        compartments=frozenset({"legal"}),
    )
    bind_objects(registry, old, (atlas,), worker_principal)
    remember(
        memory,
        registry,
        tenant,
        worker_principal,
        meaning="Atlas has a private Legal status.",
        objects=(atlas,),
        evidence=(old,),
        run="coverage-private-trigger-memory",
    )
    commit_evidence(
        ledger,
        tenant,
        source="coverage-private-revision",
        item="atlas-secret-status",
        revision="r2",
        predecessor="r1",
        order=2,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas private Legal status changed.",
        compartments=frozenset({"legal"}),
    )
    worker = ReconciliationWorker(
        ledger,
        registry,
        ledger,
        registry,
        ReconciliationImpactSelector(memory),
        retrieval,
        NeverRunner(),
        store,
        clock=FrozenClock(instant),
    )
    scope = worker.route_evidence_once(tenant, worker_principal, "coverage-route-private")
    assert scope is not None

    assert store.get_scope(tenant, scope.scope_id, public_principal) is None
    with pytest.raises(ReconciliationScopeConflict, match="inaccessible"):
        store.coverage_for_scope(tenant, scope.scope_id, public_principal)
    assert scope.scope_id not in {
        item.scope_id for item in store.coverage(tenant, public_principal)
    }


@pytest.mark.postgres
def test_assimilation_coverage_keeps_acknowledged_failure_and_retryable_batch_visible(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    store = _store(connection_factory, ledger, memory, registry, instant)
    worker_principal = _principal(tenant, "legal")
    public_principal = _principal(tenant)
    public_job = commit_evidence(
        ledger,
        tenant,
        source="coverage-job-source",
        item="public-failed-job",
        content="A public assimilation item failed.",
    )
    public_batch = commit_evidence(
        ledger,
        tenant,
        source="coverage-batch-source",
        item="public-retryable-batch",
        content="A public batch member is pending.",
    )
    private_batch = commit_evidence(
        ledger,
        tenant,
        source="coverage-private-batch-source",
        item="private-retryable-batch",
        content="A private Legal batch member is pending.",
        compartments=frozenset({"legal"}),
    )
    events = ledger.claim_outbox(
        tenant,
        "coverage-assimilation-claim",
        3,
        instant + timedelta(minutes=1),
        semantic_route=SemanticRoute.ASSIMILATE,
    )
    by_evidence = {event.evidence_id: event for event in events}
    config = SemanticExecutionConfig()
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    job = jobs.begin_or_load(by_evidence[public_job.evidence_id], worker_principal, config, 2)
    jobs.record_exhausted(
        tenant,
        job.event_id,
        job.current_attempt.semantic_run_id,
        "provider_unavailable_retry_limit_exhausted",
    )
    ledger.acknowledge_outbox(
        tenant,
        job.event_id,
        "coverage-assimilation-claim",
    )
    batch_events = (
        by_evidence[public_batch.evidence_id],
        by_evidence[private_batch.evidence_id],
    )
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    batch = batches.begin_or_load(
        batch_events,
        worker_principal,
        config,
        2,
        policy_id="fixed-count-v1:n=2",
        target_size=2,
    )
    batches.record_retryable_error(
        tenant,
        batch.batch_id,
        batch.current_attempt.semantic_run_id,
        "bootstrap_unavailable",
    )

    public_coverage = tuple(
        item
        for item in store.coverage(tenant, public_principal)
        if item.scope_id.startswith("assimilation-coverage-")
    )
    assert len(public_coverage) == 1
    item = public_coverage[0]
    assert not item.complete and item.pending_target_ids == ()
    assert item.note == (
        "Visible Evidence has unsettled or failed semantic processing; "
        "canonical Memory derived from it may be incomplete."
    )
    rendered = json.dumps(item.model_dump(mode="json"), sort_keys=True)
    for secret in (
        job.event_id,
        str(job.evidence_id),
        batch.batch_id,
        by_evidence[private_batch.evidence_id].event_id,
        str(private_batch.evidence_id),
        "provider_unavailable_retry_limit_exhausted",
        "bootstrap_unavailable",
    ):
        assert secret not in rendered

    legal_item = next(
        item
        for item in store.coverage(tenant, worker_principal)
        if item.scope_id.startswith("assimilation-coverage-")
    )
    assert legal_item.scope_id != item.scope_id

    resumed = batches.begin_or_load(
        batch_events,
        worker_principal,
        config,
        2,
        policy_id="fixed-count-v1:n=2",
        target_size=2,
    )
    assert resumed.current_attempt.attempt_number == 2
    changed = next(
        candidate
        for candidate in store.coverage(tenant, public_principal)
        if candidate.scope_id.startswith("assimilation-coverage-")
    )
    assert changed.scope_id != item.scope_id


@pytest.mark.postgres
def test_reconciliation_coverage_fails_closed_without_partial_target_enumeration(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    store = _store(connection_factory, ledger, memory, registry, instant)
    principal = _principal(tenant)
    atlas = register_object(registry, tenant, "Atlas", "coverage-bound-atlas")
    old = commit_evidence(
        ledger,
        tenant,
        source="coverage-bound-revision",
        item="atlas-status",
        revision="r1",
        order=1,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas has many independently formed status details.",
    )
    bind_objects(registry, old, (atlas,), principal)
    for index in range(11):
        remember(
            memory,
            registry,
            tenant,
            principal,
            meaning=f"Atlas status detail {index} depends on the old revision.",
            objects=(atlas,),
            evidence=(old,),
            run=f"coverage-bound-memory-{index}",
        )
    commit_evidence(
        ledger,
        tenant,
        source="coverage-bound-revision",
        item="atlas-status",
        revision="r2",
        predecessor="r1",
        order=2,
        capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        content="Atlas status details changed.",
    )
    worker = ReconciliationWorker(
        ledger,
        registry,
        ledger,
        registry,
        ReconciliationImpactSelector(memory),
        retrieval,
        NeverRunner(),
        store,
        clock=FrozenClock(instant),
    )
    scope = worker.route_evidence_once(tenant, principal, "coverage-bound-route")
    assert scope is not None and len(scope.targets) == 11

    aggregate = next(
        item
        for item in store.coverage(tenant, principal)
        if item.scope_id.startswith("reconciliation-coverage-")
    )
    assert not aggregate.complete
    assert aggregate.pending_target_ids == ()
    assert "11 unsettled target(s)" in aggregate.note
    assert "not enumerated" in aggregate.note
    assert "safe release bound of 10" in aggregate.note
