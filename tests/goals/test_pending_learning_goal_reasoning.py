"""Pending publication keeps context authority without blocking independent Goal work."""

import json
from unittest.mock import patch

import pytest

from fyralis.answering import PostgresGoalGapStore, QuestionNotAnswered
from fyralis.app.goal_feedback import release_inputs
from fyralis.app.goal_next import GoalNextDenied
from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.app.learning_worker import BackgroundLearningWorker
from fyralis.foundation import RunId
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityDefinition,
    CapabilityGrounding,
    CapabilityPublication,
    CapabilityReference,
    CapabilityStep,
)
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.learning_goals import LearningRunInput
from fyralis.semantic_loop.scientific_learning import _digest
from tests.goals.test_unified_goal_reasoning import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.semantic_loop.test_learning_publication_pending import full_pool
from tests.support.app_background_learning import _batches
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


class PendingSharedModel(ScientificModel):
    def __init__(self, answer_model, *, pause=False):
        super().__init__(investigate=True)
        self.seed_count = 2
        self.sessions = self.goal_sessions = 0
        self.answer_model = answer_model
        self.pause = pause
        self.prepared = []

    @staticmethod
    def publication(context, index):
        entry = context.trajectories[0].entries[0]
        observation = LearningObservation(
            entry_version_id=entry.entry_version_id, quote=entry.statement
        )
        return CapabilityPublication(
            command_id=f"pending-capability-{context.seed_id}",
            changes=(
                CapabilityChange(
                    key="readiness",
                    operation="create",
                    provider_object_id=context.owner_candidates[0].object_id,
                    definition=CapabilityDefinition(
                        name=f"Reported release-readiness work {index}",
                        outcome="Record the reported readiness condition",
                        unknowns=("Current readiness and general reliability remain unknown.",),
                        conditions=(
                            "The documented workflow only; deployment and current operation "
                            "are unverified.",
                        )
                        if index
                        else (),
                        steps=(
                            CapabilityStep(
                                key="observe",
                                action="Review the reported readiness condition",
                                role="Recorded project owner",
                                support=(observation,),
                            ),
                        ),
                    ),
                    assessment=CapabilityGrounding(
                        basis="documented_program" if index else "reported_action",
                        scope="Only the reported readiness case",
                        observations=(observation,),
                        limits=("No execution authority is established.",),
                    ),
                ),
            ),
        ).model_dump(mode="json")

    def run_learning_pass_with_tools(
        self, request, select, prepare, *, resume_seed_ids=None, goal_reasoning=None
    ):
        self.sessions += 1
        self.discovery = request
        ids = (
            resume_seed_ids
            if resume_seed_ids is not None
            else select(self.discover_learning(request))
        )
        for index, seed_id in enumerate(ids):
            question = prepare(seed_id)
            self.prepared.append(question)
            if self.pause and index == 1:
                question.checkpoint_budget({"tool": "read_learning_history", "seed_id": seed_id})
                break
            context = question.current()
            question.explain("The recorded readiness case supports bounded descriptive work.")
            question.publish_capabilities(self.publication(context, index))
            output = self.test_learning_hypothesis(question.current())
            question.explain(output.reason)
            submitted = question.submit(output)
            assert submitted["status"] == "publication_pending"
        if goal_reasoning is not None:
            goal_reasoning.start()
            if self.pause:
                assert goal_reasoning.deferred["learning_status"] == "budget_paused"
                return
            assert goal_reasoning.learning_run_inputs[0].purpose == "observed_context"
            while goal_reasoning.turn is not None:
                goal_reasoning.accept(
                    self.answer_model.deliberate(goal_reasoning.turn.current_turn())
                )

    def run_goal_reasoning_with_tools(self, session):
        self.goal_sessions += 1
        raise AssertionError("A shared pending outcome must not launch a fallback repair call")


