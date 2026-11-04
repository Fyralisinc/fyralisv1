"""Independent native client merge; assembled data is never a single tool response."""

import copy
import json


def respects_page_target(packet, target):
    """Independent wire check: an oversized page must stop at its first crossing record."""
    from fyralis.providers.codex_search_mcp import _ReadContinuations

    def size(value):
        return len(json.dumps(_ReadContinuations().goal_sources(value), ensure_ascii=False))

    if size(packet) <= target:
        return True
    page = packet.get("context_page")
    if not page:
        return False
    prior = copy.deepcopy(packet)
    count = len(prior.get("context_delta", {})) + len(prior.get("evidence_reference_aliases", {}))
    count += sum(
        len(rows)
        for delta in prior.get("record_catalog_delta", {}).values()
        for rows in delta.values()
    )
    lists = (
        "original_sources",
        "mandatory_original_sources",
        "initial_originals_to_check_before_answer",
    )
    count += sum(len(prior.get(name, ())) for name in lists)
    if not count:
        return False
    # Reverse the documented field/catalog/list/alias delivery order. Remove only
    # its final complete unit; earlier records and protocol overhead stay intact.
    if prior.get("evidence_reference_aliases"):
        prior["evidence_reference_aliases"].popitem()
        if not prior["evidence_reference_aliases"]:
            del prior["evidence_reference_aliases"]
    elif any(prior.get(name) for name in lists):
        name = next(name for name in reversed(lists) if prior.get(name))
        prior[name].pop()
        if not prior[name]:
            del prior[name]
    elif prior.get("record_catalog_delta"):
        catalogs = prior["record_catalog_delta"]
        name = next(name for name in reversed(catalogs) if any(catalogs[name].values()))
        op = next(op for op in ("upsert", "remove") if catalogs[name].get(op))
        catalogs[name][op].pop()
        if not catalogs[name][op]:
            del catalogs[name][op]
        if not catalogs[name]:
            del catalogs[name]
        if not catalogs:
            del prior["record_catalog_delta"]
    else:
        prior["context_delta"].popitem()
        if not prior["context_delta"]:
            del prior["context_delta"]
    prior["context_page"].update(next_offset=max(1, page["offset"]) + count - 1, complete=False)
    return size(prior) < target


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
