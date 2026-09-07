"""Composed State/Learning/answer gate, using disposable PostgreSQL and scripted prose."""

import pytest

from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.foundation import FrozenClock, ObjectId, RunId
from fyralis.objects import ObjectKind
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    PostgresInvestigationStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.learning import (
    LearningStateEntryVersion,
    LearningTrajectory,
    PostgresLearningStateWriter,
)
from fyralis.semantic_loop.runtime import (
    _ExecutionState,
    _recombine_repair,
    _SemanticRepairNeeded,
    _StructuralResponse,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningProposal,
    LearningSeedProposal,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    validate_learning_basis,
)
from tests.retrieval.conftest import register_object
from tests.semantic_loop.test_question_comparison_coverage import QUESTION, _seed_cases


def _cases():
    return tuple(
        LearningTrajectory(
            trajectory_id=f"case-{i}",
            episode_id=f"object:{i}",
            access_scope_digest="0" * 64,
            entries=tuple(
                LearningStateEntryVersion(
                    object_id=ObjectId(f"object-{i}"),
                    state_version=1,
                    state_effect_digest="1" * 64,
                    entry_version_id=f"{i}-{dimension}",
                    dimension=dimension,
                    statement=f"{dimension} fact.",
                )
                for dimension in ("duration", "ownership", "unrelated-deployment")
            ),
        )
        for i in range(3)
    )


def _proposal(basis):
    return LearningHypothesisOutput(
        decision="learned_belief",
        reason="A bounded comparison.",
        grounding_trajectory_ids=("case-0", "case-1"),
        falsification_trajectory_ids=("case-1",),
        basis_entry_version_ids=basis,
        proposal=LearningProposal(
            text="A limited observational association.", dimension="association"
        ),
    )


def test_learning_basis_selects_dimensions_without_losing_case_context():
    cases = _cases()
    basis = ("0-duration", "0-ownership", "1-duration", "1-ownership")
    assert validate_learning_basis(cases, _proposal(basis)) == basis
    assert all(len(case.entries) == 3 for case in cases)
    # Old receipts remain parseable, but cannot authorize a new write without an explicit basis.
    old = _proposal(())
    assert "basis_entry_version_ids" not in old.model_dump(mode="json")
    with pytest.raises(ValueError, match="explicit establishing"):
        validate_learning_basis(cases, old)


@pytest.mark.parametrize(
    "basis",
    [
        ("0-duration",),
        ("0-duration", "foreign-private-id"),
        ("0-duration", "1-duration", "2-duration"),
    ],
)
def test_learning_rejects_missing_foreign_and_non_grounding_basis(basis):
    cases = _cases()
    with pytest.raises(ValueError, match="Learning"):
        validate_learning_basis(cases, _proposal(basis))


