"""Requester decisions bind original results and one exact admitted action; never grants."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, PrincipalId
from fyralis.tools import ToolInvocation, ToolResult, canonical_json

if TYPE_CHECKING:
    from fyralis.execution.contracts import WorkFrame

Key = Annotated[str, Field(min_length=1, max_length=200)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class DecisionRequirementTemplate(Contract):
    key: Key
    question: Annotated[str, Field(min_length=1, max_length=4000)]
    respondent: Literal["requester"] = "requester"
    basis_steps: tuple[Key, ...] = Field(min_length=1, max_length=12)
    guarded_steps: tuple[Key, ...] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def distinct_steps(self) -> DecisionRequirementTemplate:
        if (
            len(set(self.basis_steps)) != len(self.basis_steps)
            or len(set(self.guarded_steps)) != len(self.guarded_steps)
            or set(self.basis_steps) & set(self.guarded_steps)
        ):
            raise ValueError("Decision basis and guarded steps must be unique and separate")
        return self


class DecisionRequirement(DecisionRequirementTemplate):
    expires_at: datetime

    @model_validator(mode="after")
    def aware_expiry(self) -> DecisionRequirement:
        if self.expires_at.tzinfo is None:
            raise ValueError("Decision expiry requires a timezone")
        return self


class DecisionPrompt(Contract):
    requirement_id: Key
    basis_digest: Digest
    result_commands: tuple[Key, ...] = Field(min_length=1, max_length=10000)
    step_key: Key
    action: ToolInvocation
    expires_at: datetime

    @model_validator(mode="after")
    def aware_expiry(self) -> DecisionPrompt:
        if self.expires_at.tzinfo is None:
            raise ValueError("Decision prompt expiry requires a timezone")
        return self


class DecisionReply(Contract):
    basis_digest: Digest
    choice: Literal["approve", "revise"]


class DecisionReceipt(Contract):
    prompt: DecisionPrompt
    choice: Literal["approve", "revise"]
    actor_id: PrincipalId
    command_id: Key
    decided_at: datetime

    @model_validator(mode="after")
    def timely(self) -> DecisionReceipt:
        if self.decided_at.tzinfo is None or self.decided_at >= self.prompt.expires_at:
            raise ValueError("Decision receipts require authenticated time before expiry")
        return self


def decision_prompt(
    frame: WorkFrame, rule: DecisionRequirement, now: datetime
) -> DecisionPrompt | None:
    if (
        frame.pending is None
        or frame.active_step_key not in rule.guarded_steps
        or now >= min(rule.expires_at, frame.request.deadline)
    ):
        return None
    results = _basis_results(frame, rule)
    if {frame.invocation_steps[r.command_id] for r in results} != set(rule.basis_steps):
        return None
    basis = _decision_basis(frame, rule, results)
    return DecisionPrompt(
        requirement_id=rule.key,
        basis_digest=hashlib.sha256(canonical_json(basis).encode()).hexdigest(),
        result_commands=tuple(r.command_id for r in results),
        step_key=frame.active_step_key,
        action=frame.pending,
        expires_at=min(rule.expires_at, frame.request.deadline),
    )


def _basis_results(frame: WorkFrame, rule: DecisionRequirement) -> tuple[ToolResult, ...]:
    return tuple(
        result
        for result in frame.results
        if result.status == "completed"
        and result.command_id not in frame.invalidated_commands
        and frame.invocation_steps.get(result.command_id) in rule.basis_steps
    )


def _decision_basis(
    frame: WorkFrame, rule: DecisionRequirement, results: tuple[ToolResult, ...]
) -> dict[str, Any]:
    assert frame.pending is not None
    return {
        "work_id": frame.request.command_id,
        "labels": [label.model_dump(mode="json") for label in frame.effective_labels()],
        "prior_revisions": [
            r.command_id
            for r in frame.decision_receipts
            if r.choice == "revise" and r.prompt.requirement_id == rule.key
        ],
        "requirement": rule.model_dump(mode="json"),
        "results": [r.model_dump(mode="json") for r in results],
        "inputs": [i.model_dump(mode="json") for i in frame.inputs],
        "action": frame.pending.model_dump(mode="json"),
        "step_key": frame.active_step_key,
        "resources": sorted(frame.request.resource_ids or ()),
        "plan": frame.plan_history[-1].model_dump(mode="json") if frame.plan_history else None,
    }


def decision_review_basis(frame: WorkFrame) -> dict[str, Any] | None:
    """Present the exact native digest basis once, without repeated execution history.

    This pure view is not authority. Confirmation still uses all existing fresh
    source, requester, version, expiry, result and action fences.
    """
    prompt = frame.wait.decision if frame.wait is not None else None
    if prompt is None or frame.pending is None:
        return None
    rule = next(
        (item for item in frame.request.decision_requirements if item.key == prompt.requirement_id),
        None,
    )
    if rule is None:
        return None
    results = _basis_results(frame, rule)
    if (
        tuple(result.command_id for result in results) != prompt.result_commands
        or frame.pending != prompt.action
        or frame.active_step_key != prompt.step_key
        or prompt.expires_at != min(rule.expires_at, frame.request.deadline)
    ):
        return None
    basis = _decision_basis(frame, rule, results)
    if hashlib.sha256(canonical_json(basis).encode()).hexdigest() != prompt.basis_digest:
        return None
    return basis


def decision_authorized(frame: WorkFrame, prompt: DecisionPrompt) -> bool:
    return any(
        r.choice == "approve" and r.prompt == prompt and r.decided_at < prompt.expires_at
        for r in frame.decision_receipts
    )


def decisions_completed(frame: WorkFrame) -> bool:
    """Past accepted effects remain facts after approval expires; no future authority follows."""
    for rule in frame.request.decision_requirements:
        for step in rule.guarded_steps:
            if not any(
                result.status == "completed"
                and result.command_id not in frame.invalidated_commands
                and frame.invocation_steps.get(result.command_id) == step
                and any(
                    r.choice == "approve"
                    and r.prompt.requirement_id == rule.key
                    and r.prompt.action.command_id == result.command_id
                    and r.decided_at < r.prompt.expires_at
                    for r in frame.decision_receipts
                )
                for result in frame.results
            ):
                return False
    return True
