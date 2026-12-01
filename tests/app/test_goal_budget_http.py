"""Late native Goal usage is a budget response, while saved results stay readable.

The actor drives real native publication with a scripted model and a real usage meter.
It is not a CLI/transport or live semantic qualification.
"""

import json

from fyralis.app.goal_gap_http import GoalGapHttpApp
from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.providers.conversation_usage import ConversationBudget
from tests.goals.test_unified_goal_reasoning import (
    maintained as maintained,
)
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.product.test_goal_projections import invoke


def test_late_goal_budget_is429_and_completed_results_replay_without_new_dispatch(
    maintained,
    tmp_path,
    monkeypatch,
):
    runtime, scripted, reader, goal = maintained
    budget = ConversationBudget(calls=4, input_bytes=20_000, input_tokens=100)
    completed = []

    class MeteredNativeGoal:
        attempts = 0
        contacts = 0

        def run_goal_reasoning_with_tools(self, session):
            self.attempts += 1
            ordinal = budget.begin_call("Scripted native Goal conversation", b"{}")
            self.contacts += 1
            try:
                while session.turn is not None:
                    session.accept(scripted.deliberate(session.turn.current_turn()))
                assert session.completed
                assert session.result[0]["gap"]["status"] == "completed"
                assert session.result[0]["next"]["status"] == "completed"
                completed.append(session.result[0])
                # Match the real producer's late-report ordering: native writes
                # are acknowledged before final backend input usage arrives.
                budget.observe(
                    {
                        "event": "provider_completed",
                        "physical_call_ordinal": ordinal,
                        "usage": {"input_tokens": 101, "output_tokens": 1},
                    }
                )
                budget.check_observed_input_bytes()
            finally:
                budget.finish_call(ordinal)

    actor = MeteredNativeGoal()
    coordinator = GoalReasoningCoordinator(
        actor,
        runtime.answering,
        runtime.semantic_loop,
        runtime.goal_gaps,
        runtime.goal_next,
    )
    monkeypatch.setattr(runtime.goal_gaps, "_reasoner", coordinator.refresh)
    monkeypatch.setattr(runtime.goal_next, "_reasoner", coordinator.resolve)
    host = GoalGapHttpApp(
        runtime.goal_gaps,
        authenticate=lambda _: reader,
        next_service=runtime.goal_next,
    )
    path = f"/goals/{goal.goal_id}/brief/refresh"
    command = {"command_id": "late-budget", "expected_goal_version_id": goal.version_id}
    exhausted = {
        "error": "model_allowance_exhausted",
        "message": "The model allowance is exhausted. Already saved results remain available.",
    }

    assert invoke(host, path=path, method="POST", body=command) == (429, exhausted)
    assert actor.attempts == actor.contacts == len(completed) == 1
    assert len(scripted.requests) == 4  # Gap Search/Answer and Next Search/Answer.
    charged = budget.snapshot()
    assert charged["physical_calls"] == charged["reported_input_calls"] == 1
    assert charged["input_tokens"] == 101
    assert charged["unknown_input_calls"] == charged["in_flight_calls"] == 0
    assert budget.admission_status()["reason"] == "conversation_input_tokens_exhausted"

    native = completed[0]
    assessment_id = native["gap"]["assessment_id"]
    next_id = native["next"]["run_id"]
    refresh_path = f"/goals/{goal.goal_id}/gap/refreshes/{native['gap']['refresh_id']}"
    next_path = f"/goals/{goal.goal_id}/next/runs/{next_id}"
    assert invoke(host, path=refresh_path) == (200, native["gap"])
    code, saved_next = invoke(host, path=next_path)
    assert code == 200 and saved_next["status"] == "completed"
    assert saved_next["gap_assessment_id"] == assessment_id
    saved_assessment = runtime.goal_gaps._store.get_assessment(reader, assessment_id)
    expected_assessment = saved_assessment.released.model_dump(mode="json")
    expected_next_segments = saved_next["answer"]["segments"]

    code, replay = invoke(host, path=path, method="POST", body=command)
    assert code == 200
    assert replay == {
        "refresh": native["gap"],
        "next_status": "completed",
        "next_run_id": next_id,
    }
    assert actor.attempts == actor.contacts == 1
    assert len(scripted.requests) == 4 and budget.snapshot() == charged

    # A different command may create its own durable pending/failure record, but
    # held spend cannot be bypassed to generate another assessment or Next.
    fresh = {**command, "command_id": "fresh-while-held"}
    assert invoke(host, path=path, method="POST", body=fresh) == (429, exhausted)
    assert actor.attempts == 2 and actor.contacts == 1
    assert len(scripted.requests) == 4 and budget.snapshot() == charged
    assert len(completed) == 1
    assert (
        runtime.goal_gaps._store.get_assessment(
            reader,
            assessment_id,
        ).released.model_dump(mode="json")
        == expected_assessment
    )
    code, after_hold = invoke(host, path=next_path)
    assert code == 200 and after_hold["status"] == "completed"
    assert after_hold["answer"]["segments"] == expected_next_segments

    original_authorizer = runtime.goal_gaps._authorizer
    monkeypatch.setattr(runtime.goal_gaps, "_authorizer", lambda *_: False)
    assert invoke(
        host,
        path=path,
        method="POST",
        body={**command, "command_id": "denied"},
    ) == (403, {"error": "goal_gap_denied"})
    monkeypatch.setattr(runtime.goal_gaps, "_authorizer", original_authorizer)
    assert actor.attempts == 2 and actor.contacts == 1 and budget.snapshot() == charged

    def unexpected(*_):
        raise RuntimeError("Controlled unrelated Goal host failure")

    monkeypatch.setattr(runtime.goal_gaps, "_reasoner", unexpected)
    assert invoke(
        host,
        path=path,
        method="POST",
        body={**command, "command_id": "unexpected"},
    ) == (500, {"error": "goal_gap_unavailable"})
    assert actor.contacts == 1 and len(scripted.requests) == 4
    assert budget.snapshot() == charged
    (tmp_path / "late-goal-budget-http.json").write_text(
        json.dumps(
            {
                "proof": "Scripted native Goal session and real meter; no CLI/live model",
                "initial_http_status": 429,
                "saved_replay_http_status": code,
                "assessment_id": assessment_id,
                "next_run_id": next_id,
                "native_completed_results": len(completed),
                "scripted_native_turns": len(scripted.requests),
                "metered_contacts": actor.contacts,
                "usage": charged,
                "held_new_command_http_status": 429,
                "unauthorized_http_status": 403,
                "unexpected_fault_http_status": 500,
            },
            indent=2,
        )
        + "\n"
    )


