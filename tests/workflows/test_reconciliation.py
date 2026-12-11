from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from psycopg import Connection

from fyralis.evidence import (
    AppendResult,
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SemanticRoute,
    SourceDescriptor,
)
from fyralis.evidence.payload import route_event_id
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import (
    MemoryEditBatch,
    MemoryLedger,
    MemoryRunContext,
    Remember,
    Replace,
    Support,
)
from fyralis.objects import (
    BindEvidenceRequest,
    ContextualBindEvidenceRequest,
    Mention,
    MergeObjectsRequest,
    Object,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    AbstainCall,
    NoChangeCall,
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.workflows import (
    PostgresAssimilationJobs,
    PostgresReconciliationStore,
    ReconciliationImpactSelector,
    ReconciliationScopeConflict,
    ReconciliationStatus,
    ReconciliationTargetStatus,
    ReconciliationWorker,
)


class RetractionProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        assert len(request.context.directly_affected_propositions) == 1
        target = request.context.directly_affected_propositions[0].handle
        evidence = request.context.trigger.evidence_handle
        assert evidence is not None
        return _finalize(
            RetireCall(
                target=target,
                reason=f"The prior Atlas approval was retracted. ⟦{evidence.token}⟧",
            )
        )


class CorrectPremiseProvider:
    def __init__(self, replacement: str, supporting_content: str | None = None) -> None:
        self._replacement = replacement
        self._supporting_content = supporting_content
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        target = request.context.directly_affected_propositions[0].handle
        current = request.context.trigger.evidence_handle
        if current is None:
            current = next(
                item.handle
                for item in request.context.visible_evidence
                if "approved" in item.content.casefold()
            )
        citations = [current]
        if self._supporting_content is not None:
            citations.append(
                next(
                    item.handle
                    for item in request.context.visible_evidence
                    if self._supporting_content in item.content
                )
            )
        suffix = " ".join(f"⟦{handle.token}⟧" for handle in citations)
        return _finalize(
            ReplaceCall(
                target=target,
                statement=f"{self._replacement} {suffix}",
            )
        )


class NeverRunner:
    def __init__(self) -> None:
        self.requests: list[Any] = []

    def run(self, request: Any) -> Any:
        self.requests.append(request)
        raise AssertionError("zero-impact reconciliation must not invoke Semantic")


class FailOnceProvider:
    def __init__(self) -> None:
        self.calls = 0

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("injected provider failure")
        return _no_change("retry reviewed the target")


class RetireThenRememberProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        evidence = request.context.trigger.evidence_handle
        assert evidence is not None
        if (
            "again"
            in next(
                item.content for item in request.context.visible_evidence if item.handle == evidence
            ).casefold()
        ):
            assert len(request.context.directly_affected_propositions) == 1
            assert not request.context.directly_affected_propositions[0].is_current
            return _finalize(RememberCall(statement=f"Atlas is approved again. ⟦{evidence.token}⟧"))
        target = request.context.directly_affected_propositions[0].handle
        return _finalize(
            RetireCall(
                target=target,
                reason=f"The Atlas approval was retracted. ⟦{evidence.token}⟧",
            )
        )


class MultiTargetRevisionProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        by_meaning = {
            item.meaning: item.handle for item in request.context.directly_affected_propositions
        }
        trigger = request.context.trigger.evidence_handle
        assert trigger is not None
        return _finalize(
            SameAsCall(target=by_meaning["Atlas has Legal approval."]),
            ReplaceCall(
                target=by_meaning["Atlas has a launch budget."],
                statement=f"Atlas has an increased launch budget. ⟦{trigger.token}⟧",
            ),
        )


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(*actions,))


def _no_change(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(NoChangeCall(reason=reason),))


def _abstain(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(calls=(AbstainCall(reason=reason),))


class InjectedReconciliationCrash(RuntimeError):
    pass


class OneShotFault:
    def __init__(self, point: str) -> None:
        self._point = point
        self._raised = False

    def hit(self, point: str) -> None:
        if point == self._point and not self._raised:
            self._raised = True
            raise InjectedReconciliationCrash(point)


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reconciliation-worker"),
        policy_version=1,
    )


def _source(
    ledger: EvidenceLedger,
    tenant: TenantId,
    name: str,
) -> SourceInstanceId:
    source_id = SourceInstanceId(name)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="authoritative company status",
            authority_notes="authoritative for this synthetic item",
            freshness_notes="frozen Phase 7 fixture",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    return source_id


def _register_object(
    registry: ObjectRegistry,
    tenant: TenantId,
    name: str,
    command: str,
) -> Object:
    return registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name=name,
        ),
        command,
    ).object


def _append_revision(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    source: SourceInstanceId,
    principal: PrincipalContext,
    *,
    item: str,
    revision: str,
    order: int,
    content: str,
    mention: str | None = "Atlas",
) -> AppendResult:
    result = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key=item,
            revision_key=revision,
            revision_order=order,
            kind=EvidenceKind.TICKET,
            content=content,
            source_locator=f"synthetic://{source}/{item}/{revision}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"append-{source}-{item}-{revision}",
    )
    if mention is not None:
        start = content.index(mention)
        registry.bind(
            BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=result.evidence.evidence_id,
                mention=Mention(text=mention, start=start, end=start + len(mention)),
                resolver_version="exact-v1",
                principal=principal,
            ),
            f"bind-{source}-{item}-{revision}",
        )
    return result


