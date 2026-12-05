"""Strictly fit complete fields within a serialized native delivery page."""

from collections.abc import Callable
from copy import deepcopy
from typing import Any

from fyralis.semantic_loop import SemanticHostDefect


def merge_material_fields(target: dict[str, Any], fields: dict[str, Any]) -> None:
    for key, value in fields.items():
        if isinstance(value, dict):
            merge_material_fields(target.setdefault(key, {}), value)
        elif isinstance(value, list):
            target.setdefault(key, []).extend(deepcopy(value))
        else:
            target[key] = value


def fit_material_page(
    units: list[dict[str, Any]],
    offset: int,
    frame: Callable[[dict[str, Any], int], dict[str, Any]],
    measure: Callable[[dict[str, Any]], int],
    limit: int,
    *,
    owner: str,
) -> tuple[dict[str, Any], int]:
    """Measure the complete response, including metadata, before delivery can advance."""
    fields: dict[str, Any] = {}
    position = offset
    result = frame(fields, position)
    if measure(result) > limit:
        raise SemanticHostDefect(f"{owner} delivery metadata exceeds its configured budget")
    while position < len(units):
        candidate = deepcopy(fields)
        merge_material_fields(candidate, units[position])
        page = frame(candidate, position + 1)
        if measure(page) > limit:
            if position == offset:
                raise SemanticHostDefect(
                    f"One complete {owner} field/record exceeds its configured delivery budget"
                )
            break
        fields, result = candidate, page
        position += 1
    return result, position
