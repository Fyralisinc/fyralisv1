"""Prepared Goal views through actual workers, native QA, durable recovery and product reads."""

import pytest

from fyralis.answering import QuestionNotAnswered
from fyralis.app import compose_runtime
from fyralis.app.goal_gap_worker import GoalGapWorkerDenied
from fyralis.foundation import PrincipalId, RunId
from fyralis.product.goals import ProductGoalService
from fyralis.semantic_loop import GoalNextAnswer, GoalNextQuestion, SemanticTurnResponse
from fyralis_evaluation.goals.gap_cases import CASES, gap_config, seed_gap_case
from tests.goals.test_goal_connection_flow import Provider, publish_state
from tests.goals.test_goal_gap_worker import drain
from tests.goals.test_goal_next_core import NextCoreModel
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object


@pytest.fixture
def maintained(connection_factory):
    model = NextCoreModel()
    runtime = compose_runtime(
        connection_factory,
        model,
        goal_gap_config=gap_config(),
        goal_gap_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
    )
    goal, _, _ = seed_gap_case(runtime, CASES[0])
    reader = principal(goal.tenant_id)
    return runtime, model, reader, runtime.goal_gaps.get(reader, goal.goal_id).goal


def focus(runtime, reader, goal):
    return ProductGoalService(
        connect=runtime.connect,
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        gaps=runtime.goal_gaps,
        authorizer=lambda p, g: True,
        goal_next=runtime.goal_next,
        graph=runtime.goal_graphs,
        object_states=runtime.object_states,
    ).focus(reader, goal.goal_id)


def test_worker_prepares_assessment_and_next_then_reads_and_idle_spend_nothing(maintained):
    runtime, model, reader, goal = maintained
    result = runtime.goal_gap_worker.run_once(reader)
    assert (result.processed, result.failed, result.next_processed, result.next_failed) == (
        1,
        0,
        1,
        0,
    )
    view = focus(runtime, reader, goal)
    assert view.gap.brief.title == "Launch Atlas"
    assert view.latest_next.status == "completed" and view.latest_next.freshness == "current"
    assert view.latest_next.answer.goal_next.recommendation.question
    assert view.latest_next.acceptance is None
    row = runtime.goal_next._store.get(reader, run_id=view.latest_next.run_id)
    frozen = runtime.goal_next._store.frozen(row)
    assert frozen.gap.released.receipt.request.config.prompt_version.endswith(":goal-gap-v14")
    assert frozen.question.config.prompt_version.endswith(":goal-next-v20")
    calls = len(model.requests)
    assert focus(runtime, reader, goal).latest_next == view.latest_next
    idle = runtime.goal_gap_worker.run_once(reader)
    assert idle.processed == idle.next_processed == 0
    assert len(model.requests) == calls
    assert runtime.goal_gaps.get(reader, goal.goal_id).goal == goal


def test_restart_after_assessment_prepares_next_without_repeating_assessment(maintained):
    runtime, model, reader, goal = maintained
    assessed = runtime.goal_gaps.refresh(reader, goal.goal_id, "before-stop")
    calls = len(model.requests)
    result = runtime.goal_gap_worker.run_once(reader)
    assert result.processed == 0 and result.next_processed == 1 and result.next_failed == 0
    assert all(r.goal_next_context is not None for r in model.requests[calls:])
    assert focus(runtime, reader, goal).latest_next.gap_assessment_id == assessed.assessment_id


def test_selected_goal_scope_preserves_other_pending_work_and_bootstrap_cursor(maintained):
    runtime, model, reader, goal = maintained
    pending = runtime.goal_gaps.request_refresh(reader, goal.goal_id, "queued-before-scope")
    other = ("unselected-goal",)
    assert runtime.goal_gap_worker.run_once(reader, goal_ids=other).processed == 0
    assert not model.requests
    assert (
        runtime.goal_gaps.inspect_refresh(reader, goal.goal_id, pending.refresh_id).status
        == "pending"
    )
    ready = runtime.goal_gap_worker.run_once(reader, goal_ids=(goal.goal_id,))
    assert ready.processed == ready.next_processed == 1 and ready.next_failed == 0
    assert focus(runtime, reader, goal).latest_next.status == "completed"
    calls = len(model.requests)
    assert runtime.goal_gap_worker.run_once(reader, goal_ids=(goal.goal_id,)).next_processed == 0
    assert len(model.requests) == calls