def _remember(
    ledger: EvidenceLedger,
    memory: MemoryLedger,
    registry: ObjectRegistry,
    principal: PrincipalContext,
    object_: Object,
    evidence: tuple[Evidence, ...],
    meaning: str,
    run_id: str,
    *,
    settle_assimilation: bool = True,
):  # type: ignore[no-untyped-def]
    result = memory.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning=meaning,
                    object_ids=(object_.object_id,),
                    basis_evidence_ids=tuple(item.evidence_id for item in evidence),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=principal.tenant_id,
            semantic_run_id=RunId(run_id),
            principal=principal,
            expected_object_registry_version=registry.object_registry_version(principal.tenant_id),
        ),
    )
    if settle_assimilation:
        worker_id = f"manual-assimilation-{run_id}"
        for item in evidence:
            event_id = route_event_id(
                str(principal.tenant_id),
                str(item.evidence_id),
                SemanticRoute.ASSIMILATE.value,
            )
            claimed = ledger.claim_outbox_events(
                principal.tenant_id,
                (event_id,),
                worker_id,
                item.recorded_at + timedelta(minutes=1),
            )
            if claimed:
                ledger.acknowledge_outbox(principal.tenant_id, event_id, worker_id)
    return result


def _support(
    ledger: EvidenceLedger,
    memory: MemoryLedger,
    registry: ObjectRegistry,
    principal: PrincipalContext,
    proposition_id: Any,
    expected_version: int,
    evidence: Evidence,
) -> None:
    memory.apply(
        MemoryEditBatch(
            edits=(
                Support(
                    target=proposition_id,
                    expected_target_version=expected_version,
                    corroborating_evidence_ids=(evidence.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=principal.tenant_id,
            semantic_run_id=RunId(f"support-{evidence.evidence_id}"),
            principal=principal,
            expected_object_registry_version=registry.object_registry_version(principal.tenant_id),
        ),
    )
    worker_id = f"manual-assimilation-support-{evidence.evidence_id}"
    event_id = route_event_id(
        str(principal.tenant_id),
        str(evidence.evidence_id),
        SemanticRoute.ASSIMILATE.value,
    )
    claimed = ledger.claim_outbox_events(
        principal.tenant_id,
        (event_id,),
        worker_id,
        evidence.recorded_at + timedelta(minutes=1),
    )
    if claimed:
        ledger.acknowledge_outbox(principal.tenant_id, event_id, worker_id)


def _replace(
    memory: MemoryLedger,
    registry: ObjectRegistry,
    principal: PrincipalContext,
    object_: Object,
    target: Any,
    evidence: Evidence,
    ordinal: int,
) -> Any:
    return memory.apply(
        MemoryEditBatch(
            edits=(
                Replace(
                    target=target,
                    expected_target_version=1,
                    meaning=f"Atlas status revision {ordinal}.",
                    object_ids=(object_.object_id,),
                    basis_evidence_ids=(evidence.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=principal.tenant_id,
            semantic_run_id=RunId(f"replace-long-history-{ordinal}"),
            principal=principal,
            expected_object_registry_version=registry.object_registry_version(principal.tenant_id),
        ),
    )


def _semantic_loop(
    provider: Any,
    retrieval: PostgresRetrieval,
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    memory: MemoryLedger,
    journal: PostgresRunJournal,
) -> SemanticLoop:
    return SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(ledger, registry),
        memory,
        journal,
    )


def _worker(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    retrieval: PostgresRetrieval,
    runner: Any,
    memory: MemoryLedger,
    store: PostgresReconciliationStore,
    instant: datetime,
    *,
    fault: OneShotFault | None = None,
    config: SemanticExecutionConfig | None = None,
    max_attempts: int = 2,
) -> ReconciliationWorker:
    return ReconciliationWorker(
        ledger,
        registry,
        ledger,
        registry,
        ReconciliationImpactSelector(memory),
        retrieval,
        runner,
        store,
        config=config,
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
        max_attempts=max_attempts,
        fault_injector=fault,
    )


@pytest.mark.postgres
def test_retraction_is_pending_then_retires_without_inventing_an_opposite(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    source = _source(ledger, tenant, "legal-status")
    atlas = _register_object(registry, tenant, "Atlas", "register-retract-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="launch-approval",
        revision="r1",
        order=1,
        content="Atlas launch is approved by Legal.",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas launch is approved by Legal.",
        "seed-retraction",
    )
    revision = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="launch-approval",
        revision="r2",
        order=2,
        content=(
            "The prior Atlas launch approval is retracted; no replacement status is asserted."
        ),
    )
    assert revision.old_head_evidence_id == initial.evidence.evidence_id

    provider = RetractionProvider()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-retraction")
    assert scope is not None
    assert scope.status == ReconciliationStatus.PENDING
    assert len(scope.targets) == 1
    assert scope.targets[0].proposition_id == commit.created_proposition_ids[0]

    pending = store.coverage_for_scope(tenant, scope.scope_id, principal)
    answer_context = retrieval.bootstrap(
        tenant,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("pending-answer-snapshot"),
            question="What is the Atlas launch approval status?",
            reconciliation_coverage=pending,
        ),
    )
    assert not answer_context.unsettled_reconciliation_coverage.complete
    assert len(answer_context.unsettled_reconciliation_coverage.pending_target_handles) == 1

    results = worker.work_once(tenant, principal, "reconcile-retraction")
    assert len(results) == 1
    assert results[0].scope.status == ReconciliationStatus.COMPLETE
    assert results[0].target is None
    assert results[0].scope.targets[0].status == ReconciliationTargetStatus.SETTLED
    history = memory.history(tenant, commit.created_proposition_ids[0], principal)
    assert len(history.propositions) == 1
    assert not history.propositions[0].is_current
    assert all("not approved" not in item.meaning.casefold() for item in history.propositions)
    settled = store.coverage_for_scope(tenant, scope.scope_id, principal)
    assert settled.complete
    assert settled.pending_target_ids == ()


@pytest.mark.postgres
def test_source_revision_waits_for_old_head_assimilation_then_reselects_impacts(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    source = _source(ledger, tenant, "late-assimilation")
    atlas = _register_object(registry, tenant, "Atlas", "late-assimilation-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas launch is approved by Legal.",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="The prior Atlas launch approval is retracted.",
    )
    provider = RetractionProvider()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )

    scope = worker.route_evidence_once(tenant, principal, "route-before-r1-assimilation")
    assert scope is not None and scope.targets == ()
    assert worker.work_once(tenant, principal, "blocked-before-r1-assimilation") == ()
    assert provider.requests == []

    assimilation_events = ledger.claim_outbox(
        tenant,
        "late-r1-assimilation",
        10,
        instant + timedelta(minutes=1),
        semantic_route=SemanticRoute.ASSIMILATE,
    )
    assert len(assimilation_events) == 1
    assert assimilation_events[0].evidence_id == initial.evidence.evidence_id
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas launch is approved by Legal.",
        "late-r1-memory",
    )
    ledger.acknowledge_outbox(
        tenant,
        assimilation_events[0].event_id,
        "late-r1-assimilation",
    )

    results = worker.work_once(tenant, principal, "reconcile-after-r1-assimilation")
    assert len(results) == 1
    settled = results[0].scope
    assert settled.status == ReconciliationStatus.COMPLETE
    assert len(settled.targets) == 1
    assert settled.targets[0].proposition_id == commit.created_proposition_ids[0]
    assert settled.targets[0].status == ReconciliationTargetStatus.SETTLED
    assert memory.current(tenant, principal) == ()


@pytest.mark.postgres
def test_source_revision_waits_for_complete_old_head_impact_set(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    source = _source(ledger, tenant, "partial-old-head")
    atlas = _register_object(registry, tenant, "Atlas", "partial-old-head-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="launch-record",
        revision="r1",
        order=1,
        content="Atlas has Legal approval and a launch budget.",
    )
    first = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas has Legal approval.",
        "partial-old-head-legal",
        settle_assimilation=False,
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="launch-record",
        revision="r2",
        order=2,
        content="Atlas Legal approval remains and the Atlas launch budget increased.",
    )
    provider = MultiTargetRevisionProvider()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-partial-old-head")
    assert scope is not None
    assert tuple(target.proposition_id for target in scope.targets) == (
        first.created_proposition_ids[0],
    )
    assert worker.work_once(tenant, principal, "blocked-partial-old-head") == ()
    assert provider.requests == []

    second = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas has a launch budget.",
        "partial-old-head-budget",
    )
    results = worker.work_once(tenant, principal, "work-complete-old-head")
    assert len(results) == 1
    assert results[0].scope.status == ReconciliationStatus.COMPLETE
    assert {target.proposition_id for target in results[0].scope.targets} == {
        first.created_proposition_ids[0],
        second.created_proposition_ids[0],
    }
    assert len(provider.requests) == 1
    assert len(provider.requests[0].context.directly_affected_propositions) == 2
    assert {item.meaning for item in memory.current(tenant, principal)} == {
        "Atlas has Legal approval.",
        "Atlas has an increased launch budget.",
    }


@pytest.mark.postgres
def test_terminal_old_head_assimilation_failure_does_not_strand_source_admission(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    source = _source(ledger, tenant, "failed-old-head")
    _register_object(registry, tenant, "Atlas", "failed-old-head-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas launch approval could not be semantically processed.",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="Atlas launch approval remains unknown.",
    )
    provider = ScriptedProvider((_no_change("no old-head Memory exists to reconcile"),))
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(
            provider,
            retrieval,
            ledger,
            registry,
            memory,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        ),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-failed-old-head")
    assert scope is not None and scope.targets == ()
    assimilation_event = ledger.claim_outbox(
        tenant,
        "fail-old-head-assimilation",
        1,
        instant + timedelta(minutes=1),
        semantic_route=SemanticRoute.ASSIMILATE,
    )[0]
    assert assimilation_event.evidence_id == initial.evidence.evidence_id
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    job = jobs.begin_or_load(
        assimilation_event,
        principal,
        SemanticExecutionConfig(),
        1,
    )
    jobs.record_exhausted(
        tenant,
        job.event_id,
        job.current_attempt.semantic_run_id,
        "provider_unavailable_retry_limit_exhausted",
    )
    ledger.acknowledge_outbox(
        tenant,
        assimilation_event.event_id,
        "fail-old-head-assimilation",
    )

    result = worker.work_once(tenant, principal, "work-failed-old-head")
    assert len(result) == 1 and result[0].scope.status == ReconciliationStatus.COMPLETE
    coverage = store.coverage(tenant, principal)
    assert any(item.scope_id.startswith("assimilation-coverage-") for item in coverage)
    assert any("semantic processing" in item.note for item in coverage if not item.complete)


@pytest.mark.postgres
def test_later_revision_can_form_new_memory_after_the_prior_lineage_was_retired(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    source = _source(ledger, tenant, "approval-returned")
    atlas = _register_object(registry, tenant, "Atlas", "register-returned-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas is approved.",
    )
    original = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas is approved.",
        "seed-returned-approval",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="The Atlas approval is retracted.",
    )
    provider = RetireThenRememberProvider()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    first = worker.route_evidence_once(tenant, principal, "route-returned-r2")
    assert first is not None
    assert worker.work_once(tenant, principal, "work-returned-r2")[0].scope.status == (
        ReconciliationStatus.COMPLETE
    )
    assert memory.current(tenant, principal) == ()

    latest = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r3",
        order=3,
        content="Atlas is approved again.",
    )
    second = worker.route_evidence_once(tenant, principal, "route-returned-r3")
    assert second is not None
    assert second.generation == 2
    assert second.status == ReconciliationStatus.PENDING
    assert [item.impact_root_id for item in second.targets] == [original.created_proposition_ids[0]]
    result = worker.work_once(tenant, principal, "work-returned-r3")
    assert len(result) == 1
    assert result[0].scope.status == ReconciliationStatus.COMPLETE
    current = memory.current(tenant, principal)
    assert len(current) == 1
    assert current[0].meaning == "Atlas is approved again."
    assert current[0].basis_evidence_ids == frozenset({latest.evidence.evidence_id})


@pytest.mark.postgres
def test_corroboration_revision_runs_one_new_head_admission_without_mutating_memory(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    atlas = _register_object(registry, tenant, "Atlas", "register-corroboration-atlas")
    basis_source = _source(ledger, tenant, "official-legal")
    basis = _append_revision(
        ledger,
        registry,
        tenant,
        basis_source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas launch is approved in the official Legal record.",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (basis.evidence,),
        "Atlas launch is approved in the official Legal record.",
        "seed-corroboration",
    )
    report_source = _source(ledger, tenant, "executive-report")
    report = _append_revision(
        ledger,
        registry,
        tenant,
        report_source,
        principal,
        item="approval-report",
        revision="r1",
        order=1,
        content="Atlas approval was also reported by Maya.",
    )
    _support(
        ledger,
        memory,
        registry,
        principal,
        commit.created_proposition_ids[0],
        1,
        report.evidence,
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        report_source,
        principal,
        item="approval-report",
        revision="r2",
        order=2,
        content="Maya retracts her prior Atlas approval report.",
    )
    provider = ScriptedProvider((_no_change("no basis claim depends on the report"),))
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-corroboration")
    assert scope is not None
    assert scope.status == ReconciliationStatus.PENDING
    assert scope.targets == ()
    pending = store.coverage_for_scope(tenant, scope.scope_id, principal)
    assert not pending.complete
    assert "source-admission" in pending.note
    results = worker.work_once(tenant, principal, "work-corroboration")
    assert len(results) == 1
    assert results[0].target is None
    assert results[0].scope.status == ReconciliationStatus.COMPLETE
    assert len(provider.requests) == 1

    from scripts.compact_database_history import compact_history

    with connection_factory() as connection:
        connection.execute(
            "UPDATE workflow_reconciliation.admissions a SET last_outcome=r.outcome "
            "FROM workflow_reconciliation.admission_attempts r WHERE a.tenant_id=r.tenant_id "
            "AND a.scope_id=r.scope_id AND a.generation=r.generation "
            "AND a.current_attempt=r.attempt_number AND a.scope_id=%s",
            (scope.scope_id,),
        )
        assert compact_history(connection, str(tenant), limit=1)["reconciliation_admissions"] == 1
        assert compact_history(connection, str(tenant), limit=1)["reconciliation_admissions"] == 0
    cold = PostgresReconciliationStore(connection_factory, ledger, memory, registry)
    assert cold.get_scope(tenant, scope.scope_id, principal) == results[0].scope
    current = memory.get(tenant, commit.created_proposition_ids[0], principal)
    assert current is not None and current.is_current
    assert report.evidence.evidence_id in current.corroborating_evidence_ids


@pytest.mark.postgres
def test_newer_revision_coalesces_and_corrects_one_premise_without_touching_independent_memory(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    atlas = _register_object(registry, tenant, "Atlas", "register-coalesce-atlas")
    legal_source = _source(ledger, tenant, "coalesced-legal")
    legal_r1 = _append_revision(
        ledger,
        registry,
        tenant,
        legal_source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas Legal approval is provisional.",
    )
    security_source = _source(ledger, tenant, "security")
    security = _append_revision(
        ledger,
        registry,
        tenant,
        security_source,
        principal,
        item="clearance",
        revision="r1",
        order=1,
        content="Atlas Security clearance remains recorded.",
    )
    synthesis = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (legal_r1.evidence, security.evidence),
        "Atlas can launch because provisional Legal approval and Security clearance are recorded.",
        "seed-coalesced-synthesis",
    )
    independent = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (security.evidence,),
        "Atlas Security clearance remains recorded.",
        "seed-independent-security",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        legal_source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="Atlas Legal approval is under renewed review.",
    )
    provider = CorrectPremiseProvider(
        "Atlas can launch because final Legal approval and Security clearance are recorded.",
        supporting_content="Security clearance remains recorded",
    )
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    first = worker.route_evidence_once(tenant, principal, "route-coalesced-r2")
    assert first is not None and first.generation == 1
    legal_r3 = _append_revision(
        ledger,
        registry,
        tenant,
        legal_source,
        principal,
        item="approval",
        revision="r3",
        order=3,
        content="Atlas has final Legal approval.",
    )
    second = worker.route_evidence_once(tenant, principal, "route-coalesced-r3")
    assert second is not None
    assert second.scope_id == first.scope_id
    assert second.generation == 2
    assert second.new_head_evidence_id == legal_r3.evidence.evidence_id
    assert len(second.targets) == 1

    results = worker.work_once(tenant, principal, "work-coalesced")
    assert len(results) == 1
    assert results[0].scope.status == ReconciliationStatus.COMPLETE
    synthesis_history = memory.history(
        tenant, synthesis.created_proposition_ids[0], principal
    ).propositions
    assert len(synthesis_history) == 2
    successor = synthesis_history[-1]
    assert successor.is_current
    assert "final Legal approval" in successor.meaning
    assert successor.basis_evidence_ids == frozenset(
        {legal_r3.evidence.evidence_id, security.evidence.evidence_id}
    )
    unchanged = memory.get(tenant, independent.created_proposition_ids[0], principal)
    assert unchanged is not None and unchanged.is_current
    assert unchanged.proposition_version == 1
    assert len(provider.requests) == 1


@pytest.mark.postgres
def test_later_revision_repends_a_previously_no_change_target_for_the_same_subject(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    atlas = _register_object(registry, tenant, "Atlas", "register-repeat-atlas")
    source = _source(ledger, tenant, "repeated-revision")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas Legal approval is active.",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas Legal approval is active.",
        "seed-repeated-revision",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="Atlas Legal approval remains active.",
    )
    provider = ScriptedProvider((_no_change("approval remains active"),))
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    first = worker.route_evidence_once(tenant, principal, "route-repeat-r2")
    assert first is not None
    assert worker.work_once(tenant, principal, "work-repeat-r2")[0].scope.status == (
        ReconciliationStatus.COMPLETE
    )
    unchanged = memory.get(tenant, commit.created_proposition_ids[0], principal)
    assert unchanged is not None
    assert unchanged.basis_evidence_ids == frozenset({initial.evidence.evidence_id})

    latest = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r3",
        order=3,
        content="Atlas Legal approval is now suspended.",
    )
    second = worker.route_evidence_once(tenant, principal, "route-repeat-r3")
    assert second is not None
    assert second.scope_id == first.scope_id
    assert second.generation == 2
    assert second.new_head_evidence_id == latest.evidence.evidence_id
    assert second.status == ReconciliationStatus.PENDING
    assert [target.proposition_id for target in second.targets] == [
        commit.created_proposition_ids[0]
    ]


@pytest.mark.postgres
def test_oversized_mandatory_lineage_fails_closed_and_never_settles_the_scope(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    source = _source(ledger, tenant, "oversized-history")
    atlas = _register_object(registry, tenant, "Atlas", "register-oversized-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="status",
        revision="r1",
        order=1,
        content="Atlas status revision 0.",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas status revision 0.",
        "seed-oversized-history",
    )
    current_id = commit.created_proposition_ids[0]
    for ordinal in range(1, 21):
        current_id = _replace(
            memory,
            registry,
            principal,
            atlas,
            current_id,
            initial.evidence,
            ordinal,
        ).created_proposition_ids[0]
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="status",
        revision="r2",
        order=2,
        content="Atlas status now requires review.",
    )
    runner = NeverRunner()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        runner,
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-oversized-history")
    assert scope is not None and len(scope.targets) == 1
    first = worker.work_once(tenant, principal, "work-oversized-history", limit=1)
    assert len(first) == 1
    assert first[0].scope.status == ReconciliationStatus.PENDING
    assert first[0].target is None
    assert first[0].scope.targets[0].status == ReconciliationTargetStatus.PENDING
    second = worker.work_once(tenant, principal, "work-oversized-history", limit=1)
    assert len(second) == 1
    assert second[0].scope.status == ReconciliationStatus.FAILED
    assert second[0].target is None
    assert second[0].scope.targets[0].last_error_code == "mandatory_target_set_too_large"
    assert runner.requests == []
    assert not store.coverage_for_scope(tenant, scope.scope_id, principal).complete


@pytest.mark.postgres
def test_binding_correction_reconciles_grounding_and_preserves_decision_history(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("crm"),
        namespace="project-id",
        value="LEGACY-ATLAS",
    )
    legacy = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Legacy Atlas Record",
            source_reference=reference,
        ),
        "register-binding-legacy",
    ).object
    atlas = _register_object(registry, tenant, "Atlas", "register-binding-atlas")
    source = _source(ledger, tenant, "binding-evidence")
    evidence = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas is approved by Legal.",
        mention=None,
    ).evidence
    initial = registry.bind(
        ContextualBindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="context-v1",
            principal=principal,
            expected_registry_version=registry.object_registry_version(tenant),
            selected_object_ids=(legacy.object_id,),
            support_evidence_ids=(evidence.evidence_id,),
        ),
        "bind-wrong-atlas",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        legacy,
        (evidence,),
        "Legacy Atlas Record is approved by Legal.",
        "seed-binding-correction",
    )
    corrected = registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(text="Atlas", start=0, end=5),
            resolver_version="exact-v2",
            principal=principal,
            expected_current_binding_id=initial.binding.binding_id,
        ),
        "correct-atlas-binding",
    )
    assert corrected.binding.object_ids == (atlas.object_id,)
    provider = CorrectPremiseProvider("Atlas is approved by Legal.")
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_object_once(tenant, principal, "route-binding-correction")
    assert scope is not None and scope.status == ReconciliationStatus.PENDING
    assert worker.work_once(tenant, principal, "work-binding-correction")[0].scope.status == (
        ReconciliationStatus.COMPLETE
    )

    prior = registry.get_binding(tenant, initial.binding.binding_id, principal)
    current = registry.get_binding(tenant, corrected.binding.binding_id, principal)
    assert prior is not None and prior.superseded_by_binding_id == corrected.binding.binding_id
    assert current is not None and current.supersedes_binding_id == initial.binding.binding_id
    history = memory.history(tenant, commit.created_proposition_ids[0], principal).propositions
    assert len(history) == 2
    assert history[0].object_ids == frozenset({legacy.object_id})
    assert history[1].object_ids == frozenset({atlas.object_id})
    assert history[1].is_current


