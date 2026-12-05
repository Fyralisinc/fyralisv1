"""Execution values are operational receipts, never semantic or business proof."""

import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_serializer, model_validator

from fyralis.execution.conditions import ConditionAssessment, MaintainedCondition
from fyralis.execution.decisions import DecisionPrompt, DecisionReceipt, DecisionRequirement
from fyralis.execution.goal_completion import GoalCompletionBasis
from fyralis.execution.goal_pursuit import GoalStepBasis
from fyralis.execution.outcomes import MaintainedOutcome, OutcomeAssessment
from fyralis.execution.preparation_contracts import (
    ArgumentHandoff,
    DraftBoundStep,
    ExactWriteReadback,
    PursuitBoundStep,
    StepRequirement,
    WorkStepBinding,
    validate_step_requirements,
)
from fyralis.foundation import PursuitAllowanceView
from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ToolDescription,
    ToolFeedback,
    ToolInvocation,
    ToolRef,
    ToolResult,
    WriteConnectionPin,
    canonical_json,
)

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
    equals_json: Annotated[str, Field(max_length=4000)] | None
    exact_write: ExactWriteReadback | None = Field(default=None, exclude_if=lambda v: v is None)

    @field_serializer("resource_ids", "depends_on_resource_ids", when_used="json")
    def sorted_resources(self, value: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(value))

    @model_validator(mode="after")
    def valid_expected(self) -> "CompletionCheck":
        if self.equals_json is not None:
            canonical_json(json.loads(self.equals_json))
        elif self.exact_write is not None:
            raise ValueError("A native read observation never verifies a write")
        return self


class ArgumentConstraint(Contract):
    step_key: Key
    tool: ToolRef
    pointer: Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]
    equals_json: Annotated[str, Field(max_length=16000)]

    @model_validator(mode="after")
    def canonical(self) -> "ArgumentConstraint":
        if canonical_json(json.loads(self.equals_json)) != self.equals_json:
            raise ValueError("Argument expectations require canonical JSON")
        return self


