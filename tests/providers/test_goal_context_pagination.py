"""Saved native overflow and scoped pagination; no model or Alpen database access."""

import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.foundation import EvidenceId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.goal_context_pages import context_page
from fyralis.semantic_loop import SemanticToolName, SemanticTurnRequest
from tests.providers.test_native_goal_hardening import VisibleView
from tests.providers.test_native_goal_hardening import maintained as maintained
from tests.providers.test_native_goal_hardening import (
    postgres_database_url as postgres_database_url,
)
from tests.providers.test_native_goal_hardening import (
    test_blackbox_goal_correction_publishes_gap_next_and_cold_replays as native_flow,
)
from tests.support.goal_context_pages import respects_page_target
from tests.support.native_mcp import client


def connection(server):
    command = (
        "codex",
        "--config",
        f'mcp_servers.fyralis_search.url="{server.url}"',
        "--config",
        'mcp_servers.fyralis_search.bearer_token_env_var="token"',
        "--config",
        "mcp_servers.fyralis_search.tool_timeout_sec=30",
    )
    return command, {"token": server.token}


FIXTURE = Path(__file__).parents[1] / "fixtures/native_goal/alpen-gap-overflow-20261030.json"


def saved():
    raw = json.loads(FIXTURE.read_text())
    return raw, [SemanticTurnRequest.model_validate_json(json.dumps(t)) for t in raw["turns"]]


class SavedPort:
    def __init__(self, turns):
        self.turns = turns
        self.index = 0
        self.completed = False
        self.dispatched = False
        self.revoked = set()
        self.authorized = []
        self.turn = SimpleNamespace(
            current_turn=lambda: self.turns[self.index], execute_search=self.search
        )

    def start(self):
        pass

    def search(self, query):
        self.index += 1

    def authorize_original(self, item):
        if item.handle.token in self.revoked:
            raise ValueError("Original is no longer authorized")
        self.authorized.append(item.handle.token)
        return EvidenceId("saved:" + item.handle.token)


async def drain(sdk, first, view, *, pages=None):
    packet = first
    while True:
        assert respects_page_target(packet, 100_000)
        if packet.get("context_page", {}).get("reset"):
            view.context.clear()
            view.catalog.clear()
            view.schema = view.guidance = None
        view.merge(packet)
        if pages is not None:
            pages.append(packet)
        if packet.get("continuation") is None:
            return packet
        response = await sdk.call_tool(
            "read_goal_reasoning",
            {
                "continuation": packet["continuation"],
            },
        )
        assert not response.is_error, response
        packet = response.structured_content


def test_saved_alpen_search_fits_without_full_snapshot_and_restore_is_lossless():
    raw, turns = saved()
    port = SavedPort(turns)
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    view = VisibleView()
    delivered = []

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            tools = {t.name: t for t in (await sdk.list_tools()).tools}
            assert "continuation" in tools["read_goal_reasoning"].input_schema["properties"]
            for call in raw["calls"]:
                args = dict(call["arguments"])
                if call["tool"] == "read_goal_source":
                    assert args.pop("offset") == 0
                reply = await sdk.call_tool(call["tool"], args)
                assert not reply.is_error, reply
                packet = reply.structured_content
                assert packet.get("status") != "rejected", packet
                if call["tool"] == "read_goal_source":
                    old = call["original_result"]
                    assert packet["content"] == old["content"]
                    assert packet["read_through"] == old["read_through"]
                    continue
                await drain(sdk, packet, view, pages=delivered)
                if call["ordinal"] == 40:
                    assert "context_page" not in packet  # Same single Search reply.
                    assert len(view.context["source_leads"]) == 3
                    assert len(view.catalog["evidence"]) == 37
                    assert len(view.catalog["objects"]) == 55
            expected = copy.deepcopy(view.snapshot())
            first = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "view": "restore",
                    },
                )
            ).structured_content
            assert first["context_page"]["reset"] and first["continuation"]
            restored = VisibleView()
            pages = []
            await drain(sdk, first, restored, pages=pages)
            assert len(pages) >= 2
            assert restored.snapshot() == expected
            assert all(not p["context_page"]["reset"] for p in pages[1:])
            again = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert again["context_delta"] == {} and again["record_catalog_delta"] == {}

    with CodexSearchMcpServer(
        None, goal_reasoning_tools=provider._goal_reasoning_tools(port)
    ) as server:
        asyncio.run(actor(*connection(server)))
    assert port.index == 2
    assert all(respects_page_target(p, 100_000) for p in delivered)


