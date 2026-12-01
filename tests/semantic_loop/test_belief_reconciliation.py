from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    InformationNeedCoverage,
    InformationNeedResult,
    ReconciliationCoverage,
    RetrievalBudget,
    RetrievalSnapshot,
    SearchAnchorSet,
    SearchRequest,
    SearchResultBundle,
)
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    InvestigationAssessment,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationBeliefContext,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSemanticModel,
    ReconciliationSignalType,
    ReconciliationSource,
    RemovedBelief,
    compile_reconciliation,
    reconciliation_request,
)
from fyralis.semantic_loop.errors import SemanticModelPreflightError
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
)
from fyralis.semantic_loop.prompts import compact_search_results
from fyralis.semantic_loop.tools import InvestigateCall, SearchCall
from fyralis.semantic_loop.types import (
    ActivatedInvestigation,
    ContinueInvestigationCall,
    InvestigationActivationRoute,
    InvestigationHandle,
    NoChangeCall,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    RunCapability,
    RunMode,
    SemanticInformationNeed,
    SemanticIssue,
    SemanticPhase,
    SemanticRepairScope,
    SemanticSearchContext,
    SemanticSearchRequest,
    SemanticSearchResult,
    SemanticToolName,
    SemanticTurnRequest,
    SemanticTurnResponse,
)

NOW = datetime(2026, 9, 2, tzinfo=UTC)


def test_reconciliation_selected_turn_does_not_claim_inline_search_support() -> None:
    class UnexpectedFallback:
        def supports_inline_search(self, request: SemanticTurnRequest) -> bool:
            del request
            return True

    model = ReconciliationSemanticModel(object(), UnexpectedFallback())  # type: ignore[arg-type]
    request = SemanticTurnRequest.model_construct(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        repair_scope=None,
        required_state_review_entry_handles=(),
    )

    assert not model.supports_inline_search(request)
    with pytest.raises(
        SemanticModelPreflightError,
        match="reconciliation_inline_search_unsupported",
    ):
        model.deliberate_with_search(
            request,
            lambda _: pytest.fail("must not Search"),
            lambda: request,
        )


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


SOURCE = _handle(HandleKind.SOURCE_INSTANCE, "jira")
ATLAS = _handle(HandleKind.OBJECT, "atlas")
ALICE = _handle(HandleKind.OBJECT, "alice")
BEACON = _handle(HandleKind.OBJECT, "beacon")
E1 = _handle(HandleKind.EVIDENCE, "e1")
E2 = _handle(HandleKind.EVIDENCE, "e2")
E3 = _handle(HandleKind.EVIDENCE, "e3")
SEARCH_SOURCE = _handle(HandleKind.SOURCE_INSTANCE, "security-review")
B1 = ObjectLocalStateEntryHandle(token="belief-1")
SIGNAL_TYPE = "issue_tracker.issue.fields.description"


def _request(
    *,
    write_scope: str = "direct",
    with_belief: bool = True,
    triggers: tuple[RunHandle, ...] = (E2,),
) -> BeliefReconciliationRequest:
    beliefs = (
        (
            ReconciliationBeliefContext(
                belief=B1,
                topic="execution status",
                lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                statement="Atlas is currently queued.",
            ),
        )
        if with_belief
        else ()
    )
    return BeliefReconciliationRequest(
        signal_type_catalog_version="test-v1",
        signal_types=(
            ReconciliationSignalType(
                signal_type=SIGNAL_TYPE,
                description="A Jira issue description.",
            ),
        ),
        sources=(
            ReconciliationSource(
                handle=SOURCE,
                source_type="issue_tracker",
                semantic_role="Project workflow records.",
                authority_notes="Authoritative for workflow status.",
                freshness_notes="Source timestamps are event time.",
            ),
        ),
        evidence=(
            ReconciliationEvidence(
                handle=E1,
                content="Alice moves Atlas to queued.",
                source_handle=SOURCE,
                signal_type=SIGNAL_TYPE,
                recorded_at=NOW,
                source_item_key="ATLAS-1",
                revision_key="1",
                bound_object_handles=(ATLAS, ALICE),
            ),
            ReconciliationEvidence(
                handle=E2,
                content="Alice moves Atlas to blocked.",
                source_handle=SOURCE,
                signal_type=SIGNAL_TYPE,
                recorded_at=NOW,
                source_item_key="ATLAS-1",
                revision_key="2",
                predecessor_revision_key="1",
                bound_object_handles=(ATLAS, ALICE),
            ),
        ),
        trigger_evidence_handles=triggers,
        object_catalog=(
            ReconciliationIssuedObject(
                object=ATLAS,
                kind="project",
                canonical_name="Atlas",
            ),
            ReconciliationIssuedObject(
                object=ALICE,
                kind="person",
                canonical_name="Alice",
            ),
        ),
        objects=(
            ReconciliationObjectContext(
                object=ATLAS,
                kind="project",
                canonical_name="Atlas",
                write_scope=write_scope,  # type: ignore[arg-type]
                beliefs=beliefs,
            ),
        ),
        company_timeline_cutoff=NOW,
    )


