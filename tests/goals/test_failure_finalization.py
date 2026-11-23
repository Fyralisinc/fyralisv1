"""Real Goal generators/sessions retain primary failures when receipts/cleanup fail."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from fyralis.answering import GoalNextResolveRequest
from fyralis.app.goal_reasoning import (
    GoalReasoningCoordinator,
    GoalReasoningSession,
    goal_update_steps,
)
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url


def receipt_failure(*args, **kwargs):
    raise OSError("Controlled receipt failure")


def cleanup_failure():
    raise LookupError("Controlled cleanup failure")


def assert_primary(primary, invoke):
    with pytest.raises(type(primary)) as caught:
        invoke()
    assert caught.value is primary
    assert any("OSError" in note for note in primary.__notes__)


@pytest.mark.parametrize("kind", ["gap", "next"])
@pytest.mark.parametrize("error_type", [RuntimeError, PermissionError, KeyboardInterrupt])
def test_native_goal_failure_receipt_cannot_replace_primary(
    maintained, monkeypatch, kind, error_type
):
    app, _, reader, goal = maintained
    if kind == "gap":
        refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "failure-receipt")
        service = app.goal_gaps
        steps = service.refresh_steps(reader, refresh.refresh_id)
    else:
        app.goal_gaps.refresh(reader, goal.goal_id, "before-next-failure")
        gap = app.goal_gaps.get(reader, goal.goal_id)
        service = app.goal_next
        steps = service.resolve_steps(
            reader,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="failure-next",
                expected_goal_version_id=goal.version_id,
                expected_gap_assessment_id=gap.current_gap.assessment_id,
            ),
        )
    next(steps)  # Actual canonical preparation, claim and frozen request, no provider call.
    monkeypatch.setattr(service._store, "fail", receipt_failure)
    primary = error_type("Controlled primary")
    assert_primary(primary, lambda: steps.throw(primary))
    steps.close()
    if kind == "gap":
        assert service._store.get_refresh(reader, refresh.refresh_id).status == "running"
    else:
        assert (
            service._store.get(reader, run_id=service.run_id(reader, "failure-next"))["status"]
            == "running"
        )


@pytest.mark.parametrize("entry", ["run_session", "run_cycle"])
@pytest.mark.parametrize("error_type", [RuntimeError, KeyboardInterrupt])
def test_native_goal_coordinator_keeps_primary_charge_and_incomplete_status(
    maintained, monkeypatch, entry, error_type
):
    app, _, reader, goal = maintained
    refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "coordinator-failure")
    primary = error_type("Controlled provider failure")
    saved = []

    def execute(session):
        session.start()
        session._stack.callback(cleanup_failure)
        with app.connect() as connection:
            rows = connection.execute(
                "SELECT semantic_run_id,semantic_calls FROM semantic_runs.runs"
            ).fetchall()
        saved.append(rows)
        raise primary

    model = SimpleNamespace(run_goal_reasoning_with_tools=execute)
    coordinator = GoalReasoningCoordinator(
        model, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    monkeypatch.setattr(app.goal_gaps._store, "fail", receipt_failure)
    if entry == "run_session":
        session = GoalReasoningSession(
            app.answering,
            app.semantic_loop,
            goal_update_steps(app.goal_gaps, app.goal_next, reader, (refresh.refresh_id,)),
            deferred=True,
        )

        def invoke():
            return coordinator.run_session(session)
    else:

        def work(principal, *, goal_reasoning, **options):
            execute(goal_reasoning)

        def invoke():
            return coordinator.run_cycle(
                SimpleNamespace(run_once=work), reader, limit=1, goal_ids=(goal.goal_id,)
            )

    assert_primary(primary, invoke)
    assert any("LookupError" in note for note in primary.__notes__)
    with app.connect() as connection:
        rows = connection.execute(
            "SELECT semantic_run_id,semantic_calls FROM semantic_runs.runs"
        ).fetchall()
        assert rows == saved[0] and sum(row[1] for row in rows) >= 1
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.runs "
            "WHERE terminal_outcome->>'disposition'='answered'"
        ).fetchone() == (0,)
    assert app.goal_gaps._store.get_refresh(reader, refresh.refresh_id).status == "running"


@pytest.mark.parametrize("entry", ["start", "accept"])
def test_native_goal_session_entry_failure_preserves_original(maintained, monkeypatch, entry):
    app, model, reader, goal = maintained
    refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "session-entry-failure")
    session = GoalReasoningSession(
        app.answering,
        app.semantic_loop,
        goal_update_steps(app.goal_gaps, app.goal_next, reader, (refresh.refresh_id,)),
        deferred=True,
    )
    primary = RuntimeError("Controlled native entry failure")
    monkeypatch.setattr(app.goal_gaps._store, "fail", receipt_failure)
    if entry == "start":

        @contextmanager
        def broken(*args, **kwargs):
            raise primary
            yield

        monkeypatch.setattr(app.semantic_loop, "conversation", broken)
        invoke = session.start
    else:
        session.start()
        response = model.deliberate(session.turn.current_turn())

        def broken(*args, **kwargs):
            raise primary

        monkeypatch.setattr(session._conversation, "accept", broken)

        def invoke():
            return session.accept(response)

    assert_primary(primary, invoke)
    assert session.turn is None and not session.completed
    session.close()


def test_cleanup_error_is_primary_without_an_existing_failure():
    def steps():
        yield

    session = GoalReasoningSession(None, None, steps(), deferred=True)
    session._stack.callback(cleanup_failure)
    with pytest.raises(LookupError, match="cleanup"):
        session.close()


@pytest.mark.parametrize("kind", ["gap", "next"])
def test_closing_native_unfinished_steps_preserves_hold_without_fabricated_failure(
    maintained, monkeypatch, kind
):
    app, _, reader, goal = maintained
    if kind == "gap":
        refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "abandoned-gap")
        service = app.goal_gaps
        steps = service.refresh_steps(reader, refresh.refresh_id)
    else:
        app.goal_gaps.refresh(reader, goal.goal_id, "before-abandoned-next")
        gap = app.goal_gaps.get(reader, goal.goal_id)
        service = app.goal_next
        steps = service.resolve_steps(
            reader,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="abandoned-next",
                expected_goal_version_id=goal.version_id,
                expected_gap_assessment_id=gap.current_gap.assessment_id,
            ),
        )
    next(steps)
    calls = []

    def fail(*args, **kwargs):
        calls.append((args, kwargs))
        receipt_failure()

    monkeypatch.setattr(service._store, "fail", fail)
    steps.close()
    assert not calls
    if kind == "gap":
        assert service._store.get_refresh(reader, refresh.refresh_id).status == "running"
    else:
        assert (
            service._store.get(reader, run_id=service.run_id(reader, "abandoned-next"))["status"]
            == "running"
        )
