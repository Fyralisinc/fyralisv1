"""Actual native argument boundaries, distinct from semantic/model qualification."""

import asyncio
import copy
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer

MEANING = "Maya requested Owen's plan; approval and available capacity remain unknown."


@asynccontextmanager
async def sdk_client(server):
    async with (
        httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
        streamable_http_client(server.url, http_client=http) as streams,
        ClientSession(*streams) as sdk,
    ):
        await sdk.initialize()
        yield sdk


def surface(kind, effects):
    def result(*args, **kwargs):
        effects.append((args, kwargs))
        return {"meaning": MEANING}

    def search(value):
        return SimpleNamespace(model_dump=lambda **_: result(value))

    if kind == "search":
        return CodexSearchMcpServer(search), "search_memory", {"questions": ["Who approves?"]}
    if kind == "identity":
        return (
            CodexSearchMcpServer(search, apply_identity=result, lookup_identity=result),
            "lookup_objects",
            {"names": ["Project Lantern"]},
        )
    if kind == "identity_batch":
        return (
            CodexSearchMcpServer(search, identity_batch_tools={"lookup": result, "apply": result}),
            "lookup_objects",
            {"lookup": {"sources": [{"source": "S1", "names": ["Lantern"]}]}},
        )
    if kind == "state":
        return (
            CodexSearchMcpServer(
                search, state_review_tools={"stage": result, "amend": result, "read": result}
            ),
            "stage_state_changes",
            {"submission": {"meaning": MEANING}},
        )
    if kind == "catalogs":
        return (
            CodexSearchMcpServer(search, lookup_goals=result, lookup_investigations=result),
            "lookup_goals",
            {"query": {"goal": "issued-goal"}},
        )
    if kind == "hypothesis":
        return (
            CodexSearchMcpServer(None, learning_search=result, submit_learning=result),
            "search_state_history",
            {"questions": ["Who approves?"]},
        )
    if kind == "learning":
        names = (
            "select_learning_questions",
            "prepare_learning_question",
            "read_learning_material",
            "read_learning_history",
            "read_learning_source",
            "finish_learning_explanation",
            "search_state_history",
            "submit_learning_result",
            "read_learning_capabilities",
            "publish_learning_capabilities",
        )
        return (
            CodexSearchMcpServer(None, learning_pass_tools=dict.fromkeys(names, result)),
            "finish_learning_explanation",
            {"seed_id": "seed", "explanation": MEANING},
        )
    if kind == "reasoning":
        names = (
            "read_goal_reasoning",
            "read_goal_source",
            "search_goal_reasoning",
            "submit_goal_reasoning",
        )
        return (
            CodexSearchMcpServer(None, goal_reasoning_tools=dict.fromkeys(names, result)),
            "read_goal_source",
            {"source": "issued-source"},
        )
    if kind == "goal_review":
        session = SimpleNamespace(search_context=result, read_source=result, submit=result)
        return (
            CodexSearchMcpServer(None, goal_review=session),
            "read_goal_source",
            {"source": "issued-source"},
        )
    if kind == "identity_review":
        session = SimpleNamespace(search_evidence=result, read_source=result, submit=result)
        return (
            CodexSearchMcpServer(None, identity_review=session),
            "read_identity_source",
            {"source": "issued-source"},
        )
    if kind in {"personal_author", "personal_review"}:
        session = SimpleNamespace(
            goal=result, source=result, search=result, submit=result, check_coverage=result
        )
        return (
            CodexSearchMcpServer(
                None, person_goals=session, person_goals_review=kind == "personal_review"
            ),
            "read_person_goal",
            {"goal": "issued"},
        )
    raise AssertionError(kind)


SURFACES = (
    "search",
    "identity",
    "identity_batch",
    "state",
    "catalogs",
    "hypothesis",
    "learning",
    "reasoning",
    "goal_review",
    "identity_review",
    "personal_author",
    "personal_review",
)


@pytest.mark.parametrize("kind", SURFACES)
@pytest.mark.parametrize("mistake", ["extra", "missing", "wrong_type"])
def test_registered_contract_feedback_then_valid_native_operation_retains_meaning(kind, mistake):
    effects = []
    server, name, valid = surface(kind, effects)

    async def exercise():
        async with sdk_client(server) as sdk:
            contracts = {tool.name: tool.input_schema for tool in (await sdk.list_tools()).tools}
            wrong = copy.deepcopy(valid)
            key = next(iter(wrong))
            if mistake == "extra":
                wrong["unissued_authority_override"] = "must-not-be-echoed"
            elif mistake == "missing":
                wrong.pop(key)
            else:
                wrong[key] = [] if isinstance(wrong[key], (dict, str)) else {}
            rejected = await sdk.call_tool(name, wrong)
            assert rejected.is_error
            feedback = rejected.structured_content
            assert feedback["input_schema"] == contracts[name]
            assert feedback["issues"] and effects == []
            assert "must-not-be-echoed" not in json.dumps(feedback)
            accepted = await sdk.call_tool(name, valid)
            assert not accepted.is_error, accepted
            assert accepted.structured_content["meaning"] == MEANING
            assert len(effects) == 1

    with server:
        asyncio.run(exercise())
