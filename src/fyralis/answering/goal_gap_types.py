"""Durable receipts for scoped Goal assessments; never original Evidence."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from fyralis.answering.types import QuestionRequest, ReleasedQuestionAnswer
from fyralis.foundation import Contract, PrincipalId, RunId, TenantId


class GoalGapConflict(ValueError):
    pass


class GoalGapLeaseLost(GoalGapConflict):
    pass


class GapFrozenRequest(Contract):
    change_snapshot: str = Field(min_length=1)
    question_request: QuestionRequest
    expected_goal_version_id: str
    assessed_at: datetime
    prior_assessment_id: str | None
    captured_generation: int
    versions: dict[str, str] = Field(default_factory=dict)


class GapView(Contract):
    tenant_id: TenantId
    view_id: str
    root_id: str
    goal_id: str
    goal_version_id: str
    principal_id: PrincipalId
    principal_digest: str
    latest_assessment_id: str | None
    requested_generation: int
    completed_generation: int
    next_due_at: datetime | None
    created_at: datetime
    updated_at: datetime


class GapRefresh(Contract):
    tenant_id: TenantId
    refresh_id: str
    canonical_refresh_id: str
    command_id: str
    view_id: str
    root_id: str
    goal_id: str
    goal_version_id: str
    status: Literal["pending", "running", "completed", "obsolete", "failed", "indeterminate"]
    frozen_request: GapFrozenRequest | None
    assessment_id: str | None
    failure_code: str | None
    created_at: datetime
    updated_at: datetime


class GapLease(Contract):
    view_id: str
    refresh_id: str
    owner: str
    lease_generation: int
    requested_generation: int
    prior_assessment_id: str | None
    lease_until: datetime


class GapWatch(Contract):
    kind: Literal["goal", "object", "evidence", "source", "state_entry", "investigation"]
    key: str = Field(min_length=1)


class GapAssessment(Contract):
    tenant_id: TenantId
    assessment_id: str
    view_id: str
    root_id: str
    goal_id: str
    goal_version_id: str
    refresh_id: str
    question_run_id: RunId
    captured_generation: int
    prior_assessment_id: str | None
    assessed_at: datetime
    released: ReleasedQuestionAnswer
    text_revision_id: str
    outcome: Literal["published", "obsolete"]
    next_due_at: datetime | None
    created_at: datetime


class GapHistoryPage(Contract):
    assessments: tuple[GapAssessment, ...]
    next_assessment_id: str | None
