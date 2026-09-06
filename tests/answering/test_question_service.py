from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from psycopg import Connection

from fyralis.answering import (
    QuestionAnsweringService,
    QuestionCitationError,
    QuestionCoverageChanged,
    QuestionRequest,
)
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentEntitlement, EntitlementCapability, EvidenceLedger
from fyralis.foundation import (
    FrozenClock,
    ObjectId,
    PrincipalContext,
    RunId,
    SourceInstanceId,
    TenantId,
)
from fyralis.memory import MemoryLedger
from fyralis.objects import ObjectRegistry
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    CandidateBackendResult,
    CandidateBackendSnapshot,
    PostgresRetrieval,
    ReconciliationCoverageInput,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    AnswerOutcome,
    AnswerSegment,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SearchCall,
    SemanticExecutionConfig,
    SemanticFinalization,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    TrustedAdmission,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import (
    bind_objects,
    commit_evidence,
    principal,
    register_object,
)
from tests.retrieval.test_document_retrieval import (
    _entitlement as document_entitlement,
)
from tests.retrieval.test_document_retrieval import _ledger as document_ledger
from tests.retrieval.test_document_retrieval import _occurrence as document_occurrence
from tests.retrieval.test_document_retrieval import _principal as document_principal


class StaticCoverage:
    def __init__(self, values: tuple[ReconciliationCoverageInput, ...] = ()) -> None:
        self.values = values

    def coverage(self, tenant_id: object, principal_context: object):  # type: ignore[no-untyped-def]
        return self.values


class LateChangingCoverage(StaticCoverage):
    def __init__(self, changed: ReconciliationCoverageInput) -> None:
        super().__init__()
        self.changed = changed
        self.calls = 0

    def coverage(self, tenant_id: object, principal_context: object):  # type: ignore[no-untyped-def]
        self.calls += 1
        return () if self.calls < 3 else (self.changed,)


class SameScopeChangingCoverage(StaticCoverage):
    def __init__(
        self,
        initial: ReconciliationCoverageInput,
        changed: ReconciliationCoverageInput,
    ) -> None:
        super().__init__((initial,))
        self.changed = changed
        self.calls = 0

    def coverage(self, tenant_id: object, principal_context: object):  # type: ignore[no-untyped-def]
        self.calls += 1
        return self.values if self.calls < 3 else (self.changed,)


class ContextAnswerProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        evidence = next(
            item for item in request.context.visible_evidence if "Atlas is approved" in item.content
        )
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                answer=AnswerOutcome(
                    segments=(
                        AnswerSegment(
                            text=f"Atlas is approved. ⟦{evidence.handle.token}⟧",
                            factual=True,
                            citation_handles=(evidence.handle,),
                        ),
                    ),
                    coverage_statement="MODEL AUTHORED COVERAGE MUST NOT BE RELEASED",
                )
            )
        )


class FirstEvidenceAnswerProvider:
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        evidence = request.context.visible_evidence[0]
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                answer=AnswerOutcome(
                    segments=(
                        AnswerSegment(
                            text="The Quasar budget is forty two million dollars.",
                            factual=True,
                            citation_handles=(evidence.handle,),
                        ),
                    ),
                    coverage_statement="ignored",
                )
            )
        )


class EmptyContextAnswerProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        assert request.context.visible_evidence == ()
        assert not request.context.unsettled_reconciliation_coverage.complete
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                answer=AnswerOutcome(
                    segments=(
                        AnswerSegment(
                            text="The issued context does not support a complete answer.",
                            factual=False,
                        ),
                    ),
                    coverage_statement="ignored",
                )
            )
        )


class SearchCoverageAnswerProvider:
    def __init__(self, hidden_text: str) -> None:
        self.hidden_text = hidden_text
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        assert self.hidden_text not in {
            item.content
            for result in request.search_results
            for item in result.results.visible_evidence
        }
        if len(self.requests) == 1:
            assert not any(
                "cannot enforce" in omission
                for omission in request.context.retrieval_coverage.omissions
            )
            return SemanticTurnResponse(
                search=SearchCall(
                    questions=("What Atlas status records were recorded before 2026-08-13?",)
                )
            )
        search = request.search_results[0]
        assert search.truncated
        assert search.information_needs[0].unavailable_pathways == ("vector",)
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                answer=AnswerOutcome(
                    segments=(
                        AnswerSegment(
                            text="The bounded Search cannot support a complete answer.",
                            factual=False,
                        ),
                    ),
                    coverage_statement="model coverage must not be released",
                )
            )
        )


