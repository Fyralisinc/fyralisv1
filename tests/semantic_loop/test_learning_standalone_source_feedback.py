"""Expected source misses recover through the real standalone semantic read port and MCP."""

import asyncio
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import LearningHypothesisRequest, learning_compat
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import commit_evidence
from tests.semantic_loop.test_native_learning_runtime import NativeModel
from tests.support.semantic_loop_learning_reference_repair import restart
from tests.support.semantic_loop_scientific_learning import _runtime


def test_standalone_source_miss_then_available_original_acknowledges_and_cold_replays(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    locator = "jira://offline/AVAILABLE-1"
    body = "Complete available rollback record. Causation and broad reliability remain unknown."
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="standalone-source",
        item="available",
        locator=locator,
        content=body,
    )
    model = NativeModel()
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        model,
        fallback_owner=True,
    )
    seed = seed.model_copy(
        update={"seed_id": learning_compat.run_frontier_once(loop, frontier).seed_ids[0]}
    )
    calls, diagnostics = [], []

    def transport(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(c[len(prefix) :] for c in command if c.startswith(prefix)))

        async def invoke():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + next(iter(environment.values()))}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                missing = await sdk.call_tool(
                    "search_state_history",
                    {
                        "questions": ["Inspect the unavailable exact record"],
                        "source_reads": ["jira://offline/HIDDEN-2"],
                        "rationale": "Find the original before deciding what is supported.",
                    },
                )
                assert missing.is_error, missing
                feedback = " ".join(item.text for item in missing.content)
                assert "source_unavailable_in_snapshot" in feedback
                assert "authorized snapshot" in feedback and "exact locator" in feedback
                assert "evidence gap" in feedback and "HIDDEN-2" not in feedback
                found = await sdk.call_tool(
                    "search_state_history",
                    {
                        "questions": ["Inspect the delivered available record"],
                        "source_reads": [locator],
                        "rationale": "Use an available source while retaining the unresolved gap.",
                    },
                )
                assert not found.is_error, found
                context = LearningHypothesisRequest.model_validate_json(
                    json.dumps(found.structured_content)
                )
                assert context.source_search_enabled and len(context.search_rounds) == 1
                original = context.search_rounds[0].source_search
                assert original is not None and original.cutoff == seed.snapshot
                assert [e.content for e in original.results.visible_evidence] == [body]
                assert context == loop._load_learning_conversation(seed, seed.seed_id)[1]
                wire = {
                    "decision": "no_candidate",
                    "search_questions": [],
                    "assessment": None,
                    "proposal": None,
                    "reason": (
                        "The available original retains uncertainty; no reusable claim follows."
                    ),
                }
                result = await sdk.call_tool("submit_learning_result", {"result": wire})
                assert not result.is_error and result.structured_content["status"] == "accepted"
                assert result.structured_content["outcome"]["disposition"] == "no_candidate"
                duplicate = await sdk.call_tool("submit_learning_result", {"result": wire})
                assert duplicate.structured_content == result.structured_content

        asyncio.run(invoke())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(), tool_runner=transport, mcp_tool_result_sink=diagnostics.append
    )
    with patch.object(
        model, "test_learning_hypothesis_with_tools", provider.test_learning_hypothesis_with_tools
    ):
        outcome = learning_compat.run_next_seed_with_tools(loop, seed)
    assert outcome.disposition == "no_candidate" and outcome.search_count == 1
    assert len(calls) == 1
    results = [d["result"] for d in diagnostics if d.get("event") == "learning_tool_result"]
    assert any(r.get("code") == "source_unavailable_in_snapshot" for r in results)
    assert sum(r.get("status") == "accepted" for r in results) == 2

    def forbidden(*args, **kwargs):
        raise AssertionError("No model/company calls during cold replay")

    blocked = CodexCliProvider(
        CodexCliConfig(), runner=forbidden, tool_runner=forbidden, stage_preflight=forbidden
    )
    with patch.object(loop, "_model", blocked):
        fresh = restart(loop)
    replay = learning_compat.run_next_seed_with_tools(fresh, seed)
    assert replay.replayed and replay.seed_id == outcome.seed_id
    assert replay.disposition == "no_candidate" and replay.search_count == 1
    assert {locator} == {
        e.source_locator
        for round_ in loop._load_learning_conversation(seed, seed.seed_id)[1].search_rounds
        for e in round_.source_search.results.visible_evidence
    }
    assert evidence_ledger.get(tenant, source.evidence_id, seed.principal).candidate.content == body
