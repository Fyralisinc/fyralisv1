"""Independent native client merge; assembled data is never a single tool response."""

import copy
import json


def respects_page_target(packet, target):
    """Measure the page with its actual continuation choice."""
    from fyralis.providers.codex_search_mcp import _ReadContinuations

    wire = _ReadContinuations().goal_sources(packet)
    return len(json.dumps(wire, ensure_ascii=False)) <= target


async def collect_context(sdk, first, view, *, limit=100_000, observed=None):
    combined = copy.deepcopy(first)
    packet = first
    initial = True
    while True:
        assert respects_page_target(packet, limit)
        if observed is not None:
            observed.append(copy.deepcopy(packet))
        if packet.get("context_page", {}).get("reset"):
            view.context.clear()
            view.catalog.clear()
            view.schema = view.guidance = None
        view.merge(packet)
        if not initial:
            combined.setdefault("context_delta", {}).update(
                copy.deepcopy(packet.get("context_delta", {}))
            )
            for name, change in packet.get("record_catalog_delta", {}).items():
                for operation, values in change.items():
                    combined.setdefault("record_catalog_delta", {}).setdefault(name, {}).setdefault(
                        operation, []
                    ).extend(copy.deepcopy(values))
            for name in (
                "original_sources",
                "mandatory_original_sources",
                "initial_originals_to_check_before_answer",
            ):
                if name in packet:
                    combined.setdefault(name, []).extend(copy.deepcopy(packet[name]))
            if "evidence_reference_aliases" in packet:
                combined.setdefault("evidence_reference_aliases", {}).update(
                    packet["evidence_reference_aliases"]
                )
        initial = False
        if packet.get("continuation") is None:
            combined["continuation"] = None
            return combined
        reply = await sdk.call_tool(
            "read_goal_reasoning",
            {
                "continuation": packet["continuation"],
            },
        )
        assert not reply.is_error, reply
        packet = reply.structured_content
        assert packet.get("status") != "rejected" or "context_page" in packet, packet