class SearchDocumentAnswerProvider:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        if len(self.requests) == 1:
            assert request.context.visible_evidence == ()
            return SemanticTurnResponse(
                search=SearchCall(questions=("What is the Quasar operating budget?",))
            )
        evidence = next(
            item
            for item in request.search_results[0].results.visible_evidence
            if "forty two million" in item.content
        )
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                answer=AnswerOutcome(
                    segments=(
                        AnswerSegment(
                            text="The Quasar operating budget is forty two million dollars.",
                            factual=True,
                            citation_handles=(evidence.handle,),
                        ),
                    ),
                    coverage_statement="ignored",
                )
            )
        )


class EmptyPinnedCandidateBackend:
    def freeze_generation(
        self,
        tenant_id: TenantId,
        snapshot: RetrievalSnapshot,
    ) -> CandidateBackendSnapshot:
        del tenant_id
        return CandidateBackendSnapshot(
            generation_id="answer-search-coverage-generation",
            model_id="answer-search-coverage-model",
            model_digest="0" * 64,
            dimensions=512,
            indexed_semantic_version=snapshot.semantic_cutoff_version,
            indexed_evidence_sequence=snapshot.evidence_cutoff_sequence,
        )

    def search_candidates(
        self,
        tenant_id: TenantId,
        principal_context: PrincipalContext,
        query: str,
        snapshot: RetrievalSnapshot,
        *,
        include_historical: bool,
        required_object_ids: tuple[ObjectId, ...],
        max_candidates: int,
    ) -> CandidateBackendResult:
        del (
            tenant_id,
            principal_context,
            query,
            include_historical,
            required_object_ids,
            max_candidates,
        )
        return CandidateBackendResult(
            generation_id="answer-search-coverage-generation",
            model_id="answer-search-coverage-model",
            model_digest="0" * 64,
            evidence_cutoff_sequence=snapshot.evidence_cutoff_sequence,
            semantic_cutoff_version=snapshot.semantic_cutoff_version,
        )


class RevokeAfterFinalBootstrap:
    def __init__(self, retrieval: PostgresRetrieval, evidence: EvidenceLedger) -> None:
        self._retrieval = retrieval
        self._evidence = evidence
        self.calls = 0

    def bootstrap(self, tenant_id: TenantId, principal_context: PrincipalContext, request: object):
        context = self._retrieval.bootstrap(tenant_id, principal_context, request)  # type: ignore[arg-type]
        self.calls += 1
        if self.calls == 2:
            self._evidence.append_document_entitlement(
                tenant_id,
                SourceInstanceId("knowledge-docs"),
                "annual-plan",
                DocumentEntitlement(
                    capability=EntitlementCapability.UNAVAILABLE,
                    observed_at=datetime(2026, 8, 13, tzinfo=UTC),
                ),
                "answer-search-revoke-before-release",
            )
        return context