def test_six_case_learning_and_citation_repair_preserve_comparison(
    monkeypatch,
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    company = register_object(
        object_registry, tenant, "Company", "support-company", kind=ObjectKind.ORGANIZATION
    )
    store, viewer, context = _seed_cases(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    retrieval = PostgresRetrieval(connection_factory)
    clock = FrozenClock(instant)

    class LearningModel:
        selected = ()
        inspected = ()

        def discover_learning(self, request):
            entries = tuple(
                e
                for e in request.frontier_entries
                if e.dimension
                in {
                    "January review rollback ownership",
                    "January review duration",
                }
            )
            return LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=QUESTION,
                        why_useful="Compare measured review outcomes.",
                        focus_object_ids=tuple(sorted({e.object_id for e in entries}, key=str)),
                        source_entry_version_ids=tuple(sorted(e.entry_version_id for e in entries)),
                    ),
                )
            )

        def test_learning_hypothesis(self, request):
            self.inspected = tuple(
                e.entry_version_id for c in request.trajectories for e in c.entries
            )
            self.selected = tuple(
                sorted(
                    e.entry_version_id
                    for c in request.trajectories
                    for e in c.entries
                    if e.dimension
                    in {"January review rollback ownership", "January review duration"}
                )
            )
            assert len(request.trajectories) == 6
            assert len(self.selected) == 12 and len(self.inspected) == 30
            return fixture_output(request,
                decision="learned_belief",
                reason="Compare the six measured January cases.",
                grounding_trajectory_ids=tuple(c.trajectory_id for c in request.trajectories),
                falsification_trajectory_ids=tuple(c.trajectory_id for c in request.trajectories),
                basis_entry_version_ids=self.selected,
                proposal=LearningProposal(
                    dimension="January review ownership duration association",
                    text="January assigned owners: 0 days on average; unassigned: 4 days. "
                    "A six-project association, without a causal or general claim.",
                ),
            )

    model = LearningModel()
    learning = PostgresScientificLearningLoop(
        connection_factory,
        model,
        store,
        PostgresLearningStateWriter(connection_factory, store, clock=clock),
        PostgresInvestigationStore(connection_factory, clock=clock),
        clock=clock,
    )
    learning.run_frontier_once(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            learning_run_id=RunId("claim-support-frontier"),
            learning_scope="company",
            principal=viewer,
        )
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=tenant,
        learning_scope="company",
        principal=viewer,
        snapshot=context.snapshot,
        fallback_owner_object_id=company.object_id,
    )
    learned = learning.run_next_seed(seed)
    assert learned.disposition == "learned_belief", learned
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT basis_state_entry_version_ids "
            "FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND formation_mode='synthesized'",
            (str(tenant),),
        ).fetchall()
    assert rows == [(list(model.selected),)]

    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("claim-support-question"),
            question=QUESTION,
            budget=RetrievalBudget(max_results=1),
        ),
    )

    class AnswerModel:
        def __init__(self):
            self.requests = []
            self.original = None
            self.repaired = None

        def deliberate(self, turn):
            self.requests.append(turn)
            if turn.repair_scope is not None:
                assert turn.repair_scope.issues[0].code == "answer_state_support_incomplete"
                assert len(turn.repair_scope.answer_support_repairs) == 1
                detail = turn.repair_scope.answer_support_repairs[0]
                assert detail.segment_ordinal == 7
                prior = turn.repair_scope.invalid_calls[0]
                segments = list(prior.segments)
                last = segments[-1]
                segments[-1] = last.model_copy(
                    update={
                        "citation_handles": (
                            *last.citation_handles,
                            *detail.missing_citation_handles,
                        )
                    }
                )
                self.repaired = prior.model_copy(update={"segments": tuple(segments)})
                return SemanticTurnResponse(calls=(self.repaired,))
            entries = [e for state in turn.object_local_states for e in state.entries]
            facts = sorted(
                (e for e in entries if e.dimension == "January review duration"),
                key=lambda e: e.statement,
            )
            aggregate = next(e for e in entries if e.formation_mode == "synthesized")
            assert len(facts) == 6
            self.original = AnswerCall(
                segments=(
                    *(
                        AnswerSegment(
                            text=e.statement,
                            factual=True,
                            citation_handles=e.supporting_evidence_handles,
                            state_entry_version_ids=(e.entry_version_id,),
                        )
                        for e in facts
                    ),
                    AnswerSegment(
                        text=aggregate.statement,
                        factual=True,
                        citation_handles=aggregate.supporting_evidence_handles[:-1],
                        state_entry_version_ids=(aggregate.entry_version_id,),
                    ),
                ),
                coverage_statement="Six January cases compared.",
            )
            return SemanticTurnResponse(calls=(self.original,))

    answer_model = AnswerModel()
    journal = PostgresRunJournal(connection_factory, clock=clock)
    loop = SemanticLoop(
        answer_model, retrieval, retrieval, None, None, journal, object_state_store=store
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
    )
    # Lose the terminal acknowledgement after the repaired provider response was journaled.
    # Recovery must reconstruct the exact repair diagnostic without another provider call.
    original_terminal = journal.mark_terminal

    def interrupted_terminal(*args):
        raise RuntimeError("lost answer terminal acknowledgement")

    monkeypatch.setattr(journal, "mark_terminal", interrupted_terminal)
    with pytest.raises(RuntimeError, match="lost answer terminal acknowledgement"):
        loop.run(request)
    monkeypatch.setattr(journal, "mark_terminal", original_terminal)
    assert len(answer_model.requests) == 2
    outcome = loop.run(request)
    assert outcome.disposition == SemanticDisposition.ANSWERED, outcome
    assert outcome.repairs == 1 and outcome.searches == 0
    assert outcome.answer.segments == answer_model.repaired.segments
    assert [s.text for s in outcome.answer.segments] == [
        s.text for s in answer_model.original.segments
    ]
    assert len(answer_model.requests) == 2
    assert (
        answer_model.requests[0].object_local_states == answer_model.requests[1].object_local_states
    )
    assert loop.run(request) == outcome.model_copy(update={"replayed": True})
    assert len(answer_model.requests) == 2

    # Exercise the real finalizer with no terminal write for controlled negative variants.
    class NoWriteJournal:
        def mark_terminal(self, *args):
            pass

    readonly_loop = SemanticLoop(None, None, None, None, None, NoWriteJournal())
    execution = _ExecutionState(
        exposure=retrieval.expose(tenant, viewer, context),
        context=context,
        object_state_snapshot=store.search(tenant, viewer, context.snapshot, QUESTION),
    )
    turn = answer_model.requests[0]
    only_fact = answer_model.original.model_copy(
        update={"segments": (answer_model.original.segments[0],)}
    )
    assert (
        readonly_loop._finalize(request, None, execution, turn, 1, (only_fact,)).disposition
        == SemanticDisposition.ANSWERED
    )
    opaque_fact = next(
        segment
        for segment in answer_model.original.segments[:6]
        if set(segment.citation_handles) - set(turn.model_evidence_handles)
    )
    undeclared = answer_model.original.model_copy(
        update={"segments": (opaque_fact.model_copy(update={"state_entry_version_ids": ()}),)}
    )
    with pytest.raises(_SemanticRepairNeeded) as undeclared_error:
        readonly_loop._finalize(request, None, execution, turn, 1, (undeclared,))
    assert undeclared_error.value.pending.scope.issues[0].code == "answer_state_basis_not_declared"
    for view in (
        turn,
        turn.model_copy(
            update={
                "model_evidence_handles": tuple(
                    h for s in answer_model.repaired.segments for h in s.citation_handles
                )
            }
        ),
    ):
        with pytest.raises(_SemanticRepairNeeded) as caught:
            readonly_loop._finalize(request, None, execution, view, 1, (answer_model.original,))
        pending = caught.value.pending
        assert pending.scope.issues[0].code == "answer_state_support_incomplete"
        assert _recombine_repair(pending, (answer_model.repaired,)) == (answer_model.repaired,)
        # Numeric loss, new denial, reflagging, and changing basis are not citation completion.
        for changed in (
            answer_model.repaired.model_copy(
                update={"segments": answer_model.repaired.segments[:3]}
            ),
            answer_model.repaired.model_copy(
                update={
                    "segments": (
                        AnswerSegment(text="No numeric comparison is available.", factual=False),
                    )
                }
            ),
            answer_model.repaired.model_copy(
                update={
                    "segments": (
                        answer_model.repaired.segments[0].model_copy(update={"factual": False}),
                        *answer_model.repaired.segments[1:],
                    )
                }
            ),
            answer_model.repaired.model_copy(
                update={
                    "segments": (
                        answer_model.repaired.segments[0].model_copy(
                            update={"state_entry_version_ids": ()}
                        ),
                        *answer_model.repaired.segments[1:],
                    )
                }
            ),
        ):
            with pytest.raises(_StructuralResponse, match="answer_citation_repair_changed_content"):
                _recombine_repair(pending, (changed,))