@pytest.mark.parametrize("scope", ["direct", "affected_existing"])
def test_compile_new_belief_to_add(scope) -> None:
    request = _request(with_belief=False, write_scope=scope)
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic="execution status",
                        statement="Atlas is currently blocked.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    response = compile_reconciliation(request, output)

    call = response.calls[0]
    assert call.tool == "update_object_state"
    assert call.object == ATLAS  # type: ignore[union-attr]
    assert call.add[0].dimension == "execution status"  # type: ignore[union-attr]
    assert call.add[0].lifecycle == ObjectLocalStateLifecycle.CONTINUOUS  # type: ignore[union-attr]


def test_compile_changed_existing_belief_to_revision() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=B1,
                        topic="execution status",
                        lifecycle=None,
                        statement="Atlas is currently blocked after leaving the queue.",
                        retains_existing_meaning=True,
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    response = compile_reconciliation(_request(), output)

    call = response.calls[0]
    assert call.revise[0].entry == B1  # type: ignore[union-attr]
    assert (  # type: ignore[union-attr]
        call.revise[0].support_mode == ObjectLocalStateRevisionSupportMode.EXTEND
    )


def test_compile_identical_existing_belief_to_support() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=B1,
                        topic="execution status",
                        lifecycle=None,
                        statement="Atlas is currently queued.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    response = compile_reconciliation(_request(), output)

    call = response.calls[0]
    assert call.support[0].entry == B1  # type: ignore[union-attr]
    assert call.support[0].evidence_handle == E2  # type: ignore[union-attr]
    assert not call.revise  # type: ignore[union-attr]


def test_compile_identical_support_drops_same_source_lineage_to_no_change() -> None:
    request = _request()
    current = request.objects[0].beliefs[0].model_copy(update={"basis_evidence_handles": (E1,)})
    request = request.model_copy(
        update={"objects": (request.objects[0].model_copy(update={"beliefs": (current,)}),)}
    )
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=B1,
                        topic="execution status",
                        lifecycle=None,
                        statement="Atlas is currently queued.",
                        basis_evidence_handles=(E1, E2),
                    ),
                ),
            ),
        ),
    )

    response = compile_reconciliation(request, output)

    assert len(response.calls) == 1
    assert isinstance(response.calls[0], NoChangeCall)


def test_compile_explicit_removal_to_close() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                remove=(
                    RemovedBelief(
                        belief=B1,
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason="Atlas is no longer queued because work completed.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    response = compile_reconciliation(_request(), output)

    call = response.calls[0]
    assert call.close[0].entry == B1  # type: ignore[union-attr]
    assert call.close[0].disposition == ObjectLocalStateCloseDisposition.RESOLVED  # type: ignore[union-attr]


def test_compile_complete_no_change_accounting() -> None:
    response = compile_reconciliation(
        _request(),
        BeliefReconciliationOutput(no_change_evidence_handles=(E2,)),
    )

    assert isinstance(response.calls[0], NoChangeCall)


def test_compile_investigation_only_without_terminal_no_change_call() -> None:
    request = _request(with_belief=False).model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            )
        }
    )
    output = BeliefReconciliationOutput(
        open_investigations=(
            InvestigateCall(
                focus_objects=(ATLAS,),
                question="Will the unresolved security dependency block Atlas delivery?",
                materiality="The answer determines whether Atlas can meet its delivery commitment.",
                resolution_need="An authoritative security approval or rejection.",
                seed_evidence_handles=(E2,),
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="open",
            reason="The unresolved security dependency warrants one specific question.",
        ),
        no_change_evidence_handles=(E2,),
    )

    response = compile_reconciliation(request, output)

    assert [call.tool for call in response.calls] == ["open_investigation"]


def test_compile_does_not_require_investigation_assessment_when_opening_is_allowed() -> None:
    request = _request(with_belief=False).model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            )
        }
    )

    response = compile_reconciliation(request, BeliefReconciliationOutput())
    assert [call.tool for call in response.calls] == ["no_change"]