def test_context_page_retry_foreign_stale_authority_and_interrupted_restore():
    _, turns = saved()
    port = SavedPort(turns)
    port.index = 2
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    tools = provider._goal_reasoning_tools(port)

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            first = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "view": "restore",
                    },
                )
            ).structured_content
            choice = first["continuation"]
            assert choice
            bad = await sdk.call_tool("read_goal_reasoning", {"continuation": "read:foreign"})
            assert bad.is_error
            source = next(
                h.token
                for h in turns[2].model_evidence_handles
                if h.token not in {r["handle"] for r in first.get("original_sources", ())}
            )
            port.revoked.add(source)
            denied = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "continuation": choice,
                    },
                )
            ).structured_content
            assert denied["status"] == "rejected" and "authorized" in denied["reason"]
            port.revoked.clear()
            # Restart after feedback; normal read must deliver still-unsent rows.
            view = VisibleView()
            view.merge(first)
            restarted = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            await drain(sdk, restarted, view)
            assert len(view.catalog["evidence"]) == 37
            restore = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "view": "restore",
                    },
                )
            ).structured_content
            last = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "continuation": restore["continuation"],
                    },
                )
            ).structured_content
            retry = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "continuation": restore["continuation"],
                    },
                )
            ).structured_content
            assert retry == last
            assert all(
                not row["complete"]
                for p in (restore, last)
                for row in p.get("original_sources", ())
            )
            newer = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "view": "restore",
                    },
                )
            ).structured_content
            port.turns = [
                *turns[:2],
                turns[2].model_copy(update={"instructions": "Changed context"}),
            ]
            stale = (
                await sdk.call_tool(
                    "read_goal_reasoning",
                    {
                        "continuation": newer["continuation"],
                    },
                )
            ).structured_content
            assert stale["status"] == "rejected" and "changed" in stale["reason"]

    with CodexSearchMcpServer(None, goal_reasoning_tools=tools) as server:
        asyncio.run(actor(*connection(server)))


def test_page_packer_includes_continuation_overhead_and_preserves_all_rows():
    packet = {
        "status": "pending",
        "context_delta": {"mode": {"replace": "question"}},
        "record_catalog_delta": {
            "evidence": {
                "remove": ["old"],
                "upsert": [{"handle": f"e{i}", "preview": "\\🧱" * 100} for i in range(10)],
            }
        },
        "original_sources": [{"handle": "e0", "next_offset": 0}],
    }
    from fyralis.providers.codex_search_mcp import _ReadContinuations

    def measure(value):
        return len(json.dumps(_ReadContinuations().goal_sources(value), ensure_ascii=False))

    offset = 0
    pages = []
    while True:
        page = context_page(
            packet, offset=offset, scope="x" * 64, view="restore", limit=2_000, measure=measure
        )
        assert respects_page_target(page, 2_000)
        pages.append(page)
        if page["context_page"]["next_offset"] is None:
            break
        offset = page["context_page"]["next_offset"]
    rows = [
        r
        for p in pages
        for r in p.get("record_catalog_delta", {}).get("evidence", {}).get("upsert", ())
    ]
    assert rows == packet["record_catalog_delta"]["evidence"]["upsert"]
    assert [
        h
        for p in pages
        for h in p.get("record_catalog_delta", {}).get("evidence", {}).get("remove", ())
    ] == ["old"]
    assert pages[0]["context_page"]["reset"]