@pytest.fixture
def pending_shared(maintained, instant, monkeypatch):
    app, answer_model, reader, goal = maintained
    model = PendingSharedModel(answer_model)
    loop, frontier, seed = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        model,
        fallback_owner=True,
    )
    loop._config = SemanticExecutionConfig(max_open_investigations_per_tenant=2)
    free_slot = full_pool(loop, seed, app.objects, app.evidence, app.connect, count=2)
    # The active pass's snapshot must include the already-open inquiry inputs.
    # Do not carry the helper's earlier snapshot across this fixture setup write.
    seed = seed.model_copy(
        update={
            "snapshot": app.retrieval.freeze_snapshot(
                reader.tenant_id, reader, RunId("pending-learning-with-existing-backlog")
            )
        }
    )
    # These two-question recovery witnesses represent already claimed portfolios.
    # New shared admission is one question; it must never rewrite a frozen claim.
    from functools import wraps

    original_claim = loop._claim_frontier

    @wraps(original_claim)
    def claimed_portfolio(request, **options):
        original_claim(request, snapshot=options.get("snapshot"))
        return original_claim(request, **options)

    monkeypatch.setattr(loop, "_claim_frontier", claimed_portfolio)
    return app, answer_model, reader, goal, model, loop, frontier, seed, free_slot


@pytest.mark.parametrize("native_sdk", [False, True, "early_goal"])
def test_two_pending_results_publish_gap_and_next_in_one_shared_conversation(
    pending_shared, native_sdk
):
    app, _, reader, goal, model, loop, _, seed, _ = pending_shared
    if native_sdk:
        from tests.goals.test_pending_learning_goal_sdk import SdkPendingSharedModel

        model = SdkPendingSharedModel(model.answer_model, early_goal=native_sdk == "early_goal")
        loop._model = model
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    app.goal_gaps.request_refresh(reader, goal.goal_id, "pending-research-shared-goal")
    _batches(app.connect, reader, 1, 5)
    result = coordinator.run_cycle(
        worker,
        reader,
        limit=1,
        goal_ids=(goal.goal_id,),
        max_passes=1,
        fallback_owner_object_id=seed.fallback_owner_object_id,
    )
    if hasattr(model, "transport_error"):
        raise model.transport_error
    assert result["status"] == "publication_pending", result
    assert result["goal_reasoning"]["completed"]
    assert result["goal_reasoning"]["results"][0]["next"]["status"] == "completed"
    assert model.sessions == 1 and model.goal_sessions == 0
    pending = result["learning_pass"]
    assert [outcome["disposition"] for outcome in pending["outcomes"]] == [
        "publication_pending",
        "publication_pending",
    ]
    for outcome in pending["outcomes"]:
        assert outcome["state_write"] is None and outcome["investigation_ids"] == []
        assert len(outcome["capability_writes"]) == 1
    for index, outcome in enumerate(pending["outcomes"]):
        view = loop.capabilities.get(
            reader,
            CapabilityReference.model_validate_json(json.dumps(outcome["capability_writes"][0])),
        )
        assert view.record.definition.unknowns
        if index:
            assert view.record.assessment.basis == "documented_program"
            assert view.record.definition.conditions
    gap = app.goal_gaps.get(reader, goal.goal_id)
    saved = PostgresGoalGapStore(app.connect).get_assessment(reader, gap.current_gap.assessment_id)
    (reference,) = saved.released.receipt.request.learning_run_inputs
    assert reference.purpose == "observed_context"
    app.answering.reauthorize(reader, saved.released)
    next_id = result["goal_reasoning"]["results"][0]["next"]["run_id"]
    next_row = app.goal_next._store.get(reader, run_id=next_id)
    next_frozen = app.goal_next._store.frozen(next_row)
    assert next_frozen.question.learning_run_inputs == (reference,)
    next_released = app.goal_next._store.released(next_row).released
    assert any(
        reference in dependency.learning_run_inputs for dependency in release_inputs(next_released)
    )
    app.answering.reauthorize(reader, next_released)
    assert app.goal_next.read(reader, goal.goal_id, next_id).status == "completed"
    # None of the separate Learning-case originals is a Goal citation, yet each
    # remains part of its current privacy and receipt dependency.
    with (
        patch(
            "fyralis.semantic_loop.scientific_learning._current_evidence_visible",
            return_value=False,
        ),
        pytest.raises(QuestionNotAnswered, match="no longer authorized"),
    ):
        app.answering.reauthorize(reader, saved.released)
    app.answering.reauthorize(reader, saved.released)
    with (
        patch(
            "fyralis.semantic_loop.scientific_learning._current_evidence_visible",
            return_value=False,
        ),
        pytest.raises(GoalNextDenied, match="no longer accessible"),
    ):
        app.goal_next.read(reader, goal.goal_id, next_id)
    with (
        patch(
            "fyralis.semantic_loop.scientific_learning._current_evidence_visible",
            return_value=False,
        ),
        pytest.raises(QuestionNotAnswered, match="no longer authorized"),
    ):
        app.answering.reauthorize(reader, next_released)
    assert app.goal_next.read(reader, goal.goal_id, next_id).status == "completed"
    app.answering.reauthorize(reader, next_released)
    with app.connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.investigations WHERE status='open'"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT status FROM semantic_runs.learning_passes"
        ).fetchone() == ("publication_pending",)
    restarted = coordinator.run_cycle(
        worker, reader, limit=1, goal_ids=(goal.goal_id,), max_passes=1
    )
    assert restarted["status"] == "not_due"
    assert restarted["goal_reasoning"]["completed"]
    assert model.sessions == 1 and model.goal_sessions == 0


