import pytest

from fyralis.answering import PostgresGoalGapStore, QuestionNotAnswered
from fyralis.app import compose_runtime
from fyralis.app.goal_gaps import GoalGapService
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    SemanticExecutionConfig,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import (
    GoalAchievementAssessment,
    GoalAssessmentContext,
    GoalAssessmentSource,
)
from fyralis_evaluation.goals.gap_cases import CASES, seed_gap_case
from tests.goals.test_goal_next_core import next_core as next_core
from tests.retrieval.conftest import commit_evidence, principal


def test_required_intent_and_observation_delivery_then_explicit_correction(connection_factory):
    class Model:
        calls = 0

        def deliberate(self, turn):
            self.calls += 1
            assert turn.goal_assessment_context is not None
            source = next(
                e for e in turn.context.visible_evidence if "conversion remains 18%" in e.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement=(
                            "Synthetic native control, not autonomous qualification."
                        ),
                        goal_gap=GoalGapAnswerDetails(
                            achievement=GoalAchievementAssessment(
                                status="not_achieved",
                                rationale=(
                                    "The intervention finished but the outcome did not improve."
                                ),
                                basis_evidence=(source.handle,),
                            ),
                            brief=GoalGapBrief(
                                title="Improve conversion",
                                position="Conversion remains 18%.",
                                basis_evidence=(source.handle,),
                            ),
                        ),
                    ),
                )
            )

    model = Model()
    app = compose_runtime(connection_factory, model)
    goal, _, _ = seed_gap_case(app, CASES[0])
    p = principal(goal.tenant_id)
    observation = commit_evidence(
        app.evidence,
        goal.tenant_id,
        source="business-observation",
        item="measured",
        content="Deployment completed; conversion remains 18%.",
    )
    goal = app.goal_gaps._current_goal(p, goal.goal_id)[0]
    required = tuple(dict.fromkeys((*goal.operation_evidence_ids, *goal.supporting_evidence_ids)))
    context = GoalAssessmentContext(
        pursuit_id="synthetic-pursuit",
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        sources=(
            *tuple(GoalAssessmentSource(evidence_id=e, role="goal_intent") for e in required),
            GoalAssessmentSource(evidence_id=observation.evidence_id, role="observation"),
        ),
    )

    def service(budget):
        gap = GoalGapService(
            connection_factory,
            answering=app.answering,
            retrieval=app.retrieval,
            goals=app.goals,
            store=PostgresGoalGapStore(connection_factory),
            config=SemanticExecutionConfig(max_search_rounds=0, bootstrap_max_characters=budget),
            authorizer=lambda p, g: True,
        )
        gap.assessment_context_reader = lambda *a: context
        return gap

    # Required originals cannot silently fall out of the packet and spend a call.
    with pytest.raises(QuestionNotAnswered, match="Required Goal originals"):
        service(256).refresh(p, goal.goal_id, "too-small")
    assert model.calls == 0
    gap = service(12000)
    result = gap.refresh(p, goal.goal_id, "corrected-packet")
    assert result.status == "completed" and model.calls == 1
    saved = gap._store.get_assessment(p, result.assessment_id)
    assert saved.released.receipt.request.config.prompt_version.endswith(":goal-gap-v16")
    assert saved.released.answer.goal_gap.achievement.status == "not_achieved"
    assert set(context.required_evidence_ids) <= set(saved.released.receipt.evidence_ids)
    assert gap.refresh(p, goal.goal_id, "corrected-packet") == result
    assert model.calls == 1


@pytest.fixture
def open_inquiry_case(next_core, connection_factory):
    from fyralis.answering import GoalNextAcceptRequest
    from fyralis.semantic_loop.goal_gap import GoalInquiryAnswer
    from tests.goals.test_goal_next_core import resolve_next

    app, model, p, goal, gap, next_service = next_core
    next_service._inquiry_authorizer = lambda p, g: True
    proposal, _ = resolve_next(next_core)
    accepted = next_service.accept(
        p,
        goal.goal_id,
        proposal.run_id,
        GoalNextAcceptRequest(
            command_id="adopt-question",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=proposal.gap_assessment_id,
            proposal_digest=proposal.proposal_digest,
        ),
    )
    identifier = accepted.acceptance.destination_id
    source = commit_evidence(
        app.evidence,
        p.tenant_id,
        source="issuer",
        item="answer",
        content="Issuer original: certificate issuance is scheduled for 2026-11-15.",
    )
    gap.completion_context_reader = lambda *a: ("", (str(source.evidence_id),))
    original = model.deliberate

    def answer(turn):
        if not turn.allow_goal_gap:
            return original(turn)
        issued = {q.investigation_id for q in turn.question_uncertainties}
        assert identifier in issued
        source_item = next(
            e for e in turn.context.visible_evidence if e.content.startswith("Issuer original:")
        )
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=source_item.content,
                            factual=True,
                            citation_handles=(source_item.handle,),
                        ),
                    ),
                    coverage_statement="Native inquiry settlement control.",
                    goal_gap=GoalGapAnswerDetails(
                        answered_inquiries=(
                            GoalInquiryAnswer(
                                investigation_id=identifier,
                                answer="The issuer scheduled issuance for 2026-11-15.",
                                basis_evidence=(source_item.handle,),
                            ),
                        )
                    ),
                ),
            )
        )

    model.deliberate = answer
    return app, model, p, goal, gap, next_service, identifier, source


def test_answered_native_inquiry_settles_once_from_cited_original(
    open_inquiry_case, connection_factory
):
    _app, _model, p, goal, gap, next_service, identifier, _source = open_inquiry_case
    result = gap.refresh(p, goal.goal_id, "answer-inquiry")
    assert result.status == "completed"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status FROM semantic_runs.investigations WHERE investigation_id=%s",
            (identifier,),
        ).fetchone() == ("resolved",)
    assert gap.refresh(p, goal.goal_id, "answer-inquiry") == result
    current = gap.get(p, goal.goal_id, include_connections=False).current_gap
    assert current.assessment_id == result.assessment_id and current.freshness == "current"
    assert result.assessment_id in {
        a.assessment_id for a in gap.history(p, goal.goal_id).assessments
    }
    from fyralis.answering import GoalNextResolveRequest

    following = next_service.resolve(
        p,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="next-after-settlement",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=result.assessment_id,
        ),
    )
    assert following.status == "completed" and following.freshness == "current"