def test_context_fields_page_without_losing_an_earlier_replacement():
    from tests.providers.test_native_goal_hardening import VisibleView

    packet = {
        "status": "pending",
        "context_delta": {
            "capability_context": {"replace": ["qualified program" * 100]},
            "eligible_intervention_people": {"replace": ["named coordinator" * 100]},
            "source_lead_policy": {"replace": "Preserve qualifications after the crossing field."},
        },
    }
    view = VisibleView()
    offset = 0
    pages = []
    while True:
        page = context_page(
            packet,
            offset=offset,
            scope="s" * 64,
            view="restore",
            limit=2_500,
            measure=lambda p: len(json.dumps(p)),
        )
        pages.append(page)
        view.merge(page)
        if page["context_page"]["next_offset"] is None:
            break
        offset = page["context_page"]["next_offset"]
    assert len(pages) >= 2
    assert view.context == {key: value["replace"] for key, value in packet["context_delta"].items()}


def test_page_defers_the_crossing_record_and_keeps_it_whole():
    rows = [
        {"handle": f"r{i}", "preview": "x" * size}
        for i, size in enumerate([16_000] * 5 + [40_000, 1_000])
    ]
    packet = {"status": "pending", "record_catalog_delta": {"evidence": {"upsert": rows}}}
    first = context_page(
        packet,
        offset=0,
        scope="s" * 64,
        view="restore",
        limit=100_000,
        measure=lambda value: len(json.dumps(value)),
    )
    assert first["record_catalog_delta"]["evidence"]["upsert"] == rows[:5]
    assert respects_page_target(first, 100_000)
    second = context_page(
        packet,
        offset=first["context_page"]["next_offset"],
        scope="s" * 64,
        view="restore",
        limit=100_000,
        measure=lambda value: len(json.dumps(value)),
    )
    assert second["record_catalog_delta"]["evidence"]["upsert"] == rows[5:]
    assert second["context_page"]["complete"]
    assert respects_page_target(second, 100_000)


def test_indivisible_record_has_an_explicit_budget_failure():
    from fyralis.semantic_loop import SemanticHostDefect

    packet = {"status": "pending", "original_sources": [{"preview": "x" * 140_000}]}
    first = context_page(
        packet,
        offset=0,
        scope="s" * 64,
        view="restore",
        limit=100_000,
        measure=lambda value: len(json.dumps(value)),
    )
    assert first["context_page"]["next_offset"] == 1 and respects_page_target(first, 100_000)
    assert "original_sources" not in first
    with pytest.raises(SemanticHostDefect, match="One complete Goal context field/record"):
        context_page(
            packet,
            offset=1,
            scope="s" * 64,
            view="restore",
            limit=100_000,
            measure=lambda value: len(json.dumps(value)),
        )


def test_page_stops_at_an_exact_target_without_adding_another_record():
    packet = {
        "status": "pending",
        "record_catalog_delta": {"objects": {"upsert": [{"handle": "one"}, {"handle": "two"}]}},
    }
    expected = {
        "status": "pending",
        "context_page": {
            "scope": "s" * 64,
            "view": "restore",
            "offset": 0,
            "next_offset": 2,
            "complete": False,
            "reset": True,
        },
        "record_catalog_delta": {"objects": {"upsert": [{"handle": "one"}]}},
    }

    def measure(value):
        return len(json.dumps(value))

    page = context_page(
        packet, offset=0, scope="s" * 64, view="restore", limit=measure(expected), measure=measure
    )
    assert page == expected


def test_sdk_preserves_a_whole_catalog_record_when_it_moves_to_the_next_page():
    from fyralis.providers.codex_cli import _provider_payload

    _, turns = saved()
    turn = turns[-1]
    eligible = {row["handle"] for row in _provider_payload(turn)["record_catalog"]["objects"]}
    token = next(
        row.handle.token
        for row in turn.context.resolved_objects
        if row.handle.token in eligible and row.kind != "person"
    )
    name = "Full record: " + "🧱" * 78_000

    def change(context):
        return context.model_copy(
            update={
                "resolved_objects": tuple(
                    row.model_copy(update={"canonical_name": name})
                    if row.handle.token == token
                    else row
                    for row in context.resolved_objects
                )
            }
        )

    turn = turn.model_copy(
        update={
            "context": change(turn.context),
            "search_results": tuple(
                result.model_copy(update={"results": change(result.results)})
                for result in turn.search_results
            ),
        }
    )
    port = SavedPort([turn])
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            view, pages = VisibleView(), []
            first = (
                await sdk.call_tool("read_goal_reasoning", {"view": "restore"})
            ).structured_content
            await drain(sdk, first, view, pages=pages)
            assert len(pages) >= 2 and all(respects_page_target(p, 100_000) for p in pages)
            assert view.catalog["objects"][token]["canonical_name"] == name
            assert len(view.catalog["objects"]) == 55 and len(view.catalog["evidence"]) == 37
            assert (
                sum(
                    row["handle"] == token
                    for p in pages
                    for row in p.get("record_catalog_delta", {})
                    .get("objects", {})
                    .get("upsert", ())
                )
                == 1
            )
            # A saved page choice returns identical full bytes, not another slice.
            choice = next(p["continuation"] for p in pages if p.get("continuation"))
            retry = (
                await sdk.call_tool("read_goal_reasoning", {"continuation": choice})
            ).structured_content
            assert retry == pages[1]
            again = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert again["context_delta"] == {} and again["record_catalog_delta"] == {}

    with CodexSearchMcpServer(
        None, goal_reasoning_tools=provider._goal_reasoning_tools(port)
    ) as server:
        asyncio.run(actor(*connection(server)))


