"""Real MCP boundary: bounded, lossless Learning responses and fresh page authority."""

import asyncio
import copy
import json

import httpx2
import pytest
from jsonschema import Draft202012Validator
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_handles import LearningHandles
from fyralis.providers.learning_material import (
    LearningPhaseControl,
    MaterialRead,
    PublicationReviewView,
    material_context,
)
from tests.support.providers_learning_material import request_with_entries


def _large_view():
    view = LearningHandles().issue(material_context(request_with_entries()).model_dump(mode="json"))
    # Callback and continuation fixtures use this same native question owner.
    view["seed_id"] = "seed"
    view["index"] = [
        {
            **view["index"][0],
            "entry_version_id": f"S{i + 100}",
            "dimension": f"Subject {i % 3}: precise qualification {i}. " + "detail " * 80,
        }
        for i in range(360)
    ]
    view["eligible_entry_version_ids"] = [row["entry_version_id"] for row in view["index"]]
    view["submission_schema"] = {"type": "object", "description": "contract detail " * 3500}
    assert len(json.dumps(view)) > 250_000
    return view


def merge_page(target, changes):
    """Independent client reconstruction using only returned JSON fields."""
    for key, value in changes.items():
        if isinstance(value, dict):
            merge_page(target.setdefault(key, {}), value)
        elif isinstance(value, list):
            target.setdefault(key, []).extend(copy.deepcopy(value))
        else:
            target[key] = value


async def _connect(server, actor):
    async with (
        httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
        streamable_http_client(server.url, http_client=http) as streams,
        ClientSession(*streams) as sdk,
    ):
        await sdk.initialize()
        await actor(sdk)


@pytest.mark.parametrize("closed", [False, True])
@pytest.mark.parametrize(
    "tool",
    [
        "prepare_learning_question",
        "search_state_history",
        "read_learning_material",
    ],
)
def test_actual_mcp_declares_typed_raw_material_and_closed_phase_outputs(tool, closed):
    if closed:
        expected = LearningPhaseControl(
            status="budget_paused",
            session_time_budget={"remaining_seconds": 0},
            instruction="Research is durably paused.",
            checkpoint={"paused_seed_ids": ["seed"]},
        ).model_dump(mode="json")
    elif tool == "read_learning_material":
        expected = MaterialRead(seed_id="seed", entries=()).model_dump(mode="json")
    else:
        expected = LearningHandles().issue(
            material_context(request_with_entries()).model_dump(mode="json")
        )
    with CodexSearchMcpServer(
        None,
        learning_pass_tools={
            tool: lambda _: copy.deepcopy(expected),
            "learning_submission_schema": lambda _: {"type": "object"},
        },
    ) as server:

        async def actor(sdk):
            schema = next(t.output_schema for t in (await sdk.list_tools()).tools if t.name == tool)
            dto = "MaterialRead" if tool == "read_learning_material" else "MaterialContext"
            properties = schema["$defs"][dto]["properties"]
            assert ("entries" if tool == "read_learning_material" else "index") in properties
            assert "result" not in properties
            assert {"$ref": f"#/$defs/{dto}"} in schema["anyOf"][0]["anyOf"]
            assert "LearningPhaseControl" in schema["$defs"]
            arguments = {"seed_id": "seed"}
            if tool == "search_state_history":
                arguments["questions"] = ["Compare the selected records."]
            if tool == "read_learning_material":
                arguments["entry_version_ids"] = ["S1"]
            reply = await sdk.call_tool(tool, arguments)
            assert not reply.is_error, reply
            assert reply.structured_content == expected
            assert "result" not in reply.structured_content
            Draft202012Validator(schema).validate(reply.structured_content)

        asyncio.run(_connect(server, actor))


def test_actual_mcp_publication_review_output_uses_its_exact_raw_contract():
    expected = PublicationReviewView(
        phase="publication_review",
        seed_id="seed",
        question="Retain this conclusion?",
        acknowledged_response={"decision": "no_candidate"},
        candidates=(),
        access_compartments=(),
        instruction="Assess the retained research.",
        submission_schema={"type": "object"},
    ).model_dump(mode="json")
    with CodexSearchMcpServer(
        None,
        learning_pass_publication_review=True,
        learning_pass_tools={"prepare_learning_question": lambda _: copy.deepcopy(expected)},
    ) as server:

        async def actor(sdk):
            schema = next(
                t.output_schema
                for t in (await sdk.list_tools()).tools
                if t.name == "prepare_learning_question"
            )
            assert "PublicationReviewView" in schema["$defs"]
            assert "MaterialContext" not in schema["$defs"]
            reply = await sdk.call_tool("prepare_learning_question", {"seed_id": "seed"})
            assert not reply.is_error and reply.structured_content == expected
            Draft202012Validator(schema).validate(reply.structured_content)

        asyncio.run(_connect(server, actor))


