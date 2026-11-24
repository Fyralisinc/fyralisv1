"""Native Goal checks stay fresh across model waits and canonical saves."""

import pytest

from fyralis.answering import GoalNextDenied, GoalNextResolveRequest, QuestionNotAnswered
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)


def completed_next(maintained):
    app, model, reader, goal = maintained
    processed = app.goal_gap_worker.run_once(reader)
    assert processed.processed == processed.next_processed == 1
    assert processed.failed == processed.next_failed == 0
    with app.connect() as connection:
        run_id = connection.execute(
            "SELECT run_id FROM semantic_runs.goal_next_runs WHERE status='completed'"
        ).fetchone()[0]
    row = app.goal_next._store.get(reader, run_id=run_id)
    assert row is not None
    return app, model, reader, goal, app.goal_next._store.released(row)


def original_acl(app, released):
    # This is an original observed by the Gap, not a manufactured new dependency.
    source = released.frozen.gap.released.receipt.evidence_ids[0]
    with app.connect() as connection:
        compartments = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s", (source,)
        ).fetchone()[0]
    return source, compartments


def set_acl(app, source, compartments):
    with app.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (compartments, source),
        )


def test_native_compute_rechecks_withdrawal_after_model_yield_and_restores(maintained):
    app, _, reader, _, released = completed_next(maintained)
    source, compartments = original_acl(app, released)
    capabilities = app.answering.capability_reader
    assert capabilities is not None
    steps = app.goal_next.compute_steps(reader, released.frozen)
    assert next(steps) == released.frozen.question
    assert capabilities._authorized.get() is None
    assert capabilities._records.get() is None
    assert capabilities._stamps.get() is None
    assert capabilities._reviews.get() is None
    set_acl(app, source, ["withdrawn-during-model-wait"])
    try:
        with pytest.raises(
            QuestionNotAnswered, match="Goal connection input Evidence is inaccessible"
        ):
            steps.send(released.released)
    finally:
        steps.close()
        set_acl(app, source, compartments)
    assert capabilities._authorized.get() is None
    assert capabilities._records.get() is None
    assert capabilities._stamps.get() is None
    assert capabilities._reviews.get() is None

    # Restored authority can complete the actual native computation. The rejected
    # attempt must not strand the workflow or leave a tentative cached grant.
    corrected = app.goal_next.compute_steps(reader, released.frozen)
    assert next(corrected) == released.frozen.question
    with pytest.raises(StopIteration) as completed:
        corrected.send(released.released)
    assert completed.value.value == released
    assert capabilities._authorized.get() is None
    assert capabilities._records.get() is None
    assert capabilities._stamps.get() is None
    assert capabilities._reviews.get() is None


def test_post_save_read_stays_fresh_and_recovers_after_withdrawal(maintained, monkeypatch):
    app, model, reader, goal, released = completed_next(maintained)
    source, compartments = original_acl(app, released)
    capabilities = app.answering.capability_reader
    assert capabilities is not None
    store = app.goal_next._store
    original_finish = store.finish
    saved = []

    def finish_then_withdraw(principal, result):
        assert capabilities._authorized.get() is None
        assert capabilities._records.get() is None
        assert capabilities._stamps.get() is None
        assert capabilities._reviews.get() is None
        original_finish(principal, result)
        saved.append(str(result.frozen.question.question_run_id))
        set_acl(app, source, ["withdrawn-after-canonical-save"])

    monkeypatch.setattr(store, "finish", finish_then_withdraw)
    command = GoalNextResolveRequest(
        command_id="fresh-read-after-save",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=released.frozen.gap.assessment_id,
    )
    try:
        with pytest.raises(GoalNextDenied, match="no longer accessible"):
            app.goal_next.resolve(reader, goal.goal_id, command)
    finally:
        set_acl(app, source, compartments)
    assert len(saved) == 1
    calls = len(model.requests)
    recovered = app.goal_next.read(reader, goal.goal_id, saved[0])
    assert recovered.status == "completed" and recovered.freshness == "current"
    assert len(model.requests) == calls
    assert capabilities._authorized.get() is None
    assert capabilities._records.get() is None
    assert capabilities._stamps.get() is None
    assert capabilities._reviews.get() is None


