
from pathlib import Path

import pytest

from fyralis.answering import QuestionNotAnswered, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.evaluation.learning_meaning_fixture import fixture_output
from fyralis.evaluation.scientific_learning_world_model import (
    ProviderFreeWorldModelScientificLearningModel,
    ScientificLearningWorldModelCorpus,
    ScientificLearningWorldModelRunner,
)
from fyralis.foundation import FrozenClock, RunId
from fyralis.semantic_loop import (
    Abstain,
    LearningProposal,
    RunCapability,
    SemanticFinalization,
    SemanticToolName,
    SemanticTurnResponse,
)
from tests.retrieval.conftest import principal


class ChallengedLearningModel(ProviderFreeWorldModelScientificLearningModel):
    def test_learning_hypothesis(self, request):
        if request.target_entry_version_id is None:
            return super().test_learning_hypothesis(request)
        self.hypothesis_requests.append(request)
        return fixture_output(request,
            decision="investigation",
            basis_entry_version_ids=tuple(
                sorted(
                    {
                        entry.entry_version_id
                        for case in request.trajectories[:2]
                        for entry in case.entries
                    }
                )
            ),
            grounding_trajectory_ids=tuple(item.trajectory_id for item in request.trajectories[:2]),
            reason="Later same-day approvals challenge the prior rollback ownership association.",
            proposal=LearningProposal(
                text="The ownership association requires a contemporaneous comparison.",
                resolution_test="Obtain later assigned-owner comparison approval durations.",
            ),
        )


class CaptureQuestionModel:
    def __init__(self):
        self.requests = []

    def deliberate(self, request):
        self.requests.append(request)
        return SemanticTurnResponse(
            finalization=SemanticFinalization(
                abstain=Abstain(reason="This inquiry remains unresolved.")
            )
        )


def test_learning_challenge_reaches_read_only_question_and_replays(
    connection_factory,
    instant,
    tenant,
):
    model = CaptureQuestionModel()
    learning = ChallengedLearningModel()
    app = compose_runtime(
        connection_factory,
        model,
        clock=FrozenClock(instant),
        normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        scientific_learning_model=learning,
    )
    corpus = ScientificLearningWorldModelCorpus.load(
        Path("benchmarks/scientific_learning_world_model_v2/corpus.json")
    )
    receipt = ScientificLearningWorldModelRunner(app, learning, connection_factory).run(
        corpus,
        tenant_id=tenant,
    )
    assert receipt.synthesized_state_versions == 1
    assert receipt.investigation_count == 1
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT row_to_json(i) FROM semantic_runs.investigations i ORDER BY investigation_id"
        ).fetchall()
    request = QuestionRequest(
        tenant_id=tenant,
        principal=principal(tenant),
        question_run_id=RunId("challenged-question"),
        question="What does rollback ownership tell us about approval timing?",
    )
    for _ in range(2):
        with pytest.raises(QuestionNotAnswered):
            app.answering.ask(request)
    assert len(model.requests) == 1
    turn = model.requests[0]
    assert len(turn.question_uncertainties) == 1
    assert "comparison" in turn.question_uncertainties[0].resolution_need
    assert not turn.activated_investigations
    assert set(turn.allowed_tools) <= {
        SemanticToolName.SEARCH_MEMORY,
        SemanticToolName.ANSWER,
        SemanticToolName.ABSTAIN,
    }
    assert "not Evidence" in turn.instructions
    from fyralis.providers.codex_cli import _prompt

    assert "Obtain later assigned-owner" in _prompt(turn)
    with connection_factory() as connection:
        after = connection.execute(
            "SELECT row_to_json(i) FROM semantic_runs.investigations i ORDER BY investigation_id"
        ).fetchall()
    assert after == before
    # Access filtering is checked before relevance. A public question cannot even see its text.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET access_compartments = ARRAY['leadership']"
        )
    lookup_question = before[0][0]["question"]
    public = app.investigations.read_for_question(
        tenant,
        principal(tenant),
        lookup_question,
        (),
        evidence_cutoff_sequence=10_000,
        max_results=3,
    )
    private = app.investigations.read_for_question(
        tenant,
        principal(tenant, "leadership"),
        lookup_question,
        (),
        evidence_cutoff_sequence=10_000,
        max_results=3,
    )
    assert not public.question_uncertainties
    assert len(private.question_uncertainties) == 1
    unrelated = app.investigations.read_for_question(
        tenant,
        principal(tenant, "leadership"),
        "Office cafeteria menu",
        (),
        evidence_cutoff_sequence=10_000,
        max_results=3,
    )
    assert not unrelated.question_uncertainties
    past = app.investigations.read_for_question(
        tenant,
        principal(tenant, "leadership"),
        lookup_question,
        (),
        evidence_cutoff_sequence=0,
        max_results=3,
    )
    assert not past.question_uncertainties

    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET status='resolved', "
            "closed_by_run=created_by_run,closed_at=created_at,close_reason='comparison_received'"
        )
    settled = app.investigations.read_for_question(
        tenant,
        principal(tenant, "leadership"),
        lookup_question,
        (),
        evidence_cutoff_sequence=10_000,
        max_results=3,
    )
    assert not settled.question_uncertainties


@pytest.mark.parametrize("original_records", (True, False))
def test_original_record_request_requires_search_but_current_question_does_not(
    connection_factory,
    instant,
    tenant,
    evidence_ledger,
    object_registry,
    original_records,
):
    from fyralis.semantic_loop import SearchCall
    from tests.retrieval.conftest import bind_objects, commit_evidence, register_object

    viewer = principal(tenant)
    atlas = register_object(object_registry, tenant, "Atlas", "original-records-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="original-records",
        item="approval",
        content="Atlas approval duration was three days.",
    )
    bind_objects(object_registry, evidence, (atlas,), viewer)

    class ReadQuestionModel(CaptureQuestionModel):
        def deliberate(self, request):
            if request.allowed_tools == (SemanticToolName.SEARCH_MEMORY,):
                self.requests.append(request)
                return SemanticTurnResponse(
                    calls=(
                        SearchCall(
                            questions=("Atlas original recorded approval duration",),
                        ),
                    )
                )
            return super().deliberate(request)

    model = ReadQuestionModel()
    app = compose_runtime(connection_factory, model, clock=FrozenClock(instant))
    request = QuestionRequest(
        tenant_id=tenant,
        principal=viewer,
        question_run_id=RunId("source-routing-question"),
        question=(
            "According to the original issue tracker records, what was Atlas approval duration?"
            if original_records
            else "What is currently known about Atlas approval duration?"
        ),
    )
    with pytest.raises(QuestionNotAnswered):
        app.answering.ask(request)
    assert len(model.requests) == (2 if original_records else 1)
    assert (
        model.requests[0].allowed_tools == (SemanticToolName.SEARCH_MEMORY,)
    ) == original_records
    assert SemanticToolName.ABSTAIN in model.requests[-1].allowed_tools
