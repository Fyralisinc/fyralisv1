from collections.abc import Callable
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from psycopg import Connection

from fyralis.evidence import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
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
    MemoryTargetConflict,
    Remember,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    Object,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
)
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import PostgresRetrieval
from fyralis.semantic_loop import (
    Abstain,
    InvestigationEffectReceipt,
    NoChange,
    PostgresRunJournal,
    RememberCall,
    ReplaceCall,
    RetireCall,
    RunMode,
    SameAsCall,
    SearchCall,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticFinalization,
    SemanticLoop,
    SemanticPhase,
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TriggerAccounting,
    TriggerSemanticDisposition,
    TrustedAdmission,
)
from fyralis.workflows import (
    AssimilationBatchWorkResult,
    AssimilationStatus,
    AssimilationWorker,
    FixedCountBatchPolicy,
    PostgresAssimilationBatches,
    PostgresAssimilationJobs,
)
from fyralis.workflows.batch_store import _status_for_outcome as _batch_status_for_outcome
from fyralis.workflows.ingest import (
    _batch_accounting_complete,
)
from fyralis.workflows.ingest import (
    _status_for_outcome as _job_status_for_outcome,
)


class InjectedWorkflowCrash(RuntimeError):
    pass


def test_investigation_only_outcome_completes_assimilation_with_exact_accounting() -> None:
    tenant = TenantId("frontier-workflow-regression")
    first = EvidenceId("frontier-evidence-1")
    second = EvidenceId("frontier-evidence-2")
    outcome = SemanticRunOutcome(
        tenant_id=tenant,
        semantic_run_id=RunId("frontier-workflow-run"),
        mode=RunMode.ASSIMILATE,
        disposition=SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
        semantic_calls=1,
        searches=0,
        repairs=0,
        investigation_receipt=InvestigationEffectReceipt(
            kept_open_investigation_ids=("investigation-1",),
            open_investigation_backlog=1,
        ),
        trigger_accounting=(
            TriggerAccounting(
                evidence_id=first,
                disposition=TriggerSemanticDisposition.CONTRIBUTED_TO_INVESTIGATION,
            ),
            TriggerAccounting(
                evidence_id=second,
                disposition=TriggerSemanticDisposition.CONTRIBUTED_TO_INVESTIGATION,
            ),
        ),
    )
    complete_batch = SimpleNamespace(
        members=(SimpleNamespace(evidence_id=first), SimpleNamespace(evidence_id=second))
    )
    incomplete_batch = SimpleNamespace(members=(SimpleNamespace(evidence_id=first),))

    assert _job_status_for_outcome(outcome) == AssimilationStatus.COMPLETE
    assert _batch_status_for_outcome(outcome) == AssimilationStatus.COMPLETE
    assert _batch_accounting_complete(complete_batch, outcome)
    assert not _batch_accounting_complete(incomplete_batch, outcome)


class OneShotFault:
    def __init__(self, point: str) -> None:
        self._point = point
        self._raised = False

    def hit(self, point: str) -> None:
        if point == self._point and not self._raised:
            self._raised = True
            raise InjectedWorkflowCrash(point)


class LifecycleProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        trigger = request.context.trigger.evidence_handle
        assert trigger is not None
        trigger_content = next(
            item.content for item in request.context.visible_evidence if item.handle == trigger
        )
        if "Maya reports" in trigger_content:
            return _finalize(
                RememberCall(statement=f"Maya reports that Legal approved Atlas. ⟦{trigger.token}⟧")
            )
        target = request.context.current_propositions[0].handle
        if "official approval record" in trigger_content:
            return _finalize(SameAsCall(target=target))
        if "Security cleared" in trigger_content:
            if request.phase == SemanticPhase.SEMANTIC_REPAIR:
                return _finalize(
                    RememberCall(
                        statement=(
                            f"Atlas passed the launch-controls security review. ⟦{trigger.token}⟧"
                        )
                    )
                )
            legal_basis = next(
                item.handle
                for item in request.context.visible_evidence
                if "Maya reports" in item.content
            )
            return _finalize(
                ReplaceCall(
                    target=target,
                    statement=(
                        "Atlas can launch because Legal approval and security clearance are "
                        f"both recorded. ⟦{legal_basis.token}⟧ ⟦{trigger.token}⟧"
                    ),
                )
            )
        if "Launch cancelled" in trigger_content:
            if request.phase == SemanticPhase.SEMANTIC_REPAIR:
                return _finalize(
                    RememberCall(statement=f"Atlas launch is cancelled. ⟦{trigger.token}⟧")
                )
            return _finalize(
                RetireCall(
                    target=target,
                    reason=f"Atlas launch was cancelled. ⟦{trigger.token}⟧",
                )
            )
        raise AssertionError(f"unexpected lifecycle fixture: {trigger_content}")


class PluralTriggerProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        handles = request.context.trigger.evidence_handles
        assert len(handles) == 2
        return _finalize(
            RememberCall(statement=f"Atlas risk is elevated. ⟦{handles[0].token}⟧"),
            RememberCall(statement=f"Atlas staffing is approved. ⟦{handles[1].token}⟧"),
        )


class FixedSizeBatchProvider:
    def __init__(self, expected_size: int) -> None:
        self.expected_size = expected_size
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        handles = request.context.trigger.evidence_handles
        assert len(handles) == self.expected_size
        visible = {item.handle: item.content for item in request.context.visible_evidence}
        return _finalize(
            *(RememberCall(statement=f"{visible[handle]} ⟦{handle.token}⟧") for handle in handles)
        )