@pytest.mark.postgres
def test_merge_chain_reconciles_memory_without_rewriting_identity_or_semantic_history(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    legacy = _register_object(registry, tenant, "Atlas Legacy", "register-merge-legacy")
    atlas = _register_object(registry, tenant, "Atlas", "register-merge-atlas")
    northstar = _register_object(registry, tenant, "Northstar", "register-merge-northstar")
    source = _source(ledger, tenant, "merge-evidence")
    evidence = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas Legacy is approved by Legal.",
        mention="Atlas Legacy",
    ).evidence
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        legacy,
        (evidence,),
        "Atlas Legacy is approved by Legal.",
        "seed-merge-chain",
    )
    first_merge = registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=legacy.object_id,
            target_object_id=atlas.object_id,
            expected_object_registry_version=3,
        ),
        "merge-legacy-atlas",
    )
    first_provider = CorrectPremiseProvider("Atlas is approved by Legal.")
    first_worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(first_provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    first_scope = first_worker.route_object_once(tenant, principal, "route-first-merge")
    assert first_scope is not None
    assert first_worker.work_once(tenant, principal, "work-first-merge")[0].scope.status == (
        ReconciliationStatus.COMPLETE
    )

    second_merge = registry.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=atlas.object_id,
            target_object_id=northstar.object_id,
            expected_object_registry_version=4,
        ),
        "merge-atlas-northstar",
    )
    second_provider = CorrectPremiseProvider("Northstar is approved by Legal.")
    second_worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(second_provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    second_scope = second_worker.route_object_once(tenant, principal, "route-second-merge")
    assert second_scope is not None
    assert second_worker.work_once(tenant, principal, "work-second-merge")[0].scope.status == (
        ReconciliationStatus.COMPLETE
    )

    representative = registry.representative(tenant, legacy.object_id, principal)
    assert representative is not None and representative.object_id == northstar.object_id
    assert registry.get_merge(tenant, first_merge.merge.merge_id, principal) is not None
    assert registry.get_merge(tenant, second_merge.merge.merge_id, principal) is not None
    history = memory.history(tenant, commit.created_proposition_ids[0], principal).propositions
    assert [item.object_ids for item in history] == [
        frozenset({legacy.object_id}),
        frozenset({atlas.object_id}),
        frozenset({northstar.object_id}),
    ]
    assert history[-1].is_current


@pytest.mark.postgres
def test_crash_after_semantic_commit_replays_exact_attempt_without_duplicate_effect(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    source = _source(ledger, tenant, "crash-revision")
    atlas = _register_object(registry, tenant, "Atlas", "register-crash-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas is approved by Legal.",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas is approved by Legal.",
        "seed-crash-reconciliation",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="The prior Atlas approval is retracted with no replacement assertion.",
    )
    provider = RetractionProvider()
    crashing = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
        fault=OneShotFault("after_semantic_outcome"),
    )
    scope = crashing.route_evidence_once(tenant, principal, "route-crash")
    assert scope is not None
    with pytest.raises(InjectedReconciliationCrash, match="after_semantic_outcome"):
        crashing.work_once(tenant, principal, "crashing-target-worker")
    crashed_history = memory.history(
        tenant, commit.created_proposition_ids[0], principal
    ).propositions
    assert len(crashed_history) == 1
    assert len(provider.requests) == 1

    later = instant + timedelta(minutes=2)
    recovered_store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(later))
    exhausted_provider = ScriptedProvider(())
    recovered = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(
            exhausted_provider,
            retrieval,
            ledger,
            registry,
            memory,
            journal,
        ),
        memory,
        recovered_store,
        later,
    )
    result = recovered.work_once(tenant, principal, "recovered-target-worker")
    assert len(result) == 1
    assert result[0].replayed
    assert result[0].scope.status == ReconciliationStatus.COMPLETE
    assert exhausted_provider.requests == []

    from psycopg.types.json import Jsonb

    from scripts.compact_database_history import compact_history

    outcome = result[0].scope.targets[0].last_outcome
    assert outcome is not None
    cold = PostgresReconciliationStore(connection_factory, ledger, memory, registry)
    assert cold.get_scope(tenant, scope.scope_id, principal).targets[0].last_outcome == outcome
    with connection_factory() as connection:
        (reference,) = connection.execute(
            "SELECT last_outcome FROM workflow_reconciliation.targets WHERE scope_id=%s",
            (scope.scope_id,),
        ).fetchone()
        assert set(reference) in ({"target_attempt"}, {"admission_attempt", "generation"})
        connection.execute(
            "UPDATE workflow_reconciliation.targets SET last_outcome=%s WHERE scope_id=%s",
            (Jsonb(outcome.model_dump(mode="json")), scope.scope_id),
        )
        assert compact_history(connection, str(tenant), limit=1)["reconciliation_targets"] == 1
        assert compact_history(connection, str(tenant), limit=1)["reconciliation_targets"] == 0
    assert cold.get_scope(tenant, scope.scope_id, principal).targets[0].last_outcome == outcome
    history = memory.history(tenant, commit.created_proposition_ids[0], principal).propositions
    assert len(history) == 1
    assert not history[0].is_current


