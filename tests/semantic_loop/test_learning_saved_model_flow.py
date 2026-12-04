"""Actual saved model requests through current native boundaries, never fresh inference."""

import asyncio
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers import CodexCliConfig
from tests.support.learning_authored_replay import (
    SavedMcpLearningProvider,
    current_authored_arguments,
    expected_created_capabilities,
)
from tests.support.native_mcp import client
from tests.support.semantic_loop_scientific_learning import _runtime


@pytest.mark.parametrize("case", ["normal", "nested"])
def test_saved_model_requests_publish_through_native_boundaries(
    connection_factory, instant, evidence_ledger, object_registry, tenant, case
):
    trace = json.loads(
        (Path(__file__).parents[1] / "fixtures/learning_contract" / (case + ".json")).read_text()
    )
    seen = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        async def invoke():
            async with client(command, environment) as sdk:
                for row in trace["steps"]:
                    payload = current_authored_arguments(row["tool"], row["arguments"])
                    if row["inject_nested_fault"]:
                        payload["publication"]["changes"][0]["definition"]["steps"][0] = (
                            "CONTROLLED NESTED FIELD FAULT"
                        )
                    result = await sdk.call_tool(row["tool"], payload)
                    seen.append((row["tool"], result.structured_content))
                    assert not result.is_error, result
                    assert result.structured_content.get("status") == row["original_status"], result

        asyncio.run(invoke())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = SavedMcpLearningProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), tool_runner=runner
    )
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        provider,
        fallback_owner=True,
    )
    outcome = loop.run_pass_with_tools(frontier, seed)
    assert len(seen) == len(trace["steps"])
    assert outcome.status == "completed" and len(outcome.outcomes) == 1
    assert outcome.outcomes[0].disposition == trace["scientific_disposition"]
    with connection_factory() as c:
        records = [
            r[0]
            for r in c.execute(
                "SELECT record FROM semantic_runs.capability_versions "
                "ORDER BY capability_id,version"
            ).fetchall()
        ]
        (publication_id,) = c.execute(
            "SELECT publication_id FROM semantic_runs.capability_publications"
        ).fetchone()
    assert records == expected_created_capabilities(trace, publication_id)
    assert tuple(r.capability_id for r in outcome.outcomes[0].capability_writes) == tuple(
        r["capability_id"] for r in records
    )