def test_question_service_releases_canonical_citations_and_replays_read_only(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "qa-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="qa-signals",
        item="atlas-approval",
        content="Atlas is approved.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    provider = ContextAnswerProvider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
    )
    service = QuestionAnsweringService(
        retrieval,
        loop,
        StaticCoverage(),  # type: ignore[arg-type]
        evidence_ledger,
        evidence_ledger,
    )
    request = QuestionRequest(
        tenant_id=tenant,
        question_run_id=RunId("question-service-atlas"),
        principal=viewer,
        question="Is Atlas approved?",
    )
    with connection_factory() as connection:
        before = _canonical_write_counts(connection, tenant)

    answer = service.ask(request)

    assert answer.segments[0].citations[0].evidence_id == evidence.evidence_id
    assert answer.segments[0].text == "Atlas is approved."
    assert answer.resolved_object_names == ("Atlas",)
    assert "MODEL AUTHORED" not in answer.rendered_text
    assert "⟦h_" not in answer.rendered_text
    assert "Evidence watermark" in answer.coverage_statement
    assert provider.requests[0].mutable_proposition_handles == ()
    with connection_factory() as connection:
        assert _canonical_write_counts(connection, tenant) == before
        journal_modes = connection.execute(
            "SELECT mode FROM semantic_runs.runs WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchall()
    assert journal_modes == [("question",)]

    replay = service.ask(request.model_copy(update={"snapshot": answer.snapshot}))
    assert replay.replayed
    assert replay.rendered_text == answer.rendered_text
    assert len(provider.requests) == 1


def test_question_service_fails_closed_when_coverage_changes_during_release(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "qa-late-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="qa-late-signals",
        item="atlas-approval",
        content="Atlas is approved.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    loop = SemanticLoop(
        ContextAnswerProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=clock),
    )
    changed = ReconciliationCoverageInput(
        scope_id="late-scope",
        complete=False,
        note="A reconciliation scope appeared during release.",
    )
    service = QuestionAnsweringService(  # type: ignore[arg-type]
        retrieval,
        loop,
        LateChangingCoverage(changed),
        evidence_ledger,
    )

    with pytest.raises(QuestionCoverageChanged):
        service.ask(
            QuestionRequest(
                tenant_id=tenant,
                question_run_id=RunId("question-service-late-coverage"),
                principal=viewer,
                question="Is Atlas approved?",
            )
        )


def test_question_service_fails_closed_when_visible_workflow_status_changes_in_place(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "qa-status-drift-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="qa-status-drift-signals",
        item="atlas-approval",
        content="Atlas is approved.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    loop = SemanticLoop(
        ContextAnswerProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=clock),
    )
    initial = ReconciliationCoverageInput(
        scope_id="stable-workflow-unit",
        complete=False,
        note="Visible Evidence has running semantic processing.",
    )
    changed = initial.model_copy(
        update={"note": "Visible Evidence has failed semantic processing."}
    )
    service = QuestionAnsweringService(  # type: ignore[arg-type]
        retrieval,
        loop,
        SameScopeChangingCoverage(initial, changed),
        evidence_ledger,
    )

    with pytest.raises(QuestionCoverageChanged):
        service.ask(
            QuestionRequest(
                tenant_id=tenant,
                question_run_id=RunId("question-service-workflow-status-drift"),
                principal=viewer,
                question="Is Atlas approved?",
            )
        )


def test_empty_match_keeps_visible_assimilation_incompleteness_in_trusted_coverage(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    retrieval = PostgresRetrieval(connection_factory)
    provider = EmptyContextAnswerProvider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=clock),
    )
    coverage = ReconciliationCoverageInput(
        scope_id="assimilation-visible-failed",
        complete=False,
        note=(
            "Visible Evidence has unsettled or failed semantic processing; "
            "canonical Memory derived from it may be incomplete."
        ),
    )
    service = QuestionAnsweringService(  # type: ignore[arg-type]
        retrieval,
        loop,
        StaticCoverage((coverage,)),
        evidence_ledger,
    )

    answer = service.ask(
        QuestionRequest(
            tenant_id=tenant,
            question_run_id=RunId("question-service-empty-incomplete-assimilation"),
            principal=principal(tenant),
            question="What is Atlas's approval status?",
        )
    )

    assert "No visible Evidence or Memory matched" in answer.coverage_statement
    assert "Canonical semantic processing is incomplete" in answer.coverage_statement
    assert "Visible Evidence has unsettled or failed semantic processing" in (
        answer.coverage_statement
    )
    assert len(provider.requests) == 1


