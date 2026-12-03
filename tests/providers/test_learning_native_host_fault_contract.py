"""Native actors must not ask a model to repair trusted host failures.

These tests use the actual MCP registration, SDK and transport abort polling.
The client is a bounded Python subprocess; no model or database is involved.
"""

import json
import os
import sys
import time

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import _run_process
from fyralis.semantic_loop.errors import SemanticHostDefect

GOAL_ARGUMENTS = {
    "read_goal_reasoning": {},
    "read_goal_source": {"source": "h_original"},
    "search_goal_reasoning": {"questions": ["What remains unknown?"]},
    "submit_goal_reasoning": {
        "result": {"calls": [{"tool": "abstain", "reason": "The supplied evidence is incomplete."}]}
    },
}
MATERIAL_ARGUMENTS = {
    "read_learning_material": {"seed_id": "selected-question", "entry_version_ids": ["S1"]},
    "read_learning_history": {
        "seed_id": "selected-question",
        "entry_version_id": "S1",
    },
    "read_learning_source": {
        "seed_id": "selected-question",
        "source_locator": "jira://offline/STR-1",
    },
}
CURRENT_ABORT_ARGUMENTS = {
    "prepare_learning_question": {"seed_id": "selected-question"},
    "search_state_history": {"seed_id": "selected-question", "questions": ["What changed?"]},
}
OTHER_PASS_ARGUMENTS = {
    "select_learning_questions": {"result": {}},
    "finish_learning_explanation": {
        "seed_id": "selected-question",
        "explanation": "The available record leaves a concrete capacity gap.",
    },
    "submit_learning_result": {
        "seed_id": "selected-question",
        "result": {"decision": "no_candidate", "reason": "The record is insufficient."},
    },
    "read_learning_capabilities": {"seed_id": "selected-question", "query": {"limit": 1}},
    "publish_learning_capabilities": {
        "seed_id": "selected-question",
        "publication": {
            "changes": [
                {
                    "key": "retire-unsupported-capacity",
                    "operation": "retire",
                    "target": "C1",
                }
            ],
        },
    },
}


def _client_command(marker, tool, arguments, *, corrected_arguments=None):
    requests = [arguments] if corrected_arguments is None else [arguments, corrected_arguments]
    script = """
import asyncio, json, os
from pathlib import Path
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def run():
    async with (
        httpx2.AsyncClient(headers={"Authorization": "Bearer " + os.environ["TEST_TOKEN"]}) as http,
        streamable_http_client(os.environ["TEST_URL"], http_client=http) as streams,
        ClientSession(*streams, read_timeout_seconds=3) as sdk,
    ):
        await sdk.initialize()
        replies = []
        for arguments in REQUESTS:
            result = await sdk.call_tool(TOOL, arguments)
            replies.append({"is_error": result.is_error, "structured": result.structured_content})
        Path(MARKER).write_text(json.dumps(replies))

asyncio.run(run())
"""
    script = script.replace("REQUESTS", repr(requests)).replace("TOOL", repr(tool))
    script = script.replace("MARKER", repr(str(marker)))
    return sys.executable, "-c", script


def _assert_abort_before_feedback(tmp_path, tool, arguments, **server_options):
    marker = tmp_path / "received-model-feedback.json"
    events = []
    with CodexSearchMcpServer(None, **server_options) as server:
        started = time.monotonic()
        with pytest.raises(SemanticHostDefect):
            _run_process(
                _client_command(marker, tool, arguments),
                "",
                tmp_path,
                5,
                child_environment={"TEST_TOKEN": server.token, "TEST_URL": server.url},
                diagnostic_sink=events.append,
                abort=server.raise_if_host_defect,
            )
        assert time.monotonic() - started < 5
        assert not marker.exists(), "Trusted failure was returned as model repair feedback"
        with pytest.raises(SemanticHostDefect):
            server.raise_if_host_defect()
        pid = next(event["pid"] for event in events if event["event"] == "process_started")
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    assert not marker.exists()
    return {"feedback_returned": marker.exists()}


@pytest.mark.parametrize("tool", tuple(GOAL_ARGUMENTS))
def test_goal_host_fault_aborts_before_model_feedback(tmp_path, tool):
    def broken(_):
        raise SemanticHostDefect("Trusted Goal context or publication acknowledgement failed")

    receipt = _assert_abort_before_feedback(
        tmp_path, tool, GOAL_ARGUMENTS[tool], goal_reasoning_tools={tool: broken}
    )
    assert receipt == {"feedback_returned": False}


@pytest.mark.parametrize("tool", tuple(MATERIAL_ARGUMENTS))
def test_invalid_trusted_material_view_aborts_before_model_feedback(tmp_path, tool):
    _assert_abort_before_feedback(
        tmp_path,
        tool,
        MATERIAL_ARGUMENTS[tool],
        learning_pass_tools={tool: lambda _: {"invalid": "trusted host output"}},
    )