def test_compile_rejects_incoherent_open_and_none_assessments() -> None:
    request = _request(with_belief=False).model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            )
        }
    )
    opening = InvestigateCall(
        focus_objects=(ATLAS,),
        question="Will the unresolved security dependency block Atlas delivery?",
        materiality="The answer determines whether Atlas can meet its delivery commitment.",
        resolution_need="An authoritative security approval or rejection.",
        seed_evidence_handles=(E2,),
    )

    with pytest.raises(ValueError, match="assessment"):
        compile_reconciliation(
            request,
            BeliefReconciliationOutput(
                investigation_assessment=InvestigationAssessment(
                    disposition="open",
                    reason="One consequential question remains.",
                ),
                no_change_evidence_handles=(E2,),
            ),
        )
    with pytest.raises(ValueError, match="assessment"):
        compile_reconciliation(
            request,
            BeliefReconciliationOutput(
                open_investigations=(opening,),
                investigation_assessment=InvestigationAssessment(
                    disposition="none",
                    reason="No question warrants working memory.",
                ),
                no_change_evidence_handles=(E2,),
            ),
        )


def test_compile_accepts_covered_existing_without_mutating_it() -> None:
    investigation = ActivatedInvestigation(
        handle=InvestigationHandle(token="investigation-covered"),
        focus_object_handles=(ATLAS,),
        question="Will security approval block Atlas delivery?",
        materiality="The blocker changes the delivery commitment.",
        resolution_need="An authoritative security decision.",
        created_at=NOW,
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=(E2,),
        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
    )
    request = _request(with_belief=False).model_copy(
        update={
            "activated_investigations": (investigation,),
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            ),
        }
    )

    response = compile_reconciliation(
        request,
        BeliefReconciliationOutput(
            investigation_assessment=InvestigationAssessment(
                disposition="covered_existing",
                reason="The issued Investigation already covers the same resolution need.",
                covered_investigation=investigation.handle,
            ),
            no_change_evidence_handles=(E2,),
        ),
    )

    assert response.calls == (NoChangeCall(reason="No cited State or Goal change was proposed."),)


def test_compile_search_is_exclusive_and_bounded() -> None:
    request = _request().model_copy(
        update={
            "allowed_tools": (
                SemanticToolName.SEARCH_MEMORY,
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.NO_CHANGE,
            ),
            "max_questions_per_search": 2,
            "remaining_search_rounds": 1,
        }
    )

    response = compile_reconciliation(
        request,
        BeliefReconciliationOutput(
            search_questions=("What authoritative decision governs Atlas security approval?",)
        ),
    )

    assert response.calls == (
        SearchCall(questions=("What authoritative decision governs Atlas security approval?",)),
    )


