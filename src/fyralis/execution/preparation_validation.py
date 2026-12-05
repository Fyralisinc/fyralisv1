"""Shared native schema checks for canonical methods and reviewed draft trials."""

import json
from typing import Any

from fyralis.execution.preparation_contracts import (
    LiteralValue,
    PreparationTemplate,
    SlotValue,
    WorkStepBinding,
    validate_step_requirements,
)
from fyralis.foundation import HANDOFF_ROLE, declared_schema_at
from fyralis.tools import ToolDescription, ToolRef


class PreparationSchemaValidation:
    schema_at = staticmethod(declared_schema_at)

    @classmethod
    def schema_compatible(
        cls,
        source: dict[str, Any],
        target: dict[str, Any],
        source_root: dict[str, Any],
        target_root: dict[str, Any],
        depth: int = 0,
    ) -> bool:
        """Check closed value shapes; concrete bounds are validated again at dispatch."""
        if depth > 20:
            raise ValueError("Recursive handoff shapes require a narrower installed schema")
        source = cls.schema_at({**source_root, **source}, "") if "$ref" in source else source
        target = cls.schema_at({**target_root, **target}, "") if "$ref" in target else target
        if "anyOf" in source:
            return all(
                cls.schema_compatible(s, target, source_root, target_root, depth + 1)
                for s in source["anyOf"]
            )
        if "anyOf" in target:
            return any(
                cls.schema_compatible(source, t, source_root, target_root, depth + 1)
                for t in target["anyOf"]
            )
        kind = source.get("type")
        if kind is None or (
            kind != target.get("type")
            and not (kind == "integer" and target.get("type") == "number")
        ):
            return False
        if kind == "array":
            return cls.schema_compatible(
                source.get("items", {}),
                target.get("items", {}),
                source_root,
                target_root,
                depth + 1,
            )
        if kind == "object":
            left, right = source.get("properties", {}), target.get("properties", {})
            if not set(target.get("required", ())) <= set(source.get("required", ())):
                return False
            if target.get("additionalProperties") is False and not set(left) <= set(right):
                return False
            return all(
                key in left
                and cls.schema_compatible(left[key], value, source_root, target_root, depth + 1)
                for key, value in right.items()
                if key in left or key in target.get("required", ())
            )
        return True


def validate_preparation(
    *,
    template: PreparationTemplate,
    steps: tuple[WorkStepBinding, ...],
    available: dict[ToolRef, ToolDescription],
) -> None:
    by_key = {step.key: step for step in steps}
    order = {step.key: index for index, step in enumerate(steps)}
    slots = {slot.key: slot for slot in template.slots}
    validate_step_requirements(
        template.step_requirements, steps, {check.key: check.tool for check in template.checks}
    )
    for rule in template.decision_requirements:
        if not set((*rule.basis_steps, *rule.guarded_steps)) <= by_key.keys() or any(
            order[b] >= order[g] for b in rule.basis_steps for g in rule.guarded_steps
        ):
            raise ValueError("Decisions require earlier admitted basis steps and guarded actions")

    def value_type(value: LiteralValue | SlotValue) -> str:
        if isinstance(value, LiteralValue):
            item = value.value
            if item is None:
                return "null"
            return {
                bool: "boolean",
                int: "integer",
                float: "number",
                str: "string",
                list: "array",
                dict: "object",
            }[type(item)]
        slot = slots[value.slot]
        if slot.many:
            return "array"
        return {"decimal": "string", "datetime": "string", "reference": "string"}.get(
            slot.type, slot.type
        )

    def compatible_value(schema: dict[str, Any], value: LiteralValue | SlotValue) -> None:
        variants = schema.get("anyOf", (schema,))
        expected = value_type(value)
        if not any(
            v.get("type") == expected or (expected == "integer" and v.get("type") == "number")
            for v in variants
        ):
            raise ValueError("Preparation value does not match the declared tool schema")

    for check in template.checks:
        tool = available.get(check.tool)
        if (
            tool is None
            or tool.effect != "read"
            or not any(check.tool in step.tools for step in steps)
        ):
            raise ValueError("Preparation completion requires an available read verifier")
        if check.expected is None:
            raise ValueError("Authored Work requires a trusted verifier predicate")
        compatible_value(
            PreparationSchemaValidation.schema_at(
                json.loads(tool.output_schema_json), check.pointer
            ),
            check.expected,
        )
        if check.exact_write is not None:
            write = available.get(check.exact_write.write_tool)
            writers = tuple(
                step.key for step in steps if check.exact_write.write_tool in step.tools
            )
            if (
                not check.resources
                or write is None
                or write.effect != "write"
                or write.connection_id != tool.connection_id
                or len(writers) != 1
                or not any(
                    check.tool in step.tools and order[step.key] > order[writers[0]]
                    for step in steps
                )
            ):
                raise ValueError(
                    "Exact readback needs one preceding write and the same scoped account"
                )
            requirements = {r.step_key: r.depends_on for r in template.step_requirements}
            prerequisites: dict[str, set[str]] = {}
            for step in steps:
                parents = requirements.get(step.key, ())
                prerequisites[step.key] = set(parents).union(*(prerequisites[p] for p in parents))
            if not any(
                check.tool in step.tools and writers[0] in prerequisites[step.key] for step in steps
            ):
                raise ValueError("Exact readback must depend on its write step")
            read_schema = json.loads(tool.output_schema_json)
            for field in check.exact_write.fields:
                write_schema = json.loads(
                    write.input_schema_json
                    if field.source == "arguments"
                    else write.output_schema_json
                )
                expected = PreparationSchemaValidation.schema_at(write_schema, field.source_pointer)
                observed = PreparationSchemaValidation.schema_at(
                    read_schema, field.readback_pointer
                )
                if not PreparationSchemaValidation.schema_compatible(
                    expected, observed, write_schema, read_schema
                ):
                    raise ValueError("Exact write and readback fields must have matching types")
    for handoff in template.handoffs:
        if (
            handoff.source_step not in by_key
            or handoff.target_step not in by_key
            or order[handoff.source_step] >= order[handoff.target_step]
            or handoff.source_tool not in by_key[handoff.source_step].tools
            or handoff.target_tool not in by_key[handoff.target_step].tools
        ):
            raise ValueError("Handoffs must bind preceding exact canonical steps/tools")
        source_root = json.loads(available[handoff.source_tool].output_schema_json)
        target_root = json.loads(available[handoff.target_tool].input_schema_json)
        source = PreparationSchemaValidation.schema_at(
            source_root,
            handoff.output_pointer,
        )
        target = PreparationSchemaValidation.schema_at(
            target_root,
            handoff.argument_pointer,
        )
        role = target.get(HANDOFF_ROLE)
        if role is not None and source.get(HANDOFF_ROLE) != role:
            expected = target.get("description", role)
            raise ValueError(
                f"{handoff.target_tool.tool_id}{handoff.argument_pointer} requires "
                f"matching native handoff evidence. {expected}"
            )
        if not PreparationSchemaValidation.schema_compatible(
            source, target, source_root, target_root
        ):
            raise ValueError("Handoff output and argument schemas must have matching types")
    for argument in template.slot_arguments:
        if argument.target_step not in by_key or argument.target_tool not in (
            by_key[argument.target_step].tools
        ):
            raise ValueError("Slot arguments require an exact bound target step/tool")
        compatible_value(
            PreparationSchemaValidation.schema_at(
                json.loads(available[argument.target_tool].input_schema_json),
                argument.argument_pointer,
            ),
            argument.source,
        )
