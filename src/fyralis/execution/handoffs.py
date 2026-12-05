"""Exact confirmed argument provenance within the existing work runner."""

import copy
import json

from fyralis.execution.contracts import InvocationInputReference, WorkFrame
from fyralis.foundation import PrincipalContext
from fyralis.tools import ToolDispatcher, ToolInvocation, ToolRejected, canonical_json


def _array_index(key: str, length: int) -> int:
    if key != "0" and not (key and key[0] in "123456789" and key.isascii() and key.isdecimal()):
        raise ValueError("Use a canonical nonnegative array index")
    index = int(key)
    if index >= length:
        raise ValueError("Argument array element is absent")
    return index


def json_pointer(value: object, path: str) -> object:
    for token in path.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict):
            value = value[key]
        elif isinstance(value, list):
            value = value[_array_index(key, len(value))]
        else:
            raise ValueError("Argument source pointer is absent")
    return value


def _assign(arguments: dict[str, object], path: str, value: object) -> None:
    parts = [p.replace("~1", "/").replace("~0", "~") for p in path.split("/")[1:]]
    if not parts:
        raise ValueError("A handoff must target a named tool argument")
    parent: object = arguments
    for part in parts[:-1]:
        if isinstance(parent, dict) and part in parent:
            parent = parent[part]
        elif isinstance(parent, list):
            parent = parent[_array_index(part, len(parent))]
        else:
            raise ValueError("Argument target parent is absent")
    if isinstance(parent, dict):
        parent[parts[-1]] = copy.deepcopy(value)
    elif isinstance(parent, list):
        parent[_array_index(parts[-1], len(parent))] = copy.deepcopy(value)
    else:
        raise ValueError("Argument target must be a named field")


def materialize_handoffs(
    dispatcher: ToolDispatcher,
    principal: PrincipalContext,
    frame: WorkFrame,
    invocation: ToolInvocation,
    step_key: str | None,
    references: tuple[InvocationInputReference, ...],
) -> ToolInvocation:
    steps = {step.key: step for step in frame.request.step_bindings}
    if steps and (step_key not in steps or invocation.tool not in steps[step_key].tools):
        raise ToolRejected("step_tool_denied", "Choose a tool bound to this exact canonical step.")
    declared = tuple(
        h
        for h in frame.request.handoffs
        if h.target_step == step_key and h.target_tool == invocation.tool
    )
    if {r.target_pointer for r in references} != {h.argument_pointer for h in declared}:
        raise ToolRejected(
            "handoff_required", "Provide exact confirmed sources for the declared arguments."
        )
    arguments = json.loads(invocation.arguments_json)
    if not isinstance(arguments, dict):
        raise ToolRejected("arguments_invalid", "Use a bounded tool argument object.")
    results = {r.command_id: r for r in frame.results}
    invocations = {i.command_id: i for i in frame.invocations}
    for reference in references:
        source = results.get(reference.source_command_id)
        source_invocation = invocations.get(reference.source_command_id)
        rule = next(h for h in declared if h.argument_pointer == reference.target_pointer)
        if (
            source is None
            or source_invocation is None
            or source.status != "completed"
            or source.command_id in frame.invalidated_commands
            or frame.invocation_steps.get(source.command_id) != rule.source_step
            or source.tool != rule.source_tool
            or reference.output_pointer != rule.output_pointer
        ):
            raise ToolRejected(
                "handoff_source_invalid", "Select the exact confirmed predecessor result."
            )
        if not dispatcher.result_is_current(
            principal, source_invocation, source, resource_ids=frame.request.resource_ids
        ):
            raise ToolRejected(
                "handoff_source_stale", "Refresh the affected source before this step."
            )
        try:
            value = json_pointer(json.loads(source.data_json or "null"), reference.output_pointer)
            _assign(arguments, reference.target_pointer, value)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            if source.tool.tool_id == "artifact.index":
                query = json.loads(source_invocation.arguments_json).get("query")
                if query and not json.loads(source.data_json or "{}").get("artifacts"):
                    raise ToolRejected(
                        "named_artifact_missing",
                        f"The reviewed case could not find the managed artifact {query!r}.",
                    ) from error
            raise ToolRejected(
                "handoff_pointer_invalid", "Correct the declared typed source or argument."
            ) from error
    typed = dispatcher.validate_arguments(
        principal, invocation.model_copy(update={"arguments_json": canonical_json(arguments)})
    )
    arguments = typed.model_dump(mode="json")
    for constraint in frame.request.argument_constraints:
        if constraint.step_key != step_key or constraint.tool != invocation.tool:
            continue
        try:
            expected = copy.deepcopy(arguments)
            if constraint.pointer:
                _assign(expected, constraint.pointer, json.loads(constraint.equals_json))
            else:
                expected = json.loads(constraint.equals_json)
            for handoff in declared:
                if handoff.argument_pointer.startswith(constraint.pointer + "/"):
                    # Only this already validated, current native handoff may replace
                    # a descendant of the fixed container. All siblings stay immutable.
                    _assign(
                        expected,
                        handoff.argument_pointer,
                        json_pointer(arguments, handoff.argument_pointer),
                    )
            expected = (
                type(typed).model_validate_json(canonical_json(expected)).model_dump(mode="json")
            )
            same = canonical_json(json_pointer(arguments, constraint.pointer)) == canonical_json(
                json_pointer(expected, constraint.pointer)
            )
        except (KeyError, IndexError, TypeError, ValueError):
            same = False
        if not same:
            raise ToolRejected(
                "grounded_argument_changed",
                "Use the original grounded argument for this step.",
                fields=(constraint.pointer,),
            )
    return ToolInvocation.model_validate_json(
        canonical_json(
            {**invocation.model_dump(mode="json"), "arguments_json": canonical_json(arguments)}
        )
    )