@pytest.mark.postgres
def test_crash_after_scope_persistence_redelivers_same_trigger_without_new_generation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    source = _source(ledger, tenant, "scope-crash-revision")
    atlas = _register_object(registry, tenant, "Atlas", "register-scope-crash-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas is approved by Legal.",
    )
    _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas is approved by Legal.",
        "seed-scope-crash",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="Atlas approval moved to a later date.",
    )
    crashing = _worker(
        ledger,
        registry,
        retrieval,
        NeverRunner(),
        memory,
        store,
        instant,
        fault=OneShotFault("after_scope_persist"),
    )
    with pytest.raises(InjectedReconciliationCrash, match="after_scope_persist"):
        crashing.route_evidence_once(tenant, principal, "crashing-scope-router")

    later = instant + timedelta(minutes=2)
    recovered_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovered_store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(later))
    recovered = _worker(
        recovered_ledger,
        registry,
        retrieval,
        NeverRunner(),
        memory,
        recovered_store,
        later,
    )
    scope = recovered.route_evidence_once(tenant, principal, "recovered-scope-router")
    assert scope is not None
    assert scope.generation == 1
    assert len(scope.targets) == 1
    assert scope.status == ReconciliationStatus.PENDING
    assert recovered.route_evidence_once(tenant, principal, "empty-after-ack-router") is None


