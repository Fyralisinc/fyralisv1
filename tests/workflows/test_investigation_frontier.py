from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from psycopg import Connection

from fyralis.app.companyyear_bundle import export_tenant_state
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, HandleKind, PrincipalContext, RunHandle, RunId, TenantId
from fyralis.foundation.ids import EvidenceId
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    InvestigateCall,
    InvestigationDecision,
    InvestigationDisposition,
    InvestigationDurability,
    InvestigationStore,
    NoChange,
    PostgresInvestigationStore,
    PostgresRunJournal,
    RememberCall,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticDisposition,
    SemanticFinalization,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TriggerSemanticDisposition,
    TrustedAdmission,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)


@pytest.fixture
def evidence_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(instant))


@pytest.fixture
def object_registry(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    instant: datetime,
) -> ObjectRegistry:
    return ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))


@pytest.fixture
def memory_ledger(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> MemoryLedger:
    return MemoryLedger(connection_factory, clock=FrozenClock(instant))


def _investigate(
    *,
    focus_objects: tuple[RunHandle, ...],
    question: str,
    seed_evidence_handles: tuple[RunHandle, ...],
) -> InvestigateCall:
    return InvestigateCall(
        focus_objects=focus_objects,
        question=question,
        materiality=(
            "Resolving this Atlas uncertainty would materially change the durable delivery model."
        ),
        resolution_need=(
            "Atlas compliance review records, deployment timing, and an authoritative decision."
        ),
        seed_evidence_handles=seed_evidence_handles,
    )


class FrontierProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        trigger = request.context.trigger.evidence_handles[0]
        if not request.activated_investigations:
            if not request.search_results:
                return SemanticTurnResponse(
                    search=SearchCall(
                        questions=(
                            "What prior Atlas compliance events explain the deployment stall?",
                        )
                    )
                )
            return SemanticTurnResponse(
                finalization=SemanticFinalization(
                    investigations=(
                        _investigate(
                            focus_objects=(request.context.resolved_objects[0].handle,),
                            question=(
                                "Why does Atlas deployment repeatedly stall during compliance "
                                "review?"
                            ),
                            seed_evidence_handles=(trigger,),
                        ),
                    )
                )
            )
        investigation = request.activated_investigations[0]
        if not request.search_results:
            return SemanticTurnResponse(search=SearchCall(questions=(investigation.question,)))
        historical = next(
            item.handle
            for item in (
                *request.context.visible_evidence,
                *(
                    item
                    for result in request.search_results
                    for item in result.results.visible_evidence
                ),
            )
            if item.handle != trigger
        )
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                actions=(
                    RememberCall(
                        statement=(
                            "Atlas deployment stalls when the compliance policy check is applied. "
                            f"⟦{historical.token}⟧ ⟦{trigger.token}⟧"
                        )
                    ),
                ),
                investigation_decisions=(
                    InvestigationDecision(
                        investigation=investigation.handle,
                        disposition=InvestigationDisposition.RESOLVED,
                        reason="Two incidents now support a durable explanation.",
                        evidence_handles=(historical, trigger),
                        durability=InvestigationDurability.REUSABLE_STRUCTURE,
                    ),
                ),
            )
        )


class CrashOnceStore:
    def __init__(self, delegate: InvestigationStore, fail_run: RunId) -> None:
        self.delegate = delegate
        self.fail_run = fail_run
        self.failed = False

    def activate(self, *args: Any, **kwargs: Any) -> Any:
        return self.delegate.activate(*args, **kwargs)

    def validate_opening(self, *args: Any, **kwargs: Any) -> Any:
        return self.delegate.validate_opening(*args, **kwargs)

    def search_open(self, *args: Any, **kwargs: Any) -> Any:
        return self.delegate.search_open(*args, **kwargs)

    def apply_effects(
        self, tenant_id: TenantId, semantic_run_id: RunId, *args: Any, **kwargs: Any
    ) -> Any:
        if semantic_run_id == self.fail_run and not self.failed:
            self.failed = True
            raise RuntimeError("crash after Memory commit")
        return self.delegate.apply_effects(tenant_id, semantic_run_id, *args, **kwargs)