@pytest.mark.parametrize("tool", ["prepare_learning_question", "search_state_history"])
def test_actual_mcp_overflow_preserves_every_field_without_repeating_the_operation(tool):
    view = _large_view()
    calls, authorizations = [], []
    allowed = [True]

    def operation(arguments):
        calls.append(arguments)
        return copy.deepcopy(view)

    def authorize(arguments):
        assert arguments["seed_id"] == "seed"
        if arguments.get("binding") is not None:
            authorizations.append(arguments)
            if not allowed[0]:
                raise ValueError("Saved material support was withdrawn")
        return {"binding": "frozen-question-1"}

    callbacks = {tool: operation, "_material_authorize": authorize}
    with CodexSearchMcpServer(None, learning_pass_tools=callbacks) as server:

        async def actor(sdk):
            args = {"seed_id": "seed"}
            if tool == "search_state_history":
                args["questions"] = ["Compare the three subjects under this owner"]
            response = await sdk.call_tool(tool, args)
            assert not response.is_error
            assert len(json.dumps(response.model_dump(mode="json"), ensure_ascii=False)) <= 100_000
            page = response.structured_content
            assert page["status"] == "material_page" and page["remaining_fields"]
            continuation = page["continuation"]
            assert continuation
            wrong = await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": "another-seed",
                    "continuation": continuation,
                },
            )
            assert wrong.is_error and not authorizations
            allowed[0] = False
            denied = await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": "seed",
                    "continuation": continuation,
                },
            )
            assert denied.is_error and "withdrawn" in denied.content[0].text
            allowed[0] = True
            reconstructed, seen = {}, set()
            contracts = {item.name: item.output_schema for item in (await sdk.list_tools()).tools}
            while True:
                assert (
                    len(json.dumps(response.model_dump(mode="json"), ensure_ascii=False)) <= 100_000
                )
                Draft202012Validator(
                    contracts[tool if not seen else "prepare_learning_question"]
                ).validate(response.structured_content)
                page = response.structured_content
                assert page["page"] not in seen
                seen.add(page["page"])
                merge_page(reconstructed, page["fields"])
                if page["continuation"] is None:
                    assert page["complete"] and not page["remaining_fields"]
                    break
                response = await sdk.call_tool(
                    "prepare_learning_question",
                    {
                        "seed_id": "seed",
                        "continuation": page["continuation"],
                    },
                )
                assert not response.is_error
            assert reconstructed == view
            assert len(calls) == 1 and len(authorizations) >= 2

        asyncio.run(_connect(server, actor))


def test_failed_delivery_restores_the_existing_delta_state():
    from fyralis.providers.learning_material import LearningMaterialDelivery

    request = request_with_entries()
    delivery = LearningMaterialDelivery()
    rollback = delivery.checkpoint_delivery()
    first = delivery.context(request)
    rollback()
    assert delivery.context(request) == first
    assert delivery.context(request).index == ()


async def collect_material(sdk, response):
    if response.structured_content.get("status") != "material_page":
        return response.structured_content
    result, seen = {}, set()
    while True:
        page = response.structured_content
        assert page["page"] not in seen
        seen.add(page["page"])
        merge_page(result, page["fields"])
        if page["continuation"] is None:
            return result
        response = await sdk.call_tool(
            "prepare_learning_question",
            {
                "seed_id": page["seed_id"],
                "continuation": page["continuation"],
            },
        )
        assert not response.is_error, response


