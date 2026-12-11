"""Host-issued work admission; optional recipes never confer model-authored grants."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import JsonValue

from fyralis.execution.conditions import MaintainedCondition
from fyralis.execution.contracts import ArgumentConstraint, CompletionCheck, WorkInput, WorkRequest
from fyralis.execution.decisions import DecisionRequirement
from fyralis.execution.goal_completion import GoalCompletionBasis
from fyralis.execution.grounding import (
    CompanyReferenceCandidate,
    CompanyReferenceResolver,
    GroundedReference,
    GroundedWorkAdmission,
    GroundingResult,
    PreparationEnvelope,
    WorkPreparationNeeded,
    _normalized,
)
from fyralis.execution.preparation_contracts import (
    CapabilityBindingRef,
    GoalPreparationContext,
    LiteralValue,
    PreparationCommand,
    PreparationFeedback,
    PreparationInputs,
    PreparationSlot,
    PreparationTemplate,
    PreparedCommand,
    ResourceSelector,
    SlotValue,
    WorkStepBinding,
)
from fyralis.foundation import PrincipalContext, can_read
from fyralis.tools import ToolDescription, ToolRef, canonical_json


@dataclass(frozen=True)
class PreparationRecipe:
    template: PreparationTemplate
    selection: CapabilityBindingRef | None = None
    step_bindings: tuple[WorkStepBinding, ...] = ()
    inputs: tuple[WorkInput, ...] = ()
    locked_values: dict[str, JsonValue] = field(default_factory=dict)
    extra_tools: tuple[ToolRef, ...] = ()
    extra_resource_ids: frozenset[str] = frozenset()
    goal_completion: GoalCompletionBasis | None = None


@dataclass(frozen=True)
class PreparationAuthority:
    policy_id: str
    policy_version: int
    tools: tuple[ToolRef, ...]
    resource_ids: frozenset[str]
    max_model_calls: int
    max_tool_calls: int
    deadline: datetime


@dataclass(frozen=True)
class VerifierResourceMismatch:
    key: str
    tool: ToolRef
    requested: frozenset[str]
    granted: frozenset[str]


class NativeSlotResolver:
    """One bounded directory adapter for arbitrary declared reference slots."""

    def __init__(
        self,
        *,
        candidates: Callable[[PrincipalContext], tuple[CompanyReferenceCandidate, ...]],
        current: Callable[[PrincipalContext, GroundedReference], bool],
    ):
        self.candidates, self.current = candidates, current

    def __call__(
        self,
        principal: PrincipalContext,
        slot: PreparationSlot,
        value: JsonValue,
        command: PreparationCommand,
        context: tuple[GroundedReference, ...],
    ) -> GroundedReference | PreparationFeedback:
        candidates = self.candidates(principal)
        if len(candidates) > 256:
            raise ValueError("Native reference discovery must narrow its candidate population")
        options = tuple(
            candidate
            for candidate in candidates
            if can_read(candidate.reference.access, principal)
            and slot.reference_kind in {candidate.reference.key, candidate.reference.native_kind}
        )
        if (
            isinstance(value, dict)
            and set(value)
            in (
                {"native_id"},
                {"native_id", "connection_id", "reference_kind"},
            )
            and all(isinstance(part, str) for part in value.values())
        ):
            selected = tuple(
                option
                for option in options
                if option.reference.native_id == value["native_id"]
                and option.reference.connection_id
                == value.get("connection_id", option.reference.connection_id)
                and option.reference.native_kind
                == value.get("reference_kind", option.reference.native_kind)
            )
        elif value is None or isinstance(value, str):
            selected = CompanyReferenceResolver._select(
                _normalized(value if isinstance(value, str) else command.instruction),
                options,
                frozenset(
                    identity
                    for ref in context[-1:]
                    for identity in (ref.native_id, ref.canonical_id)
                    if identity is not None
                ),
                allow_defaults=value is None,
            )
        else:
            return PreparationFeedback(
                status="needs_clarification",
                message=f"Choose a named current {slot.key}.",
                slot=slot.key,
            )
        if len(selected) != 1 or not self.current(principal, selected[0].reference):
            return PreparationFeedback(
                status="needs_clarification",
                slot=slot.key,
                message=f"Specify the current {slot.key}; its identity is missing or ambiguous.",
                alternatives=tuple(dict.fromkeys(option.aliases[0] for option in options))[:24],
            )
        return selected[0].reference.model_copy(update={"key": slot.key})


ResolvedValue = JsonValue | GroundedReference | tuple[GroundedReference, ...]


class ParameterizedWorkPreparer:
    """Interpret binding data once; authority and native readers never come from the model."""

    def __init__(
        self,
        admission: GroundedWorkAdmission,
        *,
        recipe: Callable[
            [PrincipalContext, PreparationCommand], PreparationRecipe | PreparationFeedback
        ],
        authority: Callable[[PrincipalContext, PreparationCommand], PreparationAuthority | None],
        resolve_reference: Callable[
            [
                PrincipalContext,
                PreparationSlot,
                JsonValue,
                PreparationCommand,
                tuple[GroundedReference, ...],
            ],
            GroundedReference | PreparationFeedback,
        ],
        reference_authorized: Callable[[PrincipalContext, GroundedReference], bool],
        reference_current: Callable[[PrincipalContext, GroundedReference], bool],
        tools: Callable[[PrincipalContext], tuple[ToolDescription, ...]],
        historical_recipe: Callable[
            [PrincipalContext, PreparationCommand], PreparationRecipe | PreparationFeedback
        ]
        | None = None,
        historical_authority: Callable[
            [PrincipalContext, PreparationCommand], PreparationAuthority | None
        ]
        | None = None,
        new_work_limits: tuple[int, int] | None = None,
    ):
        self.admission, self.recipe, self.authority = admission, recipe, authority
        self.resolve_reference = resolve_reference
        self.reference_authorized, self.reference_current = reference_authorized, reference_current
        self.tools = tools
        self.validate_goal_request: (
            Callable[
                [PrincipalContext, WorkRequest, dict[ToolRef, ToolDescription]],
                PreparationFeedback | None,
            ]
            | None
        ) = None
        self.historical_recipe = historical_recipe or recipe
        self.historical_authority = historical_authority or authority
        self.new_work_limits = new_work_limits
        if new_work_limits is not None and any(
            type(v) is not int or v < 1 for v in new_work_limits
        ):
            raise ValueError("New Work limits must be positive integers")
        if admission.authorize_command is not None:
            raise ValueError("One installed generic preparer owns this admission reader")
        admission.authorize_command = self._authorize

    @staticmethod
    def _literal(slot: PreparationSlot, value: JsonValue) -> JsonValue:
        if slot.type == "string":
            if not isinstance(value, str) or len(value) > slot.max_length:
                raise ValueError("a bounded string")
        elif slot.type == "boolean":
            if type(value) is not bool:
                raise ValueError("a boolean")
        elif slot.type in {"integer", "decimal"}:
            if (slot.type == "integer" and type(value) is not int) or (
                slot.type == "decimal" and not isinstance(value, str)
            ):
                raise ValueError("an integer" if slot.type == "integer" else "a decimal string")
            try:
                number = Decimal(str(value))
            except InvalidOperation as error:
                raise ValueError("a finite decimal") from error
            if (
                not number.is_finite()
                or (slot.minimum is not None and number < Decimal(slot.minimum))
                or (slot.maximum is not None and number > Decimal(slot.maximum))
            ):
                raise ValueError("a value within its declared numeric bounds")
        elif slot.type == "datetime":
            if not isinstance(value, str):
                raise ValueError("an aware ISO datetime")
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                raise ValueError("an aware ISO datetime")
            value = parsed.isoformat()
        else:
            raise ValueError("a native reference")
        return value

    def _values(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        template: PreparationTemplate,
        locked_values: dict[str, JsonValue],
    ) -> tuple[dict[str, ResolvedValue], tuple[GroundedReference, ...]] | PreparationFeedback:
        if set(command.values) - {slot.key for slot in template.slots}:
            return PreparationFeedback(
                status="needs_clarification",
                message="Use only the selected ability's named inputs.",
            )
        if any(slot.key == "work_id" for slot in template.slots):
            if locked_values.get("work_id", command.command_id) != command.command_id:
                return PreparationFeedback(
                    status="denied",
                    slot="work_id",
                    message="Preserve the exact native terms for work_id.",
                )
            # Issuance, replay and fresh reuse all derive this identity from the native command.
            # It is never guessed by the authoring model or requested from the employee.
            locked_values = {**locked_values, "work_id": command.command_id}
        values: dict[str, ResolvedValue] = {}
        refs: list[GroundedReference] = []
        for slot in template.slots:
            if (
                slot.key in locked_values
                and slot.key in command.values
                and (command.values[slot.key] != locked_values[slot.key])
            ):
                return PreparationFeedback(
                    status="denied",
                    slot=slot.key,
                    message=f"Preserve the exact native terms for {slot.key}.",
                )
            value = locked_values.get(slot.key, command.values.get(slot.key))
            if (
                value is None
                and command.kind != "maintain_outcome"
                and template.maintenance is not None
                and slot.key == template.maintenance.ends_at_slot
            ):
                # The maintenance expiry is mandatory only when issuing that mandate.
                continue
            if value is None and not slot.required:
                continue
            if value is None and slot.type != "reference":
                return PreparationFeedback(
                    status="needs_clarification",
                    slot=slot.key,
                    message=f"Specify {slot.key} ({slot.type}).",
                )
            incoming = value if slot.many else [value]
            if not isinstance(incoming, list) or not incoming or len(incoming) > slot.max_items:
                return PreparationFeedback(
                    status="needs_clarification",
                    slot=slot.key,
                    message=f"Provide a bounded nonempty list for {slot.key}.",
                )
            resolved: list[Any] = []
            for index, item in enumerate(incoming):
                if slot.type == "reference":
                    result = self.resolve_reference(principal, slot, item, command, tuple(refs))
                    if isinstance(result, PreparationFeedback):
                        return result
                    result = result.model_copy(
                        update={"key": f"{slot.key}:{index}" if slot.many else slot.key}
                    )
                    if not self.reference_authorized(
                        principal, result
                    ) or not self.reference_current(principal, result):
                        return PreparationFeedback(
                            status="denied",
                            slot=slot.key,
                            message=f"Current source permission does not cover {slot.key}.",
                        )
                    refs.append(result)
                    resolved.append(result)
                else:
                    try:
                        resolved.append(self._literal(slot, item))
                    except (ValueError, TypeError) as error:
                        return PreparationFeedback(
                            status="needs_clarification",
                            slot=slot.key,
                            message=f"Provide {slot.key} as {error}.",
                        )
            values[slot.key] = (
                tuple(resolved)
                if slot.many and slot.type == "reference"
                else (resolved if slot.many else resolved[0])
            )
        return values, tuple(refs)

    @staticmethod
    def _select(value: SlotValue, values: dict[str, ResolvedValue]) -> Any:
        if value.slot not in values:
            raise ValueError(f"Specify required input {value.slot} before preparation")
        selected = values[value.slot]
        if isinstance(selected, tuple):
            if value.field == "value":
                raise ValueError("Reference values require an explicit native field selector")
            items = tuple(getattr(ref, value.field) for ref in selected)
            if any(item is None for item in items):
                raise ValueError(f"Input {value.slot} lacks a required {value.field}")
            return items
        if isinstance(selected, GroundedReference):
            if value.field == "value":
                raise ValueError("Reference values require an explicit native field selector")
            result = getattr(selected, value.field)
            if result is None:
                raise ValueError(f"Input {value.slot} has no current {value.field}")
            return result
        if value.field != "value":
            raise ValueError("Reference field selectors require one exact reference")
        return selected

    @staticmethod
    def _resources(
        selectors: tuple[ResourceSelector, ...], values: dict[str, ResolvedValue]
    ) -> frozenset[str]:
        resources = set()
        for selector in selectors:
            selected = values.get(selector.slot)
            refs = selected if isinstance(selected, tuple) else (selected,)
            for ref in refs:
                if not isinstance(ref, GroundedReference):
                    raise ValueError(f"Specify required reference {selector.slot}")
                identity = getattr(ref, selector.field)
                if not identity:
                    raise ValueError(f"Reference {selector.slot} lacks {selector.field}")
                resources.add(identity)
        return frozenset(resources)

    def preview_verifier_resources(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        recipe: PreparationRecipe,
        tools: tuple[ToolDescription, ...],
    ) -> tuple[dict[str, frozenset[str]] | None, tuple[VerifierResourceMismatch, ...]]:
        """Check a proposal's known bindings without issuing or authorizing Work."""
        resolved = self._values(principal, command, recipe.template, recipe.locked_values)
        if isinstance(resolved, PreparationFeedback):
            return None, ()  # The normal preparation path owns unresolved inputs.
        values, _ = resolved
        try:
            checks = tuple(
                (check.key, check.tool, self._resources(check.resources, values))
                for check in recipe.template.checks
            )
        except ValueError:
            return None, ()  # Keep missing-selector feedback on the issuance path.
        return (
            {key: resources for key, _, resources in checks},
            self._verifier_resource_mismatches(checks, {tool.tool: tool for tool in tools}),
        )

    @staticmethod
    def _verifier_resource_mismatches(
        checks: tuple[tuple[str, ToolRef, frozenset[str]], ...],
        tools: dict[ToolRef, ToolDescription],
    ) -> tuple[VerifierResourceMismatch, ...]:
        return tuple(
            VerifierResourceMismatch(key, tool, requested, granted)
            for key, tool, requested in checks
            if tool in tools and not requested <= (granted := frozenset(tools[tool].resource_ids))
        )

    @staticmethod
    def reference_input(ref: GroundedReference) -> WorkInput:
        return WorkInput(
            key="preparation:" + ref.key,
            kind="evidence",
            reference=ref.source_reference,
            version=ref.source_version,
            content_json=canonical_json({"grounded_reference": ref.model_dump(mode="json")}),
            access=ref.access,
        )

    def authorize_input(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not item.key.startswith("preparation:") or item.kind != "evidence":
            return False
        import json

        try:
            ref = GroundedReference.model_validate_json(
                canonical_json(json.loads(item.content_json)["grounded_reference"])
            )
        except (ValueError, KeyError, TypeError):
            return False
        return self.reference_input(ref) == item and self.reference_authorized(principal, ref)

    def input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(principal, item):
            return False
        import json

        ref = GroundedReference.model_validate_json(
            canonical_json(json.loads(item.content_json)["grounded_reference"])
        )
        return self.reference_current(principal, ref)

    def _authorize(
        self,
        principal: PrincipalContext,
        request: WorkRequest,
        envelope: PreparationEnvelope,
        policy_id: str,
        policy_version: int,
    ) -> bool:
        authority = self.historical_authority(principal, envelope.command)
        if authority is None or (
            authority.policy_id != policy_id
            or authority.policy_version != policy_version
            or not set(request.tools) <= set(authority.tools)
            or not (request.resource_ids or frozenset()) <= authority.resource_ids
            or request.max_model_calls > authority.max_model_calls
            or request.max_tool_calls > authority.max_tool_calls
            or request.deadline > authority.deadline
            or not all(self.reference_authorized(principal, ref) for ref in envelope.references)
        ):
            return False
        try:
            recipe = self.historical_recipe(principal, envelope.command)
        except (PermissionError, ValueError):
            return False
        return (
            isinstance(recipe, PreparationRecipe)
            and recipe.template == envelope.template
            and recipe.step_bindings == request.step_bindings
            and recipe.goal_completion == request.goal_completion
            and recipe.inputs
            == tuple(item for item in envelope.inputs if not item.key.startswith("preparation:"))
        )

    def prepare_command_request(
        self, principal: PrincipalContext, command: PreparationCommand
    ) -> PreparedCommand | PreparationFeedback:
        recovered = self.admission.recover_command(principal, command)
        if recovered is not None:
            return recovered
        recipe = self.recipe(principal, command)
        if isinstance(recipe, PreparationFeedback):
            return recipe
        if recipe.selection != command.selection:
            raise ValueError("Native preparation must preserve its selected capability binding")
        authority = self.authority(principal, command)
        if authority is None:
            return PreparationFeedback(status="denied", message="Current host admission is absent.")
        resolved = self._values(principal, command, recipe.template, recipe.locked_values)
        if isinstance(resolved, PreparationFeedback):
            input_prompt = PreparationInputs(
                slots=recipe.template.slots,
                values=command.values,
                locked_values={
                    **recipe.locked_values,
                    **(
                        {"work_id": command.command_id}
                        if any(s.key == "work_id" for s in recipe.template.slots)
                        else {}
                    ),
                },
                unknown_keys=tuple(
                    sorted(set(command.values) - {slot.key for slot in recipe.template.slots})
                ),
            )
            return PreparationFeedback.model_validate(
                {
                    **resolved.model_dump(),
                    "inputs": input_prompt,
                }
            )
        values, refs = resolved
        maintenance = None
        deadline = authority.deadline
        try:
            scope = self._resources(recipe.template.resources, values)
            if command.kind == "maintain_outcome":
                declared = recipe.template.maintenance
                if declared is None:
                    return PreparationFeedback(
                        status="unavailable",
                        message="This binding has no maintained-condition template.",
                    )
                expiry = values.get(declared.ends_at_slot)
                if not isinstance(expiry, str):
                    raise ValueError("Specify the admitted aware maintenance end")
                deadline = min(deadline, datetime.fromisoformat(expiry))
                maintenance = MaintainedCondition(
                    subject_ids=tuple(sorted(self._resources(declared.subjects, values))),
                    ends_at=deadline,
                    fresh_for_seconds=declared.fresh_for_seconds,
                    max_repairs=declared.max_repairs,
                )
            checks = tuple(
                CompletionCheck(
                    key=check.key,
                    description=check.description,
                    tool=check.tool,
                    pointer=check.pointer,
                    equals_json=canonical_json(
                        check.expected.value
                        if isinstance(check.expected, LiteralValue)
                        else self._select(check.expected, values)
                    )
                    if check.expected is not None
                    else None,
                    resource_ids=self._resources(check.resources, values),
                    depends_on_resource_ids=self._resources(check.dependencies, values),
                    exact_write=check.exact_write,
                )
                for check in recipe.template.checks
            )
            constraints = tuple(
                ArgumentConstraint(
                    step_key=argument.target_step,
                    tool=argument.target_tool,
                    pointer=argument.argument_pointer,
                    equals_json=canonical_json(
                        argument.source.value
                        if isinstance(argument.source, LiteralValue)
                        else self._select(argument.source, values)
                    ),
                )
                for argument in recipe.template.slot_arguments
            )
        except ValueError as error:
            return PreparationFeedback(status="needs_clarification", message=str(error))
        scope = scope | recipe.extra_resource_ids
        tools = tuple(
            dict.fromkeys(
                (
                    *recipe.extra_tools,
                    *(tool for step in recipe.step_bindings for tool in step.tools),
                    *(check.tool for check in checks),
                )
            )
        )
        available = {tool.tool: tool for tool in self.tools(principal)}
        if (
            not scope
            or not scope <= authority.resource_ids
            or not set(tools) <= set(authority.tools)
        ):
            return PreparationFeedback(status="denied", message="Work exceeds current host scope.")
        if any(tool not in available for tool in tools):
            return PreparationFeedback(
                status="unavailable", message="An exact required tool is unavailable."
            )
        if self._verifier_resource_mismatches(
            tuple((check.key, check.tool, check.resource_ids) for check in checks), available
        ):
            return PreparationFeedback(
                status="denied", message="Verifier grants do not cover these inputs."
            )
        pins: dict[str, Any] = {}
        if command.selection is not None:
            pins.update(
                capability_id=command.selection.capability_id,
                capability_version=command.selection.capability_version,
                execution_binding_version=command.selection.binding_version,
            )
        if isinstance(command.context, GoalPreparationContext):
            pins.update(
                goal_id=command.context.goal_id,
                goal_version=command.context.goal_version,
                goal_next_run_id=command.context.next_run_id,
                goal_step=command.context.goal_step,
            )
        if recipe.goal_completion is not None:
            pins.update(
                goal_id=recipe.goal_completion.goal_id,
                goal_version=recipe.goal_completion.goal_version,
                goal_completion=recipe.goal_completion,
            )
        request = WorkRequest(
            command_id=command.command_id,
            outcome=command.outcome,
            preparation_version=1,
            resource_ids=scope,
            checks=checks,
            tools=tools,
            max_model_calls=min(authority.max_model_calls, self.new_work_limits[0])
            if self.new_work_limits
            else authority.max_model_calls,
            max_tool_calls=min(authority.max_tool_calls, self.new_work_limits[1])
            if self.new_work_limits
            else authority.max_tool_calls,
            deadline=deadline,
            maintenance=maintenance,
            step_bindings=recipe.step_bindings,
            step_requirements=recipe.template.step_requirements,
            handoffs=recipe.template.handoffs,
            argument_constraints=constraints,
            decision_requirements=tuple(
                DecisionRequirement(**rule.model_dump(), expires_at=deadline)
                for rule in recipe.template.decision_requirements
            ),
            **pins,
        )
        if request.goal_step is not None and self.validate_goal_request is not None:
            feedback = self.validate_goal_request(
                principal, request, {tool: available[tool] for tool in tools}
            )
            if feedback is not None:
                return feedback
        inputs = (*recipe.inputs, *(self.reference_input(ref) for ref in refs))
        return self.admission.issue_command(
            principal,
            command,
            request,
            PreparationEnvelope(
                command=command, references=refs, inputs=inputs, template=recipe.template
            ),
            policy_id=authority.policy_id,
            policy_version=authority.policy_version,
        )


@dataclass(frozen=True)
class WorkTemplate:
    request: WorkRequest
    kind: Literal["execute", "build_tool", "learn_demonstration", "maintain_outcome"]
    # Host routing can resolve an exact case/provider. Source/model text never installs a route.
    matches: Callable[[str, str], bool] = lambda message, outcome: True

    def __post_init__(self) -> None:
        if self.request.resource_ids is None:
            raise ValueError("Ask work templates require an explicit resource scope")


class WorkPreparer:
    def __init__(
        self,
        templates: Callable[[PrincipalContext], tuple[WorkTemplate, ...]] = lambda p: (),
        *,
        grounded: GroundedWorkAdmission | None = None,
    ):
        # Resolve current host scope on every admission, including resumed work.
        self.templates = templates
        self.grounded = grounded

    def explain(
        self, principal: PrincipalContext, message: str, outcome: str, kind: str
    ) -> GroundingResult | None:
        candidates = [
            t for t in self.templates(principal) if t.kind == kind and t.matches(message, outcome)
        ]
        if len(candidates) > 1:
            return GroundingResult(
                status="needs_clarification",
                question="Specify which configured company procedure to use.",
            )
        if candidates or self.grounded is None:
            return None
        return self.grounded.explain(principal, message, outcome, kind)

    def __call__(
        self, principal: PrincipalContext, command_id: str, message: str, outcome: str, kind: str
    ) -> WorkRequest | None:
        candidates = [
            t for t in self.templates(principal) if t.kind == kind and t.matches(message, outcome)
        ]
        if not candidates and self.grounded is not None:
            prepared = self.grounded.prepare_result(principal, command_id, message, outcome, kind)
            if isinstance(prepared, GroundingResult):
                raise WorkPreparationNeeded(prepared)
            return prepared
        if len(candidates) != 1:
            return None
        # Absolute host deadline/checks/tool versions remain fixed across submission retries.
        return candidates[0].request.model_copy(
            update={"command_id": command_id, "outcome": outcome}
        )

    def authorize(self, principal: PrincipalContext, request: WorkRequest) -> bool:
        if request.admission_id is not None:
            return self.grounded is not None and self.grounded.authorize(principal, request)
        return any(
            request
            == template.request.model_copy(
                update={
                    "command_id": request.command_id,
                    "outcome": request.outcome,
                    "instruction_digest": request.instruction_digest,
                }
            )
            for template in self.templates(principal)
        )