class TwoSearchFixedSizeBatchProvider(FixedSizeBatchProvider):
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if len(request.search_results) == 0:
            target = next(
                item.handle
                for item in request.context.current_propositions
                if "AlphaBeacon" in item.meaning
            )
            return SemanticTurnResponse(
                search=SearchCall(
                    questions=(f"What current Memory does issued {target} represent?",)
                )
            )
        if len(request.search_results) == 1:
            return SemanticTurnResponse(
                search=SearchCall(
                    questions=("What is Nebula BetaLantern's current deployment marker?",)
                )
            )
        handles = request.context.trigger.evidence_handles
        assert len(handles) == self.expected_size
        visible = {item.handle: item.content for item in request.context.visible_evidence}
        return _finalize(
            *(RememberCall(statement=f"{visible[handle]} ⟦{handle.token}⟧") for handle in handles)
        )


def _finalize(*actions: object) -> SemanticTurnResponse:
    return SemanticTurnResponse(
        finalization=SemanticFinalization.model_validate({"actions": actions})
    )


def _no_change(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(
        finalization=SemanticFinalization(no_change=NoChange(reason=reason))
    )


def _abstain(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(finalization=SemanticFinalization(abstain=Abstain(reason=reason)))


class ConflictThenNoChange:
    def __init__(
        self,
        memory: MemoryLedger,
        registry: ObjectRegistry,
        evidence: Evidence,
        atlas: Object,
        principal: PrincipalContext,
        trigger_batches: list[tuple[Evidence, ...]] | None = None,
    ) -> None:
        self._memory = memory
        self._registry = registry
        self._evidence = evidence
        self._atlas = atlas
        self._principal = principal
        self._trigger_batches = trigger_batches
        self.requests: list[SemanticRunRequest] = []

    def run(self, request: SemanticRunRequest) -> SemanticRunOutcome:
        self.requests.append(request)
        if len(self.requests) == 1:
            self._memory.apply(
                MemoryEditBatch(
                    edits=(
                        Remember(
                            meaning="A concurrent writer recorded an Atlas status.",
                            object_ids=(self._atlas.object_id,),
                            basis_evidence_ids=(self._evidence.evidence_id,),
                        ),
                    )
                ),
                MemoryRunContext(
                    tenant_id=request.tenant_id,
                    semantic_run_id=RunId("concurrent-memory-change"),
                    principal=self._principal,
                    expected_object_registry_version=self._registry.object_registry_version(
                        request.tenant_id
                    ),
                ),
            )
            raise MemoryTargetConflict("fixture simulates a stale target")
        trigger_accounting = ()
        if self._trigger_batches is not None:
            batch = self._trigger_batches[len(self.requests) - 2]
            trigger_accounting = tuple(
                TriggerAccounting(
                    evidence_id=item.evidence_id,
                    disposition=TriggerSemanticDisposition.NO_CHANGE,
                )
                for item in batch
            )
        return SemanticRunOutcome(
            tenant_id=request.tenant_id,
            semantic_run_id=request.semantic_run_id,
            mode=request.mode,
            disposition=SemanticDisposition.COMPLETED_NO_CHANGE,
            semantic_calls=1,
            searches=0,
            repairs=0,
            no_change=NoChange(reason="fresh context already contains the current status"),
            trigger_accounting=trigger_accounting,
        )


class AlwaysMemoryConflict:
    def __init__(self) -> None:
        self.requests: list[SemanticRunRequest] = []

    def run(self, request: SemanticRunRequest) -> SemanticRunOutcome:
        self.requests.append(request)
        raise MemoryTargetConflict("fixture remains stale after re-bootstrap")


def _principal(tenant: TenantId) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("assimilation-worker-principal"),
        policy_version=1,
    )


def _register_source(ledger: EvidenceLedger, tenant: TenantId) -> SourceInstanceId:
    source = SourceInstanceId("workflow-signals")
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source,
            descriptor_version=1,
            source_type="synthetic",
            semantic_role="company signal",
            authority_notes="authority is stated in each synthetic item",
            freshness_notes="frozen workflow fixture",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    return source


def _register_atlas(registry: ObjectRegistry, tenant: TenantId) -> Object:
    return registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas",
        ),
        "register-workflow-atlas",
    ).object


def _append_bound(
    ledger: EvidenceLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    source: SourceInstanceId,
    principal: PrincipalContext,
    *,
    item: str,
    content: str,
    object_name: str = "Atlas",
) -> Evidence:
    evidence = ledger.append(
        EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source,
            source_item_key=item,
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content=content,
            source_locator=f"synthetic://workflow/{item}",
            access=AccessLabel(tenant_id=tenant),
        ),
        f"append-{item}",
    ).evidence
    start = content.index(object_name)
    registry.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            mention=Mention(
                text=object_name,
                start=start,
                end=start + len(object_name),
            ),
            resolver_version="exact-v1",
            principal=principal,
        ),
        f"bind-{item}",
    )
    return evidence