@pytest.mark.postgres
def test_claim_rejects_principal_or_configuration_drift_before_creating_an_attempt(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    source = _source(ledger, tenant, "execution-identity")
    atlas = _register_object(registry, tenant, "Atlas", "register-execution-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas approval is active.",
    )
    _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas approval is active.",
        "seed-execution-identity",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="Atlas approval remains active.",
    )
    provider = ScriptedProvider((_no_change("approval remains active"),))
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-execution-identity")
    assert scope is not None

    drifted_principal = principal.model_copy(update={"compartments": frozenset({"legal"})})
    with pytest.raises(ReconciliationScopeConflict, match="Principal or execution"):
        worker.work_once(tenant, drifted_principal, "work-drifted-principal", limit=1)

    drifted_worker = _worker(
        ledger,
        registry,
        retrieval,
        NeverRunner(),
        memory,
        store,
        instant,
        config=SemanticExecutionConfig(prompt_version="semantic-normal-form-v2"),
    )
    with pytest.raises(ReconciliationScopeConflict, match="Principal or execution"):
        drifted_worker.work_once(tenant, principal, "work-drifted-config", limit=1)

    with connection_factory() as connection:
        attempt_count = connection.execute(
            "SELECT count(*) FROM workflow_reconciliation.attempts "
            "WHERE tenant_id = %s AND scope_id = %s",
            (str(tenant), scope.scope_id),
        ).fetchone()
    assert attempt_count is not None and attempt_count[0] == 0
    settled = worker.work_once(tenant, principal, "work-original-execution", limit=1)
    assert settled[0].scope.status == ReconciliationStatus.COMPLETE


