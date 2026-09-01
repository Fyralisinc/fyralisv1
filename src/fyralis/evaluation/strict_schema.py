from __future__ import annotations

from typing import cast


def strict_schema_errors(
    value: object,
    schema: dict[str, object],
    path: str = "$",
) -> list[str]:
    """Validate the strict JSON-schema subset emitted by evaluation providers."""

    any_of = schema.get("anyOf")
    if isinstance(any_of, list):
        branch_errors = [
            strict_schema_errors(value, cast(dict[str, object], branch), path)
            for branch in any_of
        ]
        if any(not errors for errors in branch_errors):
            return []
        return [f"{path} matches no anyOf branch"]

    if "const" in schema and value != schema["const"]:
        return [f"{path} does not match const"]
    enum = schema.get("enum")
    if isinstance(enum, list) and value not in enum:
        return [f"{path} is outside enum"]

    expected_type = schema.get("type")
    if expected_type == "object":
        if not isinstance(value, dict):
            return [f"{path} is not an object"]
        properties = cast(dict[str, dict[str, object]], schema.get("properties", {}))
        required = cast(list[str], schema.get("required", []))
        errors = [f"{path}.{key} is required" for key in required if key not in value]
        if schema.get("additionalProperties") is False:
            errors.extend(f"{path}.{key} is not allowed" for key in value if key not in properties)
        for key, child in value.items():
            if key in properties:
                errors.extend(strict_schema_errors(child, properties[key], f"{path}.{key}"))
        return errors
    if expected_type == "array":
        if not isinstance(value, list):
            return [f"{path} is not an array"]
        array_errors: list[str] = []
        minimum = schema.get("minItems")
        maximum = schema.get("maxItems")
        if isinstance(minimum, int) and len(value) < minimum:
            array_errors.append(f"{path} has fewer than {minimum} items")
        if isinstance(maximum, int) and len(value) > maximum:
            array_errors.append(f"{path} has more than {maximum} items")
        items = schema.get("items")
        if isinstance(items, dict):
            for index, child in enumerate(value):
                array_errors.extend(strict_schema_errors(child, items, f"{path}[{index}]"))
        return array_errors
    if expected_type == "string":
        if not isinstance(value, str):
            return [f"{path} is not a string"]
        string_errors: list[str] = []
        minimum = schema.get("minLength")
        maximum = schema.get("maxLength")
        if isinstance(minimum, int) and len(value) < minimum:
            string_errors.append(f"{path} is shorter than {minimum}")
        if isinstance(maximum, int) and len(value) > maximum:
            string_errors.append(f"{path} is longer than {maximum}")
        return string_errors
    if expected_type == "boolean" and not isinstance(value, bool):
        return [f"{path} is not a boolean"]
    if expected_type == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
        return [f"{path} is not an integer"]
    if expected_type == "null" and value is not None:
        return [f"{path} is not null"]
    return []
