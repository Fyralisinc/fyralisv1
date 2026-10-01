"""Real native MCP and database publication/restart with short model references."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import RunCapability
from tests.app.test_atomic_joint_validator import SOURCE, AtomicProposalModel
from tests.support.app_shared_identity_batch import CONFIG, counts, staged


@pytest.mark.parametrize("restart", [False, True])
def test_short_references_resolve_read_lookup_publish_and_recover(
    connection_factory, tenant, restart
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )
    proposal = {}
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(True)
        packet = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
            )[0]
        )
        evidence = packet["evidence"][0]["handle"]
        assert evidence.startswith("R")
        assert packet["evidence"][0]["content"] == SOURCE
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def exercise():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "resolve_and_read", {"batch": proposal["identity_batch"]}
                )
                assert not result.is_error
                assert counts(connection_factory)[0] == 0
                catalog = result.structured_content["context_delta"]["object_catalog"]["upsert"]
                owner = next(
                    row["handle"] for row in catalog if row["canonical_name"] == "Project Lantern"
                )
                assert owner.startswith("R")
                for index in range(5):
                    page = await session.call_tool(
                        "lookup_goals",
                        {"query": {"queries": [{"owner": owner}, {"objects": [owner]}]}},
                    )
                    assert not page.is_error
                    assert page.structured_content["tool_budget"]["remaining_calls"] == 30 - index
                proposal["identity_batch"] = None
                row = proposal["response"]["objects"][0]
                row["object"] = owner
                row["beliefs"][0]["basis_evidence_handles"] = [evidence]
                goal = proposal["response"]["goal_updates"][0]
                goal.update(owner=owner, grounded_objects=[owner], basis_evidence=[evidence])

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": proposal})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    class Provider(CodexCliProvider):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal.update(AtomicProposalModel().propose_atomic_joint_batch(*args, **kwargs))
            result = super().propose_atomic_joint_batch(*args, **kwargs)
            assert result["response"]["objects"][0]["object"].startswith("h_")
            assert result["response"]["goal_updates"][0]["basis_evidence"][0].startswith("h_")
            return result

    provider = Provider(CodexCliConfig(), tool_runner=runner)

    def fault(stage):
        if stage == "after_state_commit":
            raise RuntimeError("injected publication failure")

    if restart:
        with pytest.raises(RuntimeError, match="injected publication failure"):
            SharedIdentityBatchRunner(app, provider, CONFIG, fault=fault).run(viewer, ids)
        assert counts(connection_factory)[0] == 0
    result = SharedIdentityBatchRunner(app, provider, CONFIG).run(viewer, ids)
    assert result.batch.status.value == "complete"
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert result.batch.terminal_outcome.goal_receipt is not None
    assert len(calls) == 1
