"""Goal routing does not load an unused assessment; Next binds its authorized release."""

import pytest

from fyralis.answering import GoalNextDenied, GoalNextResolveRequest
from fyralis.app import GoalGapDenied
from fyralis.app.goal_briefs import GoalBriefRefreshRequest, refresh_goal_brief
from fyralis.app.goal_gaps import GoalGapStatus
from tests.goals.test_goal_next_core import next_core as next_core


def test_brief_routes_only_goal_metadata_and_preserves_read_purpose(next_core, monkeypatch):
    _, model, reader, goal, gaps, next_service = next_core
    pending = GoalGapStatus(
        refresh_id="metadata-only",
        goal_id=goal.goal_id,
        goal_version_id=goal.version_id,
        status="pending",
    )
    refreshes = []

    def refresh(*args, **kwargs):
        refreshes.append((args, kwargs))
        return pending

    def unused(*args, **kwargs):
        raise AssertionError("Routing must not read the unused prior Gap")

    monkeypatch.setattr(gaps, "refresh", refresh)
    monkeypatch.setattr(gaps, "get", unused)
    command = GoalBriefRefreshRequest(
        command_id="metadata-only",
        expected_goal_version_id=goal.version_id,
    )
    assert refresh_goal_brief(gaps, next_service, reader, goal.goal_id, command).refresh == pending
    assert len(refreshes) == 1 and not model.requests
    gaps._reader_authorizer = None
    with pytest.raises(GoalGapDenied):
        refresh_goal_brief(gaps, next_service, reader, goal.goal_id, command)
    assert len(refreshes) == 1 and not model.requests


def test_next_prepare_reuses_only_the_exact_authorized_gap_release(next_core, monkeypatch):
    runtime, _, reader, goal, gaps, next_service = next_core
    gap = gaps.refresh(reader, goal.goal_id, "next-prepare-input")
    assert gap.assessment_id is not None
    command = GoalNextResolveRequest(
        command_id="next-prepare-input",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=gap.assessment_id,
    )
    original = runtime.answering.reauthorize
    checks = []

    def authorize(*args, **kwargs):
        checks.append(args[1].answer.question_run_id)
        return original(*args, **kwargs)

    monkeypatch.setattr(runtime.answering, "reauthorize", authorize)
    frozen = next_service.prepare(reader, goal.goal_id, command)
    assert checks == [frozen.gap.released.answer.question_run_id]
    read = next_service._gap_store.get_assessment

    def changed(*args, **kwargs):
        value = read(*args, **kwargs)
        return value.model_copy(
            update={
                "released": value.released.model_copy(
                    update={
                        "answer": value.released.answer.model_copy(
                            update={"rendered_text": "changed"}
                        ),
                    }
                )
            }
        )

    current_gap = gaps.get

    def authorized_then_changed(*args, **kwargs):
        result = current_gap(*args, **kwargs)
        # The fixture shares the native store. Change only the subsequent immutable
        # lookup, after the real current reader has authorized its unmodified release.
        monkeypatch.setattr(next_service._gap_store, "get_assessment", changed)
        return result

    monkeypatch.setattr(gaps, "get", authorized_then_changed)
    with pytest.raises(GoalNextDenied, match="changed after"):
        next_service.prepare(reader, goal.goal_id, command)