class ActivatedDecisionProvider:
    def __init__(
        self,
        disposition: InvestigationDisposition,
        *,
        search_first: bool,
    ) -> None:
        self.disposition = disposition
        self.search_first = search_first
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        investigation = request.activated_investigations[0]
        if self.search_first and not request.search_results:
            return SemanticTurnResponse(search=SearchCall(questions=(investigation.question,)))
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                investigation_decisions=(
                    InvestigationDecision(
                        investigation=investigation.handle,
                        disposition=self.disposition,
                        reason=(
                            "The contrary observation makes the suspected pattern immaterial."
                            if self.disposition == InvestigationDisposition.REJECTED
                            else "The available Evidence remains insufficient to explain the cause."
                        ),
                        evidence_handles=investigation.matching_evidence_handles,
                        working_state=(
                            "Atlas remains stalled during compliance review; the decisive cause "
                            "is still unconfirmed."
                            if self.disposition == InvestigationDisposition.KEEP_OPEN
                            else None
                        ),
                        next_needed=(
                            "An authoritative Atlas compliance decision or a direct revision."
                            if self.disposition == InvestigationDisposition.KEEP_OPEN
                            else None
                        ),
                    ),
                )
            )
        )


def _request(
    retrieval: PostgresRetrieval,
    tenant: TenantId,
    viewer: PrincipalContext,
    evidence_id: str,
    run_id: RunId,
) -> SemanticRunRequest:
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run_id,
            trigger_evidence_id=EvidenceId(evidence_id),
        ),
    )
    return SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=run_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        context=context,
    )


def test_frontier_resolves_through_existing_search_and_replays_after_memory_commit(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    tmp_path: Path,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "workflow-frontier-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="workflow-frontier-seed",
        item="incident",
        content="Atlas deployment stalled when a new compliance policy check was applied.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    provider = FrontierProvider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    )
    opened = loop.run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(seed.evidence_id),
            RunId("workflow-frontier-open"),
        )
    )
    assert opened.disposition == SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS
    assert opened.investigation_receipt is not None
    assert len(opened.investigation_receipt.opened_investigation_ids) == 1
    assert opened.trigger_accounting[0].disposition == (
        TriggerSemanticDisposition.CONTRIBUTED_TO_INVESTIGATION
    )
    assert memory_ledger.current(tenant, viewer) == ()

    corroboration = commit_evidence(
        evidence_ledger,
        tenant,
        source="workflow-frontier-corroboration",
        item="incident",
        content="Atlas deployment stalled again during the same compliance policy check.",
    )
    bind_objects(object_registry, corroboration, (atlas,), viewer)
    resolution_run = RunId("workflow-frontier-resolve")
    request = _request(
        retrieval,
        tenant,
        viewer,
        str(corroboration.evidence_id),
        resolution_run,
    )
    crashing = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        CrashOnceStore(store, resolution_run),
    )
    try:
        unexpected = crashing.run(request)
    except RuntimeError as error:
        assert str(error) == "crash after Memory commit"
    else:
        pytest.fail(f"expected injected crash, got {unexpected}")
    propositions_after_crash = memory_ledger.current(tenant, viewer)
    assert len(propositions_after_crash) == 1
    provider_calls = len(provider.requests)

    recovered = crashing.run(request)
    assert recovered.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert recovered.investigation_receipt is not None
    assert recovered.investigation_receipt.resolved_investigation_ids == (
        opened.investigation_receipt.opened_investigation_ids
    )
    settlement = recovered.investigation_receipt.settlements[0]
    assert settlement.durability == InvestigationDurability.REUSABLE_STRUCTURE
    assert settlement.represented_by_proposition_id is None
    assert len(provider.requests) == provider_calls
    assert len(memory_ledger.current(tenant, viewer)) == 1
    assert len(memory_ledger.current(tenant, viewer)[0].basis_evidence_ids) == 2
    portable = export_tenant_state(
        connection_factory,
        tenant,
        tmp_path / "frontier-state.jsonl.gz",
    )
    assert portable.table_rows["semantic_runs.investigations"] == 1
    assert portable.table_rows["semantic_runs.investigation_seed_evidence"] == 1
    with connection_factory() as connection:
        persisted_settlement = connection.execute(
            """
            SELECT close_durability, represented_by_proposition_id
            FROM semantic_runs.investigations
            WHERE tenant_id = %s
            """,
            (str(tenant),),
        ).fetchone()
    assert persisted_settlement == ("reusable_structure", None)