@pytest.mark.postgres
def test_retryable_semantic_outcome_advances_from_attempt_one_to_attempt_two(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    source = _source(ledger, tenant, "retryable-reconciliation")
    atlas = _register_object(registry, tenant, "Atlas", "register-retry-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas approval is recorded.",
    )
    _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas approval is recorded.",
        "seed-retryable-reconciliation",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="Atlas approval remains recorded.",
    )
    provider = FailOnceProvider()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-retryable")
    assert scope is not None
    first = worker.work_once(tenant, principal, "work-retryable", limit=1)
    assert len(first) == 1
    assert first[0].scope.status == ReconciliationStatus.PENDING
    assert first[0].target is None
    assert first[0].scope.targets[0].status == ReconciliationTargetStatus.PENDING
    assert first[0].scope.targets[0].last_outcome is None

    second = worker.work_once(tenant, principal, "work-retryable", limit=1)
    assert len(second) == 1
    assert second[0].scope.status == ReconciliationStatus.COMPLETE
    assert second[0].target is None
    assert second[0].scope.targets[0].status == ReconciliationTargetStatus.SETTLED
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT attempt_number, status, outcome IS NOT NULL AS has_outcome "
            "FROM workflow_reconciliation.admission_attempts "
            "WHERE tenant_id = %s AND scope_id = %s ORDER BY attempt_number",
            (str(tenant), scope.scope_id),
        ).fetchall()
    assert rows == [(1, "retryable", True), (2, "settled", True)]


