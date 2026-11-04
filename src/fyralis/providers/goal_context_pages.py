"""Lossless pages of an existing Goal delivery; canonical context stays with its owner."""

from collections.abc import Callable
from copy import deepcopy
from typing import Any

from fyralis.semantic_loop import SemanticHostDefect

_LISTS = (
    "original_sources",
    "mandatory_original_sources",
    "initial_originals_to_check_before_answer",
)
_PAGED = {*_LISTS, "context_delta", "record_catalog_delta", "evidence_reference_aliases"}


def context_base(packet: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in packet.items() if key not in _PAGED}


PAGE_INSTRUCTION = (
    "Continue the same Goal view. Merge context_delta and catalog remove/upsert rows; "
    "combine original-source listings by handle and aliases by key. Retain context, "
    "schema and guidance from earlier pages. Only the first restore page resets them. "
    "The page target is soft: finish the record that reaches or exceeds it, then stop."
)


def _units(packet: dict[str, Any]) -> list[tuple[str, str, str, Any]]:
    units: list[tuple[str, str, str, Any]] = []
    units.extend(
        ("context", key, "", value) for key, value in packet.get("context_delta", {}).items()
    )
    for name, delta in packet.get("record_catalog_delta", {}).items():
        for operation in ("remove", "upsert"):
            units.extend(("catalog", name, operation, row) for row in delta.get(operation, ()))
    for name in _LISTS:
        units.extend(("list", name, "", row) for row in packet.get(name, ()))
    units.extend(
        ("alias", key, "", value)
        for key, value in packet.get("evidence_reference_aliases", {}).items()
    )
    return units


def state_field_frame(packet: dict[str, Any], value: Any) -> dict[str, Any]:
    """Reserve the continuation envelope for one atomic State replacement."""
    cursor = len(_units(packet)) + 1
    return {
        "status": packet.get("status", "pending"),
        "instruction": PAGE_INSTRUCTION,
        "context_delta": {"source_leads": {"replace": value}},
        "context_page": {
            "scope": "0" * 64,
            "view": "restore",
            "offset": cursor,
            "next_offset": cursor + 1,
            "complete": False,
            "reset": False,
        },
    }


def context_page(
    packet: dict[str, Any],
    *,
    offset: int,
    scope: str,
    view: str,
    limit: int,
    measure: Callable[[dict[str, Any]], int],
) -> dict[str, Any]:
    """Finish the record reaching the soft target, preserving field/row boundaries."""
    units = _units(packet)
    total = len(units) + 1  # Position zero delivers the context/schema exactly once.
    if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset < total:
        raise ValueError("Choose an issued Goal context continuation")
    result = (
        deepcopy(context_base(packet))
        if offset == 0
        else {
            "status": packet.get("status", "pending"),
            "instruction": PAGE_INSTRUCTION,
        }
    )
    end = max(1, offset)

    def mark(value: dict[str, Any], position: int) -> None:
        value["context_page"] = {
            "scope": scope,
            "view": view,
            "offset": offset,
            "next_offset": position if position < total else None,
            "complete": position == total,
            "reset": offset == 0 and view == "restore",
        }

    mark(result, end)
    if measure(result) > limit:
        raise SemanticHostDefect("Native Goal context base exceeds the existing Question budget")
    while end < total:
        if measure(result) >= limit:
            break
        candidate = deepcopy(result)
        kind, name, operation, row = units[end - 1]
        if kind == "context":
            candidate.setdefault("context_delta", {})[name] = deepcopy(row)
        elif kind == "catalog":
            candidate.setdefault("record_catalog_delta", {}).setdefault(name, {}).setdefault(
                operation, []
            ).append(deepcopy(row))
        elif kind == "list":
            candidate.setdefault(name, []).append(deepcopy(row))
        else:
            candidate.setdefault("evidence_reference_aliases", {})[name] = row
        mark(candidate, end + 1)
        result = candidate
        end += 1
    return result
