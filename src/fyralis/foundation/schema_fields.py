"""Resolve declared fields in closed tool contracts."""

from typing import Any

NULL_IS_VALUE = "x-fyralis-null-is-value"
HANDOFF_ROLE = "x-fyralis-handoff-role"


def declared_null_is_value(schema: dict[str, Any], pointer: str) -> bool:
    try:
        return declared_schema_at(schema, pointer).get(NULL_IS_VALUE) is True
    except (KeyError, TypeError, ValueError):
        return False


def declared_schema_at(schema: dict[str, Any], pointer: str) -> dict[str, Any]:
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

