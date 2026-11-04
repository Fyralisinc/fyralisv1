"""Native automatic outcome assessment reuses the existing receipt and Goal worker paths."""

from datetime import timedelta

import pytest

from fyralis.answering import (
    GoalNextAcceptRequest,
    GoalNextResolveRequest,
    GoalOutcomeEvaluateRequest,
    QuestionNotAnswered,
)
from fyralis.foundation import FrozenClock
from fyralis_evaluation.goals.outcome_cases import OUTCOMES, source
from tests.goals.test_goal_outcome_service import outcomes as outcomes


def accept_expectation(outcomes):
    app, _model, reader, goal, proposal, accept = outcomes
    accepted = app.goal_next.accept(reader, goal.goal_id, proposal.run_id, accept)
    return accepted.acceptance.expectation_id


def test_native_worker_observation_evaluates_then_refreshes_goal_and_idle_is_free(outcomes):
    app, model, reader, goal, *_ = outcomes
    service = app.goal_outcomes
    assert service.maintain(reader) == (0, 0)  # No accepted expectation.
    eid = accept_expectation(outcomes)
    assert service.maintain(reader) == (0, 0)  # Acceptance is not observed execution.
    source(app, reader, OUTCOMES["main"], "automatic-outcome")
    before = len(model.requests)
    assert service.maintain(reader, limit=0) == (0, 0)
    assert service.maintain(reader, goal_ids=("another-goal",)) == (0, 0)
    authorizer = service._authorizer
    service._authorizer = None
    assert service.maintain(reader) == (0, 0)
    service._authorizer = lambda p, g: False
    assert service.maintain(reader) == (0, 0)
    assert len(model.requests) == before
    service._authorizer = authorizer
    app.goal_gap_worker._authorize = lambda p: True
    result = app.goal_gap_worker.run_once(reader, goal_ids=(goal.goal_id,), maintain_outcomes=True)
    assert (
        result.outcome_processed,
        result.outcome_failed,
        result.processed,
        result.next_processed,
    ) == (1, 0, 1, 1)
    evaluated = service.read(reader, goal.goal_id, eid)
    assert evaluated.status == "settled"
    assert evaluated.latest_assessment.answer.goal_outcome.parent_effect.status == "not_supported"
    assert evaluated.latest_assessment.followup == "completed"
    assert any(
        r.goal_feedback_context and r.goal_feedback_context.episodes
        for r in model.requests[before:]
    )
    before = len(model.requests)
    idle = app.goal_gap_worker.run_once(reader, goal_ids=(goal.goal_id,), maintain_outcomes=True)
    assert idle.outcome_processed == idle.processed == idle.next_processed == 0
    assert len(model.requests) == before


def test_typed_goal_review_date_evaluates_once_without_parsing_horizon(
    outcomes, connection_factory
):
    app, model, reader, goal, *_ = outcomes
    eid = accept_expectation(outcomes)
    now = app.goal_outcomes._clock.now()
    clock = FrozenClock(now)
    app.goal_outcomes._clock = clock
    with connection_factory() as conn:
        conn.execute(
            "UPDATE semantic_runs.goal_gap_views SET next_due_at=%s WHERE goal_id=%s",
            (now + timedelta(hours=1), goal.goal_id),
        )
    before = len(model.requests)
    assert app.goal_outcomes.maintain(reader) == (0, 0)
    assert len(model.requests) == before
    app.goal_outcomes._clock = FrozenClock(now + timedelta(hours=2))
    assert app.goal_outcomes.maintain(reader) == (1, 0)
    first = app.goal_outcomes.read(reader, goal.goal_id, eid)
    assert first.latest_assessment.status == "completed"
    before = len(model.requests)
    assert app.goal_outcomes.maintain(reader) == (0, 0)
    assert len(model.requests) == before