def test_coordinator_prepares_next_inside_reader_then_opens_native_journal(maintained, monkeypatch):
    from contextlib import closing, contextmanager

    from fyralis.app import goal_gaps as goal_gap_module
    from fyralis.app.goal_reasoning import GoalReasoningCoordinator

    app, model, reader, goal = maintained
    capabilities = app.answering.capability_reader
    assert capabilities is not None
    original_answer = app.answering.answer_steps
    original_conversation = app.semantic_loop.conversation
    prepared = []
    entered = []
    writes = []
    gap_store = app.goal_gaps._store
    original_freeze = gap_store.freeze
    original_publish = type(gap_store).publish
    original_admit = goal_gap_module.admit_supporting_inquiries

    def assert_read_scope_closed():
        assert capabilities._authorized.get() is None
        assert capabilities._records.get() is None
        assert capabilities._stamps.get() is None
        assert capabilities._reviews.get() is None

    def freeze(*args, **kwargs):
        assert_read_scope_closed()
        writes.append("freeze")
        return original_freeze(*args, **kwargs)

    def publish(store, *args, **kwargs):
        assert_read_scope_closed()
        writes.append("publish")
        return original_publish(store, *args, **kwargs)

    def admit(*args, **kwargs):
        assert_read_scope_closed()
        writes.append("inquiries")
        return original_admit(*args, **kwargs)

    def answer(request, **kwargs):
        if request.goal_next_context is not None:
            assert capabilities._authorized.get() is not None
            assert capabilities._stamps.get() is not None
            assert capabilities._reviews.get() is not None
            prepared.append(str(request.question_run_id))
        return (yield from original_answer(request, **kwargs))

    @contextmanager
    def conversation(request):
        assert capabilities._authorized.get() is None
        assert capabilities._records.get() is None
        assert capabilities._stamps.get() is None
        assert capabilities._reviews.get() is None
        if request.goal_next_context is not None:
            entered.append(str(request.semantic_run_id))
        with original_conversation(request) as active:
            yield active

    monkeypatch.setattr(app.answering, "answer_steps", answer)
    monkeypatch.setattr(app.semantic_loop, "conversation", conversation)
    monkeypatch.setattr(gap_store, "freeze", freeze)
    monkeypatch.setattr(type(gap_store), "publish", publish)
    monkeypatch.setattr(goal_gap_module, "admit_supporting_inquiries", admit)
    app.goal_gaps.request_refresh(reader, goal.goal_id, "read-only-preparation-handoff")
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    with closing(coordinator.pending(reader, goal_ids=(goal.goal_id,))) as session:
        session.start()
        while session.turn is not None:
            assert capabilities._authorized.get() is None
            assert capabilities._records.get() is None
            assert capabilities._stamps.get() is None
            assert capabilities._reviews.get() is None
            session.accept(model.deliberate(session.turn.current_turn()))
        assert session.completed
        assert session.result[0]["gap"]["status"] == "completed"
        assert session.result[0]["next"]["status"] == "completed"
    assert len(prepared) == 1 and entered == prepared
    assert writes == ["freeze", "publish", "inquiries"]


@pytest.mark.parametrize("visits", [1, 7])
def test_history_checks_shared_input_once_per_page_and_freshly_after_withdrawal(
    maintained, monkeypatch, visits
):
    from unittest.mock import Mock

    from tests.retrieval.conftest import bind_objects, commit_evidence

    app, model, reader, goal = maintained
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    extra = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="history-uncited-context",
        item="support",
        content=f"{owner.canonical_name}: Atlas readiness is reported context, not approval.",
    )
    bind_objects(app.objects, extra, (owner,), reader)
    result = app.goal_gaps.refresh(reader, goal.goal_id, "history-shared-input")
    assert result.status == "completed"
    page = app.goal_gaps._store.history(reader, goal.goal_id)
    original = page.assessments[0]
    cited = {c.evidence_id for s in original.released.answer.segments for c in s.citations}
    assert extra.evidence_id in original.released.receipt.evidence_ids
    assert extra.evidence_id not in cited
    # Generate multiplicity over one real frozen input closure, without extra
    # company examples, fake permissions or extra model/provider contacts.
    selected = page.model_copy(
        update={
            "assessments": tuple(
                original.model_copy(update={"assessment_id": f"history-shared-{i}"})
                for i in range(visits)
            )
        }
    )
    monkeypatch.setattr(app.goal_gaps._store, "history", lambda *a, **k: selected)
    check = Mock(wraps=app.semantic_loop.reauthorize_question_inputs)
    monkeypatch.setattr(app.semantic_loop, "reauthorize_question_inputs", check)
    calls = len(model.requests)
    first = app.goal_gaps.history(reader, goal.goal_id)
    assert len(first.assessments) == visits
    assert check.call_count == 1
    check.reset_mock()
    assert app.goal_gaps.history(reader, goal.goal_id) == first
    assert check.call_count == 1  # A new page starts a fresh authority boundary.

    if visits > 1:
        malformed = original.model_copy(
            update={
                "released": original.released.model_copy(
                    update={
                        "receipt": original.released.receipt.model_copy(
                            update={"answer_digest": "0" * 64}
                        )
                    }
                )
            }
        )
        selected = page.model_copy(
            update={
                "assessments": (
                    selected.assessments[0],
                    malformed,
                    selected.assessments[-1],
                )
            }
        )
        check.reset_mock()
        assert len(app.goal_gaps.history(reader, goal.goal_id).assessments) == 2
        assert check.call_count == 2  # A filtered failure clears tentative checks.

    source, compartments = extra.evidence_id, None
    with app.connect() as connection:
        compartments = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s", (source,)
        ).fetchone()[0]
    set_acl(app, source, ["withdrawn-after-history-page"])
    try:
        assert not app.goal_gaps.history(reader, goal.goal_id).assessments
    finally:
        set_acl(app, source, compartments)
    assert app.goal_gaps.history(reader, goal.goal_id).assessments
    assert len(model.requests) == calls
    capabilities = app.answering.capability_reader
    assert capabilities._authorized.get() is None
    assert capabilities._records.get() is None
    assert capabilities._stamps.get() is None
    assert capabilities._reviews.get() is None