def test_omitted_activated_investigation_is_auto_carried_without_progress(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "frontier-accounting-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="frontier-accounting-seed",
        item="incident",
        content="Atlas deployment stalled at compliance review.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    opening_provider = FrontierProvider()
    opening_loop = SemanticLoop(
        opening_provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    )
    opening_loop.run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(seed.evidence_id),
            RunId("frontier-accounting-open"),
        )
    )
    with connection_factory() as connection:
        before = connection.execute(
            """
            SELECT progress_count, no_progress_count,
                   last_evaluated_evidence_sequence, expires_after_evidence_sequence
            FROM semantic_runs.investigations WHERE tenant_id = %s
            """,
            (str(tenant),),
        ).fetchone()
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="frontier-accounting-trigger",
        item="incident",
        content="Atlas deployment stalled at compliance review again.",
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    response = SemanticTurnResponse(
        finalization=SemanticFinalization(no_change=NoChange(reason="Nothing durable changed."))
    )
    provider = type(
        "NoChangeProvider",
        (),
        {"deliberate": lambda self, request: response},
    )()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    )
    outcome = loop.run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(trigger.evidence_id),
            RunId("frontier-accounting-trigger"),
        )
    )
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS
    assert outcome.investigation_receipt is not None
    assert outcome.investigation_receipt.kept_open_investigation_ids
    assert outcome.trigger_accounting[0].disposition == TriggerSemanticDisposition.NO_CHANGE
    with connection_factory() as connection:
        after = connection.execute(
            """
            SELECT progress_count, no_progress_count,
                   last_evaluated_evidence_sequence, expires_after_evidence_sequence
            FROM semantic_runs.investigations WHERE tenant_id = %s
            """,
            (str(tenant),),
        ).fetchone()
    assert before is not None
    assert after is not None
    assert after[0] == before[0]
    assert after[1] == before[1] + 1
    assert after[2] > before[2]
    assert after[3] == before[3]


def test_investigation_can_settle_local_only_after_search_without_memory(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "local-settlement-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="local-settlement-seed",
        item="review",
        content="Atlas review status differs across two operational dashboards.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    opened = SemanticLoop(
        FrontierProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(seed.evidence_id),
            RunId("local-settlement-open"),
        )
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="local-settlement-trigger",
        item="review",
        content=(
            "Atlas compliance review records show deployment timing differs because the "
            "dashboards cover separate operational workstreams."
        ),
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)

    class LocalSettlementProvider:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            investigation = request.activated_investigations[0]
            if not request.search_results:
                return SemanticTurnResponse(search=SearchCall(questions=(investigation.question,)))
            return SemanticTurnResponse(
                finalization=SemanticFinalization(
                    investigation_decisions=(
                        InvestigationDecision(
                            investigation=investigation.handle,
                            disposition=InvestigationDisposition.RESOLVED,
                            reason="The difference is local dashboard scope, not reusable Memory.",
                            evidence_handles=investigation.matching_evidence_handles,
                            durability=InvestigationDurability.LOCAL_ONLY,
                        ),
                    )
                )
            )

    outcome = SemanticLoop(
        LocalSettlementProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(trigger.evidence_id),
            RunId("local-settlement-resolve"),
        )
    )

    assert outcome.investigation_receipt is not None
    assert outcome.investigation_receipt.resolved_investigation_ids == (
        opened.investigation_receipt.opened_investigation_ids
        if opened.investigation_receipt is not None
        else ()
    )
    assert outcome.investigation_receipt.settlements[0].durability == (
        InvestigationDurability.LOCAL_ONLY
    )
    assert memory_ledger.current(tenant, viewer) == ()
    with connection_factory() as connection:
        persisted = connection.execute(
            """
            SELECT close_durability, represented_by_proposition_id
            FROM semantic_runs.investigations
            WHERE tenant_id = %s
            """,
            (str(tenant),),
        ).fetchone()
    assert persisted == ("local_only", None)


