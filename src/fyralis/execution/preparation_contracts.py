"""Pure, closed preparation values; native business readers remain app-owned."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from fyralis.execution.decisions import DecisionRequirementTemplate
from fyralis.execution.goal_completion import GoalCompletionBasis
from fyralis.execution.goal_pursuit import GoalStepBasis
from fyralis.foundation import PursuitAllowanceView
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
    goal_step: GoalStepBasis | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def exact_step(self) -> GoalPreparationContext:
        if self.goal_step is not None and (
            self.goal_step.goal_id != self.goal_id
            or self.goal_step.goal_version != self.goal_version
            or self.goal_step.next_run_id != self.next_run_id
            or self.goal_step.proposal_digest != self.proposal_digest
        ):
            raise ValueError("Goal step pins differ from preparation")
        return self


class RequestPreparationContext(Contract):
    kind: Literal["request_gap", "request_fulfillment"]
    request_id: Key
    expected_version: int = Field(ge=1)


class GoalCompletionPreparationContext(Contract):
    kind: Literal["goal_completion"] = "goal_completion"
    question_run_id: Key
    basis: GoalCompletionBasis


class WorkflowTrialPreparationContext(Contract):
    kind: Literal["workflow_trial"] = "workflow_trial"
    authoring_id: Key
    authoring_revision: int = Field(ge=1)
    draft_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    approval_reference: Key
    origin: AskPreparationContext | GoalPreparationContext | RequestPreparationContext


PreparationContext = Annotated[
    AskPreparationContext
    | GoalPreparationContext
    | GoalCompletionPreparationContext
    | RequestPreparationContext
    | WorkflowTrialPreparationContext,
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
    inputs: PreparationInputs | None = Field(default=None, exclude_if=lambda value: value is None)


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


class PursuitBoundStep(Contract):
    """An operational one-off proposal, deliberately not company Evidence or a method."""

    origin_kind: Literal["goal_pursuit"] = "goal_pursuit"
    local_step_key: Key
    proposal_receipt_id: Key
    draft_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    key: Key
    tools: tuple[ToolRef, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_tools(self) -> PursuitBoundStep:
        if len(set(self.tools)) != len(self.tools):
            raise ValueError("One-off steps require unique exact tools")
        return self


WorkStepBinding = BoundStep | DraftBoundStep | PursuitBoundStep


class ArgumentHandoff(Contract):
    source_step: Key
    target_step: Key
    source_tool: ToolRef
    target_tool: ToolRef
    output_pointer: Pointer
    argument_pointer: Pointer


class PreparationSlot(Contract):
    key: Key
    description: Annotated[str, Field(min_length=1, max_length=1000)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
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
        if self.key == "work_id" and (self.type != "string" or self.many):
            raise ValueError("The native work_id slot must be one string")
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


class PreparationInputs(Contract):
    """Authorized selected recipe disclosure, never a grant or an executable request."""

    slots: tuple[PreparationSlot, ...] = Field(max_length=64)
    values: dict[Key, JsonValue] = Field(default_factory=dict, max_length=64)
    locked_values: dict[Key, JsonValue] = Field(default_factory=dict, max_length=64)
    unknown_keys: tuple[Key, ...] = Field(default=(), max_length=64)


class BindingProposal(Contract):
    status: Literal["ready", "needs_input"]
    values: dict[Key, JsonValue] = Field(default_factory=dict, max_length=64)
    replaced_keys: tuple[Key, ...] = Field(default=(), max_length=64)
    explanation: Text
    question: Text | None = None

    @model_validator(mode="after")
    def coherent(self) -> BindingProposal:
        if (self.status == "needs_input") != (self.question is not None):
            raise ValueError("Only unresolved binding carries a question")
        if len(canonical_json(self.values).encode()) > 64000:
            raise ValueError("Binding values exceed the native preparation boundary")
        if len(set(self.replaced_keys)) != len(self.replaced_keys):
            raise ValueError("Replaced input keys must be unique")
        return self


class BindingRequest(Contract):
    pursuit_allowance: PursuitAllowanceView | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    command: PreparationCommand
    inputs: PreparationInputs
    feedback: PreparationFeedback
    clarification: Text | None = None


def bind_values(
    command: PreparationCommand, inputs: PreparationInputs, proposal: BindingProposal
) -> PreparationCommand:
    """Preserve native terms; all resulting values still require ordinary native admission."""
    if proposal.status != "ready":
        raise ValueError("Resolve the pending binding question before admission")
    changed = {
        key
        for key, value in command.values.items()
        if key not in proposal.values
        or canonical_json(proposal.values[key]) != canonical_json(value)
    }
    if changed != set(proposal.replaced_keys):
        raise ValueError("Account explicitly for every replaced or removed proposed input")
    if set(proposal.values) - {slot.key for slot in inputs.slots}:
        raise ValueError("Bind only the selected method's declared input names")
    if any(
        key in proposal.values and proposal.values[key] != value
        for key, value in inputs.locked_values.items()
    ):
        raise ValueError("Preserve exact native origin terms")
    from fyralis.execution.preparation import ParameterizedWorkPreparer

    for slot in inputs.slots:
        if slot.key not in proposal.values:
            continue
        value = proposal.values[slot.key]
        items = value if slot.many else [value]
        if not isinstance(items, list) or not items or len(items) > slot.max_items:
            raise ValueError(f"Provide a nonempty list for {slot.key}")
        if slot.type != "reference":
            for item in items:
                ParameterizedWorkPreparer._literal(slot, item)
    return PreparationCommand.model_validate(
        {
            **command.model_dump(),
            "values": proposal.values,
        }
    )


PreparationFeedback.model_rebuild()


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
    field: Literal["value", "native_id", "canonical_id", "revision"] = Field(
        default="value",
        description=(
            "For a declared reference slot select native_id, canonical_id or revision explicitly; "
            "value is only for scalar slots. Workspace resource_id arguments use native_id."
        ),
    )


ExpectedValue = Annotated[LiteralValue | SlotValue, Field(discriminator="kind")]


class ReadbackField(Contract):
    source: Literal["arguments", "result"]
    source_pointer: Pointer
    readback_pointer: Pointer


class ExactWriteReadback(Contract):
    """Installed comparison of the actual write and an independent read."""

    write_tool: ToolRef
    fields: tuple[ReadbackField, ...] = Field(min_length=2, max_length=24)

    @model_validator(mode="after")
    def coherent(self) -> ExactWriteReadback:
        if {field.source for field in self.fields} != {"arguments", "result"} or len(
            {field.readback_pointer for field in self.fields}
        ) != len(self.fields):
            raise ValueError(
                "Readback must compare saved identity and approved arguments at distinct fields"
            )
        return self


class CompletionCheckTemplate(Contract):
    key: Key
    description: Text
    tool: ToolRef
    pointer: Pointer
    # A host-bound Goal read can require a result without predicting the answer.
    # LiteralValue(value=None) still checks equality to JSON null.
    expected: ExpectedValue | None
    resources: tuple[ResourceSelector, ...] = Field(default=(), max_length=64)
    dependencies: tuple[ResourceSelector, ...] = Field(default=(), max_length=64)
    exact_write: ExactWriteReadback | None = Field(default=None, exclude_if=lambda v: v is None)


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


class StepRequirement(Contract):
    step_key: Key
    depends_on: tuple[Key, ...] = Field(default=(), max_length=12)
    readiness_checks: tuple[Key, ...] = Field(default=(), max_length=24)

    @model_validator(mode="after")
    def coherent(self) -> StepRequirement:
        if len(set(self.depends_on)) != len(self.depends_on) or len(
            set(self.readiness_checks)
        ) != len(self.readiness_checks):
            raise ValueError("Step prerequisites and readiness checks must be unique")
        if self.step_key in self.depends_on:
            raise ValueError("A step cannot depend on itself")
        return self


def validate_step_requirements(
    requirements: tuple[StepRequirement, ...],
    steps: tuple[WorkStepBinding, ...],
    check_tools: dict[str, ToolRef],
) -> None:
    step_tools = {step.key: step.tools for step in steps}
    order = {step.key: index for index, step in enumerate(steps)}
    if len({requirement.step_key for requirement in requirements}) != len(requirements):
        raise ValueError("Each admitted step can have one native requirement")
    for requirement in requirements:
        key = requirement.step_key
        if (
            key not in order
            or any(
                dependency not in order or order[dependency] >= order[key]
                for dependency in requirement.depends_on
            )
            or any(
                check_tools.get(check) not in step_tools[key]
                for check in requirement.readiness_checks
            )
        ):
            raise ValueError("Step requirements must bind earlier steps and their own check tools")


class PreparationTemplate(Contract):
    slots: tuple[PreparationSlot, ...] = Field(default=(), max_length=64)
    resources: tuple[ResourceSelector, ...] = Field(min_length=1, max_length=64)
    checks: tuple[CompletionCheckTemplate, ...] = Field(min_length=1, max_length=24)
    handoffs: tuple[ArgumentHandoff, ...] = Field(default=(), max_length=100)
    slot_arguments: tuple[SlotArgument, ...] = Field(default=(), max_length=100)
    step_requirements: tuple[StepRequirement, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    decision_requirements: tuple[DecisionRequirementTemplate, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )
    maintenance: MaintenanceTemplate | None = None

    @model_validator(mode="after")
    def coherent(self) -> PreparationTemplate:
        slots = {slot.key: slot for slot in self.slots}
        if len(slots) != len(self.slots) or len({c.key for c in self.checks}) != len(self.checks):
            raise ValueError("Preparation slot and completion keys must be unique")
        if len({r.key for r in self.decision_requirements}) != len(self.decision_requirements):
            raise ValueError("Decision requirement keys must be unique")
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
        if slot is None:
            raise ValueError(
                f"A value selector must name a compatible declared slot: '{value.slot}' "
                "is not declared. Declare it or use an existing slot."
            )
        if slot.type == "reference" and value.field == "value":
            raise ValueError(
                "A value selector must name a compatible declared slot: "
                f"reference slot '{value.slot}' requires field 'native_id', 'canonical_id' "
                "or 'revision'; workspace resource_id arguments use 'native_id'."
            )
        if slot.type != "reference" and value.field != "value":
            raise ValueError(
                "A value selector must name a compatible declared slot: "
                f"scalar slot '{value.slot}' requires field 'value'."
            )


def canonical_preparation_json(command: PreparationCommand) -> str:
    """One canonical codec for hashing and the immutable admission envelope."""
    return canonical_json(json.loads(command.model_dump_json()))