def test_search_only_limitations_survive_trusted_release_without_hidden_data(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "qa-search-coverage-atlas")
    for index in range(8):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="qa-search-coverage",
            item=f"atlas-status-{index}",
            content=f"Atlas status record {index} was recorded for review.",
        )
        bind_objects(object_registry, evidence, (atlas,), viewer)
    hidden_text = "HIDDEN LEGAL Atlas STATUS MUST NEVER APPEAR"
    hidden = commit_evidence(
        evidence_ledger,
        tenant,
        source="qa-search-coverage",
        item="atlas-status-hidden",
        content=hidden_text,
        compartments=frozenset({"legal"}),
    )
    bind_objects(object_registry, hidden, (atlas,), principal(tenant, "legal"))
    retrieval = PostgresRetrieval(
        connection_factory,
        candidate_backend=EmptyPinnedCandidateBackend(),
    )
    provider = SearchCoverageAnswerProvider(hidden_text)
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, object_registry),
        memory_ledger,
        PostgresRunJournal(connection_factory, clock=clock),
    )
    service = QuestionAnsweringService(
        retrieval,
        loop,
        StaticCoverage(),  # type: ignore[arg-type]
        evidence_ledger,
    )

    request = QuestionRequest(
        tenant_id=tenant,
        question_run_id=RunId("question-search-only-coverage"),
        principal=viewer,
        question="What is the Zephyr anomaly?",
        config=SemanticExecutionConfig(
            max_search_rounds=1,
            search_max_results=2,
            search_max_characters=20_000,
        ),
    )
    answer = service.ask(request)

    assert "pinned vector backend cannot enforce" in answer.coverage_statement
    assert "Search pathways unavailable at the frozen snapshot: vector" in (
        answer.coverage_statement
    )
    assert "Search results were truncated" in answer.coverage_statement
    assert "No visible Evidence or Memory matched" not in answer.coverage_statement
    assert hidden_text not in answer.rendered_text
    assert "model coverage" not in answer.rendered_text
    replay = service.ask(request.model_copy(update={"snapshot": answer.snapshot}))
    assert replay.replayed
    assert replay.rendered_text == answer.rendered_text
    assert len(provider.requests) == 2


def test_search_only_document_citation_is_rechecked_after_final_snapshot_validation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    evidence_ledger = document_ledger(connection_factory, tenant)
    evidence_ledger.append_document_revision(
        normalize_document(document_occurrence(tenant, document_entitlement("reader"))),
        "answering-search-document-r1",
    )
    viewer = document_principal(tenant, "reader")
    objects = ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    provider = SearchDocumentAnswerProvider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, objects),
        memory,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
    )
    bootstrapper = RevokeAfterFinalBootstrap(retrieval, evidence_ledger)
    service = QuestionAnsweringService(  # type: ignore[arg-type]
        bootstrapper,
        loop,
        StaticCoverage(),
        evidence_ledger,
        evidence_ledger,
    )

    with pytest.raises(QuestionCitationError, match="became absent or inaccessible"):
        service.ask(
            QuestionRequest(
                tenant_id=tenant,
                question_run_id=RunId("question-search-document-revocation"),
                principal=viewer,
                question="What is the Zephyr anomaly?",
            )
        )

    assert len(provider.requests) == 2
    assert bootstrapper.calls == 2