def test_question_basis_repair_can_search_within_remaining_budget(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    from fyralis.semantic_loop import SearchCall, SemanticToolName

    store, viewer, context = _seed_cases(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
    )
    retrieval = PostgresRetrieval(connection_factory)

    class Model:
        def __init__(self):
            self.requests = []

        def deliberate(self, turn):
            self.requests.append(turn)
            if turn.repair_scope:
                assert SemanticToolName.SEARCH_MEMORY in turn.allowed_tools
                assert turn.remaining_search_rounds == 2
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("What is Cedar's January review duration?",)),)
                )
            entry = next(
                e
                for state in turn.object_local_states
                for e in state.entries
                if e.dimension == "January review duration" and "Cedar" in e.statement
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=entry.statement,
                                factual=True,
                                citation_handles=entry.supporting_evidence_handles,
                                state_entry_version_ids=(entry.entry_version_id,)
                                if turn.search_results
                                else ("unissued-entry",),
                            ),
                        ),
                        coverage_statement="Only Cedar's measured January duration.",
                    ),
                )
            )

    model = Model()
    loop = SemanticLoop(
        model,
        retrieval,
        retrieval,
        None,
        None,
        PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
        object_state_store=store,
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
    )
    result = loop.run(request)
    assert result.disposition == SemanticDisposition.ANSWERED, result
    assert result.searches == 1 and result.repairs == 1
    assert len(model.requests) == 3
    assert loop.run(request).replayed
    assert len(model.requests) == 3