def test_new_shared_admission_publishes_one_question_gap_and_next_then_restarts(
    pending_shared,
    monkeypatch,
):
    from tests.goals.test_pending_learning_goal_sdk import SdkPendingSharedModel

    app, answer_model, reader, goal, _, loop, _, seed, _ = pending_shared
    # Exercise the new admission policy, not the legacy claimed-portfolio wrapper.
    monkeypatch.setattr(loop, "_claim_frontier", loop._claim_frontier.__wrapped__)
    model = SdkPendingSharedModel(answer_model)
    model.seed_count = 1
    loop._model = model
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    app.goal_gaps.request_refresh(reader, goal.goal_id, "new-bounded-shared-goal")
    _batches(app.connect, reader, 1, 5)
    result = coordinator.run_cycle(
        worker,
        reader,
        limit=1,
        goal_ids=(goal.goal_id,),
        max_passes=1,
        fallback_owner_object_id=seed.fallback_owner_object_id,
    )
    assert result["goal_reasoning"]["completed"]
    assert result["goal_reasoning"]["results"][0]["gap"]["status"] == "completed"
    assert result["goal_reasoning"]["results"][0]["next"]["status"] == "completed"
    assert len(result["learning_pass"]["outcomes"]) == 1
    assert model.sessions == 1 and model.goal_sessions == 0
    with app.connect() as connection:
        assert connection.execute(
            "SELECT (model_request->>'max_questions')::int FROM semantic_runs.learning_batches"
        ).fetchone() == (1,)
    # Read the saved work; another worker cycle may legitimately claim remaining backlog.
    saved = result["goal_reasoning"]["results"][0]
    answer_calls = len(answer_model.requests)
    restarted = app.goal_gaps.run_refresh(reader, saved["gap"]["refresh_id"])
    assert restarted.status == "completed"
    assert app.goal_next.read(reader, goal.goal_id, saved["next"]["run_id"]).status == "completed"
    assert len(answer_model.requests) == answer_calls
    assert model.sessions == 1 and model.goal_sessions == 0