def test_restart_after_next_journal_recovers_original_command_without_inference(
    maintained, monkeypatch
):
    runtime, model, reader, goal = maintained
    finish = runtime.goal_next._store.finish

    def crash(*args):
        raise RuntimeError("publication interrupted")

    monkeypatch.setattr(runtime.goal_next._store, "finish", crash)
    first = runtime.goal_gap_worker.run_once(reader)
    assert first.next_failed == 1
    calls = len(model.requests)
    failed = focus(runtime, reader, goal).latest_next
    assert failed.status == "failed" and failed.answer is None
    monkeypatch.setattr(runtime.goal_next._store, "finish", finish)
    recovered = runtime.goal_gap_worker.run_once(reader)
    assert recovered.processed == 0 and recovered.next_processed == 1 and recovered.next_failed == 0
    ready = focus(runtime, reader, goal).latest_next
    assert ready.run_id == failed.run_id and ready.status == "completed"
    assert len(model.requests) == calls


def test_failed_native_next_is_visible_and_not_replaced_by_an_automatic_retry(maintained):
    runtime, model, reader, goal = maintained
    model.unissued_basis = True
    first = runtime.goal_gap_worker.run_once(reader)
    assert first.next_processed == first.next_failed == 1
    view = focus(runtime, reader, goal)
    assert view.gap.brief is not None and view.latest_next.status == "failed"
    assert view.latest_next.answer is None and view.latest_next.acceptance is None
    assert not runtime.goal_next._store.semantic_complete(reader, view.latest_next.run_id)
    calls = len(model.requests)
    assert runtime.goal_gap_worker.run_once(reader).next_processed == 0
    assert len(model.requests) == calls
    runtime.goal_gap_worker._authorize = None
    with pytest.raises(GoalGapWorkerDenied):
        runtime.goal_gap_worker.run_once(reader)
    assert len(model.requests) == calls


def test_native_citation_feedback_corrects_and_publishes_through_maintenance(maintained):
    runtime, model, reader, goal = maintained
    runtime.goal_next._config = runtime.goal_next._config.model_copy(
        update={"max_semantic_repairs": 1}
    )
    original = model.deliberate
    feedback = []

    def correcting(request):
        if request.goal_next_context is not None:
            if request.phase == "semantic_repair":
                feedback.extend(i.code for i in request.repair_scope.issues)
                model.unissued_basis = False
            else:
                model.unissued_basis = True
        return original(request)

    model.deliberate = correcting
    result = runtime.goal_gap_worker.run_once(reader)
    assert result.next_processed == 1 and result.next_failed == 0
    assert "goal_next_evidence_not_issued" in feedback
    assert focus(runtime, reader, goal).latest_next.status == "completed"


def test_new_authorized_evidence_reassesses_and_replaces_next_in_background(maintained):
    runtime, _model, reader, goal = maintained
    runtime.goal_gap_worker.run_once(reader)
    before = focus(runtime, reader, goal)
    update = commit_evidence(
        runtime.evidence,
        reader.tenant_id,
        source="availability-update",
        item="certificate",
        content="Atlas certificate operator is unavailable for the release window.",
    )
    project = runtime.objects.get(reader.tenant_id, goal.grounded_object_ids[-1], reader)
    bind_objects(runtime.objects, update, (project,), reader)
    drain(runtime.goal_gap_worker._router, reader)
    result = runtime.goal_gap_worker.run_once(reader)
    assert result.processed == result.next_processed == 1 and result.next_failed == 0
    after = focus(runtime, reader, goal)
    assert after.gap.assessment_id != before.gap.assessment_id
    assert after.latest_next.run_id != before.latest_next.run_id
    assert after.latest_next.gap_assessment_id == after.gap.assessment_id
    assert after.latest_next.freshness == "current"


def test_next_authority_and_principal_scope_remain_independent(maintained):
    runtime, model, reader, goal = maintained
    runtime.goal_gaps.refresh(reader, goal.goal_id, "assess-only")
    calls = len(model.requests)
    other = reader.model_copy(update={"principal_id": PrincipalId("other-reader")})
    assert runtime.goal_next.maintain(other) == (0, 0)
    runtime.goal_next._authorizer = lambda p, g: False
    assert runtime.goal_gap_worker.run_once(reader).next_processed == 0
    assert len(model.requests) == calls


