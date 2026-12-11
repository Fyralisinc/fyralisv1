"""Native company/Goal/Request readers around the one parameterized work builder."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import TYPE_CHECKING, Any, Protocol

from psycopg import Connection
from pydantic import JsonValue, TypeAdapter

from fyralis.app.capability_execution import CapabilityExecutionService
from fyralis.execution import (
    CapabilityBindingRef,
    GoalPreparationContext,
    GroundedReference,
    GroundedWorkAdmission,
    NativeSlotResolver,
    ParameterizedWorkPreparer,
    PreparationAuthority,
    PreparationCommand,
    PreparationFeedback,
    PreparationRecipe,
    PreparedCommand,
    WorkInput,
    WorkRequest,
)
from fyralis.foundation import AccessLabel, PrincipalContext
from fyralis.semantic_loop import CapabilityReference, GoalNextQuestion
from fyralis.semantic_loop import GoalNextRecommendation

if TYPE_CHECKING:
    from fyralis.app.capability_request_work import CapabilityRequestWorkService
    from fyralis.app.goal_next import GoalNextService
    from fyralis.app.goal_work import GoalWorkService


@dataclass(frozen=True)
class PreparationOrigin:
    selection: CapabilityBindingRef | None
    inputs: tuple[WorkInput, ...] = ()
    deadline: datetime | None = None
    locked_values: dict[str, JsonValue] = field(default_factory=dict)


class WorkflowTrialReader(Protocol):
    def selected_inputs(
        self, principal: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> tuple[WorkInput, ...]: ...

    def constrain_authority(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        allowed: PreparationAuthority,
    ) -> PreparationAuthority: ...

    def trial_origin(
        self, principal: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationOrigin: ...

    def trial_recipe(
        self, principal: PrincipalContext, command: PreparationCommand, *, current: bool = True
    ) -> PreparationRecipe | PreparationFeedback: ...

    def authorize_input(self, principal: PrincipalContext, item: WorkInput) -> bool: ...

    def input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool: ...


class CompanyWorkPreparation:
    """Install once per host; company abilities contribute reviewed binding data."""

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        execution: CapabilityExecutionService,
        authority: Callable[[PrincipalContext, PreparationCommand], PreparationAuthority | None],
        references: NativeSlotResolver,
        reference_authorized: Callable[[PrincipalContext, GroundedReference], bool],
        gap_recipe: PreparationRecipe | None = None,
        new_work_limits: tuple[int, int] | None = None,
    ):
        self.execution, self.host_authority = execution, authority
        self.gap_recipe = gap_recipe
        self.new_work_limits = new_work_limits
        self.goal_completion: GoalWorkService | None = None
        self.workflow_authoring: WorkflowTrialReader | None = None
        self.staff_case_recipe: Callable[..., PreparationRecipe | None] | None = None
        self.staff_case_authority: (
            Callable[
                [PrincipalContext, PreparationCommand, PreparationAuthority], PreparationAuthority
            ]
            | None
        ) = None
        self.origins: dict[
            str, Callable[[PrincipalContext, PreparationCommand], PreparationOrigin]
        ] = {"ask": self._ask_origin}
        self.historical_origins = dict(self.origins)
        self.admission = GroundedWorkAdmission(connect)
        self.builder = ParameterizedWorkPreparer(
            self.admission,
            new_work_limits=self.new_work_limits,
            recipe=self.recipe,
            authority=self.authority,
            resolve_reference=references,
            reference_authorized=reference_authorized,
            reference_current=references.current,
            tools=execution.tools.discover,
            historical_recipe=lambda p, c: self.recipe(p, c, current=False),
            historical_authority=lambda p, c: self.authority(p, c, current=False),
        )

    @staticmethod
    def _ask_origin(principal: PrincipalContext, command: PreparationCommand) -> PreparationOrigin:
        del principal
        if command.context.kind != "ask" or (command.context.question_run_id != command.command_id):
            raise ValueError("Ask preparation must retain the exact current native question")
        return PreparationOrigin(command.selection)

    def install_origins(
        self, goal_next: GoalNextService, request_work: CapabilityRequestWorkService | None
    ) -> None:
        self.origins["goal_next"] = goal_next.preparation_origin
        self.historical_origins["goal_next"] = lambda p, c: goal_next.preparation_origin(
            p, c, current=False
        )
        self.goal_inputs = goal_next
        if request_work is not None:
            self.origins["request_gap"] = request_work.preparation_origin
            self.origins["request_fulfillment"] = request_work.preparation_origin
            self.historical_origins["request_gap"] = lambda p, c: request_work.preparation_origin(
                p, c, current=False
            )
            self.historical_origins["request_fulfillment"] = self.historical_origins["request_gap"]

    def install_workflow_authoring(self, service: WorkflowTrialReader) -> None:
        """Add reviewed proposals to the same origin, admission and runner wiring."""
        if self.workflow_authoring is not None and self.workflow_authoring is not service:
            raise ValueError("One native authoring reader owns workflow trial admission")
        self.workflow_authoring = service
        self.origins["workflow_trial"] = service.trial_origin
        self.historical_origins["workflow_trial"] = lambda p, c: service.trial_origin(
            p, c, current=False
        )

    def _origin(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        *,
        current: bool = True,
    ) -> PreparationOrigin:
        reader = (self.origins if current else self.historical_origins).get(command.context.kind)
        if reader is None:
            raise PermissionError("The native origin reader is not installed")
        return reader(principal, command)

    def authority(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        *,
        current: bool = True,
    ) -> PreparationAuthority | None:
        allowed = self.host_authority(principal, command)
        if allowed is None:
            return None
        origin = self._origin(principal, command, current=current)
        if (
            isinstance(command.context, GoalPreparationContext)
            and command.context.goal_step is not None
        ):
            if self.goal_completion is None:
                raise PermissionError("Goal pursuit is not installed")
            state = self.goal_completion.pursuits.read(
                principal, command.context.goal_step.pursuit_id
            )
            # Fresh host scope can shrink this native admission, never enlarge its frozen grant.
            allowed = replace(
                allowed,
                tools=tuple(tool for tool in allowed.tools if tool in state.grant.tools),
                resource_ids=allowed.resource_ids & state.grant.resources,
                deadline=min(allowed.deadline, state.allowance.deadline),
            )
            # The origin has already validated this exact native Next and its custody.
            # Apply the same purpose limit during issuance and historical reauthorization.
            action: GoalNextRecommendation = TypeAdapter(GoalNextRecommendation).validate_json(
                next(
                    item.content_json
                    for item in origin.inputs
                    if item.key == "goal-next-context:" + command.context.goal_step.next_run_id
                )
            )
            if isinstance(action, GoalNextQuestion) and action.purpose == "factual":
                reads = {
                    tool.tool
                    for tool in self.execution.tools.discover(principal)
                    if tool.effect == "read"
                }
                allowed = replace(
                    allowed, tools=tuple(tool for tool in allowed.tools if tool in reads)
                )
        if self.workflow_authoring is not None:
            allowed = self.workflow_authoring.constrain_authority(principal, command, allowed)
        if self.staff_case_authority is not None:
            allowed = self.staff_case_authority(principal, command, allowed)
        if origin.deadline is None or allowed.deadline <= origin.deadline:
            return allowed
        return replace(allowed, deadline=origin.deadline)

    def select_command(
        self, principal: PrincipalContext, command: PreparationCommand
    ) -> PreparationCommand | PreparationFeedback:
        recovered = self.admission.selected_command(principal, command)
        if recovered is not None:
            return recovered
        origin = self._origin(principal, command)
        if (
            isinstance(command.context, GoalPreparationContext)
            and command.context.goal_step is not None
        ):
            return command
        if command.context.kind == "workflow_trial":
            if command.selection is not None or origin.selection is not None:
                raise PermissionError("A draft trial cannot impersonate a saved capability binding")
            return command
        if command.context.kind == "request_gap":
            return command
        if origin.selection is not None:
            if command.selection is not None and command.selection != origin.selection:
                raise ValueError("Preparation selection differs from its native origin")
            return command.model_copy(update={"selection": origin.selection})
        if command.selection is not None:
            return command
        materialize = getattr(self.workflow_authoring, "materialize_shared_methods", None)
        if callable(materialize):
            materialize(principal)
        options = self.execution.preparation_options(principal)
        named = tuple(
            item
            for item in options
            if re.search(
                r"(?<!\w)" + re.escape(item[1].casefold()) + r"(?!\w)",
                command.instruction.casefold(),
            )
            or item[0].capability_id in command.instruction
        )
        # In an authoring-enabled Ask, semantic selection runs outside its saved-answer
        # transaction. Names remain hints, not sufficient applicability evidence.
        if self.workflow_authoring is not None and command.context.kind == "ask":
            return PreparationFeedback(
                status="needs_clarification",
                slot="method",
                message="Check which current saved method fits this request before execution.",
                alternatives=tuple(name[:200] for _, name in named)[:24],
            )
        # Candidate count is not evidence that a method serves this requested outcome.
        choices = named
        if len(choices) != 1:
            return PreparationFeedback(
                status="needs_clarification" if choices else "unavailable",
                slot="method",
                message="Choose the company ability to use."
                if choices
                else "No clearly applicable saved method was identified for this request.",
                alternatives=tuple(name[:200] for _, name in choices)[:24],
            )
        return command.model_copy(update={"selection": choices[0][0]})

    def recipe(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        *,
        current: bool = True,
    ) -> PreparationRecipe | PreparationFeedback:
        if (
            isinstance(command.context, GoalPreparationContext)
            and command.context.goal_step is not None
        ):
            if self.goal_completion is None:
                raise PermissionError("Goal pursuit is not installed")
            step_recipe = self.goal_completion.pursuit_recipe(principal, command, current=current)
            if step_recipe is not None:
                return step_recipe
        if command.context.kind == "goal_completion":
            if self.goal_completion is None:
                return PreparationFeedback(
                    status="unavailable", message="Goal execution is not installed."
                )
            return self.goal_completion.recipe(principal, command, current=current)
        origin = self._origin(principal, command, current=current)
        if command.context.kind == "workflow_trial":
            if self.workflow_authoring is None:
                raise PermissionError("The native workflow trial reader is not installed")
            if command.selection is not None or origin.selection is not None:
                raise PermissionError("A draft trial cannot impersonate a saved capability binding")
            recipe = self.workflow_authoring.trial_recipe(principal, command, current=current)
            if isinstance(recipe, PreparationFeedback):
                return recipe
            if recipe.selection is not None:
                raise PermissionError("Draft recipe capability pins must remain absent")
            if any(
                key in recipe.locked_values and recipe.locked_values[key] != value
                for key, value in origin.locked_values.items()
            ):
                raise PermissionError("The draft recipe cannot replace exact native origin terms")
            return PreparationRecipe(
                recipe.template,
                step_bindings=recipe.step_bindings,
                inputs=(*origin.inputs, *recipe.inputs),
                locked_values={**origin.locked_values, **recipe.locked_values},
            )
        if command.context.kind == "request_gap":
            if self.gap_recipe is None:
                return PreparationFeedback(
                    status="unavailable", message="Install the native evidence-gathering template."
                )
            recipe = self.gap_recipe
            if recipe.selection is not None:
                gathering = recipe.selection
                binding = self.execution.read(
                    principal,
                    CapabilityReference(
                        capability_id=gathering.capability_id, version=gathering.capability_version
                    ),
                    gathering.binding_version,
                    current=current,
                )
                if binding.preparation is None or binding.preparation != recipe.template:
                    raise PermissionError("The gathering template differs from its native binding")
                recipe = PreparationRecipe(
                    binding.preparation,
                    step_bindings=self.execution.bound_steps(principal, binding, current=current),
                    inputs=self.execution.preparation_inputs(principal, binding, current=current),
                )
            return PreparationRecipe(
                recipe.template,
                step_bindings=recipe.step_bindings,
                inputs=(*origin.inputs, *recipe.inputs),
                locked_values=origin.locked_values,
            )
        selected = command.selection
        if selected is None:
            return PreparationFeedback(
                status="needs_clarification", message="Choose the company ability to use."
            )
        if origin.selection is not None and selected != origin.selection:
            raise PermissionError("The exact origin no longer permits this execution binding")
        if self.staff_case_recipe is not None:
            preset = self.staff_case_recipe(principal, command, current=current)
            if preset is not None:
                return preset
        binding = self.execution.read(
            principal,
            CapabilityReference(
                capability_id=selected.capability_id, version=selected.capability_version
            ),
            selected.binding_version,
            current=current,
        )
        if binding.preparation is None:
            return PreparationFeedback(
                status="unavailable", message="This binding has no validated preparation template."
            )
        inputs = self.execution.preparation_inputs(principal, binding, current=current)
        if self.workflow_authoring is not None and command.context.kind == "ask":
            inputs += self.workflow_authoring.selected_inputs(principal, command, current=current)
        return PreparationRecipe(
            binding.preparation,
            selected,
            self.execution.bound_steps(principal, binding, current=current),
            (*origin.inputs, *inputs),
            locked_values=origin.locked_values,
        )

    def prepare_command_request(
        self, principal: PrincipalContext, command: PreparationCommand
    ) -> PreparedCommand | PreparationFeedback:
        return self.builder.prepare_command_request(principal, command)

    def authorize(self, principal: PrincipalContext, request: WorkRequest) -> bool:
        return self.admission.authorize(principal, request)

    def labels(self, principal: PrincipalContext, request: WorkRequest) -> tuple[AccessLabel, ...]:
        return self.admission.labels(principal, request)

    def install(self) -> None:
        work = self.execution.work
        previous_authorize, previous_labels = work.authorize, work.labels
        previous_input, previous_current = work.authorize_input, work.input_is_current
        work.authorize = lambda p, r: (
            self.authorize(p, r) if r.preparation_version == 1 else previous_authorize(p, r)
        )
        work.labels = lambda p, r: (
            self.labels(p, r) if r.preparation_version == 1 else previous_labels(p, r)
        )
        work.authorize_input = lambda p, i: (
            self.goal_completion.authorize_original_input(p, i)
            if i.key.startswith("goal-original:") and self.goal_completion is not None
            else self.goal_completion.authorize_step_input(p, i)
            if i.key.startswith("goal-next-context:") and self.goal_completion is not None
            else self.goal_completion.authorize_input(p, i)
            if i.key.startswith("goal-completion:") and self.goal_completion is not None
            else self.workflow_authoring is not None
            and self.workflow_authoring.authorize_input(p, i)
            if i.key.startswith("workflow-authoring:")
            else self.builder.authorize_input(p, i)
            if i.key.startswith("preparation:")
            else self.execution.authorize_input(p, i)
            if i.kind == "capability"
            else self.goal_inputs.authorize_work_input(p, i)
            if i.kind == "goal" and hasattr(self, "goal_inputs")
            else previous_input(p, i)
        )
        work.input_is_current = lambda p, i: (
            self.goal_completion.authorize_original_input(p, i, current=True)
            if i.key.startswith("goal-original:") and self.goal_completion is not None
            else self.goal_completion.authorize_step_input(p, i, current=True)
            if i.key.startswith("goal-next-context:") and self.goal_completion is not None
            else self.goal_completion.input_is_current(p, i)
            if i.key.startswith("goal-completion:") and self.goal_completion is not None
            else self.workflow_authoring is not None
            and self.workflow_authoring.input_is_current(p, i)
            if i.key.startswith("workflow-authoring:")
            else self.builder.input_is_current(p, i)
            if i.key.startswith("preparation:")
            else self.execution.input_is_current(p, i)
            if i.kind == "capability"
            else self.goal_inputs.work_input_is_current(p, i)
            if i.kind == "goal" and hasattr(self, "goal_inputs")
            else previous_current(p, i)
        )
        work.prepare_command_request = self.prepare_command_request
        work.prepare_intent_command = self.select_command
