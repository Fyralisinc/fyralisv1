"""Execution values are operational receipts, never semantic or business proof."""

import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_serializer, model_validator

from fyralis.execution.outcomes import MaintainedOutcome, OutcomeAssessment
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import ToolDescription, ToolInvocation, ToolRef, ToolResult, canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200)]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Status = Literal[
    "queued", "running", "waiting", "needs_attention", "completed", "failed", "cancelled"
]


class CompletionCheck(Contract):
    key: Key
    description: Text
    tool: ToolRef
    resource_ids: frozenset[str] = frozenset()
    depends_on_resource_ids: frozenset[str] = frozenset()
    pointer: Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]
    equals_json: Annotated[str, Field(max_length=4000)]

    @field_serializer("resource_ids", "depends_on_resource_ids", when_used="json")
    def sorted_resources(self, value: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(value))

    @model_validator(mode="after")
    def valid_expected(self) -> "CompletionCheck":
        canonical_json(json.loads(self.equals_json))
        return self


class WorkRequest(Contract):
    command_id: Key
    admission_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    planning_required: bool = Field(default=True, exclude_if=lambda value: value is True)
    instruction_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    resource_ids: frozenset[str] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    outcome: Text
    checks: Annotated[tuple[CompletionCheck, ...], Field(min_length=1, max_length=24)]
    tools: Annotated[tuple[ToolRef, ...], Field(min_length=1, max_length=100)]
    max_model_calls: Annotated[int, Field(ge=0, le=1000)]
    max_tool_calls: Annotated[int, Field(ge=0, le=10000)]
    deadline: datetime
    maintenance: MaintainedOutcome | None = None
    goal_next_run_id: Key | None = None
    goal_id: Key | None = None
    goal_version: Key | None = None
    execution_binding_version: Annotated[int, Field(ge=1)] | None = None
    capability_id: Key | None = None
    capability_version: Annotated[int, Field(ge=1)] | None = None

    @field_serializer("resource_ids", when_used="json")
    def sorted_scope(self, value: frozenset[str] | None) -> tuple[str, ...] | None:
        return tuple(sorted(value)) if value is not None else None

    @model_validator(mode="after")
    def coherent(self) -> "WorkRequest":
        if self.resource_ids is not None and any(
            not check.resource_ids <= self.resource_ids for check in self.checks
        ):
            raise ValueError("Completion checks must stay within the work resource scope")
        if self.maintenance is not None and any(
            not check.depends_on_resource_ids
            or not check.depends_on_resource_ids <= set(self.maintenance.finding_ids)
            for check in self.checks
        ):
            raise ValueError("Every maintained completion check must pin its finding dependencies")
        if self.maintenance is not None and self.maintenance.ends_at != self.deadline:
            raise ValueError("Maintained work deadline must equal the mandate end")
        if self.deadline.tzinfo is None:
            raise ValueError("Work deadline requires a timezone")
        if len({c.key for c in self.checks}) != len(self.checks):
            raise ValueError("Completion keys must be unique")
        if len(set(self.tools)) != len(self.tools) or any(
            c.tool not in self.tools for c in self.checks
        ):
            raise ValueError("Checks must use unique installed work tools")
        if (self.goal_id is None) != (self.goal_version is None):
            raise ValueError("Pin both Goal identity and version")
        if (self.capability_id is None) != (self.capability_version is None):
            raise ValueError("Pin both capability identity and version")
        return self


class WorkWait(Contract):
    key: Key
    reason: Literal["human_decision", "external_event"]
    question: Text
    expires_at: datetime

    @model_validator(mode="after")
    def aware(self) -> "WorkWait":
        if self.expires_at.tzinfo is None:
            raise ValueError("Wait expiry requires a timezone")
        return self


class WorkPlanStep(Contract):
    key: Key
    action: Text
    depends_on: Annotated[tuple[Key, ...], Field(max_length=12)] = ()


class WorkPlan(Contract):
    version: Annotated[int, Field(ge=1, le=1000)]
    reason: Text
    steps: Annotated[tuple[WorkPlanStep, ...], Field(min_length=1, max_length=12)]
    completion_keys: Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]
    unknowns: Annotated[tuple[Text, ...], Field(max_length=12)] = ()

    @model_validator(mode="after")
    def coherent(self) -> "WorkPlan":
        seen: set[str] = set()
        for step in self.steps:
            if step.key in seen or len(set(step.depends_on)) != len(step.depends_on):
                raise ValueError("Plan steps and dependencies must be unique")
            if not set(step.depends_on) <= seen:
                raise ValueError("Plan dependencies must name preceding steps")
            seen.add(step.key)
        if len(set(self.completion_keys)) != len(self.completion_keys):
            raise ValueError("Plan completion keys must be unique")
        return self


class WorkDecision(Contract):
    kind: Literal["plan", "invoke", "wait", "complete"]
    plan: WorkPlan | None = None
    step_key: Key | None = None
    invocation: ToolInvocation | None = None
    wait: WorkWait | None = None
    evidence_commands: tuple[Key, ...] = ()

    @model_validator(mode="after")
    def coherent(self) -> "WorkDecision":
        if (self.kind == "plan") != (self.plan is not None):
            raise ValueError("Only plan carries a plan")
        if self.step_key is not None and self.kind not in {"invoke", "wait"}:
            raise ValueError("Only invoke or wait identifies a plan step")
        if (self.kind == "invoke") != (self.invocation is not None):
            raise ValueError("Only invoke carries a tool command")
        if (self.kind == "wait") != (self.wait is not None):
            raise ValueError("Only wait carries a wait")
        if self.kind != "complete" and self.evidence_commands:
            raise ValueError("Only completion selects evidence commands")
        return self


class WorkInput(Contract):
    key: Key
    kind: Literal["capability", "capability_request", "evidence", "goal"]
    reference: Key
    version: Key
    content_json: Annotated[str, Field(max_length=64000)]
    access: AccessLabel


class WorkFrame(Contract):
    request: WorkRequest
    status: Status = "queued"
    version: int = 1
    model_calls: int = 0
    tool_calls: int = 0
    phase: Literal["idle", "model_reserved", "tool_reserved"] = "idle"
    pending: ToolInvocation | None = None
    results: tuple[ToolResult, ...] = ()
    invocations: tuple[ToolInvocation, ...] = ()
    labels: tuple[AccessLabel, ...] = ()
    inputs: tuple[WorkInput, ...] = ()
    wait: WorkWait | None = None
    messages: tuple[str, ...] = ()
    completion_commands: tuple[Key, ...] = ()
    invalidated_commands: tuple[Key, ...] = ()
    outcome: OutcomeAssessment | None = None
    repairs: int = 0
    plan_history: tuple[WorkPlan, ...] = ()
    plan_needs_revision: bool = False
    active_step_key: Key | None = None


class WorkContext(Contract):
    frame: WorkFrame
    tools: tuple[ToolDescription, ...]