def test_indeterminate_next_stays_paused_without_a_fresh_command(maintained, monkeypatch):
    runtime, _model, reader, goal = maintained
    runtime.goal_gaps.refresh(reader, goal.goal_id, "before-indeterminate")
    attempts = []

    def uncertain(request):
        attempts.append(request.question_run_id)
        raise QuestionNotAnswered(
            "Unknown provider result", error_code="provider_call_indeterminate"
        )

    monkeypatch.setattr(runtime.goal_next._answering, "ask_with_receipt", uncertain)
    result = runtime.goal_gap_worker.run_once(reader)
    assert result.next_failed == 1
    view = focus(runtime, reader, goal)
    assert view.latest_next.status == "indeterminate" and view.latest_next.answer is None
    assert runtime.goal_gap_worker.run_once(reader).next_processed == 0
    assert len(attempts) == 1


def test_unlinked_state_connection_and_correction_prepare_the_complete_view(
    scenario, connection_factory
):
    class ConnectedNextProvider(Provider):
        def deliberate(self, request):
            response = super().deliberate(request)
            if request.goal_next_context is None or not request.search_results:
                return response
            answer = response.calls[0]
            source = next(
                e
                for result in request.search_results
                for e in result.results.visible_evidence
                if e.handle in answer.segments[0].citation_handles
            )
            obj = next(
                o
                for context in (request.context, *(r.results for r in request.search_results))
                for o in context.resolved_objects
                if o.canonical_name == "Zircon"
            )
            revoked = "revoked" in source.content
            return SemanticTurnResponse(
                calls=(
                    answer.model_copy(
                        update={
                            "goal_gap": None,
                            "goal_next": GoalNextAnswer(
                                status="ready",
                                recommendation=GoalNextQuestion(
                                    purpose="factual",
                                    question="What will restore the revoked certificate?"
                                    if revoked
                                    else "Who confirms certificate validity for launch?",
                                    rationale="Certificate validity changes launch readiness.",
                                    materiality="The certificate is a required launch condition.",
                                    resolution_need="Current issuer confirmation.",
                                    focus_objects=(obj.handle,),
                                    basis_evidence=(source.handle,),
                                    novelty_reason="No equivalent supplied inquiry.",
                                ),
                            ),
                        }
                    ),
                )
            )

    tenant, reader, _, _, goals, _, op, *_ = scenario
    goal = goals.apply(
        tenant, RunId("first"), reader, (op(),), expected_publication_sequence=0
    ).versions[0]
    model = ConnectedNextProvider()
    runtime = compose_runtime(
        connection_factory,
        model,
        goal_review_model=model,
        goal_review_authorizer=lambda p, g: True,
        goal_gap_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        goal_graph_reader_authorizer=lambda p, g: True,
        goal_gap_worker_authorizer=lambda p: True,
        goal_gap_config=gap_config(),
    )
    component = register_object(runtime.objects, tenant, "Zircon", "zircon")
    publish_state(
        runtime,
        reader,
        component,
        "Zircon export certificate for Atlas launch is issued and valid.",
        1,
    )
    first = runtime.goal_gap_worker.run_once(reader)
    assert first.processed == first.next_processed == 1 and first.failed == first.next_failed == 0
    before = focus(runtime, reader, goal)
    assert before.connections and before.gap.conditions[0].status == "satisfied"
    assert before.latest_next.status == "completed" and before.latest_next.acceptance is None
    correction = publish_state(
        runtime,
        reader,
        component,
        "Correction: Zircon export certificate is revoked; prior issued report was mistaken.",
        2,
    )
    drain(runtime.goal_gap_worker._router, reader)
    second = runtime.goal_gap_worker.run_once(reader)
    assert (
        second.processed == second.next_processed == 1 and second.failed == second.next_failed == 0
    )
    after = focus(runtime, reader, goal)
    assert after.gap.conditions[0].status == "unsatisfied"
    assert str(correction.evidence_id) in after.gap.conditions[0].evidence_ids
    assert after.latest_next.gap_assessment_id == after.gap.assessment_id
    assert (
        after.latest_next.answer.goal_next.recommendation.question
        == "What will restore the revoked certificate?"
    )
    assert after.goal.version_id == before.goal.version_id
    calls = len(model.questions)
    assert focus(runtime, reader, goal).latest_next == after.latest_next
    assert runtime.goal_gap_worker.run_once(reader).next_processed == 0
    assert len(model.questions) == calls