@pytest.mark.parametrize("tool", tuple(CURRENT_ABORT_ARGUMENTS))
def test_existing_prepare_and_search_host_fault_controls(tmp_path, tool):
    _assert_abort_before_feedback(
        tmp_path,
        tool,
        CURRENT_ABORT_ARGUMENTS[tool],
        learning_pass_tools={tool: lambda _: {"invalid": "trusted host output"}},
    )


@pytest.mark.parametrize("tool", (*CURRENT_ABORT_ARGUMENTS, *MATERIAL_ARGUMENTS))
def test_non_json_trusted_learning_view_aborts_before_model_feedback(tmp_path, tool):
    arguments = {**CURRENT_ABORT_ARGUMENTS, **MATERIAL_ARGUMENTS}[tool]
    _assert_abort_before_feedback(
        tmp_path,
        tool,
        arguments,
        learning_pass_tools={tool: lambda _: {"invalid_host_payload": object()}},
    )


def test_circular_trusted_learning_view_aborts_before_model_feedback(tmp_path):
    view = {}
    view["circular_host_payload"] = view
    _assert_abort_before_feedback(
        tmp_path,
        "read_learning_source",
        MATERIAL_ARGUMENTS["read_learning_source"],
        learning_pass_tools={"read_learning_source": lambda _: view},
    )


@pytest.mark.parametrize("tool", tuple(OTHER_PASS_ARGUMENTS))
def test_other_learning_actor_callback_fault_aborts_before_model_feedback(tmp_path, tool):
    def broken(_):
        raise SemanticHostDefect("Trusted Learning callback or publication acknowledgement failed")

    _assert_abort_before_feedback(
        tmp_path, tool, OTHER_PASS_ARGUMENTS[tool], learning_pass_tools={tool: broken}
    )


def test_bad_model_arguments_can_correct_without_host_abort(tmp_path):
    marker = tmp_path / "corrected-client-result.json"
    calls = []

    def material(payload):
        calls.append(payload)
        return {"seed_id": payload["seed_id"], "entries": []}

    bad = {"seed_id": "selected-question", "entry_version_ids": []}
    good = MATERIAL_ARGUMENTS["read_learning_material"]
    with CodexSearchMcpServer(
        None, learning_pass_tools={"read_learning_material": material}
    ) as server:
        _run_process(
            _client_command(marker, "read_learning_material", bad, corrected_arguments=good),
            "",
            tmp_path,
            5,
            child_environment={"TEST_TOKEN": server.token, "TEST_URL": server.url},
            abort=server.raise_if_host_defect,
        )
        server.raise_if_host_defect()
        replies = json.loads(marker.read_text())
        assert replies[0]["is_error"] is True
        assert replies[1]["is_error"] is False
        assert replies[1]["structured"] == {
            "seed_id": "selected-question",
            "entries": [],
            "remaining_entry_version_ids": [],
        }
        assert calls == [good], "Malformed client arguments reached a trusted callback"


@pytest.mark.parametrize("error", [TypeError, ValueError])
def test_model_callback_mistake_can_correct_without_host_abort(tmp_path, error):
    marker = tmp_path / "corrected-callback-result.json"
    calls = []
    bad = {"seed_id": "selected-question", "entry_version_ids": ["unissued-entry"]}
    good = MATERIAL_ARGUMENTS["read_learning_material"]

    def material(payload):
        calls.append(payload)
        if payload == bad:
            raise error("Select an issued entry instead")
        return {"seed_id": payload["seed_id"], "entries": []}

    with CodexSearchMcpServer(
        None, learning_pass_tools={"read_learning_material": material}
    ) as server:
        _run_process(
            _client_command(marker, "read_learning_material", bad, corrected_arguments=good),
            "",
            tmp_path,
            5,
            child_environment={"TEST_TOKEN": server.token, "TEST_URL": server.url},
            abort=server.raise_if_host_defect,
        )
        server.raise_if_host_defect()
        replies = json.loads(marker.read_text())
        assert replies[0]["is_error"] is True
        assert replies[1]["is_error"] is False
        assert calls == [bad, good]


@pytest.mark.parametrize("tool", ("prepare_learning_question", "search_state_history"))
@pytest.mark.parametrize("field", ("index", "source_read_progress"))
def test_invalid_context_shape_aborts_before_native_choice_projection(tmp_path, tool, field):
    from fyralis.providers.learning_material import material_context
    from tests.support.semantic_loop_learning_maintenance_review import fixture

    request, _ = fixture()
    view = material_context(request).model_dump(mode="json")
    view[field] = None
    _assert_abort_before_feedback(
        tmp_path, tool, CURRENT_ABORT_ARGUMENTS[tool], learning_pass_tools={tool: lambda _: view}
    )