@pytest.mark.parametrize("item_count", [1, 48])
def test_inquiry_continuation_retains_its_native_delivery_owner(item_count):
    """A continuation-only lookup must page beside pending material without a model seed."""
    calls, authorized = [], []
    allowed = [True]
    items = [
        {
            "investigation_id": f"inquiry-{n}",
            "question": f"Question {n}: " + "reported scope " * 70,
            "resolution_need": "Applicable evidence " * 65,
            "focus_object_ids": ["O1"],
            "status": "open",
        }
        for n in range(item_count)
    ]
    if item_count > 1:
        assert len(json.dumps(items)) > 100_000  # Actual overflow without the pending tail.

    def lookup(query):
        calls.append(copy.deepcopy(query))
        assert query["seed_id"] == "seed" and query["question"] == "Existing investigation?"
        if not allowed[0]:
            raise ValueError("Inquiry inputs are no longer authorized")
        return {
            "items": items if query["offset"] else [],
            "next_offset": None if query["offset"] else 1,
        }

    def authorize(query):
        authorized.append(copy.deepcopy(query))
        assert query["seed_id"] == "seed"
        if not allowed[0]:
            raise ValueError("Inquiry inputs are no longer authorized")
        return {"binding": "exact-question-snapshot"}

    with CodexSearchMcpServer(
        None,
        lookup_investigations=lookup,
        learning_pass_tools={
            "prepare_learning_question": lambda _: _large_view(),
            "_material_authorize": authorize,
        },
    ) as server:

        async def actor(sdk):
            initial = await sdk.call_tool("prepare_learning_question", {"seed_id": "seed"})
            assert initial.structured_content["continuation"]  # Leave the tail pending.
            for unscoped in (
                {"question": "Existing investigation?"},
                {"select_investigation_id": "unissued"},
            ):
                missing = await sdk.call_tool("lookup_investigations", {"query": unscoped})
                assert missing.is_error and not calls and server._host_defect is None
            head = await sdk.call_tool(
                "lookup_investigations",
                {
                    "query": {"seed_id": "seed", "question": "Existing investigation?"},
                },
            )
            head = await collect_material(sdk, head)
            choice = head["continuation"]
            assert choice and not head["items"]
            before = len(calls)
            wrong = await sdk.call_tool(
                "lookup_investigations",
                {
                    "query": {"continuation": choice, "seed_id": "other"},
                },
            )
            assert wrong.is_error and len(calls) == before
            allowed[0] = False
            denied = await sdk.call_tool(
                "lookup_investigations",
                {
                    "query": {"continuation": choice},
                },
            )
            assert denied.structured_content["status"] == "rejected"
            assert "no longer authorized" in denied.structured_content["reason"]
            assert "items" not in denied.structured_content
            assert server._host_defect is None
            allowed[0] = True
            for _ in range(2):
                response = await sdk.call_tool(
                    "lookup_investigations",
                    {
                        "query": {"continuation": choice},
                    },
                )
                assert not response.is_error, response
                assert len(json.dumps(response.model_dump(mode="json"))) <= 100_000
                if item_count > 1:
                    assert response.structured_content["continuation"]
                packet = await collect_material(sdk, response)
                assert packet["items"] == items and packet["continuation"] is None
                assert packet["seed_id"] == "seed"
            assert all(q["seed_id"] == "seed" for q in calls)
            # Each lookup, including the denied attempt, rechecks native inputs.
            # Only actual oversized replies need separate material-page checks.
            assert len(calls) == 4
            assert len(authorized) >= (3 if item_count > 1 else 1)
            assert server._host_defect is None

        asyncio.run(_connect(server, actor))