def test_compile_orders_state_opening_and_activated_decision_deterministically() -> None:
    investigation = ActivatedInvestigation(
        handle=InvestigationHandle(token="investigation-1"),
        focus_object_handles=(ATLAS,),
        question="Why is Atlas blocked?",
        materiality="The blocker changes the delivery commitment.",
        resolution_need="An authoritative dependency record.",
        created_at=NOW,
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=(E2,),
        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
    )
    request = _request(with_belief=False).model_copy(
        update={
            "activated_investigations": (investigation,),
            "allowed_tools": (
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.CONTINUE_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            ),
        }
    )
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic="execution status",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement="Atlas is blocked by an unresolved security dependency.",
                        admission_path="existing_consequence",
                        consequence="The dependency prevents Atlas from proceeding.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
        open_investigations=(
            InvestigateCall(
                focus_objects=(ATLAS,),
                question="When will security decide the Atlas dependency?",
                materiality="The answer determines the Atlas delivery date.",
                resolution_need="An authoritative security decision date.",
                seed_evidence_handles=(E2,),
            ),
        ),
        investigation_decisions=(
            ContinueInvestigationCall(
                investigation=investigation.handle,
                reason="New Evidence confirms the blocker but not its cause.",
                evidence_handles=(E2,),
                working_state="Atlas remains blocked on security.",
                next_needed="The authoritative security decision.",
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="open",
            reason="A distinct security decision-date question remains unresolved.",
        ),
    )

    response = compile_reconciliation(request, output)

    assert [call.tool for call in response.calls] == [
        "update_object_state",
        "open_investigation",
        "continue_investigation",
    ]


def test_compile_accepts_uncited_trigger_but_rejects_foreign_legacy_handle() -> None:
    response = compile_reconciliation(_request(), BeliefReconciliationOutput())
    assert [call.tool for call in response.calls] == ["no_change"]
    with pytest.raises(ValueError, match="only trigger Evidence"):
        compile_reconciliation(
            _request(), BeliefReconciliationOutput(no_change_evidence_handles=(E1,))
        )


def test_compile_rejects_duplicate_new_topic() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic=" Execution   Status ",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement="Atlas remains queued.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    with pytest.raises(ValueError, match="duplicate active belief topic"):
        compile_reconciliation(_request(), output)


def test_compile_enforces_write_scopes() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=B1,
                        topic="execution status",
                        lifecycle=None,
                        statement="Atlas is blocked.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    with pytest.raises(ValueError, match="may only remove"):
        compile_reconciliation(_request(write_scope="referenced_close_only"), output)
    with pytest.raises(ValueError, match="cannot be reconciled"):
        compile_reconciliation(_request(write_scope="visible_support_only"), output)


def test_compile_derives_stable_question_for_existing_belief() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=B1,
                        topic=None,
                        lifecycle=None,
                        statement="Atlas is blocked.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    response = compile_reconciliation(_request(), output)

    assert response.calls[0].revise[0].entry == B1  # type: ignore[union-attr]
    assert response.calls[0].revise[0].statement == "Atlas is blocked."  # type: ignore[union-attr]


def test_contract_rejects_existing_belief_lifecycle_change() -> None:
    with pytest.raises(ValidationError, match="cannot change lifecycle"):
        ReconciledBelief(
            belief=B1,
            topic="execution status",
            lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
            statement="Atlas is queued.",
            basis_evidence_handles=(E2,),
        )


