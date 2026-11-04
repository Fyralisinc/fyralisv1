"""Inline contract references when embedding capability schemas in native MCP/Goal tools."""

from typing import Any, cast

from pydantic import BaseModel


def capability_schema(contract: type[BaseModel]) -> dict[str, Any]:
    raw = contract.model_json_schema()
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