def _loop(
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
    retrieval: PostgresRetrieval,
    runner: Any,
    jobs: PostgresAssimilationJobs,
    instant: datetime,
    *,
    fault: OneShotFault | None = None,
    max_attempts: int = 2,
) -> AssimilationWorker:
    return AssimilationWorker(
        ledger,
        retrieval,
        runner,
        jobs,
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
        max_attempts=max_attempts,
        fault_injector=fault,
    )


@pytest.mark.postgres
def test_batch_tenant_lease_serializes_workers_without_holding_a_database_session(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    lease_until = instant + timedelta(minutes=1)

    assert batches.claim_tenant(tenant, "batch-owner-1", lease_until)
    assert not batches.claim_tenant(tenant, "batch-owner-2", lease_until)
    with connection_factory() as connection:
        other_sessions = connection.execute(
            """
            SELECT count(*)
            FROM pg_stat_activity
            WHERE datname = current_database() AND pid <> pg_backend_pid()
            """
        ).fetchone()
    assert other_sessions == (0,)

    batches.release_tenant(tenant, "batch-owner-1")
    assert batches.claim_tenant(tenant, "batch-owner-2", lease_until)


@pytest.mark.postgres
def test_fixed_count_batch_waits_for_n_then_runs_one_atomic_semantic_transaction(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    provider = PluralTriggerProvider()
    worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(provider, retrieval, ledger, registry, memory, journal),
        jobs,
        batches=batches,
        batch_policy=FixedCountBatchPolicy(2),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )

    first = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="batch-risk",
        content="Atlas risk is elevated.",
    )
    assert worker.run_once(tenant, principal, "batch-worker") == ()
    assert provider.requests == []

    second = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="batch-staffing",
        content="Atlas staffing is approved.",
    )
    claimed = worker.run_once(tenant, principal, "batch-worker")

    assert len(claimed) == 1
    result = claimed[0]
    assert hasattr(result, "batch")
    batch = result.batch
    assert result.acknowledged
    assert tuple(item.evidence_id for item in batch.members) == (
        first.evidence_id,
        second.evidence_id,
    )
    assert len(provider.requests) == 1
    trigger_handles = provider.requests[0].context.trigger.evidence_handles
    assert len(trigger_handles) == 2
    assert batch.terminal_outcome is not None
    assert {item.evidence_id for item in batch.terminal_outcome.trigger_accounting} == {
        first.evidence_id,
        second.evidence_id,
    }
    assert len(memory.current(tenant, principal)) == 2
    assert batches.telemetry(tenant).model_dump() == {
        "tenant_id": tenant,
        "total_batches": 1,
        "running_batches": 0,
        "retryable_batches": 0,
        "completed_batches": 1,
        "failed_batches": 0,
        "total_members": 2,
        "total_attempts": 1,
    }


@pytest.mark.postgres
def test_configured_bootstrap_budget_carries_a_long_document_with_batch_peers(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    provider = ScriptedProvider((_no_change("the long document adds no durable change"),))
    worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(
            provider,
            retrieval,
            ledger,
            registry,
            memory,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        ),
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant)),
        batches=PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant)),
        batch_policy=FixedCountBatchPolicy(2),
        config=SemanticExecutionConfig(bootstrap_max_characters=40_000),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )
    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="long-document-peer",
        content="Atlas has a short operational update.",
    )
    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="long-document",
        content="Atlas long document section: " + ("x" * 20_500),
    )

    completed = worker.run_once(tenant, principal, "long-document-worker")

    assert len(completed) == 1
    result = completed[0]
    assert isinstance(result, AssimilationBatchWorkResult)
    assert result.acknowledged
    assert result.batch.status == AssimilationStatus.COMPLETE
    assert len(provider.requests) == 1
    assert sum(len(item.content) for item in provider.requests[0].context.visible_evidence) > 20_000


@pytest.mark.postgres
def test_oversized_mandatory_trigger_is_terminal_without_a_pointless_retry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    provider = ScriptedProvider(())
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="oversized-mandatory-trigger",
        content="Atlas oversized document section: " + ("x" * 20_500),
    )
    worker = _worker(
        ledger,
        retrieval,
        _loop(
            provider,
            retrieval,
            ledger,
            registry,
            memory,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        ),
        jobs,
        instant,
    )

    completed = worker.run_once(tenant, principal, "oversized-trigger-worker")

    assert len(completed) == 1
    result = completed[0]
    assert result.acknowledged
    assert result.job.status == AssimilationStatus.FAILED
    assert result.job.current_attempt.attempt_number == 1
    assert result.job.last_error_code == "mandatory_trigger_set_too_large"
    assert provider.requests == []
    assert jobs.telemetry(tenant).total_attempts == 1
    assert worker.run_once(tenant, principal, "oversized-trigger-worker") == ()


