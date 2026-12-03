import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexCliProvider
from fyralis.providers.codex_transport import _safe_progress_event
from fyralis.providers.learning_wire import learning_hypothesis_schema
from tests.providers.unified_learning_fixture import LearningFixture

TRACE = Path(__file__).parent / "fixtures/learning_submission_repair/captured-submissions.json"


def captured():
    return json.loads(TRACE.read_text())


@pytest.mark.parametrize("scenario", ["envelope", "placeholder", "root", "scalar", "exhaustion"])
def test_real_failed_inputs_get_bounded_format_correction(connection_factory, instant, scenario):
    f = LearningFixture(connection_factory, instant)
    f.search(("rollback release readiness",))
    calls = captured()
    final = calls[-1]["arguments"]
    # Keep failed historical calls untouched; the corrected submission uses today's
    # advertised wire, which makes these nullable/default fields explicit.
    final["result"].setdefault("search_questions", [])
    for field in (
        "capability",
        "novelty_reason",
        "reuse_investigation_id",
        "target_entry_version_id",
    ):
        final["result"]["proposal"].setdefault(field, None)
    final["result"]["proposal"].setdefault("retire", False)
    malformed = calls[0]["arguments"]
    if scenario == "placeholder":
        malformed = next(
            c["arguments"]
            for c in calls
            if c["arguments"]["result"].get("proposal", {}).get("text") == "test"
            and c["arguments"]["result"].get("proposal", {}).get("dimension")
        )
    elif scenario == "root":
        malformed = {"decision": "learned_belief"}
    elif scenario == "scalar":
        malformed = {"result": "not an object"}
    inputs = [malformed] * (3 if scenario == "exhaustion" else 1) + [final]
    responses = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "SUBMISSION WIRE CONTRACT" in prompt
        assert "placeholder" in prompt
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                tools = await session.list_tools()
                tool = next(t for t in tools.tools if t.name == "submit_learning_result")
                assert tool.input_schema["properties"]["result"] == learning_hypothesis_schema()
                assert "$defs" not in tool.input_schema
                for value in inputs:
                    response = await session.call_tool("submit_learning_result", value)
                    assert not response.is_error, response
                    responses.append(response.structured_content)

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    if scenario == "exhaustion":
        with pytest.raises(CodexCliProtocolError, match="without accepted submission"):
            provider.test_learning_hypothesis_with_tools(
                f.context, f.search, f.submit, lambda: f.context
            )
        assert not f.submissions
        assert [r.get("remaining_corrections") for r in responses] == [2, 1, 0, 0]
    else:
        output = provider.test_learning_hypothesis_with_tools(
            f.context, f.search, f.submit, lambda: f.context
        )
        assert output.decision == "learned_belief"
        assert len(f.submissions) == 1
        assert responses[0]["code"] == "submission_format_invalid"
        assert responses[0]["remaining_corrections"] == 2
        assert responses[0]["issues"]
        assert responses[-1]["status"] == "accepted"


def test_captured_sdk_error_survives_progress_projection():
    event = {"type": "item.completed", "item": captured()[0]}
    result = _safe_progress_event(json.dumps(event).encode())
    assert "validation errors" in result["error_message"]
    assert "result.claim_change" in result["error_message"]
    assert len(result["error_message"]) <= 2000


def test_progress_does_not_collect_successful_tool_content():
    item = captured()[0]
    item["status"] = "completed"
    item["result"] = {"content": [{"type": "text", "text": "private successful result"}]}
    result = _safe_progress_event(json.dumps({"type": "item.completed", "item": item}).encode())
    assert "error_message" not in result