def test_goal_timeout_after_gap_preserves_completed_assessment_and_failed_next_without_retry(
    maintained,
    tmp_path,
    monkeypatch,
):
    from fyralis.providers.codex_transport import CodexCliTimeout
    from fyralis.semantic_loop import goal_digest

    runtime, scripted, reader, goal = maintained
    published = []
    original_timeout = CodexCliTimeout(
        "Controlled timeout after Gap publication, before Next answer"
    )

    class TimeoutAfterGap:
        contacts = 0

        def run_goal_reasoning_with_tools(self, session):
            self.contacts += 1
            # The actual native session commits Gap before it prepares Next.
            # Timeout is injected at that boundary, with no fabricated Next answer.
            while session.turn is not None:
                if session.turn.request.goal_next_context is not None:
                    gap = runtime.goal_gaps.get(reader, goal.goal_id).current_gap
                    assert gap.freshness == "current" and gap.assessment_id is not None
                    published.append(gap.assessment_id)
                    raise original_timeout
                session.accept(scripted.deliberate(session.turn.current_turn()))
            raise AssertionError("The fixture must reach prepared, unfinished Next")

    actor = TimeoutAfterGap()
    coordinator = GoalReasoningCoordinator(
        actor,
        runtime.answering,
        runtime.semantic_loop,
        runtime.goal_gaps,
        runtime.goal_next,
    )
    monkeypatch.setattr(runtime.goal_gaps, "_reasoner", coordinator.refresh)
    monkeypatch.setattr(runtime.goal_next, "_reasoner", coordinator.resolve)
    host = GoalGapHttpApp(
        runtime.goal_gaps,
        authenticate=lambda _: reader,
        next_service=runtime.goal_next,
    )
    path = f"/goals/{goal.goal_id}/brief/refresh"
    command = {"command_id": "timeout-after-gap", "expected_goal_version_id": goal.version_id}
    assert invoke(host, path=path, method="POST", body=command) == (
        504,
        {
            "error": "model_timed_out",
            "message": (
                "The model timed out. Saved results remain available; "
                "unfinished work was not completed."
            ),
        },
    )
    assert actor.contacts == len(published) == 1
    assert len(scripted.requests) == 2  # Only Gap Search/Answer were answered.
    assessment_id = published[0]
    saved = runtime.goal_gaps._store.get_assessment(reader, assessment_id)
    expected_assessment = saved.released.model_dump(mode="json")
    runtime.answering.reauthorize(reader, saved.released)
    current_path = f"/goals/{goal.goal_id}/gap"
    code, current_gap = invoke(host, path=current_path)
    assert code == 200 and current_gap["assessment_id"] == assessment_id
    assert current_gap["freshness"] == "current" and current_gap["brief"] is not None

    # Recover the exact saved command identities, never an implicit fresh attempt.
    key = "brief:" + goal_digest([command["command_id"]])[:32]
    refresh = runtime.goal_gaps.request_refresh(reader, goal.goal_id, key)
    refresh_path = f"/goals/{goal.goal_id}/gap/refreshes/{refresh.refresh_id}"
    code, saved_refresh = invoke(host, path=refresh_path)
    assert code == 200 and saved_refresh["status"] == "completed"
    assert saved_refresh["assessment_id"] == assessment_id
    next_id = runtime.goal_next.run_id(reader, "automatic:" + assessment_id)
    next_path = f"/goals/{goal.goal_id}/next/runs/{next_id}"
    code, saved_next = invoke(host, path=next_path)
    assert code == 500 and saved_next["status"] == "failed"
    assert saved_next["failure_code"] == "CodexCliTimeout" and saved_next["answer"] is None
    with runtime.connect() as connection:
        assert connection.execute(
            "SELECT status, failure_code, released FROM semantic_runs.goal_next_runs "
            "WHERE run_id=%s",
            (next_id,),
        ).fetchone() == ("failed", "CodexCliTimeout", None)

    code, replay = invoke(host, path=path, method="POST", body=command)
    assert code == 200 and replay == {
        "refresh": saved_refresh,
        "next_status": "failed",
        "next_run_id": next_id,
    }
    assert invoke(host, path=current_path) == (200, current_gap)
    assert invoke(host, path=refresh_path) == (200, saved_refresh)
    assert invoke(host, path=next_path) == (500, saved_next)
    assert actor.contacts == 1 and len(scripted.requests) == 2
    assert (
        runtime.goal_gaps._store.get_assessment(
            reader,
            assessment_id,
        ).released.model_dump(mode="json")
        == expected_assessment
    )
    runtime.answering.reauthorize(reader, saved.released)

    original_authorizer = runtime.goal_gaps._reader_authorizer
    monkeypatch.setattr(runtime.goal_gaps, "_reader_authorizer", lambda *_: False)
    assert invoke(host, path=current_path) == (403, {"error": "goal_gap_denied"})
    monkeypatch.setattr(runtime.goal_gaps, "_reader_authorizer", original_authorizer)
    assert invoke(host, path=current_path) == (200, current_gap)
    assert actor.contacts == 1 and len(scripted.requests) == 2
    (tmp_path / "goal-timeout-after-gap-http.json").write_text(
        json.dumps(
            {
                "proof": "Scripted native Goal session; no CLI, live model or usage/refund simulation",
                "initial_http_status": 504,
                "same_command_replay_http_status": code,
                "assessment_id": assessment_id,
                "next_run_id": next_id,
                "saved_gap_status": "completed",
                "saved_next_status": "failed",
                "saved_next_failure_code": "CodexCliTimeout",
                "saved_next_answer": None,
                "native_model_contacts": actor.contacts,
                "scripted_answered_turns": len(scripted.requests),
                "unauthorized_gap_http_status": 403,
            },
            indent=2,
        )
        + "\n"
    )