def test_routine_observation_can_remain_evidence_without_memory_or_frontier(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    tmp_path: Path,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "routine-frontier-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="routine-frontier",
        item="status",
        content="Atlas daily status check completed normally.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    response = SemanticTurnResponse(
        finalization=SemanticFinalization(
            no_change=NoChange(reason="This routine observation changes no durable understanding.")
        )
    )
    provider = type(
        "RoutineNoChangeProvider",
        (),
        {"deliberate": lambda self, request: response},
    )()
    retrieval = PostgresRetrieval(connection_factory)
    outcome = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(evidence.evidence_id),
            RunId("routine-frontier-no-change"),
        )
    )

    assert outcome.disposition == SemanticDisposition.COMPLETED_NO_CHANGE
    assert memory_ledger.current(tenant, viewer) == ()
    portable = export_tenant_state(
        connection_factory,
        tenant,
        tmp_path / "routine-frontier-state.jsonl.gz",
    )
    assert portable.table_rows["semantic_runs.investigations"] == 0


@pytest.mark.parametrize(
    ("disposition", "search_first", "receipt_field"),
    (
        (InvestigationDisposition.REJECTED, False, "rejected_investigation_ids"),
        (InvestigationDisposition.KEEP_OPEN, True, "kept_open_investigation_ids"),
    ),
)
def test_activated_investigation_can_be_rejected_or_searched_and_kept_open(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    disposition: InvestigationDisposition,
    search_first: bool,
    receipt_field: str,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "decision-frontier-atlas")
    seed = commit_evidence(
        evidence_ledger,
        tenant,
        source="decision-frontier-seed",
        item="incident",
        content="Atlas deployment stalled at compliance review.",
    )
    bind_objects(object_registry, seed, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    store = PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant))
    opened = SemanticLoop(
        FrontierProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(seed.evidence_id),
            RunId("decision-frontier-open"),
        )
    )
    trigger = commit_evidence(
        evidence_ledger,
        tenant,
        source="decision-frontier-trigger",
        item="incident",
        content=(
            "Atlas passed compliance review without a stall."
            if disposition == InvestigationDisposition.REJECTED
            else "Atlas deployment reached compliance review again."
        ),
    )
    bind_objects(object_registry, trigger, (atlas,), viewer)
    provider = ActivatedDecisionProvider(disposition, search_first=search_first)
    outcome = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        journal,
        store,
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(trigger.evidence_id),
            RunId(f"decision-frontier-{disposition.value}"),
        )
    )

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS
    assert outcome.investigation_receipt is not None
    assert getattr(outcome.investigation_receipt, receipt_field) == (
        opened.investigation_receipt.opened_investigation_ids
        if opened.investigation_receipt is not None
        else ()
    )
    assert outcome.searches == int(search_first)
    assert memory_ledger.current(tenant, viewer) == ()


