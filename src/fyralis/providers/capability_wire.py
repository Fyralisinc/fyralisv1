"""Inline contract references when embedding capability schemas in native MCP/Goal tools."""

import json
from collections import Counter
from collections.abc import Callable
from typing import Any, cast

from pydantic import BaseModel


def capability_schema(contract: type[BaseModel]) -> dict[str, Any]:
    return inline_schema(contract.model_json_schema())


def capability_publication_schema(*, legacy: bool = False) -> dict[str, Any]:
    """Current native authors omit replay IDs and already-bound write metadata."""
    from fyralis.semantic_loop import capability_model_schema

    return project_capability_publication_schema(capability_model_schema(legacy=legacy))


def project_capability_publication_schema(raw: dict[str, Any]) -> dict[str, Any]:
    """Project the question's canonical contract once at the native author boundary."""
    schema = inline_schema(raw)
    if "command_id" in schema["properties"]:
        return schema
    schema["properties"]["changes"]["description"] = (
        "Atomic changes; the host orders dependencies. Select issued C references "
        "or new:<change key> components; the host binds exact identities and versions."
    )
    for choice in schema["properties"]["changes"]["items"]["anyOf"]:
        if "target" in choice["properties"]:
            choice["properties"]["target"] = {
                "type": "string",
                "pattern": "^C[1-9][0-9]*$",
                "description": "Select the exact issued capability version.",
            }

    def references(node: Any) -> Any:
        if isinstance(node, list):
            return [references(child) for child in node]
        if not isinstance(node, dict):
            return node
        if set(node.get("properties", {})) == {"capability_id", "version"}:
            return {
                "type": "string",
                "pattern": "^(C[1-9][0-9]*|new:.+)$",
                "description": "Choose an issued capability or new:<change key>.",
            }
        result = {key: references(child) for key, child in node.items()}
        if "component" in result.get("properties", {}):
            result["properties"]["component"]["description"] = (
                "Select an issued C reference, new:<change key>, or null; "
                "the host orders dependencies and binds exact versions."
            )
        return result

    return cast(dict[str, Any], references(schema))


def inline_schema(raw: dict[str, Any]) -> dict[str, Any]:
    """MCP embeds schemas below an argument; local refs must be expanded first."""
    definitions = raw.get("$defs", {})

    def inline(node: Any) -> Any:
        if isinstance(node, list):
            return [inline(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return inline(definitions[node["$ref"].split("/")[-1]])
        return {key: inline(value) for key, value in node.items() if key != "$defs"}

    return cast(dict[str, Any], inline(raw))


def compact_author_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Share identical nested schemas in model delivery; native validation stays inline."""
    single = {
        "items",
        "additionalProperties",
        "contains",
        "not",
        "if",
        "then",
        "else",
        "propertyNames",
        "unevaluatedItems",
        "unevaluatedProperties",
    }
    sequences = {"allOf", "anyOf", "oneOf", "prefixItems"}
    mappings = {"properties", "patternProperties", "dependentSchemas"}
    encoded_schema = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    # The current author schemas are inline. Preserve reference scope for any other input.
    if any(f'"{key}":' in encoded_schema for key in ("$defs", "$ref", "$id", "$dynamicRef")):
        return schema

    def children(node: dict[str, Any], visit: Callable[[Any], Any]) -> dict[str, Any]:
        projected = {}
        for key, value in node.items():
            if key in single:
                value = visit(value)
            elif key in sequences and isinstance(value, list):
                value = [visit(item) for item in value]
            elif key in mappings and isinstance(value, dict):
                value = {name: visit(child) for name, child in value.items()}
            projected[key] = value
        return projected

    def identity(node: dict[str, Any]) -> str:
        return json.dumps(node, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    occurrences: Counter[str] = Counter()

    def count(node: Any) -> Any:
        if isinstance(node, dict):
            encoded = identity(node)
            if len(encoded) >= 128:
                occurrences[encoded] += 1
            children(node, count)
        return node

    children(schema, count)
    names: dict[str, str] = {}
    definitions: dict[str, Any] = {}

    def replace(node: Any) -> Any:
        if not isinstance(node, dict):
            return node
        encoded = identity(node)
        if occurrences[encoded] < 2:
            return children(node, replace)
        if encoded not in names:
            name = f"definition_{len(names) + 1}"
            names[encoded] = name
            definitions[name] = children(node, replace)
        return {"$ref": f"#/$defs/{names[encoded]}"}

    projected = children(schema, replace)
    if not definitions:
        return schema
    projected["$defs"] = definitions
    return projected