@pytest.mark.postgres
def test_ten_signal_batch_runs_one_end_to_end_semantic_and_memory_transaction(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    provider = FixedSizeBatchProvider(10)
    worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(provider, retrieval, ledger, registry, memory, journal),
        jobs,
        batches=batches,
        batch_policy=FixedCountBatchPolicy(10),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )

    evidence = []
    for index in range(9):
        evidence.append(
            _append_bound(
                ledger,
                registry,
                tenant,
                source,
                principal,
                item=f"ten-batch-{index}",
                content=f"Atlas durable batch fact {index} is active.",
            )
        )
        assert worker.run_once(tenant, principal, "ten-batch-worker") == ()
        assert provider.requests == []

    evidence.append(
        _append_bound(
            ledger,
            registry,
            tenant,
            source,
            principal,
            item="ten-batch-9",
            content="Atlas durable batch fact 9 is active.",
        )
    )
    completed = worker.run_once(tenant, principal, "ten-batch-worker")

    assert len(completed) == 1
    result = completed[0]
    assert isinstance(result, AssimilationBatchWorkResult)
    assert result.acknowledged
    assert result.batch.target_size == 10
    with connection_factory() as connection:
        expected_order = tuple(
            row[0]
            for row in connection.execute(
                """
                SELECT evidence_id FROM evidence.route_outbox
                WHERE tenant_id = %s
                ORDER BY created_at, event_id
                """,
                (str(tenant),),
            ).fetchall()
        )
    assert tuple(str(item.evidence_id) for item in result.batch.members) == expected_order
    assert {item.evidence_id for item in result.batch.members} == {
        item.evidence_id for item in evidence
    }
    assert len(provider.requests) == 1
    request = provider.requests[0]
    assert len(request.context.trigger.evidence_handles) == 10
    assert request.context.snapshot.scope_id == result.batch.current_attempt.semantic_run_id
    outcome = result.batch.terminal_outcome
    assert outcome is not None
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert outcome.semantic_calls == 1
    assert outcome.memory_commit is not None
    assert len(outcome.memory_commit.created_proposition_ids) == 10
    assert {item.evidence_id for item in outcome.trigger_accounting} == {
        item.evidence_id for item in evidence
    }
    assert len(memory.current(tenant, principal)) == 10
    assert batches.telemetry(tenant).model_dump() == {
        "tenant_id": tenant,
        "total_batches": 1,
        "running_batches": 0,
        "retryable_batches": 0,
        "completed_batches": 1,
        "failed_batches": 0,
        "total_members": 10,
        "total_attempts": 1,
    }
    with connection_factory() as connection:
        assert connection.execute(
            """
            SELECT count(*) FROM evidence.route_outbox
            WHERE tenant_id = %s AND status = 'published'
            """,
            (str(tenant),),
        ).fetchone() == (10,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.runs WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone() == (1,)


@pytest.mark.postgres
def test_twenty_signal_batch_keeps_two_search_followups_compact(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    atlas = _register_atlas(registry, tenant)
    nebula = registry.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Nebula",
        ),
        "register-workflow-nebula",
    ).object
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    alpha = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="compact-search-alpha-seed",
        content="Atlas AlphaBeacon's current deployment marker is green.",
    )
    beta = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="compact-search-beta-seed",
        content="Nebula BetaLantern's current deployment marker is amber.",
        object_name="Nebula",
    )
    memory.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas AlphaBeacon's current deployment marker is green.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(alpha.evidence_id,),
                ),
                Remember(
                    meaning="Nebula BetaLantern's current deployment marker is amber.",
                    object_ids=(nebula.object_id,),
                    basis_evidence_ids=(beta.evidence_id,),
                ),
            )
        ),
        MemoryRunContext(
            tenant_id=tenant,
            semantic_run_id=RunId("compact-search-seed"),
            principal=principal,
            expected_object_registry_version=registry.object_registry_version(tenant),
        ),
    )
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            """
            UPDATE evidence.route_outbox
            SET status = 'published', published_at = %s
            WHERE tenant_id = %s AND evidence_id = ANY(%s::text[])
            """,
            (instant, str(tenant), [str(alpha.evidence_id), str(beta.evidence_id)]),
        )
    provider = TwoSearchFixedSizeBatchProvider(20)
    worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(provider, retrieval, ledger, registry, memory, journal),
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant)),
        batches=PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant)),
        batch_policy=FixedCountBatchPolicy(20),
        config=SemanticExecutionConfig(
            max_search_rounds=2,
            search_max_results=1,
            search_max_characters=5_000,
            max_actions_per_finalization=20,
        ),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )
    for index in range(20):
        _append_bound(
            ledger,
            registry,
            tenant,
            source,
            principal,
            item=f"compact-search-{index:02d}",
            content=f"Atlas compact-search fact {index:02d} is active.",
        )

    completed = worker.run_once(tenant, principal, "compact-search-worker", limit=1)

    assert len(completed) == 1
    result = completed[0]
    assert isinstance(result, AssimilationBatchWorkResult)
    assert result.acknowledged
    assert result.batch.terminal_outcome is not None
    assert result.batch.terminal_outcome.semantic_calls == 3
    assert result.batch.terminal_outcome.searches == 2
    assert len(memory.current(tenant, principal)) == 22
    request_characters = tuple(len(item.model_dump_json()) for item in provider.requests)
    assert request_characters[1] < request_characters[0] * 1.5
    assert request_characters[2] < request_characters[0] * 1.75
    first_delta = provider.requests[1].search_results[0].results.visible_evidence
    second_delta = provider.requests[2].search_results[1].results.visible_evidence
    assert {item.content for item in first_delta} == {
        "Atlas AlphaBeacon's current deployment marker is green.",
        "Nebula BetaLantern's current deployment marker is amber.",
    }
    assert second_delta == ()
    assert provider.requests[2].search_results[1].new_result_count == 0
    assert {item.handle for item in first_delta} <= set(provider.requests[1].model_evidence_handles)