@pytest.mark.parametrize("code", ["model_budget_exhausted", "provider_call_indeterminate"])
def test_failed_or_indeterminate_attempt_does_not_redispatch(outcomes, monkeypatch, code):
    app, _model, reader, _goal, *_ = outcomes
    accept_expectation(outcomes)
    source(app, reader, OUTCOMES["main"], "failure-observation")
    calls = []

    def fail(request):
        calls.append(request.question_run_id)
        raise QuestionNotAnswered("Stopped at existing dispatch guard", error_code=code)

    monkeypatch.setattr(app.answering, "ask_with_receipt", fail)
    assert app.goal_outcomes.maintain(reader) == (1, 1)
    assert app.goal_outcomes.maintain(reader) == (0, 1)
    assert len(calls) == 1


def test_completed_semantic_journal_and_followup_recover_exact_command(outcomes, monkeypatch):
    app, model, reader, goal, *_ = outcomes
    eid = accept_expectation(outcomes)
    source(app, reader, OUTCOMES["main"], "recover-observation")
    finish = app.goal_outcomes._finish

    def crash(*args):
        raise RuntimeError("publication interrupted")

    monkeypatch.setattr(app.goal_outcomes, "_finish", crash)
    assert app.goal_outcomes.maintain(reader) == (1, 1)
    before = len(model.requests)
    monkeypatch.setattr(app.goal_outcomes, "_finish", finish)
    refresh = app.goal_gaps.request_refresh

    def unavailable(*args):
        raise ValueError("followup interrupted")

    monkeypatch.setattr(app.goal_gaps, "request_refresh", unavailable)
    assert app.goal_outcomes.maintain(reader) == (1, 0)
    saved = app.goal_outcomes.read(reader, goal.goal_id, eid).latest_assessment
    assert saved.followup == "pending"
    monkeypatch.setattr(app.goal_gaps, "request_refresh", refresh)
    assert app.goal_outcomes.maintain(reader) == (1, 0)
    assert (
        app.goal_outcomes.read(reader, goal.goal_id, eid).latest_assessment.followup == "completed"
    )
    assert len(app.goal_outcomes.history(reader, goal.goal_id, eid)["items"]) == 1
    assert len(model.requests) == before
    assert app.goal_outcomes.evaluate(
        reader,
        goal.goal_id,
        eid,
        GoalOutcomeEvaluateRequest(
            command_id=app.goal_outcomes._store.frozen(
                app.goal_outcomes._store.assessment(reader, saved.assessment_id)
            ).command.command_id,
            expected_assessment_id=None,
        ),
    ).replayed


@pytest.mark.parametrize("stage", ["candidate", "recovery"])
def test_first_failure_stops_later_dispatch_in_the_same_poll(outcomes, monkeypatch, stage):
    app, _model, reader, goal, proposal, accept = outcomes
    eid = accept_expectation(outcomes)
    if stage == "recovery":
        source(app, reader, OUTCOMES["main"], "stop-observation")
        claim = app.goal_outcomes._store.claim
        monkeypatch.setattr(app.goal_outcomes._store, "claim", lambda *args: False)
        for index in range(2):
            assert (
                app.goal_outcomes.evaluate(
                    reader,
                    goal.goal_id,
                    eid,
                    GoalOutcomeEvaluateRequest(
                        command_id=f"pending-{index}", expected_assessment_id=None
                    ),
                ).status
                == "pending"
            )
        monkeypatch.setattr(app.goal_outcomes._store, "claim", claim)
    else:
        # Freeze a second real prospective expectation, not a fabricated queue row.
        second = app.goal_next.resolve(
            reader,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="second-next",
                expected_goal_version_id=proposal.goal_version_id,
                expected_gap_assessment_id=proposal.gap_assessment_id,
            ),
        )
        app.goal_next.accept(
            reader,
            goal.goal_id,
            second.run_id,
            GoalNextAcceptRequest(
                command_id="second-accept",
                expected_goal_version_id=accept.expected_goal_version_id,
                expected_gap_assessment_id=accept.expected_gap_assessment_id,
                proposal_digest=second.proposal_digest,
            ),
        )
        source(app, reader, OUTCOMES["main"], "after-second-accept")
    calls = []

    def stopped(request):
        calls.append(request.question_run_id)
        raise QuestionNotAnswered(
            "Existing allowance exhausted", error_code="model_budget_exhausted"
        )

    monkeypatch.setattr(app.answering, "ask_with_receipt", stopped)
    assert app.goal_outcomes.maintain(reader, limit=16) == (1, 1)
    assert len(calls) == 1


