"""Operational Goal pursuit state. Goal truth and business effects live elsewhere."""

import hashlib
from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.foundation import PursuitAllowance as PursuitAllowance
from fyralis.tools import ToolInvocation, ToolRef, canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200)]
PURSUIT_WAIT_REASONS = (
    "work",
    "owner_choice",
    "goal",
    "reused_goal",
    "observation",
    "no_supported_next",
)


def pursuit_digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


class GoalPursuitGrant(Contract):
    policy_id: Key
    policy_version: int = Field(ge=1)
    resources: frozenset[str]
    tools: tuple[ToolRef, ...]
    approval_bindings: dict[str, str] = Field(default_factory=dict)


class GoalResultRequirement(Contract):
    tool: ToolRef
    pointer: Annotated[str, Field(max_length=1000, pattern=r"^(?:/(?:[^~/]|~[01])*)*$")]
    producer_step: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    connection_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    resource_ids: tuple[Key, ...] = Field(default=(), exclude_if=lambda values: not values)
    query: dict[str, JsonValue] = Field(default_factory=dict, exclude_if=lambda values: not values)
    null_is_value: bool = Field(default=False, exclude_if=lambda value: not value)


class GoalStepBasis(Contract):
    pursuit_id: Key
    goal_id: Key
    goal_version: Key
    assessment_id: Key
    next_run_id: Key
    proposal_digest: Key
    expectation_id: Key | None = None
    adoption_xid: int | None = Field(default=None, ge=1)
    approval_bindings: dict[str, str] = Field(default_factory=dict)

    criterion_keys: tuple[Key, ...] = Field(default=(), max_length=8, exclude_if=lambda v: not v)

    required_results: tuple[GoalResultRequirement, ...] = Field(
        default=(), max_length=32, exclude_if=lambda value: not value
    )

    def digest(self) -> str:
        return pursuit_digest(self.model_dump(mode="json"))


class GoalPursuitFailure(Contract):
    kind: Literal["proposal", "next", "binding", "stale_step", "capacity", "authority", "execution"]
    recovery: Literal["correct", "replan"] | None = None