@pytest.mark.postgres
def test_ten_batches_of_twenty_signals_run_end_to_end(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    provider = FixedSizeBatchProvider(20)
    worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(provider, retrieval, ledger, registry, memory, journal),
        jobs,
        batches=batches,
        batch_policy=FixedCountBatchPolicy(20),
        config=SemanticExecutionConfig(max_actions_per_finalization=20),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )

    evidence = tuple(
        _append_bound(
            ledger,
            registry,
            tenant,
            source,
            principal,
            item=f"ten-by-twenty-{index:03d}",
            content=f"Atlas durable scale fact {index:03d} is active.",
        )
        for index in range(200)
    )
    assert provider.requests == []
    with connection_factory() as connection:
        expected_order = tuple(
            row[0]
            for row in connection.execute(
                """
                SELECT evidence_id FROM evidence.route_outbox
                WHERE tenant_id = %s
                ORDER BY created_at, event_id
                """,
                (str(tenant),),
            ).fetchall()
        )

    completed = worker.run_once(tenant, principal, "ten-by-twenty-worker", limit=10)

    assert len(completed) == 10
    assert len(provider.requests) == 10
    assert all(len(request.context.trigger.evidence_handles) == 20 for request in provider.requests)
    batch_results = tuple(
        result for result in completed if isinstance(result, AssimilationBatchWorkResult)
    )
    assert len(batch_results) == 10
    for ordinal, result in enumerate(batch_results):
        assert result.acknowledged
        assert result.batch.target_size == 20
        assert (
            tuple(str(item.evidence_id) for item in result.batch.members)
            == expected_order[ordinal * 20 : (ordinal + 1) * 20]
        )
        outcome = result.batch.terminal_outcome
        assert outcome is not None
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
        assert outcome.semantic_calls == 1
        assert outcome.memory_commit is not None
        assert len(outcome.memory_commit.created_proposition_ids) == 20
        assert len(outcome.trigger_accounting) == 20
    assert {item.evidence_id for result in batch_results for item in result.batch.members} == {
        item.evidence_id for item in evidence
    }
    assert len(memory.current(tenant, principal)) == 200
    assert batches.telemetry(tenant).model_dump() == {
        "tenant_id": tenant,
        "total_batches": 10,
        "running_batches": 0,
        "retryable_batches": 0,
        "completed_batches": 10,
        "failed_batches": 0,
        "total_members": 200,
        "total_attempts": 10,
    }
    with connection_factory() as connection:
        assert connection.execute(
            """
            SELECT count(*) FROM evidence.route_outbox
            WHERE tenant_id = %s AND status = 'published'
            """,
            (str(tenant),),
        ).fetchone() == (200,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.runs WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone() == (10,)
        assert connection.execute(
            "SELECT count(*) FROM memory.memory_commits WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone() == (10,)


@pytest.mark.postgres
def test_fixed_count_batch_flushes_a_partial_batch_only_on_explicit_drain(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    provider = ScriptedProvider((_no_change("the partial signal has no durable effect"),))
    worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(provider, retrieval, ledger, registry, memory, journal),
        jobs,
        batches=batches,
        batch_policy=FixedCountBatchPolicy(3),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )
    evidence = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="partial-drain",
        content="Atlas emitted a non-durable diagnostic signal.",
    )

    assert worker.run_once(tenant, principal, "drain-worker") == ()
    drained = worker.run_once(tenant, principal, "drain-worker", drain=True)

    assert len(drained) == 1
    assert drained[0].acknowledged
    assert drained[0].batch.target_size == 3
    assert tuple(item.evidence_id for item in drained[0].batch.members) == (evidence.evidence_id,)


@pytest.mark.postgres
def test_partial_retry_recovers_exact_members_before_forming_a_fresh_batch(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    atlas = _register_atlas(registry, tenant)
    first_evidence = tuple(
        _append_bound(
            ledger,
            registry,
            tenant,
            source,
            principal,
            item=f"partial-retry-{index}",
            content=f"Atlas partial retry fact {index} is active.",
        )
        for index in range(2)
    )
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    batches = PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant))
    trigger_batches = [first_evidence]
    runner = ConflictThenNoChange(
        memory,
        registry,
        first_evidence[0],
        atlas,
        principal,
        trigger_batches,
    )
    first_worker = AssimilationWorker(
        ledger,
        retrieval,
        runner,
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant)),
        batches=batches,
        batch_policy=FixedCountBatchPolicy(3),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
    )

    first = first_worker.run_once(tenant, principal, "partial-retry-first", drain=True)
    assert len(first) == 1
    assert first[0].batch.status == AssimilationStatus.RETRYABLE
    assert not first[0].acknowledged

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovery_registry = ObjectRegistry(
        connection_factory,
        recovery_ledger,
        clock=FrozenClock(later),
    )
    fresh_evidence = tuple(
        _append_bound(
            recovery_ledger,
            recovery_registry,
            tenant,
            source,
            principal,
            item=f"fresh-after-retry-{index}",
            content=f"Atlas fresh post-retry fact {index} is active.",
        )
        for index in range(2)
    )
    trigger_batches.append(fresh_evidence)
    recovery_batches = PostgresAssimilationBatches(
        connection_factory,
        clock=FrozenClock(later),
    )
    recovery_worker = AssimilationWorker(
        recovery_ledger,
        retrieval,
        runner,
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later)),
        batches=recovery_batches,
        batch_policy=FixedCountBatchPolicy(3),
        clock=FrozenClock(later),
        lease_duration=timedelta(minutes=1),
    )

    recovered = recovery_worker.run_once(
        tenant,
        principal,
        "partial-retry-recovery",
        limit=1,
        drain=True,
    )
    fresh = recovery_worker.run_once(
        tenant,
        principal,
        "partial-retry-fresh",
        limit=1,
        drain=True,
    )

    assert len(recovered) == 1
    assert recovered[0].acknowledged and recovered[0].replayed
    assert recovered[0].batch.current_attempt.attempt_number == 2
    assert {item.evidence_id for item in recovered[0].batch.members} == {
        item.evidence_id for item in first_evidence
    }
    assert len(fresh) == 1
    assert fresh[0].acknowledged
    assert fresh[0].batch.current_attempt.attempt_number == 1
    assert {item.evidence_id for item in fresh[0].batch.members} == {
        item.evidence_id for item in fresh_evidence
    }
    assert recovered[0].batch.batch_id != fresh[0].batch.batch_id
    assert len(runner.requests) == 3
    assert recovery_batches.telemetry(tenant).model_dump() == {
        "tenant_id": tenant,
        "total_batches": 2,
        "running_batches": 0,
        "retryable_batches": 0,
        "completed_batches": 2,
        "failed_batches": 0,
        "total_members": 4,
        "total_attempts": 3,
    }


