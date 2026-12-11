"""Lossless pages of an existing Goal delivery; canonical context stays with its owner."""

from collections.abc import Callable
from typing import Any

from fyralis.providers.material_pages import fit_material_page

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
    "Follow the next page for records outside this page budget."
)


def _units(packet: dict[str, Any]) -> list[dict[str, Any]]:
    # Position zero delivers the page base, including schema and guidance.
    units: list[dict[str, Any]] = [{}]
    units.extend(
        {"context_delta": {key: value}} for key, value in packet.get("context_delta", {}).items()
    )
    for name, delta in packet.get("record_catalog_delta", {}).items():
        for operation in ("remove", "upsert"):
            units.extend(
                {"record_catalog_delta": {name: {operation: [row]}}}
                for row in delta.get(operation, ())
            )
    units.extend({name: [row]} for name in _LISTS for row in packet.get(name, ()))
    units.extend(
        {"evidence_reference_aliases": {key: value}}
        for key, value in packet.get("evidence_reference_aliases", {}).items()
    )
    return units


def state_field_frame(packet: dict[str, Any], value: Any) -> dict[str, Any]:
    """Reserve the continuation envelope for one atomic State replacement."""
    cursor = len(_units(packet))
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
    """Deliver complete records up to the strict Goal page budget."""
    units = _units(packet)
    total = len(units)
    if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset < total:
        raise ValueError("Choose an issued Goal context continuation")
    base = (
        context_base(packet)
        if offset == 0
        else {
            "status": packet.get("status", "pending"),
            "instruction": PAGE_INSTRUCTION,
        }
    )

    def frame(fields: dict[str, Any], position: int) -> dict[str, Any]:
        position = max(1, position)
        return {
            **base,
            **fields,
            "context_page": {
                "scope": scope,
                "view": view,
                "offset": offset,
                "next_offset": position if position < total else None,
                "complete": position == total,
                "reset": offset == 0 and view == "restore",
            },
        }

    page, _ = fit_material_page(units, offset, frame, measure, limit, owner="Goal context")
    return page