@pytest.mark.parametrize("code", ["semantic_release_failed", "provider_call_indeterminate"])
def test_new_evidence_can_start_a_new_failed_generation_but_not_an_indeterminate_call(
    outcomes, monkeypatch, code
):
    app, model, reader, goal, *_ = outcomes
    eid = accept_expectation(outcomes)
    source(app, reader, OUTCOMES["main"], "first-generation")
    ask = app.answering.ask_with_receipt

    def stopped(request):
        raise QuestionNotAnswered("Failed attempt remains immutable", error_code=code)

    monkeypatch.setattr(app.answering, "ask_with_receipt", stopped)
    assert app.goal_outcomes.maintain(reader) == (1, 1)
    assert app.goal_outcomes.maintain(reader) == (0, 1)
    monkeypatch.setattr(app.answering, "ask_with_receipt", ask)
    source(app, reader, OUTCOMES["missing"], "new-generation")
    before = len(model.requests)
    if code == "provider_call_indeterminate":
        assert app.goal_outcomes.maintain(reader) == (0, 1)
        assert len(model.requests) == before
    else:
        assert app.goal_outcomes.maintain(reader) == (1, 0)
        assert (
            app.goal_outcomes.read(reader, goal.goal_id, eid).latest_assessment.status
            == "completed"
        )
        assert len(app.goal_outcomes.history(reader, goal.goal_id, eid)["items"]) == 2