def test_compile_rejects_existing_belief_topic_drift() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                beliefs=(
                    ReconciledBelief(
                        belief=B1,
                        topic="enterprise pipeline",
                        lifecycle=None,
                        statement="Atlas has three enterprise pipeline opportunities.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
    )

    with pytest.raises(ValueError, match="existing belief topic changed"):
        compile_reconciliation(_request(), output)


def test_request_requires_exact_source_descriptor_coverage() -> None:
    base = _request()
    data = base.model_dump(mode="python")
    extra_source = ReconciliationSource(
        handle=SEARCH_SOURCE,
        source_type="security_review",
        semantic_role="Formal Security decisions.",
        authority_notes="Authoritative for Security approval.",
        freshness_notes="Decision time is event time.",
    )

    for sources in ((), (*base.sources, extra_source)):
        data["sources"] = sources
        with pytest.raises(ValidationError, match="Sources must exactly cover visible Evidence"):
            BeliefReconciliationRequest.model_validate(data)


@pytest.mark.parametrize(
    ("run_mode", "bootstrap_mode"),
    (
        (RunMode.ASSIMILATE, BootstrapMode.ASSIMILATION),
        (RunMode.RECONCILE, BootstrapMode.RECONCILIATION),
    ),
)
def test_reconciliation_request_projects_state_only_assimilation_and_source_revision(
    run_mode: RunMode,
    bootstrap_mode: BootstrapMode,
) -> None:
    predecessor = (
        ContextEvidence(
            handle=E1,
            content="Alice moves Atlas to queued.",
            source_handle=SOURCE,
            source_locator="jira://ATLAS-1/1",
            signal_type=SIGNAL_TYPE,
            recorded_at=NOW,
            source_updated_at=NOW,
            source_item_key="ATLAS-1",
            revision_key="1",
            bound_object_handles=(ATLAS, ALICE),
        )
        if run_mode == RunMode.RECONCILE
        else None
    )
    snapshot = RetrievalSnapshot(
        scope_id=RunId("reconciliation-request"),
        frozen_at=NOW,
        evidence_cutoff_sequence=2,
        semantic_cutoff_version=0,
        object_cutoff_version=0,
        binding_cutoff_sequence=0,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    turn = SemanticTurnRequest(
        mode=run_mode,
        phase=SemanticPhase.FINALIZATION,
        capabilities=frozenset({RunCapability.OBJECT_STATE}),
        instructions="Maintain current Object beliefs.",
        context=ContextBundle(
            tenant_id=TenantId("tenant-a"),
            mode=bootstrap_mode,
            snapshot=snapshot,
            trigger=ContextTrigger(
                mode=bootstrap_mode,
                evidence_handles=(E2,),
                previous_evidence_handle=(E1 if predecessor is not None else None),
            ),
            resolved_objects=(
                ContextObject(handle=ATLAS, kind="project", canonical_name="Atlas"),
                ContextObject(handle=ALICE, kind="person", canonical_name="Alice"),
            ),
            source_context=(
                ContextSource(
                    handle=SOURCE,
                    source_type="issue_tracker",
                    semantic_role="Project workflow records.",
                    authority_notes="Authoritative for status.",
                    freshness_notes="Source time is event time.",
                    descriptor_version=1,
                ),
            ),
            current_propositions=(),
            historical_predecessors=(),
            directly_affected_propositions=(),
            counterevidence_candidates=(),
            visible_evidence=(
                *((predecessor,) if predecessor is not None else ()),
                ContextEvidence(
                    handle=E2,
                    content="Alice moves Atlas to blocked.",
                    source_handle=SOURCE,
                    source_locator="jira://ATLAS-1/2",
                    surface="Atlas project board",
                    parent_item_id="parent-comment",
                    signal_type=SIGNAL_TYPE,
                    recorded_at=NOW,
                    source_updated_at=NOW,
                    source_item_key="ATLAS-1",
                    revision_key="2",
                    predecessor_revision_key="1",
                    bound_object_handles=(ATLAS, ALICE),
                ),
            ),
            unsettled_reconciliation_coverage=ReconciliationCoverage(note="Nothing pending."),
            retrieval_coverage=CoverageLimitations(
                searched_sources=(),
                evidence_cutoff_sequence=2,
                semantic_cutoff_version=0,
                object_cutoff_version=0,
                binding_cutoff_sequence=0,
                access_policy_version=1,
                access_scope_digest="0" * 64,
            ),
            budget_report=BudgetReport(
                max_results=20,
                max_characters=20_000,
                consumed_results=1,
                consumed_characters=30,
            ),
            why_retrieved=(),
        ),
        model_evidence_handles=(
            *((E1,) if predecessor is not None else ()),
            E2,
        ),
        allowed_tools=(SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.NO_CHANGE),
        object_local_states=(
            ObjectLocalStateContext(
                object_handle=ATLAS,
                entries=(
                    ObjectLocalStateEntryContext(
                        entry=B1,
                        dimension="execution status",
                        statement="Atlas is currently queued.",
                        support_evidence_count=8,
                    ),
                ),
            ),
        ),
        object_state_target_handles=(ATLAS,),
        remaining_search_rounds=0,
    )

    request = reconciliation_request(turn)

    assert request.trigger_evidence_handles == (E2,)
    assert tuple(item.canonical_name for item in request.object_catalog) == ("Atlas", "Alice")
    assert request.objects[0].beliefs[0].belief == B1
    assert request.objects[0].beliefs[0].support_evidence_count == 8
    assert request.evidence[-1].source_item_key == "ATLAS-1"
    assert request.evidence[-1].surface == "Atlas project board"
    assert request.evidence[-1].parent_item_id == "parent-comment"
    from fyralis.providers.codex_cli import _belief_reconciliation_payload

    evidence_packet = _belief_reconciliation_payload(request)["evidence"]
    assert evidence_packet[-1]["surface"] == "Atlas project board"
    assert evidence_packet[-1]["parent_item_id"] == "parent-comment"
    assert request.trigger_evidence_handles == (E2,)

    class Reconciler:
        def reconcile_beliefs(
            self, projected: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            return BeliefReconciliationOutput(
                objects=(
                    ReconciledObject(
                        object=ATLAS,
                        beliefs=(
                            ReconciledBelief(
                                belief=B1,
                                topic="execution status",
                                lifecycle=None,
                                statement="Atlas is currently blocked.",
                                basis_evidence_handles=projected.trigger_evidence_handles,
                            ),
                        ),
                    ),
                )
            )

    class Fallback:
        called = False

        def deliberate(self, value: SemanticTurnRequest) -> SemanticTurnResponse:
            del value
            self.called = True
            return SemanticTurnResponse(calls=(NoChangeCall(reason="Fallback control."),))

    fallback = Fallback()
    response = ReconciliationSemanticModel(Reconciler(), fallback).deliberate(turn)
    assert response.calls[0].tool == "update_object_state"
    assert not fallback.called

    search_request = SemanticSearchRequest(
        questions=("What authoritative record governs Atlas security approval?",)
    )
    searched = turn.model_copy(
        update={
            "prior_searches": (search_request,),
            "search_results": (
                SemanticSearchResult(
                    ordinal=1,
                    request=search_request,
                    results=SemanticSearchContext(
                        source_context=(
                            ContextSource(
                                handle=SEARCH_SOURCE,
                                source_type="security_review",
                                semantic_role="Formal Security decisions.",
                                authority_notes="Authoritative for Security approval.",
                                freshness_notes="Decision time is event time.",
                                descriptor_version=1,
                            ),
                        ),
                        visible_evidence=(
                            ContextEvidence(
                                handle=E3,
                                content="Security formally blocks Atlas pending remediation.",
                                source_handle=SEARCH_SOURCE,
                                source_locator="security://atlas/decision",
                                signal_type=SIGNAL_TYPE,
                                recorded_at=NOW,
                                source_updated_at=NOW,
                                bound_object_handles=(ATLAS,),
                            ),
                        ),
                    ),
                    information_needs=(
                        SemanticInformationNeed(
                            ordinal=1,
                            question=search_request.questions[0],
                            relevant_handles=(E3,),
                            programs_attempted=1,
                        ),
                    ),
                    result_count=1,
                    new_result_count=1,
                    searched_source_handles=(SEARCH_SOURCE,),
                ),
            ),
            "model_evidence_handles": (*turn.model_evidence_handles, E3),
        }
    )

    searched_request = reconciliation_request(searched)

    assert searched_request.evidence[-1].handle == E3
    assert searched_request.sources[-1].handle == SEARCH_SOURCE

    repeated = turn.model_copy(
        update={
            "prior_searches": (search_request,),
            "search_results": (
                SemanticSearchResult(
                    ordinal=1,
                    request=search_request,
                    results=SemanticSearchContext(
                        resolved_objects=(
                            ContextObject(
                                handle=BEACON,
                                kind="vendor",
                                canonical_name="Beacon",
                            ),
                        ),
                        visible_evidence=(
                            turn.context.visible_evidence[-1].model_copy(
                                update={"bound_object_handles": (BEACON,)}
                            ),
                        ),
                    ),
                    information_needs=(
                        SemanticInformationNeed(
                            ordinal=1,
                            question=search_request.questions[0],
                            relevant_handles=(E2,),
                            programs_attempted=1,
                        ),
                    ),
                    result_count=1,
                    new_result_count=0,
                ),
            ),
        }
    )

    repeated_request = reconciliation_request(repeated)
    repeated_evidence = next(item for item in repeated_request.evidence if item.handle == E2)
    assert repeated_evidence.bound_object_handles == tuple(sorted((ATLAS, ALICE, BEACON), key=str))

    conflicting = repeated.model_copy(
        update={
            "search_results": (
                repeated.search_results[0].model_copy(
                    update={
                        "results": repeated.search_results[0].results.model_copy(
                            update={
                                "visible_evidence": (
                                    turn.context.visible_evidence[-1].model_copy(
                                        update={"content": "Conflicting content."}
                                    ),
                                )
                            }
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="conflicting Evidence context"):
        reconciliation_request(conflicting)

    search_context = turn.context.model_copy(
        update={
            "resolved_objects": (
                *turn.context.resolved_objects,
                ContextObject(handle=BEACON, kind="vendor", canonical_name="Beacon"),
            ),
            "source_context": turn.context.source_context,
            "visible_evidence": (
                *turn.context.visible_evidence[:-1],
                turn.context.visible_evidence[-1].model_copy(
                    update={"bound_object_handles": (BEACON,)}
                ),
            ),
            "evidence_candidates": (E2,),
            "budget_report": BudgetReport(
                max_results=4,
                max_characters=4_000,
                consumed_results=1,
                consumed_characters=30,
            ),
        }
    )
    raw_search_request = SearchRequest(
        questions=search_request.questions,
        snapshot=snapshot,
        anchors=SearchAnchorSet(mode=bootstrap_mode),
        budget=RetrievalBudget(max_results=4, max_characters=4_000),
    )
    raw_search = SearchResultBundle(
        request=raw_search_request,
        results=search_context,
        information_needs=(
            InformationNeedResult(
                need_id="need-1",
                ordinal=1,
                question=search_request.questions[0],
                relevant_handles=(E2,),
                coverage=InformationNeedCoverage(programs_attempted=1),
            ),
        ),
        plan_digest="0" * 64,
        result_count=1,
        searched_sources=(),
        cutoff=snapshot,
        coverage_limitations=search_context.retrieval_coverage,
        why_retrieved=(),
        budget_consumed=search_context.budget_report,
    )

    compact = compact_search_results(
        turn.context,
        (raw_search,),
        initially_visible_evidence_handles=turn.model_evidence_handles,
    )[0]

    assert compact.new_result_count == 0
    assert compact.results.evidence_candidates == ()
    assert compact.results.visible_evidence[0].bound_object_handles == tuple(
        sorted((ATLAS, ALICE, BEACON), key=str)
    )

    repair_turn = turn.model_copy(
        update={
            "phase": SemanticPhase.SEMANTIC_REPAIR,
            "allowed_tools": (SemanticToolName.NO_CHANGE,),
            "repair_scope": SemanticRepairScope(
                original_ordinals=(1,),
                invalid_calls=(response.calls[0],),
                issues=(SemanticIssue(code="invalid_object_state_update"),),
                allowed_replacement_tools=(SemanticToolName.NO_CHANGE,),
            ),
        }
    )

    class DropInvalidEffect:
        def reconcile_beliefs(
            self, projected: BeliefReconciliationRequest
        ) -> BeliefReconciliationOutput:
            raise AssertionError("semantic repair must not use the belief projection")

    repaired = ReconciliationSemanticModel(DropInvalidEffect(), fallback).deliberate(repair_turn)

    assert repaired.calls == (NoChangeCall(reason="Fallback control."),)
    assert fallback.called


def test_valid_operation_takes_precedence_over_redundant_no_change_label() -> None:
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=ATLAS,
                remove=(
                    RemovedBelief(
                        belief=B1,
                        disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                        reason="Atlas work completed.",
                        basis_evidence_handles=(E2,),
                    ),
                ),
            ),
        ),
        no_change_evidence_handles=(E2,),
    )
    response = compile_reconciliation(_request(), output)
    assert len(response.calls) == 1
    assert response.calls[0].close[0].entry == B1
    # Accounting normalization must not erase a proposed operation or fabricate a no-change act.
    assert not isinstance(response.calls[0], NoChangeCall)