@pytest.mark.postgres
def test_abstained_repair_stays_failed_and_visible_as_unsettled_coverage(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(
        connection_factory,
        ledger,
        memory,
        registry,
        clock=FrozenClock(instant),
    )
    source = _source(ledger, tenant, "abstain-revision")
    atlas = _register_object(registry, tenant, "Atlas", "register-abstain-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r1",
        order=1,
        content="Atlas approval is conditionally recorded.",
    )
    commit = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas approval is conditionally recorded.",
        "seed-abstained-repair",
    )
    _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="approval",
        revision="r2",
        order=2,
        content="The Atlas approval update is internally contradictory.",
    )
    provider = ScriptedProvider((_abstain("the correction cannot be resolved safely"),))
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-abstained")
    assert scope is not None
    result = worker.work_once(tenant, principal, "work-abstained")
    assert len(result) == 1
    assert result[0].scope.status == ReconciliationStatus.FAILED
    assert result[0].target is None
    assert result[0].scope.targets[0].status == ReconciliationTargetStatus.FAILED
    coverage = store.coverage_for_scope(tenant, scope.scope_id, principal)
    assert not coverage.complete
    assert coverage.pending_target_ids == (commit.created_proposition_ids[0],)
    current = memory.get(tenant, commit.created_proposition_ids[0], principal)
    assert current is not None and current.is_current
    assert worker.work_once(tenant, principal, "work-abstained-again") == ()