def test_private_pending_report_cannot_suppress_public_outcome_evaluation(outcomes):
    from fyralis.evidence import (
        EvidenceCandidate,
        EvidenceKind,
        RevisionCapability,
        SourceDescriptor,
    )
    from fyralis.foundation import AccessLabel, SourceInstanceId

    app, _model, reader, goal, *_ = outcomes
    eid = accept_expectation(outcomes)
    native_source = SourceInstanceId("fyralis:human-goal-outcomes:v1")
    app.evidence.register_source(
        SourceDescriptor(
            tenant_id=reader.tenant_id,
            source_instance_id=native_source,
            descriptor_version=1,
            source_type="human_goal_outcome",
            semantic_role="human factual response",
            authority_notes="Scoped original source fixture, not independently verified truth.",
            freshness_notes="Immutable report.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    # Native ledger fixture for an inaccessible pending original. The public observation
    # endpoint cannot widen the frozen expectation's scope to create this report itself.
    app.evidence.append_for_identity(
        EvidenceCandidate(
            tenant_id=reader.tenant_id,
            source_instance_id=native_source,
            source_item_key="private-pending-report",
            revision_key="v1",
            source_locator="private-pending-report",
            kind=EvidenceKind.EVENT,
            content="Private report still awaiting normal processing.",
            access=AccessLabel(
                tenant_id=reader.tenant_id, required_compartments=frozenset({"private"})
            ),
            attributes=(("expectation_id", eid),),
        ),
        "private-pending-report",
    )
    assert app.goal_outcomes.observations(reader, goal.goal_id, eid)["items"] == []
    source(app, reader, OUTCOMES["main"], "public-observation")
    assert app.goal_outcomes.maintain(reader) == (1, 0)
    assert app.goal_outcomes.read(reader, goal.goal_id, eid).latest_assessment.status == "completed"


def test_failed_due_evaluation_blocks_later_polls_until_explicit_success(
    outcomes, connection_factory, monkeypatch
):
    app, model, reader, goal, *_ = outcomes
    eid = accept_expectation(outcomes)
    due = app.goal_outcomes._clock.now() - timedelta(seconds=1)
    with connection_factory() as conn:
        conn.execute(
            "UPDATE semantic_runs.goal_gap_views SET next_due_at=%s WHERE goal_id=%s",
            (due, goal.goal_id),
        )
    source(app, reader, OUTCOMES["main"], "failed-due-source")
    ask = app.answering.ask_with_receipt
    calls = []

    def stopped(request):
        calls.append(request.question_run_id)
        raise QuestionNotAnswered(
            "Existing dispatch guard", error_code="provider_call_indeterminate"
        )

    monkeypatch.setattr(app.answering, "ask_with_receipt", stopped)
    app.goal_gap_worker._authorize = lambda p: True
    for attempt in range(2):
        result = app.goal_gap_worker.run_once(
            reader, goal_ids=(goal.goal_id,), maintain_outcomes=True
        )
        assert result.outcome_failed == 1 and result.processed == result.next_processed == 0
        assert result.outcome_processed == (1 if attempt == 0 else 0)
        with connection_factory() as conn:
            assert (
                conn.execute(
                    "SELECT next_due_at FROM semantic_runs.goal_gap_views WHERE goal_id=%s",
                    (goal.goal_id,),
                ).fetchone()[0]
                == due
            )
    assert len(calls) == 1
    monkeypatch.setattr(app.answering, "ask_with_receipt", ask)
    explicit = app.goal_outcomes.evaluate(
        reader,
        goal.goal_id,
        eid,
        GoalOutcomeEvaluateRequest(
            command_id="explicit-corrected-evaluation", expected_assessment_id=None
        ),
    )
    assert explicit.status == "completed"
    before = len(model.requests)
    refreshed = app.goal_gap_worker.run_once(
        reader, goal_ids=(goal.goal_id,), maintain_outcomes=True
    )
    assert refreshed.outcome_processed == refreshed.outcome_failed == 0
    assert refreshed.processed == 1 and refreshed.failed == 0
    # Successful explicit evaluation covers the old timer without repeating its indeterminate call.
    assert len(model.requests) > before
    assert (
        app.goal_outcomes.read(reader, goal.goal_id, eid).latest_assessment.assessment_id
        == explicit.assessment_id
    )


def test_denied_first_metadata_page_does_not_hide_later_native_expectation(outcomes, monkeypatch):
    from fyralis.answering import GoalOutcomeDenied
    from fyralis.app import goal_outcome_maintenance

    app, _model, reader, goal, proposal, accept = outcomes
    first = accept_expectation(outcomes)
    second = app.goal_next.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="later-native-next",
            expected_goal_version_id=proposal.goal_version_id,
            expected_gap_assessment_id=proposal.gap_assessment_id,
        ),
    )
    accepted = app.goal_next.accept(
        reader,
        goal.goal_id,
        second.run_id,
        GoalNextAcceptRequest(
            command_id="later-native-accept",
            expected_goal_version_id=accept.expected_goal_version_id,
            expected_gap_assessment_id=accept.expected_gap_assessment_id,
            proposal_digest=second.proposal_digest,
        ),
    )
    later = accepted.acceptance.expectation_id
    source(app, reader, OUTCOMES["main"], "later-page-source")
    load = app.goal_outcomes._load

    def scoped(p, g, eid):
        if eid == first:
            raise GoalOutcomeDenied("Original input permission revoked")
        return load(p, g, eid)

    monkeypatch.setattr(app.goal_outcomes, "_load", scoped)
    # Force a real PostgreSQL page boundary with two native accepted expectations.
    monkeypatch.setattr(goal_outcome_maintenance, "_PAGE_SIZE", 1)
    assert app.goal_outcomes.maintain(reader, limit=1) == (1, 0)
    assert (
        app.goal_outcomes.read(reader, goal.goal_id, later).latest_assessment.status == "completed"
    )
    assert app.goal_outcomes._store.expectation(reader, first)["latest_assessment_id"] is None
