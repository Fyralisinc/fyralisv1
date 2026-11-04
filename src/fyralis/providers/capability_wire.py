"""Inline contract references when embedding capability schemas in native MCP/Goal tools."""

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
