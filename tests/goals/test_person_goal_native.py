"""Real MCP correction and a separate source-review stage, without model transport."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.goals.test_person_goal_core import session, submission


@pytest.mark.parametrize("exhaust_sources", [False, True])
def test_native_person_link_omission_corrects_and_independent_review_releases(exhaust_sources):
    core = session()
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        calls.append(prompt)
        config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
        prefix = "mcp_servers.fyralis_search"
        token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]
        enabled = json.loads(config[prefix + ".enabled_tools"])
        reviewing = "review_person_goal_coverage" in enabled

        async def exercise():
            async with (
                httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}) as client,
                streamable_http_client(
                    json.loads(config[prefix + ".url"]), http_client=client
                ) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                assert {tool.name for tool in (await sdk.list_tools()).tools} == set(enabled)
                if reviewing:
                    # The generator cannot approve its own result through its tool surface.
                    assert "submit_person_goals" not in enabled
                    review = await sdk.call_tool(
                        "review_person_goal_coverage",
                        {"result": {"complete": True, "missing_or_incorrect": []}},
                    )
                    assert review.structured_content["released"]
                else:
                    assert "review_person_goal_coverage" not in enabled
                    if exhaust_sources:
                        for i in range(100):
                            read = await sdk.call_tool("read_person_goal", {"goal": "G1"})
                            assert read.is_error == (i >= 60)
                    wrong = submission()
                    wrong["dispositions"] = []
                    failed = await sdk.call_tool("submit_person_goals", {"result": wrong})
                    assert "G2" in failed.structured_content["error"]
                    passed = await sdk.call_tool("submit_person_goals", {"result": submission()})
                    assert passed.structured_content["review_required"]
                    assert not passed.structured_content["released"]

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), tool_runner=runner).prepare_person_goals(core)
    assert len(calls) == 2
    assert result["cards"][0]["relationship"] == "You requested the plan."
    assert result["cards"][0]["goal"] == "G1"


def test_source_reviewer_catches_material_goal_excluded_then_native_correction_completes():
    core = session()
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        calls.append(prompt)
        config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
        prefix = "mcp_servers.fyralis_search"
        token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]
        phase = len(calls)

        async def exercise():
            async with (
                httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}) as client,
                streamable_http_client(
                    json.loads(config[prefix + ".url"]), http_client=client
                ) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                if phase == 1:
                    omitted = submission()
                    omitted["cards"] = []
                    omitted["dispositions"].append(
                        {"goals": ["G1"], "disposition": "not_relevant", "reason": "No link."}
                    )
                    result = await sdk.call_tool("submit_person_goals", {"result": omitted})
                    assert result.structured_content["acknowledged"]
                elif phase == 2:
                    result = await sdk.call_tool(
                        "review_person_goal_coverage",
                        {
                            "result": {
                                "complete": False,
                                "missing_or_incorrect": [
                                    "G1 is material: E1 says Founder requested the launch plan. "
                                    "Restore the Person relationship and its "
                                    "priority/status/next card."
                                ],
                            }
                        },
                    )
                    assert not result.structured_content["released"]
                elif phase == 3:
                    assert "G1 is material" in prompt
                    result = await sdk.call_tool("submit_person_goals", {"result": submission()})
                    assert result.structured_content["acknowledged"]
                else:
                    result = await sdk.call_tool(
                        "review_person_goal_coverage",
                        {"result": {"complete": True, "missing_or_incorrect": []}},
                    )
                    assert result.structured_content["released"]

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    result = CodexCliProvider(CodexCliConfig(), tool_runner=runner).prepare_person_goals(core)
    assert len(calls) == 4
    assert result["cards"][0]["goal"] == "G1"
    assert result["cards"][0]["relationship_support"]