@pytest.mark.postgres
def test_partial_terminal_batch_is_acknowledged_before_fresh_events_are_formed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    first_evidence = tuple(
        _append_bound(
            ledger,
            registry,
            tenant,
            source,
            principal,
            item=f"partial-terminal-{index}",
            content=f"Atlas partial terminal fact {index} is non-durable.",
        )
        for index in range(2)
    )
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    first_provider = ScriptedProvider((_no_change("the partial batch changes nothing"),))
    first_worker = AssimilationWorker(
        ledger,
        retrieval,
        _loop(first_provider, retrieval, ledger, registry, memory, journal),
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant)),
        batches=PostgresAssimilationBatches(connection_factory, clock=FrozenClock(instant)),
        batch_policy=FixedCountBatchPolicy(3),
        clock=FrozenClock(instant),
        lease_duration=timedelta(minutes=1),
        fault_injector=OneShotFault("after_job_terminal"),
    )

    with pytest.raises(InjectedWorkflowCrash, match="after_job_terminal"):
        first_worker.run_once(tenant, principal, "partial-terminal-first", drain=True)

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovery_registry = ObjectRegistry(
        connection_factory,
        recovery_ledger,
        clock=FrozenClock(later),
    )
    fresh_evidence = tuple(
        _append_bound(
            recovery_ledger,
            recovery_registry,
            tenant,
            source,
            principal,
            item=f"fresh-after-terminal-{index}",
            content=f"Atlas fresh post-terminal fact {index} is non-durable.",
        )
        for index in range(2)
    )
    recovery_batches = PostgresAssimilationBatches(
        connection_factory,
        clock=FrozenClock(later),
    )
    empty_provider = ScriptedProvider(())
    recovery_worker = AssimilationWorker(
        recovery_ledger,
        retrieval,
        _loop(empty_provider, retrieval, recovery_ledger, recovery_registry, memory, journal),
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later)),
        batches=recovery_batches,
        batch_policy=FixedCountBatchPolicy(3),
        clock=FrozenClock(later),
        lease_duration=timedelta(minutes=1),
    )

    recovered = recovery_worker.run_once(
        tenant,
        principal,
        "partial-terminal-recovery",
        limit=1,
        drain=True,
    )

    assert len(recovered) == 1
    assert recovered[0].acknowledged and recovered[0].replayed
    assert {item.evidence_id for item in recovered[0].batch.members} == {
        item.evidence_id for item in first_evidence
    }
    assert empty_provider.requests == []

    fresh_provider = ScriptedProvider((_no_change("the fresh batch changes nothing"),))
    fresh_worker = AssimilationWorker(
        recovery_ledger,
        retrieval,
        _loop(fresh_provider, retrieval, recovery_ledger, recovery_registry, memory, journal),
        PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later)),
        batches=recovery_batches,
        batch_policy=FixedCountBatchPolicy(3),
        clock=FrozenClock(later),
        lease_duration=timedelta(minutes=1),
    )
    fresh = fresh_worker.run_once(
        tenant,
        principal,
        "partial-terminal-fresh",
        limit=1,
        drain=True,
    )

    assert len(fresh) == 1
    assert fresh[0].acknowledged
    assert {item.evidence_id for item in fresh[0].batch.members} == {
        item.evidence_id for item in fresh_evidence
    }
    assert recovered[0].batch.batch_id != fresh[0].batch.batch_id
    assert len(first_provider.requests) == 1
    assert len(fresh_provider.requests) == 1
    assert recovery_batches.telemetry(tenant).model_dump() == {
        "tenant_id": tenant,
        "total_batches": 2,
        "running_batches": 0,
        "retryable_batches": 0,
        "completed_batches": 2,
        "failed_batches": 0,
        "total_members": 4,
        "total_attempts": 2,
    }