@pytest.mark.parametrize("found", [True, False])
def test_exact_source_acquisition_keeps_nested_context_within_the_same_budget(found):
    from fyralis.providers import question_quotes

    _, turns = saved()
    final = turns[-1].model_copy(update={"max_input_characters": 60_000})
    source = question_quotes.source_leads(final, set())[0]["original_references"][0]
    # Existing saved State advertises this unloaded original. Supply an explicit
    # synthetic successful acquisition rather than inventing the Alpen body.
    original = final.context.visible_evidence[0].model_copy(
        update={
            "handle": final.model_evidence_handles[0].model_copy(update={"token": source}),
            "content": "Synthetic exact source with an unresolved prerequisite.",
            "references": (),
        }
    )
    before = final.model_copy(
        update={
            "allowed_tools": (*final.allowed_tools, SemanticToolName.SEARCH_MEMORY),
            "remaining_search_rounds": 1,
        }
    )
    after = final.model_copy(
        update={
            "model_evidence_handles": (*final.model_evidence_handles, original.handle),
            "context": final.context.model_copy(
                update={"visible_evidence": (*final.context.visible_evidence, original)}
            ),
        }
    )
    port = SavedPort([before, after if found else before])
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))

    async def actor(command, environment):
        async with client(command, environment) as sdk:
            initial = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
            assert initial["continuation"]  # Leave the oversized initial listing unfinished.
            reply = await sdk.call_tool("read_goal_source", {"source": source})
            assert not reply.is_error, reply
            packet = reply.structured_content
            assert respects_page_target(
                packet["context_update"],
                60_000
                - len(
                    json.dumps(
                        {k: v for k, v in packet.items() if k != "context_update"},
                        ensure_ascii=False,
                    )
                )
                - len(', "context_update": '),
            )
            context = packet["context_update"]
            assert isinstance(context, dict) and context["status"] == "pending"
            if found:
                assert packet["content"] and packet["handle"] == source
            else:
                assert packet["code"] == "original_not_acquired"
                assert source not in port.authorized
            view = VisibleView()
            view.merge(initial)
            await drain(sdk, context, view)
            assert len(view.catalog["evidence"]) == (38 if found else 37)

    with CodexSearchMcpServer(
        None, goal_reasoning_tools=provider._goal_reasoning_tools(port)
    ) as server:
        asyncio.run(actor(*connection(server)))
    assert port.index == 1  # Exact acquisition executes once, never renders Search twice.


@pytest.mark.parametrize("next_delivery_failure", [False, True])
def test_paged_native_correction_publication_and_cold_replay(
    maintained,
    tmp_path,
    record_property,
    next_delivery_failure,
):
    result = native_flow(
        maintained,
        tmp_path,
        record_property,
        next_delivery_failure,
        page_limit=32_000,
    )
    assert result["page_count"] >= 2
    assert result["pages_respect_target"]
    assert result["max_page_size"] <= 32_000
    assert result["cold"]["passed"] and result["cold"]["providers"] == 0
    assert result["cold"]["sql"].get("write_attempts", 0) == 0
    assert result["trace"][0] == ("gap", "corrected-issued-reference")
