"""Standalone coverage feedback names readers the native client can actually use."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import LearningHypothesisRequest, learning_compat
from tests.providers.test_learning_native_host_fault_contract import _assert_abort_before_feedback
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_native_learning_runtime import NativeModel
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import _runtime


@pytest.mark.parametrize("kind", ["history", "source"])
@pytest.mark.parametrize("invalid", ["schema", "serialization"])
def test_standalone_reader_host_fault_aborts_before_feedback(tmp_path, kind, invalid):
    arguments = (
        {"entry_version_id": "issued-entry"}
        if kind == "history"
        else {"source_locator": "jira://one/SCOPE-1"}
    )
    value = {"invalid": object() if invalid == "serialization" else "trusted view"}
    _assert_abort_before_feedback(
        tmp_path,
        f"read_learning_{kind}",
        arguments,
        learning_search=lambda *args, **kwargs: {},
        submit_learning=lambda _: {},
        **{f"learning_read_{kind}": lambda *args, **kwargs: value},
    )


def test_standalone_native_source_and_history_continuation_complete_and_cold_replay(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
):
    root = "jira://offline/CONTINUE-17"
    expected = set()
    for index in range(25):
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source="standalone-contract",
            item=str(index),
            locator=root if index == 0 else f"{root}/comment/{index:03}",
            content=f"Rollback qualification record {index}; readiness is not established.",
        )
        expected.add(str(evidence.evidence_id))
    model = NativeModel()
    model.supports_learning_read_tools = True
    loop, frontier, request = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    seed = request.model_copy(
        update={
            "seed_id": learning_compat.run_frontier_once(loop, frontier).seed_ids[0],
        }
    )
    calls = []

    def transport(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        enabled = next(
            c for c in command if c.startswith("mcp_servers.fyralis_search.enabled_tools=")
        )
        assert "read_learning_source" in enabled and "read_learning_history" in enabled
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def drive():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                names = {tool.name for tool in (await sdk.list_tools()).tools}
                assert {"read_learning_source", "read_learning_history"} <= names
                search = await sdk.call_tool(
                    "search_state_history",
                    {
                        "questions": ["Inspect rollback qualification"],
                        "source_reads": ["CONTINUE-17"],
                    },
                )
                assert not search.is_error, search
                context = LearningHypothesisRequest.model_validate_json(
                    json.dumps(search.structured_content)
                )
                entry = context.trajectories[0].entries[0]
                after = 0
                continuation = None
                while after is not None:
                    history = await sdk.call_tool(
                        "read_learning_history",
                        {
                            "entry_version_id": entry.entry_version_id,
                            "continuation": continuation,
                        },
                    )
                    assert not history.is_error, history
                    assert history.structured_content["after_sequence"] == after
                    assert history.structured_content["entries"]
                    assert all(item["statement"] for item in history.structured_content["entries"])
                    after = history.structured_content["next_after_sequence"]
                    continuation = history.structured_content["continuation"]
                page = await sdk.call_tool(
                    "read_learning_source",
                    {
                        "source_locator": root,
                    },
                )
                assert not page.is_error, page
                acquired = set(page.structured_content["evidence_ids"])
                effect = {
                    "decision": "no_candidate",
                    "search_questions": [],
                    "assessment": None,
                    "proposal": None,
                    "reason": "These records leave readiness unestablished.",
                }
                feedback = await sdk.call_tool("submit_learning_result", {"result": effect})
                assert not feedback.is_error, feedback
                assert feedback.structured_content["code"] == "context_reads_incomplete"
                pending = feedback.structured_content["pending_reads"]
                assert len(pending) == 1 and pending[0]["kind"] == "source"
                offset = pending[0]["offset"]
                continuation = pending[0]["continuation"]
                while offset is not None:
                    page = await sdk.call_tool(
                        "read_learning_source",
                        {
                            "source_locator": pending[0]["source_locator"],
                            "continuation": continuation,
                        },
                    )
                    assert not page.is_error, page
                    assert page.structured_content["offset"] == offset
                    acquired.update(page.structured_content["evidence_ids"])
                    offset = page.structured_content["next_offset"]
                    continuation = page.structured_content["continuation"]
                assert acquired == expected
                accepted = await sdk.call_tool("submit_learning_result", {"result": effect})
                assert not accepted.is_error, accepted
                assert accepted.structured_content["status"] == "accepted"

        asyncio.run(drive())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=transport)
    with patch.object(
        model, "test_learning_hypothesis_with_tools", provider.test_learning_hypothesis_with_tools
    ):
        outcome = learning_compat.run_next_seed_with_tools(loop, seed)
    assert outcome.disposition == "no_candidate" and len(calls) == 1
    with patch.object(model, "test_learning_hypothesis_with_tools", side_effect=AssertionError):
        replay = learning_compat.run_next_seed_with_tools(restart(loop), seed)
    assert replay.replayed and replay.seed_id == outcome.seed_id