class GoalPursuitAuthorityError(PermissionError):
    """A current admission check with a safe, actionable status for Work."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = "pursuit_authority_" + code


class GoalWorkRetirement(Contract):
    kind: Literal["native_work_retirement"] = "native_work_retirement"
    record_role: Literal["execution_record"] = "execution_record"
    pursuit_id: Key
    goal_id: Key
    work_id: Key
    work_version: int = Field(ge=1)
    work_status: Literal["cancelled", "failed"]
    confirmed_commands: tuple[Key, ...]


class GoalVerificationContinuation(Contract):
    work_id: Key
    work_version: int = Field(ge=1)
    approved_command_id: Key
    decision_id: Key
    step_key: Key
    invocation: ToolInvocation


class GoalPursuitRestartAuthorization(Contract):
    authorization_id: Key
    predecessor_id: Key
    goal_id: Key
    goal_version: Key
    principal: PrincipalContext
    allowance: PursuitAllowance
    assessment_only: bool = Field(default=False, exclude_if=lambda value: not value)
    verification_only: bool = Field(default=False, exclude_if=lambda value: not value)
    reuse_saved_plan: bool = Field(default=False, exclude_if=lambda value: not value)
    settle_saved_read: bool = Field(default=False, exclude_if=lambda value: not value)
    # An explicit fresh authorization may retain terminal unknown model liabilities.
    # It does not settle them or authorize uncertain tool effects or a paused run.
    retained_unsettled_requests: tuple[Key, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def fresh_capacity(self) -> "GoalPursuitRestartAuthorization":
        if self.allowance.model_calls or self.allowance.tool_calls or self.allowance.unsettled:
            raise ValueError("A new admission requires fresh separately authorized capacity")
        if self.assessment_only and self.allowance.tool_limit:
            raise ValueError("An evidence-only restart cannot authorize tools")
        if self.verification_only and (self.assessment_only or self.allowance.tool_limit != 1):
            raise ValueError("Exact verification requires an allowance for one tool read")
        if self.reuse_saved_plan and (self.assessment_only or self.verification_only):
            raise ValueError("A saved pre-dispatch plan requires execution authority")
        if self.settle_saved_read and (self.verification_only or self.reuse_saved_plan):
            raise ValueError("Choose one saved Work continuation")
        if len(set(self.retained_unsettled_requests)) != len(self.retained_unsettled_requests):
            raise ValueError("Retained unknown requests must be unique")
        return self


class GoalPursuit(Contract):
    format_version: Literal[1] = 1
    pursuit_id: Key
    principal: PrincipalContext
    goal_id: Key
    goal_version: Key
    instruction: Annotated[str, Field(min_length=1, max_length=16000)]
    command_id: Key
    admission_number: int = Field(default=1, ge=1)
    predecessor_id: Key | None = None
    inherited_work_id: Key | None = None
    grant: GoalPursuitGrant
    allowance: PursuitAllowance
    assessment_only: bool = Field(default=False, exclude_if=lambda value: not value)
    verification: GoalVerificationContinuation | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    status: Literal["active", "waiting", "paused", "needs_attention", "achieved", "cancelled"] = (
        "active"
    )
    phase: Literal[
        "assess", "select", "handoff", "execute", "observe", "verify", "reassess", "close"
    ] = "assess"
    version: int = Field(default=1, ge=1)
    cycle: int = Field(default=0, ge=0)
    attempt: int = Field(default=0, ge=0)
    next_revision: int | None = Field(default=None, ge=0, exclude_if=lambda value: value is None)
    paused_from_status: Literal["active", "waiting", "needs_attention"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    assessment_id: Key | None = None
    next_run_id: Key | None = None
    expectation_id: Key | None = None
    work_id: Key | None = None
    step: GoalStepBasis | None = None
    destination_id: Key | None = None
    wait_reason: str | None = None
    message: str | None = None
    observation_ids: tuple[EvidenceId, ...] = ()
    required_source_ids: tuple[EvidenceId, ...] = ()
    wake_digest: str | None = None
    closure_version: Key | None = None
    preparation_correction_id: Key | None = None
    failure: GoalPursuitFailure | None = None
    proposal_revision: int = Field(default=0, ge=0)
    binding_revision: int = Field(default=0, ge=0, exclude_if=lambda value: value == 0)
    correction_feedback: Annotated[str, Field(max_length=4000)] | None = None

    @property
    def blocked_on_next(self) -> bool:
        return (
            self.status in {"waiting", "needs_attention"}
            and self.wait_reason == "no_supported_next"
        )

    @model_validator(mode="after")
    def phase_contract(self) -> "GoalPursuit":
        if self.verification is not None and (
            self.predecessor_id is None
            or self.assessment_only
            or self.grant.tools != (self.verification.invocation.tool,)
            or self.phase not in {"observe", "verify", "reassess", "close"}
        ):
            raise ValueError(
                "Verification continuation requires exact read-only recovery authority"
            )
        if self.phase == "verify" and self.verification is None:
            raise ValueError("Verification requires the saved check")
        if self.assessment_only and (
            self.grant.tools
            or self.allowance.tool_limit
            or self.phase not in {"assess", "observe", "reassess", "close"}
        ):
            raise ValueError("An evidence-only pursuit may only assess admitted originals")
        if self.status != "paused" and self.paused_from_status is not None:
            raise ValueError("A pause origin requires a paused pursuit")
        if (
            self.phase in {"select", "handoff", "execute", "observe", "close"}
            and self.assessment_id is None
        ):
            raise ValueError("This pursuit phase requires an assessment")
        if self.phase in {"handoff", "execute"} and self.next_run_id is None:
            raise ValueError("This pursuit phase requires a released Next")
        if self.phase == "execute" and (self.work_id is None or self.step is None):
            raise ValueError("Execution requires the exact adopted intervention")
        if (
            self.phase == "observe"
            and self.work_id is None
            and self.destination_id is None
            and self.inherited_work_id is None
        ):
            raise ValueError("Observation requires Work or an adopted child Goal")
        if self.inherited_work_id is not None and (
            self.predecessor_id is None or self.work_id is not None
        ):
            raise ValueError(
                "Inherited observation requires one exact predecessor without new Work"
            )
        if self.step is not None and (
            self.step.pursuit_id != self.pursuit_id
            or self.step.goal_id != self.goal_id
            or self.step.goal_version != self.goal_version
            or self.step.next_run_id != self.next_run_id
        ):
            raise ValueError("Intervention basis differs from its pursuit")
        if self.status == "achieved" and self.closure_version is None:
            raise ValueError("Achievement requires a canonical closure receipt")
        return self

    def validate_wait(self) -> None:
        """Validate a newly issued wait, without rejecting historical records on read."""
        if self.status != "waiting":
            return
        reason = self.wait_reason
        if reason not in PURSUIT_WAIT_REASONS:
            raise ValueError("Pursuit wait classification is unsupported")
        if reason == "work":
            valid = self.phase == "execute" and self.work_id is not None and self.step is not None
        elif reason in {"owner_choice", "goal", "reused_goal"}:
            valid = (
                self.phase == "handoff" and self.destination_id is not None and self.work_id is None
            )
        elif reason == "observation":
            valid = (
                self.phase == "observe"
                or (
                    (self.assessment_only or self.verification is not None)
                    and self.phase == "reassess"
                )
            ) and self.wake_digest is not None
        else:
            valid = (
                self.phase == "reassess"
                and self.assessment_id is not None
                and self.wake_digest is not None
            )
        if not valid:
            raise ValueError("Pursuit wait lacks its native phase or correlation")


def business_transition(status: str) -> Literal["select", "close"]:
    """Unknown outcome still permits a useful Next; absence of Next never means success."""
    return "close" if status == "achieved" else "select"