@pytest.mark.parametrize("read_discovery_tail", [False, True])
def test_initial_discovery_reserves_prompt_schema_and_credits_only_delivered_records(
    read_discovery_tail,
):
    from dataclasses import replace
    from unittest.mock import Mock

    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop import learning_discovery_instructions
    from fyralis.semantic_loop.scientific_learning import (
        LearningDiscoveryRequest,
        LearningFrontierEntry,
    )
    from tests.providers.test_learning_selection_preparation import _question
    from tests.support.native_mcp import client

    first = _question()
    history = first.initial.trajectories[0]
    entries = tuple(
        history.entries[0].model_copy(
            update={
                "entry_version_id": f"initial-{n}",
                "statement": f"Exact frozen observation {n}. " * 300,
            }
        )
        for n in range(32)
    )
    context = first.initial.model_copy(
        update={
            "trajectories": (history.model_copy(update={"entries": entries}),),
            "target_entry_version_id": None,
        }
    )
    question = replace(
        first,
        initial=context,
        current=lambda: context,
        trigger_entry_version_ids=(entries[-1].entry_version_id,),
        authorize_context=Mock(),
    )
    frontier = tuple(
        LearningFrontierEntry(
            learning_sequence=n + 1,
            entry_id=f"e{n}",
            entry_version_id=e.entry_version_id,
            object_id="project",
            object_name="Project",
            dimension="Ownership",
            statement=e.statement,
        )
        for n, e in enumerate(entries)
    )
    discovery = LearningDiscoveryRequest(
        learning_run_id="initial-budget", frontier_entries=frontier
    )
    authorize = Mock()
    selected = Mock(return_value=("seed",))

    class ActorFinished(Exception):
        pass

    def transport(command, prompt, workspace, timeout, environment, abort):
        assert (
            len(prompt) + len((workspace / "learning-pass-response.schema.json").read_text())
            <= 100_000
        )
        initial = json.JSONDecoder().raw_decode(prompt[len(learning_discovery_instructions()) :])[0]
        assert initial["status"] == "material_page"
        assert initial["continuation"] and initial["seed_id"] == "discovery:initial-budget"
        caps = {
            arg.split("=", 1)[0].split(".tools.")[-1].split(".")[0]: int(arg.split("=", 1)[1])
            for arg in command
            if ".output_token_limit=" in arg
        }
        from fyralis.providers.learning_material import LEARNING_DELIVERY_TOOLS

        assert caps.keys() >= LEARNING_DELIVERY_TOOLS
        assert min(caps.values()) >= 400_000

        async def actor():
            async with client(command, environment) as sdk:
                if read_discovery_tail:
                    restored = await collect_material(
                        sdk, type("Reply", (), {"structured_content": initial})()
                    )
                    assert [row["statement"] for row in restored["frontier_entries"]] == [
                        e.statement for e in entries
                    ]
                    assert authorize.call_count > 0
                selected_reply = await sdk.call_tool(
                    "select_learning_questions", {"result": {"seeds": []}}
                )
                assert not selected_reply.is_error, selected_reply
                selected_view = (await collect_material(sdk, selected_reply))["prepared_question"]
                inline = selected_view.get("selected_entries", [])
                if read_discovery_tail:
                    assert not inline
                else:
                    assert len(inline) == 1 and inline[0]["statement"] == entries[-1].statement
                selected.assert_called_once()

        asyncio.run(actor())
        raise ActorFinished

    def forbidden(*a, **kw):
        pytest.fail("No real CLI/provider execution in the scripted delivery test")

    provider = CodexCliProvider(
        CodexCliConfig(timeout_seconds=240),
        runner=forbidden,
        tool_runner=transport,
        stage_preflight=lambda _: None,
    )
    with pytest.raises(ActorFinished):
        provider.run_learning_pass_with_tools(
            discovery, selected, lambda _: question, authorize_discovery=authorize
        )


def test_publication_receipt_pages_do_not_repeat_the_write():
    view = {
        "status": "published",
        "capabilities": [
            {
                "record": {
                    "capability_id": f"committed-{n}",
                    "version": 1,
                    "description": "exact result " * 500,
                }
            }
            for n in range(50)
        ],
    }
    calls = []

    def publish(args):
        calls.append(args)
        return copy.deepcopy(view)

    callbacks = {
        "publish_learning_capabilities": publish,
        "capability_publication_schema": lambda _: {
            "type": "object",
            "additionalProperties": False,
        },
        "_material_authorize": lambda _: {"binding": "committed-native-question"},
    }
    with CodexSearchMcpServer(None, learning_pass_tools=callbacks) as server:

        async def actor(sdk):
            response = await sdk.call_tool(
                "publish_learning_capabilities",
                {
                    "seed_id": "seed",
                    "publication": {},
                },
            )
            assert not response.is_error, response
            assert response.structured_content["status"] == "material_page"
            assert await collect_material(sdk, response) == {"seed_id": "seed", **view}
            assert len(calls) == 1

        asyncio.run(_connect(server, actor))


def test_native_delivery_rollback_restores_inline_credit_and_contracts():
    from dataclasses import replace
    from unittest.mock import Mock

    from tests.providers.test_learning_selection_preparation import _drive, _question

    question = _question()
    question = replace(question, trigger_entry_version_ids=("entry-1",))

    def actor(tools):
        tools["_delivery_boundary"]({"phase": "begin"})
        first = tools["select_learning_questions"]({"result": {"seeds": []}})["prepared_question"]
        assert first["selected_entries"]
        tools["_delivery_boundary"]({"phase": "rollback"})
        recovered = tools["prepare_learning_question"]({"seed_id": "seed", "view": "restore"})
        assert recovered["index"] == first["index"]
        assert recovered["submission_schema"] == first["submission_schema"]
        assert recovered["capability_publication_schema"] == first["capability_publication_schema"]
        assert recovered.get("selected_entries") == first.get("selected_entries")

    _drive(actor, Mock(return_value=("seed",)), Mock(return_value=question))


