"""Independent Goal pages bind together and produce one issued-context update."""

from contextlib import contextmanager

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProvider, goal_wire
from fyralis.semantic_loop import GoalLookupCall, reconciliation_request
from fyralis.semantic_loop.api import PreparedGoalLookupResult
from tests.providers.test_goal_reconciliation import request
from tests.support.providers_native_belief_search import native_turn


def test_batch_wire_preserves_order_and_independent_scopes():
    issued = request(existing=True)
    owner = issued.object_catalog[0].object
    goal = issued.goals[0].handle
    raw = {
        "queries": [
            {"owner": owner.token, "limit": 1, "cursor": "issued-next"},
            {"objects": [owner.token]},
            {"goal": goal.token, "limit": 32},
        ]
    }
    assert goal_wire.parse_lookup_payload(issued, raw) == {
        "queries": [
            GoalLookupCall(cursor="issued-next").model_dump(mode="json"),
            GoalLookupCall(objects=(owner,)).model_dump(mode="json"),
            GoalLookupCall(goal=goal, limit=32).model_dump(mode="json"),
        ]
    }
    assert goal_wire.parse_lookup_payload(issued, {"owner": owner.token}) == GoalLookupCall(
        owner=owner
    ).model_dump(mode="json")
    nine = {"queries": [{"goal": goal.token}] * 9}
    assert len(goal_wire.parse_lookup_payload(issued, nine)["queries"]) == 9


@pytest.mark.parametrize(
    "payload",
    [
        {"queries": []},
        {"queries": "owner"},
        {"queries": [{}], "owner": "h_owner"},
        {"queries": [{"queries": [{}]}]},
        {"queries": [None]},
    ],
)
def test_batch_wire_rejects_invalid_envelopes(payload):
    with pytest.raises(ValueError):
        goal_wire.parse_lookup_payload(request(), payload)


def test_native_batch_binds_every_member_before_host_and_uses_prepared_turn(monkeypatch):
    first = native_turn()
    old = first.context.resolved_objects[0]
    new = old.model_copy(update={"handle": old.handle.model_copy(update={"token": "new-owner"})})
    refreshed = first.model_copy(
        update={
            "context": first.context.model_copy(
                update={"resolved_objects": (*first.context.resolved_objects, new)}
            ),
            "goal_lookup_results": ({"prior_page": "already delivered"},),
        }
    )
    provider = CodexCliProvider(CodexCliConfig())
    calls = []

    def current_turn():
        raise AssertionError("Goal operation already prepared and authorized the updated turn")

    def host(payload):
        calls.append(payload)
        return PreparedGoalLookupResult(
            result={
                "results": [
                    {"complete": True, "query_index": i}
                    for i in range(len(payload.get("queries", (payload,))))
                ]
            },
            turn=refreshed,
        )

    @contextmanager
    def runner(*args, **kwargs):
        assert kwargs["goal_lookup_batch_enabled"]
        lookup = kwargs["lookup_goals"]
        with pytest.raises(ValueError, match="/queries/1: /owner: use a currently issued"):
            lookup({"queries": [{"owner": old.handle.token}, {"owner": new.handle.token}]})
        assert calls == []
        result = lookup({"queries": [{"owner": old.handle.token}, {"objects": [old.handle.token]}]})
        assert [page["query_index"] for page in result["results"]] == [0, 1]
        assert "goal_lookup_results" not in result["context_delta"]
        assert len(calls) == 1
        nine = lookup({"queries": [{"owner": old.handle.token}] * 9})
        assert len(nine["results"]) == 9
        assert len(calls) == 2
        # Newly issued handles from the operation's context can be used next time.
        lookup({"owner": new.handle.token})
        assert len(calls) == 3
        raise RuntimeError("batch binding checked")
        yield

    monkeypatch.setattr(provider, "_search_runner", runner)
    with pytest.raises(RuntimeError, match="batch binding checked"):
        provider.propose_atomic_joint_batch(
            first, [], lambda _: None, lambda _: {}, current_turn, lookup_goals=host
        )
    issued = reconciliation_request(first).object_catalog[0].object
    assert calls[0] == {
        "queries": [
            GoalLookupCall(owner=issued).model_dump(mode="json"),
            GoalLookupCall(objects=(issued,)).model_dump(mode="json"),
        ]
    }