@pytest.mark.postgres
def test_source_revision_reconciles_all_mandatory_targets_in_one_semantic_transaction(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresReconciliationStore(connection_factory, clock=FrozenClock(instant))
    source = _source(ledger, tenant, "multi-target-revision")
    atlas = _register_object(registry, tenant, "Atlas", "register-multi-target-atlas")
    initial = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="launch-record",
        revision="r1",
        order=1,
        content="Atlas has Legal approval and a launch budget.",
    )
    first = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas has Legal approval.",
        "seed-multi-target-legal",
    )
    second = _remember(
        ledger,
        memory,
        registry,
        principal,
        atlas,
        (initial.evidence,),
        "Atlas has a launch budget.",
        "seed-multi-target-budget",
    )
    revised = _append_revision(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="launch-record",
        revision="r2",
        order=2,
        content="Atlas Legal approval remains and the Atlas launch budget increased.",
    )
    provider = MultiTargetRevisionProvider()
    worker = _worker(
        ledger,
        registry,
        retrieval,
        _semantic_loop(provider, retrieval, ledger, registry, memory, journal),
        memory,
        store,
        instant,
    )
    scope = worker.route_evidence_once(tenant, principal, "route-multi-target")
    assert scope is not None
    assert {target.proposition_id for target in scope.targets} == {
        first.created_proposition_ids[0],
        second.created_proposition_ids[0],
    }
    results = worker.work_once(tenant, principal, "work-multi-target", limit=10)
    assert len(results) == 1
    assert results[0].scope.status == ReconciliationStatus.COMPLETE
    assert results[0].target is None
    assert len(provider.requests) == 1
    assert len(provider.requests[0].context.directly_affected_propositions) == 2
    assert len(provider.requests[0].mutable_proposition_handles) == 2
    assert all(
        target.status == ReconciliationTargetStatus.SETTLED for target in results[0].scope.targets
    )
    current = memory.current(tenant, principal)
    assert {item.meaning for item in current} == {
        "Atlas has Legal approval.",
        "Atlas has an increased launch budget.",
    }
    assert all(
        item.basis_evidence_ids == frozenset({revised.evidence.evidence_id}) for item in current
    )
    assert (
        len(memory.history(tenant, first.created_proposition_ids[0], principal).propositions) == 2
    )
    assert (
        len(memory.history(tenant, second.created_proposition_ids[0], principal).propositions) == 2
    )