@pytest.mark.postgres
def test_no_change_abstain_and_operational_telemetry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))

    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="no-change",
        content="Atlas status repeats the already-understood position.",
    )
    no_change = ScriptedProvider((_no_change("nothing material changed"),))
    first = _worker(
        ledger,
        retrieval,
        _loop(no_change, retrieval, ledger, registry, memory, journal),
        jobs,
        instant,
    ).run_once(tenant, principal, "worker-no-change")
    assert len(first) == 1
    assert first[0].acknowledged
    assert first[0].job.terminal_outcome is not None
    assert first[0].job.terminal_outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE

    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="abstain",
        content="Atlas signal is too ambiguous to interpret safely.",
    )
    abstain = ScriptedProvider((_abstain("insufficient semantic clarity"),))
    second = _worker(
        ledger,
        retrieval,
        _loop(abstain, retrieval, ledger, registry, memory, journal),
        jobs,
        instant,
    ).run_once(tenant, principal, "worker-abstain")
    assert len(second) == 1
    assert second[0].job.terminal_outcome is not None
    assert second[0].job.terminal_outcome.disposition == SemanticDisposition.ABSTAINED_NO_WRITE
    assert memory.current(tenant, principal) == ()
    assert jobs.telemetry(tenant).model_dump() == {
        "tenant_id": tenant,
        "total_jobs": 2,
        "running_jobs": 0,
        "retryable_jobs": 0,
        "completed_jobs": 2,
        "failed_jobs": 0,
        "total_attempts": 2,
    }


@pytest.mark.postgres
def test_assimilation_preserves_existing_memory_when_lifecycle_edits_are_rejected(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    provider = LifecycleProvider()
    runner = _loop(provider, retrieval, ledger, registry, memory, journal)

    first_evidence = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="attributed",
        content="Maya reports that Legal approved Atlas.",
    )
    assert (
        _worker(ledger, retrieval, runner, jobs, instant)
        .run_once(tenant, principal, "worker-remember")[0]
        .job.terminal_outcome.disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    attributed = memory.current(tenant, principal)
    assert len(attributed) == 1
    assert attributed[0].meaning == "Maya reports that Legal approved Atlas."
    assert attributed[0].basis_evidence_ids == frozenset({first_evidence.evidence_id})

    corroboration = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="corroboration",
        content="The official approval record corroborates the Atlas approval.",
    )
    assert (
        _worker(ledger, retrieval, runner, jobs, instant)
        .run_once(tenant, principal, "worker-support")[0]
        .job.terminal_outcome.disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    supported = memory.current(tenant, principal)[0]
    assert supported.basis_evidence_ids == frozenset({first_evidence.evidence_id})
    assert supported.corroborating_evidence_ids == frozenset({corroboration.evidence_id})
    assert supported.proposition_version == 2

    security = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="coherent-explanation",
        content="Security cleared Atlas after reviewing the launch controls.",
    )
    assert (
        _worker(ledger, retrieval, runner, jobs, instant)
        .run_once(tenant, principal, "worker-replace")[0]
        .job.terminal_outcome.disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    after_security = memory.current(tenant, principal)
    assert {item.meaning for item in after_security} == {
        "Maya reports that Legal approved Atlas.",
        "Atlas passed the launch-controls security review.",
    }
    security_memory = next(
        item
        for item in after_security
        if item.meaning == "Atlas passed the launch-controls security review."
    )
    assert security_memory.basis_evidence_ids == frozenset({security.evidence_id})

    retirement = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="retirement",
        content="Launch cancelled for Atlas after the market changed.",
    )
    assert (
        _worker(ledger, retrieval, runner, jobs, instant)
        .run_once(tenant, principal, "worker-retire")[0]
        .job.terminal_outcome.disposition
        == SemanticDisposition.COMPLETED_WITH_WRITES
    )
    current = memory.current(tenant, principal)
    assert {item.meaning for item in current} == {
        "Maya reports that Legal approved Atlas.",
        "Atlas passed the launch-controls security review.",
        "Atlas launch is cancelled.",
    }
    cancellation = next(item for item in current if item.meaning == "Atlas launch is cancelled.")
    assert cancellation.basis_evidence_ids == frozenset({retirement.evidence_id})
    assert all(item.superseded_by is None for item in current)
    assert len(provider.requests) == 6
    assert all(not request.mutable_proposition_handles for request in provider.requests)
    assert "semantic_tool_not_allowed" in provider.requests[3].instructions
    assert "semantic_tool_not_allowed" in provider.requests[5].instructions


@pytest.mark.postgres
def test_crash_after_semantic_outcome_rehydrates_fixed_snapshot_and_replays_journal(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    evidence = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="semantic-crash",
        content="Atlas produced a no-change signal.",
    )
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    provider = ScriptedProvider((_no_change("the signal changes nothing"),))
    first_worker = _worker(
        ledger,
        retrieval,
        _loop(provider, retrieval, ledger, registry, memory, journal),
        jobs,
        instant,
        fault=OneShotFault("after_semantic_outcome"),
    )
    with pytest.raises(InjectedWorkflowCrash, match="after_semantic_outcome"):
        first_worker.run_once(tenant, principal, "worker-crashed-after-outcome")
    with connection_factory() as connection:
        event_id = connection.execute(
            "SELECT event_id FROM evidence.route_outbox WHERE tenant_id = %s AND evidence_id = %s",
            (str(tenant), str(evidence.evidence_id)),
        ).fetchone()[0]
    interrupted = jobs.get_job(tenant, event_id)
    assert interrupted is not None
    assert interrupted.status == AssimilationStatus.RUNNING
    assert interrupted.current_attempt.retrieval_snapshot is not None

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovery_jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later))
    empty_provider = ScriptedProvider(())
    recovered = _worker(
        recovery_ledger,
        retrieval,
        _loop(empty_provider, retrieval, recovery_ledger, registry, memory, journal),
        recovery_jobs,
        later,
    ).run_once(tenant, principal, "worker-recovered-outcome")
    assert len(recovered) == 1
    assert recovered[0].acknowledged and recovered[0].replayed
    assert recovered[0].job.current_attempt.attempt_number == 1
    assert recovered[0].job.status == AssimilationStatus.COMPLETE
    assert empty_provider.requests == []
    assert recovery_jobs.telemetry(tenant).total_attempts == 1