class WorkRequest(Contract):
    goal_step: "GoalStepBasis | None" = Field(default=None, exclude_if=lambda v: v is None)
    command_id: Key
    admission_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    planning_required: bool = Field(default=True, exclude_if=lambda value: value is True)
    instruction_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    preparation_version: Literal[1] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    step_bindings: tuple[WorkStepBinding, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    step_requirements: tuple[StepRequirement, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    handoffs: tuple[ArgumentHandoff, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    argument_constraints: tuple[ArgumentConstraint, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    decision_requirements: tuple[DecisionRequirement, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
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
    maintenance: MaintainedOutcome | MaintainedCondition | None = None
    goal_next_run_id: Key | None = None
    goal_id: Key | None = None
    goal_version: Key | None = None
    goal_completion: GoalCompletionBasis | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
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
        subjects = (
            set(self.maintenance.subject_ids)
            if isinstance(self.maintenance, MaintainedCondition)
            else set(self.maintenance.finding_ids)
            if self.maintenance is not None
            else set()
        )
        if self.maintenance is not None and any(
            not check.depends_on_resource_ids or not check.depends_on_resource_ids <= subjects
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
        if any(
            c.exact_write is not None
            and (
                c.exact_write.write_tool not in self.tools
                or c.exact_write.write_tool == c.tool
                or not c.resource_ids
            )
            for c in self.checks
        ):
            raise ValueError(
                "Exact readback requires distinct admitted tools and a scoped resource"
            )
        if (self.goal_id is None) != (self.goal_version is None):
            raise ValueError("Pin both Goal identity and version")
        if self.goal_completion is not None and (
            self.goal_completion.goal_id != self.goal_id
            or self.goal_completion.goal_version != self.goal_version
        ):
            raise ValueError("Goal completion must retain its admitted Goal identity and version")
        if self.goal_step is not None and (
            self.goal_completion is not None
            or self.goal_step.goal_id != self.goal_id
            or self.goal_step.goal_version != self.goal_version
            or self.goal_step.next_run_id != self.goal_next_run_id
            or any(result.tool not in self.tools for result in self.goal_step.required_results)
            or any(
                result.producer_step is not None
                and not any(
                    step.key == result.producer_step and result.tool in step.tools
                    for step in self.step_bindings
                )
                for result in self.goal_step.required_results
            )
        ):
            raise ValueError(
                "A Goal intervention retains its exact pursuit, Goal, Next and result tools"
            )
        if (self.capability_id is None) != (self.capability_version is None):
            raise ValueError("Pin both capability identity and version")
        draft_steps = tuple(step for step in self.step_bindings if isinstance(step, DraftBoundStep))
        pursuit_steps = tuple(
            step for step in self.step_bindings if isinstance(step, PursuitBoundStep)
        )
        observation_checks = tuple(check for check in self.checks if check.equals_json is None)
        if observation_checks and (
            self.goal_step is None
            or self.maintenance is not None
            or self.decision_requirements
            or len(observation_checks) != len(self.checks)
            or not pursuit_steps
            or {check.tool for check in observation_checks} != set(self.tools)
            or any(
                not any(
                    result.tool == check.tool
                    and result.pointer == check.pointer
                    and result.producer_step is not None
                    for result in self.goal_step.required_results
                )
                for check in observation_checks
            )
        ):
            raise ValueError(
                "Presence checks require an exact Goal read with required native results"
            )
        if pursuit_steps and (
            self.goal_step is None
            or len(pursuit_steps) != len(self.step_bindings)
            or self.capability_id is not None
            or self.execution_binding_version is not None
            or len({(s.proposal_receipt_id, s.draft_digest) for s in pursuit_steps}) != 1
        ):
            raise ValueError(
                "One-off intervention requires one native pursuit proposal and no method pins"
            )
        if draft_steps and (
            len(draft_steps) != len(self.step_bindings)
            or self.capability_id is not None
            or self.execution_binding_version is not None
            or len({(s.draft_evidence_id, s.draft_digest) for s in draft_steps}) != 1
        ):
            raise ValueError(
                "Draft trials require one proposal origin and no canonical binding pins"
            )
        steps = {step.key: step for step in self.step_bindings}
        if len(steps) != len(self.step_bindings) or any(
            not set(step.tools) <= set(self.tools) for step in self.step_bindings
        ):
            raise ValueError("Bound steps require unique keys and admitted exact tools")
        if len({r.key for r in self.decision_requirements}) != len(self.decision_requirements):
            raise ValueError("Decision requirement keys must be unique")
        order = {step.key: i for i, step in enumerate(self.step_bindings)}
        validate_step_requirements(
            self.step_requirements,
            self.step_bindings,
            {check.key: check.tool for check in self.checks},
        )
        for rule in self.decision_requirements:
            if (
                not set((*rule.basis_steps, *rule.guarded_steps)) <= steps.keys()
                or rule.expires_at > self.deadline
                or any(order[b] >= order[g] for b in rule.basis_steps for g in rule.guarded_steps)
            ):
                raise ValueError(
                    "Decisions require earlier admitted basis steps and bounded expiry"
                )
        for handoff in self.handoffs:
            if (
                handoff.source_step not in steps
                or handoff.target_step not in steps
                or handoff.source_tool not in steps[handoff.source_step].tools
                or handoff.target_tool not in steps[handoff.target_step].tools
            ):
                raise ValueError("Handoffs must bind exact admitted steps and tools")
        for argument in self.argument_constraints:
            if (
                argument.step_key not in steps
                or argument.tool not in steps[argument.step_key].tools
            ):
                raise ValueError("Argument constraints require an exact admitted step/tool")
        return self


class WorkWait(Contract):
    key: Key
    reason: Literal["human_decision", "external_event"]
    question: Text
    expires_at: datetime
    decision: DecisionPrompt | None = Field(default=None, exclude_if=lambda value: value is None)
    originating_action_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    native_decision_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def aware(self) -> "WorkWait":
        if self.originating_action_id is not None and self.reason != "external_event":
            raise ValueError("Only an external wait identifies an outgoing request")
        if self.native_decision_id is not None and (
            self.reason != "human_decision" or self.decision is not None
        ):
            raise ValueError("A native company Decision uses its own human decision wait")
        if self.expires_at.tzinfo is None:
            raise ValueError("Wait expiry requires a timezone")
        if self.decision is not None and (
            self.reason != "human_decision" or self.expires_at != self.decision.expires_at
        ):
            raise ValueError("Required decisions use their exact requester wait and expiry")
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


class InvocationInputReference(Contract):
    target_pointer: Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]
    source_command_id: Key
    output_pointer: Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]


class ParallelRead(Contract):
    step_key: Key
    invocation: ToolInvocation
    input_references: tuple[InvocationInputReference, ...] = Field(default=(), max_length=100)

    @model_validator(mode="after")
    def coherent(self) -> "ParallelRead":
        if len({r.target_pointer for r in self.input_references}) != len(self.input_references):
            raise ValueError("Parallel read argument references must have unique targets")
        return self


RecordCollection = Literal[
    "inputs", "results", "invocations", "messages", "plans", "tools", "decisions"
]
RecordPointer = Annotated[str, Field(pattern=r"^(?:/(?:[^~/]|~[01])*)*$", max_length=500)]


class WorkRecordReference(Contract):
    key: Key
    revision: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    invalidated: bool = False
    reference: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    label: Annotated[str, Field(max_length=240)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    read_pointer: RecordPointer | None = Field(default=None, exclude_if=lambda value: value is None)


class WorkRecordList(Contract):
    mode: Literal["list"]
    collection: RecordCollection
    offset: Annotated[int, Field(ge=0)] = 0
    limit: Annotated[int, Field(ge=1, le=32)] = 16


class WorkRecordRead(Contract):
    mode: Literal["read"]
    collection: RecordCollection
    key: Key
    revision: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    pointer: RecordPointer = ""
    offset: Annotated[int, Field(ge=0, description="Unicode character offset, not byte offset")] = 0
    limit: Annotated[int, Field(ge=1, le=4096)] = 4096


WorkInspection = Annotated[WorkRecordList | WorkRecordRead, Field(discriminator="mode")]


class WorkInspectionResult(Contract):
    request: WorkInspection
    entries: tuple[WorkRecordReference, ...] = Field(default=(), max_length=32)
    text: Annotated[str, Field(max_length=4096)] | None = None
    format: Literal["text", "json"] | None = None
    next_offset: Annotated[int, Field(ge=0)] | None = None
    feedback: ToolFeedback | None = None

    @model_validator(mode="after")
    def coherent(self) -> "WorkInspectionResult":
        if self.feedback is not None:
            if (
                self.entries
                or self.text is not None
                or self.format is not None
                or self.next_offset is not None
            ):
                raise ValueError("Failed inspection contains feedback only")
        elif self.request.mode == "read":
            if self.text is None or self.format is None or self.entries:
                raise ValueError("Record reads contain an explicitly formatted text page")
            if len(self.text) > self.request.limit:
                raise ValueError("Read page exceeds the requested character limit")
        elif self.text is not None or self.format is not None:
            raise ValueError("Record listings contain references only")
        elif len(self.entries) > self.request.limit:
            raise ValueError("Listing exceeds the requested record limit")
        if self.next_offset is not None:
            count = len(self.text) if self.text is not None else len(self.entries)
            if count == 0 or self.next_offset != self.request.offset + count:
                raise ValueError("Continuation must follow this nonempty page")
        return self


class WorkDecision(Contract):
    kind: Literal["plan", "invoke", "invoke_parallel", "inspect", "wait", "complete"]
    inspection: WorkInspection | None = None
    plan: WorkPlan | None = None
    step_key: Key | None = Field(
        default=None,
        description="A saved plan step for invoke or wait only. Use null for plan, inspect and complete.",
    )
    invocation: ToolInvocation | None = None
    wait: WorkWait | None = None
    evidence_commands: tuple[Key, ...] = ()
    input_references: tuple[InvocationInputReference, ...] = Field(
        default=(), max_length=100, exclude_if=lambda value: not value
    )
    parallel_reads: tuple[ParallelRead, ...] = Field(
        default=(), max_length=4, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def coherent(self) -> "WorkDecision":
        if self.kind == "invoke_parallel":
            if len(self.parallel_reads) < 2 or len(
                {r.step_key for r in self.parallel_reads}
            ) != len(self.parallel_reads):
                raise ValueError("Parallel execution needs 2-4 distinct planned read steps")
        elif self.parallel_reads:
            raise ValueError("Only invoke_parallel carries parallel reads")
        if self.wait is not None and (
            self.wait.decision is not None or self.wait.native_decision_id is not None
        ):
            raise ValueError("Only the native decision guard issues required decision prompts")
        if (self.kind == "inspect") != (self.inspection is not None):
            raise ValueError("Only inspect carries an owned-record inspection request")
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
        if self.kind != "invoke" and self.input_references:
            raise ValueError("Only invocation carries typed input references")
        if len({r.target_pointer for r in self.input_references}) != len(self.input_references):
            raise ValueError("Invocation argument references must have unique targets")
        return self


class WorkInput(Contract):
    key: Key
    kind: Literal["capability", "capability_request", "evidence", "goal", "goal_next"]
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
    write_connection_pins: dict[Key, WriteConnectionPin] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    write_connection_hold: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    pending_reads: tuple[ToolInvocation, ...] = Field(
        default=(), max_length=4, exclude_if=lambda value: not value
    )
    results: tuple[ToolResult, ...] = ()
    invocations: tuple[ToolInvocation, ...] = ()
    labels: tuple[AccessLabel, ...] = ()
    inputs: tuple[WorkInput, ...] = ()
    wait: WorkWait | None = None
    deferred_waits: dict[Key, WorkWait] = Field(
        default_factory=dict, max_length=12, exclude_if=lambda value: not value
    )
    messages: tuple[str, ...] = ()
    completion_commands: tuple[Key, ...] = ()
    verified_checks: dict[Key, Key] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    accepted_nulls: dict[Key, tuple[str, ...]] = Field(
        default_factory=dict,
        max_length=32,
        exclude_if=lambda value: not value,
    )
    invalidated_commands: tuple[Key, ...] = ()
    stale_action_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    outcome: OutcomeAssessment | ConditionAssessment | None = None
    repairs: int = 0
    plan_history: tuple[WorkPlan, ...] = ()
    plan_needs_revision: bool = False
    active_step_key: Key | None = None
    invocation_steps: dict[Key, Key] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    invocation_sources: dict[Key, tuple[InvocationInputReference, ...]] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    decision_receipts: tuple[DecisionReceipt, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    inspection: WorkInspectionResult | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    inspection_reads: tuple[WorkRecordRead, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @property
    def has_reservation(self) -> bool:
        return self.pending is not None or bool(self.pending_reads)

    @model_validator(mode="after")
    def exact_stale_action(self) -> "WorkFrame":
        if self.stale_action_id is not None and (
            self.request.goal_step is None
            or self.has_reservation
            or self.status not in {"needs_attention", "cancelled"}
            or not any(
                r.command_id == self.stale_action_id
                and r.status == "rejected"
                and r.feedback is not None
                and r.feedback.code in {"live_basis_changed", "live_basis_scope"}
                for r in self.results
            )
        ):
            raise ValueError("A stale action handoff requires one settled native rejected write")
        return self

    @model_validator(mode="after")
    def exact_deferred_waits(self) -> "WorkFrame":
        plan_keys = (
            {step.key for step in self.plan_history[-1].steps} if self.plan_history else set()
        )
        if (
            not self.deferred_waits.keys() <= plan_keys
            or any(
                wait.reason != "external_event" or wait.originating_action_id is None
                for wait in self.deferred_waits.values()
            )
            or len({wait.key for wait in self.deferred_waits.values()}) != len(self.deferred_waits)
        ):
            raise ValueError("Deferred waits require current plan steps and distinct launch waits")
        return self

    @model_validator(mode="after")
    def authorized_parallel_shape(self) -> "WorkFrame":
        if self.pending_reads:
            commands = {item.command_id for item in self.pending_reads}
            if (
                self.phase != "tool_reserved"
                or self.pending is not None
                or len(commands) != len(self.pending_reads)
                or not commands <= self.invocation_steps.keys()
                or any(item not in self.invocations for item in self.pending_reads)
                or any(result.command_id in commands for result in self.results)
            ):
                raise ValueError("Parallel pending reads require their exact unmerged reservations")
        return self

    def effective_labels(self) -> tuple[AccessLabel, ...]:
        """Retain restrictions from observed originals, including old recovery records."""
        return tuple(
            dict.fromkeys(
                (
                    *self.labels,
                    *(item.access for item in self.inputs),
                    *(result.access for result in self.results if result.status == "completed"),
                )
            )
        )


def settle_result(frame: WorkFrame, result: ToolResult) -> WorkFrame:
    """Normal execution and readback share result custody and monotone restrictions."""
    updated = frame.model_copy(
        update={
            "results": (*[r for r in frame.results if r.command_id != result.command_id], result),
        }
    )
    return updated.model_copy(update={"labels": updated.effective_labels()})


def interrupt_parallel_reads(
    frame: WorkFrame,
    at: datetime,
    access: AccessLabel,
) -> WorkFrame:
    if not frame.pending_reads:
        return frame
    feedback = ToolFeedback(
        code="read_interrupted",
        message="This read has no saved result. Retry only the interrupted branch under a new command.",
    )
    interrupted = tuple(
        ToolResult(
            command_id=invocation.command_id,
            tool=invocation.tool,
            status="rejected",
            observed_at=at,
            access=access,
            feedback=feedback,
        )
        for invocation in frame.pending_reads
    )
    return frame.model_copy(
        update={
            "results": (*frame.results, *interrupted),
            "pending_reads": (),
            "phase": "idle",
        }
    )


class WorkControlCommandReceipt(Contract):
    """Committed control identity without any business or source disclosure."""

    work_id: Key
    command_id: Key
    operation: Literal["cancel", "resume", "reply", "steer", "reconcile"]
    committed_version: Annotated[int, Field(ge=1)]
    status: Literal["committed"] = "committed"


class WorkControlAcknowledgement(WorkControlCommandReceipt):
    kind: Literal["acknowledgement"] = "acknowledgement"
    details_available: Literal[False] = False


class WorkControlReceipt(Contract):
    kind: Literal["work"] = "work"
    acknowledgement: WorkControlCommandReceipt
    work: WorkFrame


class WorkFrameView(Contract):
    """Explicitly partial decision view; never a durable WorkFrame or authority."""

    request: WorkRequest
    status: Status
    version: int
    model_calls: int
    tool_calls: int
    phase: Literal["idle", "model_reserved", "tool_reserved"]
    pending: ToolInvocation | None
    wait: WorkWait | None
    deferred_waits: dict[Key, WorkWait] = Field(
        default_factory=dict, max_length=12, exclude_if=lambda value: not value
    )
    results: tuple[ToolResult, ...] = ()
    invocations: tuple[ToolInvocation, ...] = ()
    labels: tuple[AccessLabel, ...] = ()
    inputs: tuple[WorkInput, ...] = ()
    messages: tuple[str, ...] = ()
    completion_commands: tuple[Key, ...] = ()
    invalidated_commands: tuple[Key, ...] = ()
    outcome: OutcomeAssessment | ConditionAssessment | None = None
    repairs: int = 0
    plan_history: tuple[WorkPlan, ...] = ()
    plan_needs_revision: bool = False
    active_step_key: Key | None = None
    invocation_steps: dict[Key, Key] = Field(default_factory=dict)
    invocation_sources: dict[Key, tuple[InvocationInputReference, ...]] = Field(
        default_factory=dict
    )
    decision_receipts: tuple[DecisionReceipt, ...] = ()
    inspection: WorkInspectionResult | None = None
    prior_inspections: tuple[WorkInspectionResult, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    records: dict[RecordCollection, tuple[WorkRecordReference, ...]] = Field(default_factory=dict)
    record_counts: dict[RecordCollection, int] = Field(default_factory=dict)


class WorkContext(Contract):
    pursuit_allowance: "PursuitAllowanceView | None" = Field(
        default=None, exclude_if=lambda v: v is None
    )
    format_version: Literal[2] = 2
    frame: WorkFrameView
    tools: tuple[ToolDescription, ...]
    # Native wire issuance derives from the full authorized frame; the provider prompt is bounded.
    qualified_completion: tuple[Key, ...] = Field(default=(), exclude=True)
    qualified_handoffs: tuple[tuple[ToolRef, Key, Key], ...] = Field(default=(), exclude=True)
    inspected_tools: tuple[ToolDescription, ...] = Field(default=(), exclude=True)
    correctable_commands: tuple[Key, ...] = Field(default=(), exclude_if=lambda value: not value)
