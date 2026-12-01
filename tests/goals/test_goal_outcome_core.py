import pytest

from fyralis.answering.errors import QuestionNotAnswered
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalNextAction,
    GoalNextAnswer,
    GoalNextQuestion,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_outcomes import (
    GoalExpectationDraft,
    GoalOutcomeAnswer,
    GoalOutcomeLayer,
)
from fyralis_evaluation.goals.outcome_cases import run_core


class OutcomeModel:
    def __init__(self):
        self.requests = []
        self.uncited = False
        self.search_initially = True

    def deliberate(self, request):
        self.requests.append(request)
        if not request.search_results and self.search_initially:
            return SemanticTurnResponse(
                calls=(
                    SearchCall(
                        questions=(
                            (
                                "Atlas enterprise outcome execution observation review "
                                "deployment conversion"
                            ),
                        )
                    ),
                )
            )
        sources = [
            *request.context.visible_evidence,
            *(e for r in request.search_results for e in r.results.visible_evidence),
        ]
        sources.sort(key=lambda item: "audit correction" not in item.content)
        source = next(
            (
                e
                for e in sources
                if any(
                    marker in e.content
                    for marker in (
                        "October 30 Atlas",
                        "October 30 Project Atlas",
                        "Atlas audit correction",
                    )
                )
            ),
            next((e for e in sources if "Atlas enterprise review" in e.content), sources[0]),
        )
        next_item = outcome = gap = None
        if request.goal_outcome_context is not None:
            missing = "no completion record is available" in source.content.lower()
            failed = "vendor access outage" in source.content
            outcome = GoalOutcomeAnswer(
                execution_outcome="unknown" if missing else "failed" if failed else "completed",
                execution_summary="No completion is documented."
                if missing
                else "Reported execution outcome.",
                execution_basis=() if missing else (source.handle,),
                immediate_effect=GoalOutcomeLayer(
                    status="inconclusive"
                    if missing
                    else "not_supported"
                    if failed
                    else "supported",
                    summary="The source reports the measured immediate outcome.",
                    basis_evidence=(source.handle,),
                ),
                parent_effect=GoalOutcomeLayer(
                    status="inconclusive" if missing or failed else "not_supported",
                    summary="The strategic effect is untested."
                    if missing or failed
                    else "Conversion stayed at 18 percent.",
                    basis_evidence=(source.handle,),
                ),
                observation_sufficiency="Unknown coverage."
                if missing
                else "The record describes coverage.",
                concurrent_changes="Preserve the recorded constraints and uncertainty.",
                disposition="continue_observing" if missing else "settle",
                disposition_reason="The source establishes the limits of this evaluation.",
            )
        elif request.goal_next_context is not None:
            if request.goal_feedback_context is None:
                item = GoalNextAction(
                    statement="Roll out the approved self-service workflow.",
                    intended_effect="Deployment takes fewer than 7 days.",
                    rationale="The approved route addresses the proposed friction.",
                    constraints="Execution is separate.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=(source.handle,),
                    expectation=GoalExpectationDraft(
                        parent_effect="Conversion improves if deployment friction falls.",
                        observation_basis="Compare the same qualified population with baseline.",
                        evaluation_horizon="After 20 qualified opportunities complete.",
                    ),
                )
            else:
                item = GoalNextQuestion(
                    purpose="factual",
                    question="What other conditions constrain conversion?",
                    rationale="Deployment improvement did not produce the expected benefit.",
                    materiality="Determines the next commitment.",
                    resolution_need="Original buyer evidence.",
                    focus_objects=(request.object_local_states[0].object_handle,),
                    basis_evidence=(source.handle,),
                    novelty_reason="New outcome challenges prior explanation.",
                )
            next_item = GoalNextAnswer(status="ready", recommendation=item)
        elif request.allow_goal_gap:
            gap = GoalGapAnswerDetails()
        segment = AnswerSegment(
            text=source.content, factual=True, citation_handles=(source.handle,)
        )
        if self.uncited and outcome:
            segment = AnswerSegment(text="Cannot release unsupported output.", factual=False)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(segment,),
                    coverage_statement="Visible original records.",
                    goal_next=next_item,
                    goal_outcome=outcome,
                    goal_gap=gap,
                ),
            )
        )


@pytest.mark.parametrize("variant", ["main", "missing", "failed"])
def test_core_uses_search_preserves_phases_and_replays(connection_factory, variant):
    model, saved = OutcomeModel(), {}
    result = run_core(
        connection_factory, model, lambda name, value: saved.update({name: value}), variant=variant
    )
    assert result.parent_effect.status == ("not_supported" if variant == "main" else "inconclusive")
    assert saved["assessment"].answer.segments[0].text.startswith("Execution (")
    assert (
        saved["assessment"].answer.goal_outcome.execution_summary
        in saved["assessment"].answer.rendered_text
    )
    if variant == "main":
        assert all("October 30 Atlas" not in r.model_dump_json() for r in model.requests[:2])
        assert saved["next-after"].answer.goal_next.recommendation.type == "question"
    assert len(model.requests) == (8 if variant == "main" else 2)


def test_core_rejects_uncited_outcome_basis(connection_factory):
    model = OutcomeModel()
    model.uncited = True
    with pytest.raises(QuestionNotAnswered) as caught:
        run_core(connection_factory, model, lambda *a: None, variant="failed")
    assert caught.value.error_code == "semantic_repair_exhausted"