def test_state_support_citation_is_rechecked_after_final_snapshot_validation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    evidence_ledger = document_ledger(connection_factory, tenant)
    receipt = evidence_ledger.append_document_revision(
        normalize_document(document_occurrence(tenant, document_entitlement("reader"))),
        "answering-state-document-r1",
    )
    support = receipt.inserted_evidence[0]
    viewer = document_principal(tenant, "reader")
    objects = ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))
    quasar = register_object(objects, tenant, "Quasar", "state-answer-quasar")
    bind_objects(objects, support, (quasar,), viewer)
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    state_store = PostgresObjectLocalStateStore(
        connection_factory,
        clock=FrozenClock(instant),
    )
    state_context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("question-state-support-seed"),
            trigger_evidence_id=support.evidence_id,
        ),
    )

    # Seed preserved historical State directly: this test covers citation revocation,
    # not fresh ADD authority from an untyped document section.
    PostgresRunJournal(connection_factory, clock=FrozenClock(instant)).begin_or_load(
        SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=state_context.snapshot.scope_id,
            principal=viewer,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            context=state_context,
        )
    )
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="add",
        dimension="operating budget",
        entry_id="quasar-historical-budget",
        entry_version=1,
        entry_version_id="quasar-historical-budget-v1",
        statement="Quasar's current operating budget is forty two million dollars.",
        basis_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(quasar.object_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )
    effect = make_object_local_state_entry_effect(
        effect_ordinal=1,
        object_id=quasar.object_id,
        expected_object_version=quasar.object_version,
        expected_state_version=0,
        expected_prior_effect_digest=None,
        supporting_evidence_ids=(support.evidence_id,),
        grounded_object_ids=(quasar.object_id,),
        entry_mutations=(mutation,),
        active_entry_version_ids=(mutation.entry_version_id,),
        access_scope_digest=state_context.snapshot.access_scope_digest,
        formation_context=ObjectLocalStateFormationContext(
            turn_request_digest="1" * 64,
            model_evidence_ids=(support.evidence_id,),
            trigger_evidence_ids=(support.evidence_id,),
        ),
    )
    state_store.apply_effects(tenant, state_context.snapshot.scope_id, viewer, (effect,))

    class StateAnswerProvider:
        def __init__(self) -> None:
            self.requests: list[SemanticTurnRequest] = []

        def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
            self.requests.append(request)
            support_handles = request.object_local_states[0].entries[0].supporting_evidence_handles
            return SemanticTurnResponse(
                finalization=SemanticFinalization(
                    answer=AnswerOutcome(
                        segments=(
                            AnswerSegment(
                                text=(
                                    "Quasar's current operating budget is forty two million "
                                    "dollars."
                                ),
                                factual=True,
                                citation_handles=support_handles,
                            ),
                        ),
                        coverage_statement="ignored",
                    )
                )
            )

    provider = StateAnswerProvider()
    loop = SemanticLoop(
        provider,
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, objects),
        memory,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=state_store,
    )
    bootstrapper = RevokeAfterFinalBootstrap(retrieval, evidence_ledger)
    service = QuestionAnsweringService(  # type: ignore[arg-type]
        bootstrapper,
        loop,
        StaticCoverage(),
        evidence_ledger,
        evidence_ledger,
    )

    with pytest.raises(QuestionCitationError, match="became absent or inaccessible"):
        service.ask(
            QuestionRequest(
                tenant_id=tenant,
                question_run_id=RunId("question-state-support-revocation"),
                principal=viewer,
                question="What is Quasar's current operating budget?",
            )
        )

    assert len(provider.requests) == 1
    assert provider.requests[0].object_local_states
    assert bootstrapper.calls == 2


def test_question_service_releases_exact_document_section_citations(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    evidence_ledger = document_ledger(connection_factory, tenant)
    evidence_ledger.append_document_revision(
        normalize_document(document_occurrence(tenant, document_entitlement("reader"))),
        "answering-document-r1",
    )
    viewer = document_principal(tenant, "reader")
    objects = ObjectRegistry(connection_factory, evidence_ledger, clock=FrozenClock(instant))
    memory = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    retrieval = PostgresRetrieval(connection_factory)
    loop = SemanticLoop(
        FirstEvidenceAnswerProvider(),
        retrieval,
        retrieval,
        TrustedAdmission(evidence_ledger, objects),
        memory,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
    )
    service = QuestionAnsweringService(
        retrieval,
        loop,
        StaticCoverage(),  # type: ignore[arg-type]
        evidence_ledger,
        evidence_ledger,
    )

    answer = service.ask(
        QuestionRequest(
            tenant_id=tenant,
            question_run_id=RunId("question-document-citation"),
            principal=viewer,
            question="What is the Quasar operating budget?",
        )
    )

    citation = answer.segments[0].citations[0]
    assert citation.document_title == "Annual Plan"
    assert citation.document_revision_key == "r1"
    assert citation.section_ordinal == 1
    assert citation.heading_path == ("Finance",)
    assert "Annual Plan, Finance; section 1" in answer.rendered_text


def _canonical_write_counts(
    connection: Connection[tuple[object, ...]], tenant: TenantId
) -> tuple[int, int]:
    evidence_count = connection.execute(
        "SELECT count(*) FROM evidence.items WHERE tenant_id = %s", (str(tenant),)
    ).fetchone()
    memory_count = connection.execute(
        "SELECT count(*) FROM memory.propositions WHERE tenant_id = %s", (str(tenant),)
    ).fetchone()
    assert evidence_count is not None and memory_count is not None
    return int(evidence_count[0]), int(memory_count[0])
