"""Pure, closed preparation values; native business readers remain app-owned."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from fyralis.foundation import Contract
from fyralis.tools import ToolRef, canonical_json

if TYPE_CHECKING:
    from fyralis.execution.contracts import WorkInput, WorkRequest

Key = Annotated[str, Field(min_length=1, max_length=200)]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Pointer = Annotated[str, Field(pattern=r"^(/[^/]*)*$", max_length=500)]
WorkKind = Literal["execute", "build_tool", "learn_demonstration", "maintain_outcome"]


class CapabilityBindingRef(Contract):
    capability_id: Key
    capability_version: int = Field(ge=1)
    binding_version: int = Field(ge=1)


class AskPreparationContext(Contract):
    kind: Literal["ask"] = "ask"
    question_run_id: Key


class GoalPreparationContext(Contract):
    kind: Literal["goal_next"] = "goal_next"
    goal_id: Key
    goal_version: Key
    next_run_id: Key
    proposal_digest: Key


class RequestPreparationContext(Contract):
    kind: Literal["request_gap", "request_fulfillment"]
    request_id: Key
    expected_version: int = Field(ge=1)


class WorkflowTrialPreparationContext(Contract):
    kind: Literal["workflow_trial"] = "workflow_trial"
    authoring_id: Key
    authoring_revision: int = Field(ge=1)
    draft_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    approval_reference: Key
    origin: AskPreparationContext | GoalPreparationContext | RequestPreparationContext


PreparationContext = Annotated[
    AskPreparationContext | GoalPreparationContext | RequestPreparationContext | WorkflowTrialPreparationContext,
    Field(discriminator="kind"),
]


class PreparationCommand(Contract):
    format_version: Literal[1] = 1
    command_id: Key
    instruction: Annotated[str, Field(min_length=1, max_length=16000)]
    outcome: Text
    kind: WorkKind = "execute"
    context: PreparationContext
    selection: CapabilityBindingRef | None = None
    values: dict[Key, JsonValue] = Field(default_factory=dict, max_length=64)

    @model_validator(mode="after")
    def bounded(self) -> PreparationCommand:
        if len(canonical_json(self.values).encode()) > 64000:
            raise ValueError("Preparation values exceed the native input boundary")
        if self.context.kind == "request_gap" and self.selection is not None:
            raise ValueError("Gap gathering cannot invoke the unresolved provider capability")
        return self


def preparation_digest(command: PreparationCommand) -> str:
    return hashlib.sha256(canonical_json(command.model_dump(mode="json")).encode()).hexdigest()


class PreparationFeedback(Contract):
    status: Literal["needs_clarification", "unavailable", "denied"]
    message: Text
    slot: Key | None = None
    alternatives: tuple[Key, ...] = Field(default=(), max_length=24)


@dataclass(frozen=True)
class PreparedCommand:
    request: WorkRequest
    inputs: tuple[WorkInput, ...] = ()


class QualifiedStep(Contract):
    capability_id: Key
    capability_version: int = Field(ge=1)
    local_step_key: Key


def bound_step_key(step: QualifiedStep) -> str:
    return "step:" + hashlib.sha256(canonical_json(step.model_dump()).encode()).hexdigest()[:32]


class BoundStep(QualifiedStep):
    key: Key
    tools: tuple[ToolRef, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_tools(self) -> BoundStep:
        if len(set(self.tools)) != len(self.tools):
            raise ValueError("A bound step must use unique exact tool versions")
        return self


class DraftBoundStep(Contract):
    """An admitted proposal step, deliberately distinct from canonical capabilities."""

    origin_kind: Literal["workflow_draft"] = "workflow_draft"
    local_step_key: Key
    draft_evidence_id: Key
    draft_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    key: Key
    tools: tuple[ToolRef, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_tools(self) -> DraftBoundStep:
        if len(set(self.tools)) != len(self.tools):
            raise ValueError("A draft step must use unique exact tool versions")
        return self


WorkStepBinding = BoundStep | DraftBoundStep


class ArgumentHandoff(Contract):
    source_step: Key
    target_step: Key
    source_tool: ToolRef
    target_tool: ToolRef
    output_pointer: Pointer
    argument_pointer: Pointer


class PreparationSlot(Contract):
    key: Key
    type: Literal["string", "integer", "decimal", "boolean", "datetime", "reference"]
    required: bool = True
    reference_kind: Key | None = None
    many: bool = False
    max_items: int = Field(default=64, ge=1, le=64)
    max_length: int = Field(default=4000, ge=1, le=10000)
    minimum: str | None = Field(default=None, max_length=100)
    maximum: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def coherent(self) -> PreparationSlot:
        if (self.type == "reference") != (self.reference_kind is not None):
            raise ValueError("Only reference slots require an installed reference kind")
        if (self.minimum is not None or self.maximum is not None) and self.type not in {
            "integer",
            "decimal",
        }:
            raise ValueError("Numeric bounds apply only to numeric slots")
        try:
            bounds = [Decimal(v) for v in (self.minimum, self.maximum) if v is not None]
        except InvalidOperation as error:
            raise ValueError("Slot bounds must be finite decimals") from error
        if any(not value.is_finite() for value in bounds):
            raise ValueError("Slot bounds must be finite decimals")
        if len(bounds) == 2 and bounds[0] > bounds[1]:
            raise ValueError("Slot minimum must not exceed maximum")
        return self


class ResourceSelector(Contract):
    slot: Key
    field: Literal["native_id", "canonical_id"] = "native_id"
    role: Literal["input", "target", "destination"] = "input"


class LiteralValue(Contract):
    kind: Literal["literal"] = "literal"
    value: JsonValue


class SlotValue(Contract):
    kind: Literal["slot"] = "slot"
    slot: Key
    field: Literal["value", "native_id", "canonical_id", "revision"] = "value"


ExpectedValue = Annotated[LiteralValue | SlotValue, Field(discriminator="kind")]


class CompletionCheckTemplate(Contract):
    key: Key
    description: Text
    tool: ToolRef
    pointer: Pointer
    expected: ExpectedValue
    resources: tuple[ResourceSelector, ...] = Field(default=(), max_length=64)
    dependencies: tuple[ResourceSelector, ...] = Field(default=(), max_length=64)


class SlotArgument(Contract):
    target_step: Key
    target_tool: ToolRef
    argument_pointer: Pointer
    source: ExpectedValue


class MaintenanceTemplate(Contract):
    subjects: tuple[ResourceSelector, ...] = Field(min_length=1, max_length=64)
    ends_at_slot: Key
    fresh_for_seconds: int = Field(ge=1, le=2_678_400)
    max_repairs: int = Field(ge=0, le=1000)


class PreparationTemplate(Contract):
    slots: tuple[PreparationSlot, ...] = Field(default=(), max_length=64)
    resources: tuple[ResourceSelector, ...] = Field(min_length=1, max_length=64)
    checks: tuple[CompletionCheckTemplate, ...] = Field(min_length=1, max_length=24)
    handoffs: tuple[ArgumentHandoff, ...] = Field(default=(), max_length=100)
    slot_arguments: tuple[SlotArgument, ...] = Field(default=(), max_length=100)
    maintenance: MaintenanceTemplate | None = None

    @model_validator(mode="after")
    def coherent(self) -> PreparationTemplate:
        slots = {slot.key: slot for slot in self.slots}
        if len(slots) != len(self.slots) or len({c.key for c in self.checks}) != len(self.checks):
            raise ValueError("Preparation slot and completion keys must be unique")
        selectors = [*self.resources]
        if self.maintenance is not None:
            selectors.extend(self.maintenance.subjects)
            expiry = slots.get(self.maintenance.ends_at_slot)
            if expiry is None or expiry.type != "datetime" or expiry.many or not expiry.required:
                raise ValueError("Maintenance expiry requires one required aware datetime slot")
        for check in self.checks:
            selectors.extend((*check.resources, *check.dependencies))
            if isinstance(check.expected, SlotValue):
                self._slot_value(check.expected, slots)
        for selector in selectors:
            if selector.slot not in slots or slots[selector.slot].type != "reference":
                raise ValueError("Resources must select declared reference slots")
        destinations = [(h.target_step, h.target_tool, h.argument_pointer) for h in self.handoffs]
        for argument in self.slot_arguments:
            if isinstance(argument.source, SlotValue):
                self._slot_value(argument.source, slots)
            destinations.append(
                (argument.target_step, argument.target_tool, argument.argument_pointer)
            )
        if len(set(destinations)) != len(destinations):
            raise ValueError("A target argument has exactly one declared source")
        return self

    @staticmethod
    def _slot_value(value: SlotValue, slots: dict[str, PreparationSlot]) -> None:
        slot = slots.get(value.slot)
        if slot is None or ((value.field != "value") != (slot.type == "reference")):
            raise ValueError("A value selector must name a compatible declared slot")


def canonical_preparation_json(command: PreparationCommand) -> str:
    """One canonical codec for hashing and the immutable admission envelope."""
    return canonical_json(json.loads(command.model_dump_json()))
