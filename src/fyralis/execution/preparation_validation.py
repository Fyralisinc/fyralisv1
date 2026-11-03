"""Shared native schema checks for canonical methods and reviewed draft trials."""

import json
from typing import Any

from fyralis.execution.preparation_contracts import (
    LiteralValue,
    PreparationTemplate,
    SlotValue,
    WorkStepBinding,
)
from fyralis.tools import ToolDescription, ToolRef


class PreparationSchemaValidation:
    @staticmethod
    def schema_at(schema: dict[str, Any], pointer: str) -> dict[str, Any]:
        current = schema
        for token in pointer.split("/")[1:] if pointer else ():
            while "$ref" in current:
                reference = str(current["$ref"])
                if not reference.startswith("#/$defs/"):
                    raise ValueError("Only local closed schema references are supported")
                current = schema.get("$defs", {})[reference.removeprefix("#/$defs/")]
            token = token.replace("~1", "/").replace("~0", "~")
            if current.get("type") == "array":
                if token != "0" and not (
                    token and token[0] in "123456789" and token.isascii() and token.isdecimal()
                ):
                    raise ValueError("A preparation pointer requires a canonical array index")
                current = current["items"]
            else:
                if token not in current.get("properties", {}):
                    raise ValueError("A preparation pointer must name a declared schema field")
                current = current["properties"][token]
        while "$ref" in current:
            reference = str(current["$ref"])
            if not reference.startswith("#/$defs/"):
                raise ValueError("Only local closed schema references are supported")
            current = schema.get("$defs", {})[reference.removeprefix("#/$defs/")]
        return current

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
        compatible_value(
            PreparationSchemaValidation.schema_at(
                json.loads(tool.output_schema_json), check.pointer
            ),
            check.expected,
        )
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