def test_observed_reference_retains_pending_issuance_and_survives_host_publication(pending_shared):
    app, _, reader, _, model, loop, frontier, seed, free_slot = pending_shared
    pending = loop.run_pass_with_tools(frontier, seed)
    reference = loop.observed_input(frontier, seed)
    loop.authorize_observed_input(reader, reference)
    with pytest.raises(ValueError, match="Complete the selected"):
        loop.completed_input(frontier, seed)
    with pytest.raises(PermissionError, match="does not establish completed"):
        loop.authorize_completed_input(reader, reference)
    with pytest.raises(PermissionError, match="Shared Learning question is unsealed"):
        loop.authorize_completed_input(
            reader, reference.model_copy(update={"purpose": "completed_research"})
        )
    with pytest.raises(PermissionError, match="absent or changed"):
        app.capability_inquiries._issued(reader, pending.outcomes[0].seed_id)
    free_slot()
    before = model.sessions
    replay = loop.run_pass_with_tools(frontier, seed)
    assert replay.replayed and model.sessions == before
    assert any(item.disposition == "investigation" for item in replay.outcomes)
    # Publication status, assigned inquiry IDs and completion timestamps are not
    # changes to the model's acknowledged input/output context.
    loop.authorize_observed_input(reader, reference)
    with pytest.raises(PermissionError, match="changed its input purpose"):
        loop.authorize_observed_input(
            reader, reference.model_copy(update={"purpose": "completed_research"})
        )


@pytest.mark.parametrize("mutation", ["seed", "context", "output", "cutoff"])
def test_observed_input_rejects_changed_seed_context_output_or_cutoff(pending_shared, mutation):
    app, _, reader, _, _, loop, frontier, seed, _ = pending_shared
    result = loop.run_pass_with_tools(frontier, seed)
    reference = loop.observed_input(frontier, seed)
    seed_id = result.outcomes[0].seed_id
    if mutation == "cutoff":
        forged = seed.model_copy(
            update={
                "snapshot": seed.snapshot.model_copy(
                    update={"evidence_cutoff_sequence": seed.snapshot.evidence_cutoff_sequence + 1}
                )
            }
        )
        reference = reference.model_copy(update={"seed_request_json": forged.model_dump_json()})
    else:
        with app.connect() as connection:
            if mutation == "seed":
                connection.execute(
                    "UPDATE semantic_runs.learning_seeds SET seed_json=jsonb_set("
                    "seed_json,'{why_useful}',to_jsonb(%s::text)) WHERE seed_id=%s",
                    ("A coherently changed but unissued seed", seed_id),
                )
            elif mutation == "context":
                context = (
                    loop._load_learning_conversation(seed, seed_id)[1]
                    .model_copy(
                        update={"working_explanation": "A changed explanation after sealing"}
                    )
                    .model_dump(mode="json")
                )
                connection.execute(
                    "UPDATE semantic_runs.learning_conversations SET issued_context=%s::jsonb,"
                    "issued_digest=%s WHERE seed_id=%s",
                    (json.dumps(context), _digest(context), seed_id),
                )
            else:
                output = connection.execute(
                    "SELECT response_json FROM semantic_runs.attempts WHERE semantic_run_id=%s "
                    "AND attempt_number=1",
                    (seed_id,),
                ).fetchone()[0]
                output["reason"] = "A coherently rehashed output that was never sealed"
                connection.execute(
                    "UPDATE semantic_runs.attempts SET response_json=%s::jsonb,response_digest=%s "
                    "WHERE semantic_run_id=%s AND attempt_number=1",
                    (json.dumps(output), _digest(output), seed_id),
                )
    with pytest.raises(PermissionError, match="changed"):
        loop.authorize_observed_input(reader, reference)