@pytest.mark.parametrize(
    ("run_mode", "bootstrap_mode"),
    (
        (RunMode.QUESTION, BootstrapMode.ANSWER),
        (RunMode.RECONCILE, BootstrapMode.RECONCILIATION),
    ),
)
def test_non_assimilation_modes_cannot_open_investigations(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    run_mode: RunMode,
    bootstrap_mode: BootstrapMode,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", f"mode-frontier-{run_mode.value}")
    run_id = RunId(f"mode-frontier-{run_mode.value}")
    bootstrap = BootstrapRequest(
        mode=bootstrap_mode,
        scope_id=run_id,
        object_ids=(atlas.object_id,),
        question="What is happening with Atlas?" if run_mode == RunMode.QUESTION else None,
        reconciliation_instruction=(
            "Reconcile the issued Atlas identity context."
            if run_mode == RunMode.RECONCILE
            else None
        ),
    )
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(tenant, viewer, bootstrap)
    invented_seed = RunHandle(kind=HandleKind.EVIDENCE, token="not-issued-evidence")
    response = SemanticTurnResponse(
        finalization=SemanticFinalization(
            investigations=(
                _investigate(
                    focus_objects=(context.resolved_objects[0].handle,),
                    question="Why is Atlas status unresolved?",
                    seed_evidence_handles=(invented_seed,),
                ),
            )
        )
    )
    provider = type(
        "ForbiddenInvestigationProvider",
        (),
        {"deliberate": lambda self, request: response},
    )()
    capabilities = (
        frozenset({RunCapability.SEARCH, RunCapability.ANSWER})
        if run_mode == RunMode.QUESTION
        else frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
    )
    outcome = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
    ).run(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=viewer,
            mode=run_mode,
            capabilities=capabilities,
            context=context,
        )
    )

    assert outcome.disposition == SemanticDisposition.FAILED_TERMINAL
    assert outcome.error_code == "semantic_repair_exhausted"


def test_per_run_question_flood_is_rejected_before_any_frontier_write(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
    tmp_path: Path,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "flood-frontier-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="flood-frontier",
        item="status",
        content="Atlas has an unexplained operational anomaly.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)

    class FloodProvider:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            seed = request.context.trigger.evidence_handles[0]
            return SemanticTurnResponse(
                finalization=SemanticFinalization(
                    investigations=tuple(
                        _investigate(
                            focus_objects=(request.context.resolved_objects[0].handle,),
                            question=f"Why does Atlas show unexplained anomaly {index}?",
                            seed_evidence_handles=(seed,),
                        )
                        for index in range(3)
                    )
                )
            )

    outcome = SemanticLoop(
        FloodProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(evidence.evidence_id),
            RunId("flood-frontier"),
        )
    )

    assert outcome.disposition == SemanticDisposition.FAILED_TERMINAL
    assert outcome.error_code == "semantic_repair_exhausted"
    portable = export_tenant_state(
        connection_factory,
        tenant,
        tmp_path / "flood-frontier-state.jsonl.gz",
    )
    assert portable.table_rows["semantic_runs.investigations"] == 0


def test_one_finalization_can_write_memory_and_open_a_noncanonical_question(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "combined-frontier-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="combined-frontier",
        item="decision",
        content="Atlas is approved, but the recurring compliance delay has no known cause.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)

    class CombinedProvider:
        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            seed = request.context.trigger.evidence_handles[0]
            if not request.search_results:
                return SemanticTurnResponse(
                    search=SearchCall(
                        questions=(
                            "What prior Atlas compliance delays clarify this recurring cause?",
                        )
                    )
                )
            return SemanticTurnResponse(
                finalization=SemanticFinalization(
                    actions=(RememberCall(statement=f"Atlas is approved. ⟦{seed.token}⟧"),),
                    investigations=(
                        _investigate(
                            focus_objects=(request.context.resolved_objects[0].handle,),
                            question="Why does Atlas have a recurring compliance delay?",
                            seed_evidence_handles=(seed,),
                        ),
                    ),
                )
            )

    outcome = SemanticLoop(
        CombinedProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        PostgresInvestigationStore(connection_factory, clock=FrozenClock(instant)),
    ).run(
        _request(
            retrieval,
            tenant,
            viewer,
            str(evidence.evidence_id),
            RunId("combined-frontier"),
        )
    )

    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert outcome.memory_commit is not None
    assert outcome.investigation_receipt is not None
    assert len(outcome.investigation_receipt.opened_investigation_ids) == 1
    assert len(memory_ledger.current(tenant, viewer)) == 1
