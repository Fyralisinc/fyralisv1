"""Admission is a separate atomic application effect, never a QA capability."""

import pytest

from fyralis.answering import PostgresGoalGapStore
from fyralis.app import compose_runtime
from fyralis.app.goal_gaps import GoalGapService
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapInquiryProposal,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
from tests.retrieval.conftest import principal


@pytest.mark.parametrize("crash_after_release", [False, True])
@pytest.mark.parametrize("reject_second", [False, True])
def test_gap_admits_inquiry_and_replays_without_reopening(
    connection_factory, monkeypatch, reject_second, crash_after_release
):
    case = CASES[0]
    if reject_second:
        from fyralis.semantic_loop import InvestigationCapacityExceeded, PostgresInvestigationStore

        original = PostgresInvestigationStore.apply_effects

        def limited(self, tenant, run, openings, decisions, **kwargs):
            result = original(self, tenant, run, openings, decisions, **kwargs)
            if len(openings) == 2:
                raise InvestigationCapacityExceeded("test capacity boundary after sibling writes")
            return result

        monkeypatch.setattr(PostgresInvestigationStore, "apply_effects", limited)

    class Provider:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            if not request.search_results:
                return SemanticTurnResponse(calls=(SearchCall(questions=("Atlas readiness?",)),))
            source = next(
                item
                for result in request.search_results
                for item in result.results.visible_evidence
                if case.marker in item.content
            )
            focus = request.object_local_states[0].object_handle
            details = GoalGapAnswerDetails(
                supporting_inquiries=(
                    GoalGapInquiryProposal(
                        question="When will the required cobalt export certificate be issued?",
                        materiality="Issuance determines whether the declared launch can proceed.",
                        resolution_need="An authenticated issuance date or permitted alternative.",
                        focus_objects=(focus,),
                        basis_evidence=(source.handle,),
                        novelty_reason="No certificate inquiry is present in the issued context.",
                    ),
                )
            )
            if reject_second:
                second = details.supporting_inquiries[0].model_copy(
                    update={"question": "Is a permitted substitute available?"}
                )
                details = details.model_copy(
                    update={"supporting_inquiries": (*details.supporting_inquiries, second)}
                )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text="The required certificate remains unissued.",
                                factual=True,
                                citation_handles=(source.handle,),
                            ),
                        ),
                        coverage_statement="Visible records.",
                        goal_gap=details,
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(connection_factory, provider)
    goal, _, _ = seed_gap_case(app, case)
    reader = principal(goal.tenant_id)
    service = GoalGapService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        store=PostgresGoalGapStore(connection_factory),
        config=gap_config(),
        authorizer=lambda p, g: True,
    )
    if crash_after_release:
        from fyralis.app import goal_gaps

        original_admit = goal_gaps.admit_supporting_inquiries
        attempts = []

        def crash_once(*args, **kwargs):
            result = original_admit(*args, **kwargs)
            attempts.append(1)
            if len(attempts) == 1:
                raise RuntimeError("injected after inquiry writes before outer commit")
            return result

        monkeypatch.setattr(goal_gaps, "admit_supporting_inquiries", crash_once)
        with pytest.raises(RuntimeError, match="injected"):
            service.refresh(reader, goal.goal_id, "inquiry-refresh")
        assert provider.calls == 2
        assert service.get(reader, goal.goal_id).current_gap.refresh_state == "failed"
        with connection_factory() as connection:
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.goal_gap_assessments"
            ).fetchone() == (0,)
            assert connection.execute(
                "SELECT count(*) FROM semantic_runs.investigations"
            ).fetchone() == (0,)
    status = service.refresh(reader, goal.goal_id, "inquiry-refresh")
    view = service.get(reader, goal.goal_id).current_gap
    assert status.status == "completed"
    assert view.inquiry_admission.status == ("rejected" if reject_second else "admitted")
    assert len(view.supporting_questions) == (0 if reject_second else 1)
    assert provider.calls == 2
    assert service.refresh(reader, goal.goal_id, "inquiry-refresh") == status
    assert provider.calls == 2
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations"
        ).fetchone() == (0 if reject_second else 1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_inquiry_admissions"
        ).fetchone() == (1,)


def test_indeterminate_answer_is_not_automatically_repeated(connection_factory, monkeypatch):
    from fyralis.answering import QuestionNotAnswered
    from tests.support.app_identity_ingestion import NoModel

    app = compose_runtime(connection_factory, NoModel())
    goal, _, _ = seed_gap_case(app, CASES[0])
    reader = principal(goal.tenant_id)
    store = PostgresGoalGapStore(connection_factory)
    service = GoalGapService(
        connection_factory,
        answering=app.answering,
        retrieval=app.retrieval,
        goals=app.goals,
        store=store,
        config=gap_config(),
        authorizer=lambda p, g: True,
    )
    attempts = []

    def unknown(request):
        attempts.append(request.question_run_id)
        raise QuestionNotAnswered("Run is indeterminate", error_code="provider_call_indeterminate")

    monkeypatch.setattr(app.answering, "ask_with_receipt", unknown)
    with pytest.raises(QuestionNotAnswered):
        service.refresh(reader, goal.goal_id, "uncertain")
    assert service.refresh(reader, goal.goal_id, "uncertain").status == "indeterminate"
    assert len(attempts) == 1
    assert store.pending(reader) == ()
    view = service.get(reader, goal.goal_id).current_gap
    assert view.refresh_state == "failed" and view.text is None