def test_budget_checkpoint_defers_goal_without_sealing_or_fallback(pending_shared):
    app, _, reader, goal, model, loop, _, seed, _ = pending_shared
    model.pause = True
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    worker = BackgroundLearningWorker(app.connect, loop, app.retrieval)
    queued = app.goal_gaps.request_refresh(reader, goal.goal_id, "paused-shared-goal")
    _batches(app.connect, reader, 1, 5)
    result = coordinator.run_cycle(
        worker,
        reader,
        limit=1,
        goal_ids=(goal.goal_id,),
        max_passes=1,
        fallback_owner_object_id=seed.fallback_owner_object_id,
    )
    assert result["status"] == "budget_paused"
    assert not result["goal_reasoning"]["completed"]
    assert result["goal_reasoning"]["deferred"]["learning_status"] == "budget_paused"
    assert model.sessions == 1 and model.goal_sessions == 0
    assert (
        app.goal_gaps.inspect_refresh(reader, goal.goal_id, queued.refresh_id).status == "pending"
    )
    with app.connect() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_assessments"
        ).fetchone() == (0,)

    # A later explicitly requested cycle may perform independent Goal-only work:
    # it has a fresh conversation and none of the unfinished research context.
    def independent_goal(session):
        model.goal_sessions += 1
        assert session.before_start is None and not session.learning_run_inputs
        session.start()
        while session.turn is not None:
            session.accept(model.answer_model.deliberate(session.turn.current_turn()))

    model.run_goal_reasoning_with_tools = independent_goal
    followup = coordinator.run_cycle(
        worker, reader, limit=1, goal_ids=(goal.goal_id,), max_passes=1
    )
    # Learning remains explicitly paused; the independent Goal-only result is separate.
    assert followup["status"] == "budget_paused"
    assert followup["goal_reasoning"]["completed"]
    assert model.sessions == model.goal_sessions == 1


def test_explicit_budget_resume_seals_acknowledged_context_from_both_sessions(pending_shared):
    app, _, reader, goal, model, loop, frontier, seed, _ = pending_shared
    model.pause = True
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    app.goal_gaps.request_refresh(reader, goal.goal_id, "paused-before-explicit-resume")
    first = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
    try:
        paused = loop.run_pass_with_tools(frontier, seed, goal_reasoning=first)
        assert paused.status == "budget_paused" and first.deferred is not None
        with pytest.raises(ValueError, match="Acknowledge selected"):
            loop.observed_input(frontier, seed)
    finally:
        first.close()
    model.pause = False
    resumed = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
    try:
        result = loop.run_pass_with_tools(
            frontier, seed, resume_budget_paused=True, goal_reasoning=resumed
        )
        assert result.status == "publication_pending"
        assert resumed.completed and resumed.result[0]["next"]["status"] == "completed"
        (reference,) = resumed.learning_run_inputs
        loop.authorize_observed_input(reader, reference)
        assert len(result.outcomes) == 2
        assert model.sessions == 2 and model.goal_sessions == 0
    finally:
        resumed.close()


def test_observed_purpose_cannot_be_forged_into_completion_after_publication(pending_shared):
    _, _, reader, _, model, loop, frontier, seed, free_slot = pending_shared
    model.seed_count = 1
    assert loop.run_pass_with_tools(frontier, seed).status == "publication_pending"
    observed = loop.observed_input(frontier, seed)
    free_slot()
    assert loop.run_pass_with_tools(frontier, seed).status == "completed"
    loop.authorize_observed_input(reader, observed)
    completed = loop.completed_input(frontier, seed)
    loop.authorize_completed_input(reader, completed)
    assert "purpose" not in completed.model_dump(mode="json")
    with pytest.raises(PermissionError, match="receipt changed"):
        loop.authorize_completed_input(
            reader, observed.model_copy(update={"purpose": "completed_research"})
        )
    with pytest.raises(PermissionError, match="receipt changed"):
        loop.authorize_observed_input(
            reader, completed.model_copy(update={"purpose": "observed_context"})
        )


def test_publication_pending_is_not_a_goal_deferral(pending_shared):
    app, _, reader, goal, model, _, _, _, _ = pending_shared
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    app.goal_gaps.request_refresh(reader, goal.goal_id, "capacity-is-not-goal-deferral")
    session = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
    try:
        with pytest.raises(ValueError, match="budget checkpoint"):
            session.defer_learning(
                status="publication_pending", learning_run_id="pending", pending_seed_ids=("seed",)
            )
        assert session.deferred is None and not session.started
    finally:
        session.close()


def test_historical_completed_reference_serialization_is_unchanged():
    value = {"learning_run_id": "old", "seed_request_json": "{}", "context_digest": "digest"}
    assert LearningRunInput.model_validate(value).model_dump(mode="json") == value