def test_started_history_pages_finish_before_complete_publication_then_succeed():
    view = _large_view()
    entries = [
        {
            **row,
            "statement": "Complete reported history; approval remained unknown. " * 80,
            "source_lineage_ids": [],
            "source_metadata": [],
        }
        for row in view["index"][:60]
    ]
    history = {
        "seed_id": "seed",
        "entries": entries,
        "remaining_entry_version_ids": [],
        "object_id": "owner",
        "after_sequence": 0,
        "next_after_sequence": None,
    }
    published = []
    callbacks = {
        "read_learning_history": lambda _: copy.deepcopy(history),
        "publish_learning_capabilities": lambda value: (
            published.append(value) or {"status": "published"}
        ),
        "capability_publication_schema": lambda _: {
            "type": "object",
            "additionalProperties": False,
        },
        "_material_authorize": lambda _: {"binding": "frozen-history"},
    }
    with CodexSearchMcpServer(None, learning_pass_tools=callbacks) as server:

        async def actor(sdk):
            read = await sdk.call_tool(
                "read_learning_history",
                {
                    "seed_id": "seed",
                    "entry_version_id": entries[0]["entry_version_id"],
                },
            )
            assert read.structured_content["status"] == "material_page"
            attempted = await sdk.call_tool(
                "publish_learning_capabilities",
                {
                    "seed_id": "seed",
                    "publication": {},
                },
            )
            rejected = await collect_material(sdk, attempted)
            assert attempted.structured_content["status"] == "rejected"
            assert rejected["code"] == "pending_material_read" and not published
            assert rejected["pending_material"][0]["continuation"]
            pending = rejected["pending_material"][0]
            tail = await sdk.call_tool(
                "prepare_learning_question",
                {
                    "seed_id": pending["seed_id"],
                    "continuation": pending["continuation"],
                },
            )
            assert not tail.is_error
            restored = {}
            merge_page(restored, read.structured_content["fields"])
            merge_page(restored, await collect_material(sdk, tail))
            assert restored["entries"] == history["entries"]
            assert restored["next_after_sequence"] is None
            accepted = await sdk.call_tool(
                "publish_learning_capabilities",
                {
                    "seed_id": "seed",
                    "publication": {},
                },
            )
            assert (await collect_material(sdk, accepted))["status"] == "published"
            assert len(published) == 1

        asyncio.run(_connect(server, actor))


def test_unstructured_learning_error_cannot_bypass_final_budget(monkeypatch):
    from mcp.types import CallToolResult, TextContent

    from fyralis.semantic_loop import SemanticHostDefect

    def stop(error):
        raise error

    with CodexSearchMcpServer(
        None, learning_pass_tools={"prepare_learning_question": lambda _: {}}
    ) as server:
        monkeypatch.setattr(server, "_abort_host_defect", stop)
        small = CallToolResult(
            content=[TextContent(type="text", text="Choose an issued seed")], is_error=True
        )
        assert server._finalize_learning_response(small, "prepare_learning_question") is small
        huge = CallToolResult(
            content=[TextContent(type="text", text="error " * 20_000)], is_error=True
        )
        with pytest.raises(SemanticHostDefect, match="Unstructured Learning response"):
            server._finalize_learning_response(huge, "prepare_learning_question")


def test_error_page_never_commits_delivery_credit(monkeypatch):
    from mcp.types import CallToolRequestParams, CallToolResult

    from fyralis.providers.codex_search_mcp import _StrictSearchArguments

    phases = []
    gate = _StrictSearchArguments(lambda _: None)
    gate.learning_response = lambda result, _tool: result
    gate.learning_delivery_boundary = lambda payload: phases.append(payload["phase"])

    async def error_page(*_):
        return CallToolResult(
            content=[],
            structured_content={
                "status": "material_page",
                "source_is_error": True,
                "fields": {},
            },
        )

    monkeypatch.setattr(gate, "_intercept_tool_call", error_page)
    result = asyncio.run(
        gate.intercept_tool_call(
            CallToolRequestParams(name="prepare_learning_question", arguments={}),
            None,
            None,
        )
    )
    assert result.structured_content["source_is_error"]
    assert phases == ["begin", "rollback"]
