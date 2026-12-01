"""Explicit brief refresh using existing durable assessment and Next commands."""

from typing import Annotated, Literal

from pydantic import Field

from fyralis.answering import (
    GoalGapConflict,
    GoalNextConflict,
    GoalNextDenied,
    GoalNextNotReady,
    GoalNextResolveRequest,
)
from fyralis.app.goal_gaps import GoalGapService, GoalGapStatus
from fyralis.app.goal_next import GoalNextService
from fyralis.foundation import Contract, PrincipalContext
from fyralis.semantic_loop import goal_digest


class GoalBriefRefreshRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
    expected_goal_version_id: Annotated[str, Field(min_length=1)]


class GoalBriefRefreshResult(Contract):
    refresh: GoalGapStatus
    next_status: Literal[
        "not_ready",
        "needs_adoption",
        "not_authorized",
        "unavailable",
        "pending",
        "running",
        "completed",
        "failed",
        "indeterminate",
        "historical",
    ] = "not_ready"
    next_run_id: str | None = None


def refresh_goal_brief(
    gaps: GoalGapService,
    next_service: GoalNextService | None,
    principal: PrincipalContext,
    goal_id: str,
    command: GoalBriefRefreshRequest,
) -> GoalBriefRefreshResult:
    """No new writer, allowance or retry loop. Each underlying command owns its recovery."""
    # Routing needs the selected Goal, not its potentially large prior assessment.
    # Preserve both native visibility and the independent saved-Goal read purpose.
    goal, _, _ = gaps._current_goal(principal, goal_id)
    gaps._authorize_read(principal, goal)
    if goal.version_id != command.expected_goal_version_id:
        raise GoalGapConflict("Goal changed; review the current outcome before refreshing")
    key = "brief:" + goal_digest([command.command_id])[:32]
    refresh = gaps.refresh(
        principal,
        goal_id,
        key,
        expected_goal_version_id=command.expected_goal_version_id,
    )
    result = GoalBriefRefreshResult(refresh=refresh)
    if refresh.status != "completed":
        return result
    current = gaps.get(principal, goal_id, include_connections=False)
    gap = current.current_gap
    if (
        current.goal.version_id != command.expected_goal_version_id
        or gap.freshness != "current"
        or gap.assessment_id != refresh.assessment_id
        or gap.brief is None
    ):
        return result
    if current.goal.standing != "declared":
        return result.model_copy(update={"next_status": "needs_adoption"})
    if next_service is None:
        return result.model_copy(update={"next_status": "unavailable"})
    assert gap.assessment_id is not None
    try:
        next_value = next_service.resolve(
            principal,
            goal_id,
            # Unified Gap reasoning already publishes this automatic Next. Reuse
            # its identity rather than dispatching a second generation. Preserve
            # exact recovery of older brief-specific commands if one exists.
            next_service.saved_command(principal, goal_id, key + ":next")
            or GoalNextResolveRequest(
                command_id="automatic:" + str(gap.assessment_id),
                expected_goal_version_id=current.goal.version_id,
                expected_gap_assessment_id=gap.assessment_id,
            ),
        )
    except GoalNextDenied:
        return result.model_copy(update={"next_status": "not_authorized"})
    except (GoalNextConflict, GoalNextNotReady):
        return result
    return result.model_copy(
        update={
            "next_status": (
                "historical" if next_value.freshness == "historical" else next_value.status
            ),
            "next_run_id": next_value.run_id,
        }
    )
