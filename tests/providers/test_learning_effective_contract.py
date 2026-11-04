"""Current native phase owns strict submission and issued reference contracts."""

import asyncio
import copy
import json

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer


async def _client(server, action):
    async with (
        httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
        streamable_http_client(server.url, http_client=http) as streams,
        ClientSession(*streams) as sdk,
    ):
        await sdk.initialize()
        await action(sdk)


def _effect_schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "decision": {"type": "string", "const": "no_candidate"},
            "reason": {"type": "string", "minLength": 1},
        },
        "required": ["decision", "reason"],
    }


def test_actual_sdk_uses_current_phase_schema_for_validation_feedback_and_correction():
    effective = _effect_schema()
    accepted, invalid, lookups = [], [], []

    def contract(payload):
        assert payload == {"seed_id": "saved-question"}
        lookups.append(payload)
        return copy.deepcopy(effective)

    def submit(payload):
        if "invalid_envelope" in payload:
            invalid.append(payload)
            return {
                "status": "rejected",
                "code": "submission_format_invalid",
                "input_schema": payload["input_schema"],
                "issues": payload["argument_issues"],
            }
        accepted.append(payload)
        return {"status": "accepted"}

    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            "submit_learning_result": submit,
            "learning_submission_schema": contract,
        },
    ) as server:

        async def action(sdk):
            tools = {t.name: t.input_schema for t in (await sdk.list_tools()).tools}
            advertised = tools["submit_learning_result"]["properties"]["result"]
            assert "anyOf" not in advertised
            assert "capability_review" not in advertised.get("properties", {})
            wrong = await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "saved-question",
                    "result": {
                        "decision": "no_candidate",
                        "reason": "The supported account is saved.",
                        "capability_review": {"status": "published"},
                    },
                },
            )
            feedback = wrong.structured_content
            assert feedback["status"] == "rejected" and not accepted
            assert feedback["input_schema"]["properties"]["result"] == effective
            assert any(issue["path"] == "/result/capability_review" for issue in feedback["issues"])
            corrected = await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": "saved-question",
                    "result": {
                        "decision": "no_candidate",
                        "reason": "The bounded account is saved.",
                    },
                },
            )
            assert corrected.structured_content == {"status": "accepted"}
            assert len(accepted) == 1 and len(invalid) == 1 and len(lookups) == 2

        asyncio.run(_client(server, action))


def test_actual_sdk_issued_capability_choice_reaches_exact_read_and_raw_tuple_gets_feedback():
    calls = []
    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            "read_learning_capabilities": lambda payload: (
                calls.append(payload)
                or {
                    "capabilities": [],
                    "next_offset": None,
                    "complete": True,
                }
            ),
            "learning_submission_schema": lambda _: _effect_schema(),
        },
    ) as server:

        async def action(sdk):
            tools = {t.name: t.input_schema for t in (await sdk.list_tools()).tools}
            reference = tools["read_learning_capabilities"]["properties"]["query"]["properties"][
                "references"
            ]["items"]
            assert reference == {"type": "string", "pattern": "^C[1-9][0-9]*$"}
            assert (
                "limit"
                not in tools["read_learning_capabilities"]["properties"]["query"]["properties"]
            )
            selected = await sdk.call_tool(
                "read_learning_capabilities",
                {
                    "seed_id": "saved-question",
                    "query": {"references": ["C7"]},
                },
            )
            assert not selected.is_error and len(calls) == 1
            assert calls[0]["query"]["references"] == ["C7"]
            raw = await sdk.call_tool(
                "read_learning_capabilities",
                {
                    "seed_id": "saved-question",
                    "query": {"references": [{"capability_id": "opaque", "version": 7}]},
                },
            )
            assert raw.is_error and len(calls) == 1
            assert "issued C" in json.dumps(raw.structured_content["input_schema"])

        asyncio.run(_client(server, action))


def test_actual_sdk_current_inquiry_page_size_is_host_owned():
    calls = []
    with CodexSearchMcpServer(
        None,
        learning_pass_tools={"learning_submission_schema": lambda _: _effect_schema()},
        lookup_investigations=lambda payload: calls.append(payload) or {"items": []},
    ) as server:

        async def action(sdk):
            tools = {t.name: t.input_schema for t in (await sdk.list_tools()).tools}
            assert (
                "limit" not in tools["lookup_investigations"]["properties"]["query"]["properties"]
            )
            query = {"seed_id": "saved-question", "question": "Known issue?"}
            read = await sdk.call_tool("lookup_investigations", {"query": query})
            assert not read.is_error and calls == [{**query, "offset": 0}]
            obsolete = await sdk.call_tool(
                "lookup_investigations", {"query": {**query, "limit": 99}}
            )
            assert obsolete.is_error and len(calls) == 1

        asyncio.run(_client(server, action))


def test_actual_sdk_material_read_has_no_binding_control_and_preserves_ordinary_read():
    calls = []
    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            "read_learning_material": lambda payload: (
                calls.append(payload) or {"seed_id": "saved-question", "entries": []}
            ),
            "learning_submission_schema": lambda _: _effect_schema(),
        },
    ) as server:

        async def action(sdk):
            tools = {t.name: t.input_schema for t in (await sdk.list_tools()).tools}
            assert set(tools["read_learning_material"]["properties"]) == {
                "seed_id",
                "entry_version_ids",
            }
            read = await sdk.call_tool(
                "read_learning_material",
                {"seed_id": "saved-question", "entry_version_ids": ["S1"]},
            )
            assert not read.is_error and len(calls) == 1
            assert calls[0] == {"seed_id": "saved-question", "entry_version_ids": ["S1"]}
            obsolete = await sdk.call_tool(
                "read_learning_material",
                {"seed_id": "saved-question", "entry_version_ids": ["S1"], "bind_support": True},
            )
            assert obsolete.is_error and len(calls) == 1

        asyncio.run(_client(server, action))


def test_goal_sdk_transport_shell_does_not_duplicate_issued_inner_contract():
    submissions = []
    with CodexSearchMcpServer(
        None,
        goal_reasoning_tools={
            "submit_goal_reasoning": lambda payload: (
                submissions.append(payload) or {"status": "native_contract_checked"}
            ),
        },
    ) as server:

        async def action(sdk):
            tools = {t.name: t for t in (await sdk.list_tools()).tools}
            result = tools["submit_goal_reasoning"].input_schema["properties"]["result"]
            assert {key: value for key, value in result.items() if key != "title"} == {
                "type": "object",
                "additionalProperties": False,
                "required": ["calls"],
                "properties": {"calls": {"type": "array", "items": {"type": "object"}}},
            }
            assert "currently issued response_schema" in tools["submit_goal_reasoning"].description
            authored = {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": "Bounded finding.",
                                "factual": True,
                                "basis": ["S1"],
                            }
                        ],
                    }
                ]
            }
            reply = await sdk.call_tool("submit_goal_reasoning", {"result": authored})
            assert reply.structured_content == {"status": "native_contract_checked"}
            assert submissions == [{"result": authored}]

        asyncio.run(_client(server, action))