def test_native_shared_budget_counts_calls_not_goal_queries():
    import asyncio
    from types import SimpleNamespace

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers.assimilation_handles import AssimilationHandles
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer

    refs = AssimilationHandles()
    owner = refs.issue({"owner": "h_owner"})["owner"]
    calls = []

    def lookup(query):
        calls.append(query)
        return {"results": [{"complete": True} for _ in query.get("queries", [query])]}

    def search(_):
        calls.append("search")
        return SimpleNamespace(model_dump=lambda **kwargs: {})

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            for index in range(32):
                result = await session.call_tool(
                    "search_memory" if index == 1 else "lookup_goals",
                    {"questions": ["missing fact"]}
                    if index == 1
                    else {"query": {"queries": [{"owner": owner}] * 9}},
                )
                assert not result.is_error
                assert result.structured_content["tool_budget"] == {
                    "max_calls": 32,
                    "calls_used": index + 1,
                    "remaining_calls": 31 - index,
                }
                if index != 1:
                    assert len(result.structured_content["results"]) == 9
            denied = await session.call_tool("lookup_goals", {"query": {"owner": owner}})
            assert denied.is_error and len(calls) == 32
            assert denied.structured_content["code"] == "tool_budget_exhausted"
            assert denied.structured_content["tool_budget"]["remaining_calls"] == 0
            assert "Finish" in denied.structured_content["next_action"]

    with CodexSearchMcpServer(
        search, lookup_goals=lookup, goal_lookup_batch_enabled=True, references=refs
    ) as server:
        asyncio.run(exercise(server))


@pytest.mark.parametrize(
    "reason,expected",
    [
        ("goal_lookup_character_budget_exhausted", "Finish using already issued context"),
        ("goal_lookup_batch_requires_nonempty_queries", "Send at least one query"),
    ],
)
def test_goal_budget_feedback_describes_the_actual_limit(reason, expected):
    import asyncio

    import httpx2
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from fyralis.providers.assimilation_handles import AssimilationHandles
    from fyralis.providers.codex_search_mcp import CodexSearchMcpServer

    def lookup(_):
        raise ValueError(reason)

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            result = await session.call_tool("lookup_goals", {"query": {}})
            assert result.structured_content["reason"] == reason
            assert result.structured_content["code"] == reason
            assert expected in result.structured_content["instruction"]
            assert result.structured_content["tool_budget"]["remaining_calls"] == 31

    with CodexSearchMcpServer(
        lambda _: None, lookup_goals=lookup, references=AssimilationHandles()
    ) as server:
        asyncio.run(exercise(server))


@pytest.mark.parametrize(
    "query,valid",
    [
        ({"owner": "R1"}, True),
        ({"objects": ["R1"]}, True),
        ({"owner": "R1", "objects": ["R2"]}, False),
        ({"goal": "R3", "limit": 4}, True),
        ({"cursor": "R4"}, True),
        ({}, False),
        ({"owner": None}, False),
        ({"objects": []}, False),
        ({"objects": ["R1", "R1"]}, False),
        ({"goal": "R3", "owner": "R1"}, False),
        ({"cursor": "R4", "limit": 32}, False),
        ({"cursor": "R4", "objects": ["R1"]}, False),
        ({"queries": [{"cursor": "R4"}, {"goal": "R3"}]}, True),
        ({"queries": [{"cursor": "R4"}] * 9}, True),
    ],
)
def test_native_schema_advertises_only_coherent_lookup_operations(query, valid):
    from jsonschema import Draft202012Validator

    assert Draft202012Validator(goal_wire.native_lookup_schema(True)).is_valid(query) == valid