@pytest.mark.postgres
def test_terminal_job_precedes_ack_and_repeated_delivery_never_repeats_memory(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="ack-crash",
        content="Maya reports that Legal approved Atlas.",
    )
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    provider = LifecycleProvider()
    with pytest.raises(InjectedWorkflowCrash, match="after_job_terminal"):
        _worker(
            ledger,
            retrieval,
            _loop(provider, retrieval, ledger, registry, memory, journal),
            jobs,
            instant,
            fault=OneShotFault("after_job_terminal"),
        ).run_once(tenant, principal, "worker-crashed-before-ack")

    visible_before_ack = memory.current(tenant, principal)
    assert len(visible_before_ack) == 1
    assert jobs.telemetry(tenant).completed_jobs == 1
    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovery_jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later))
    recovered = _worker(
        recovery_ledger,
        retrieval,
        _loop(ScriptedProvider(()), retrieval, recovery_ledger, registry, memory, journal),
        recovery_jobs,
        later,
        max_attempts=1,
    ).run_once(tenant, principal, "worker-ack-recovery")
    assert len(recovered) == 1
    assert recovered[0].acknowledged and recovered[0].replayed
    assert memory.current(tenant, principal) == visible_before_ack
    assert len(provider.requests) == 1


@pytest.mark.postgres
def test_memory_conflict_starts_a_fresh_attempt_and_rebootstraps_current_state(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    atlas = _register_atlas(registry, tenant)
    evidence = _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="stale-target",
        content="Atlas has a signal that races with another Memory writer.",
    )
    retrieval = PostgresRetrieval(connection_factory)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    runner = ConflictThenNoChange(memory, registry, evidence, atlas, principal)

    first = _worker(ledger, retrieval, runner, jobs, instant).run_once(
        tenant, principal, "worker-stale-first"
    )
    assert len(first) == 1
    assert not first[0].acknowledged
    assert first[0].job.status == AssimilationStatus.RETRYABLE
    assert first[0].job.last_error_code == "memory_conflict"

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovery_jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later))
    second = _worker(recovery_ledger, retrieval, runner, recovery_jobs, later).run_once(
        tenant, principal, "worker-stale-second"
    )
    assert len(second) == 1
    assert second[0].acknowledged
    assert second[0].job.current_attempt.attempt_number == 2
    assert second[0].job.status == AssimilationStatus.COMPLETE
    first_snapshot = runner.requests[0].context.snapshot
    second_snapshot = runner.requests[1].context.snapshot
    assert first_snapshot.semantic_cutoff_version == 0
    assert second_snapshot.semantic_cutoff_version == 1
    assert second_snapshot.scope_id != first_snapshot.scope_id
    assert recovery_jobs.telemetry(tenant).total_attempts == 2


@pytest.mark.postgres
def test_persistent_memory_conflict_stops_after_the_configured_rebootstrap(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    source = _register_source(ledger, tenant)
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    _register_atlas(registry, tenant)
    _append_bound(
        ledger,
        registry,
        tenant,
        source,
        principal,
        item="persistent-stale-target",
        content="Atlas remains in conflict after a bounded re-bootstrap.",
    )
    retrieval = PostgresRetrieval(connection_factory)
    jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(instant))
    runner = AlwaysMemoryConflict()

    first = _worker(ledger, retrieval, runner, jobs, instant).run_once(
        tenant, principal, "worker-persistent-stale-first"
    )
    assert first[0].job.status == AssimilationStatus.RETRYABLE
    assert not first[0].acknowledged

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovery_jobs = PostgresAssimilationJobs(connection_factory, clock=FrozenClock(later))
    second = _worker(recovery_ledger, retrieval, runner, recovery_jobs, later).run_once(
        tenant, principal, "worker-persistent-stale-second"
    )
    assert second[0].acknowledged
    assert second[0].job.status == AssimilationStatus.FAILED
    assert second[0].job.terminal_outcome is None
    assert second[0].job.last_error_code == "memory_conflict_retry_limit_exhausted"
    assert len(runner.requests) == 2
    assert recovery_jobs.telemetry(tenant).failed_jobs == 1
    assert (
        recovery_ledger.claim_outbox(
            tenant,
            "worker-persistent-stale-third",
            10,
            later + timedelta(minutes=1),
        )
        == ()
    )


def _retirement_link_exists(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    tenant: TenantId,
    proposition_id: str,
    evidence_id: str,
) -> bool:
    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM memory.proposition_retirement_evidence
                WHERE tenant_id = %s AND proposition_id = %s AND evidence_id = %s
            )
            """,
            (str(tenant), proposition_id, evidence_id),
        ).fetchone()
        return bool(row and row[0])
