"""Demand lookup delivers State before a direct native reconciliation decision."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import jsonschema
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.evidence.conftest import candidate
from tests.support.app_joint_identity_state import setup
from tests.support.app_shared_identity_batch import CONFIG
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client as native_client
from tests.support.providers_shared_identity_core import final


@pytest.mark.parametrize("changed", [False, True])
def test_existing_state_precedes_even_no_change_judgment(connection_factory, tenant, changed):
    app, ids, viewer, _, seed = setup(connection_factory, tenant)
    assert seed.run(viewer, ids).acknowledged
    text = "Our delivery milestone " + ("moved to August 9." if changed else "remains August 7.")
    source = candidate(tenant, "decisions", "later-milestone", "1", order=2, content=text)
    source = source.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later = app.evidence.append_for_identity(source, "held:later").evidence.evidence_id
    calls = []

    def scripted(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        initial = json.JSONDecoder().raw_decode(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1]
        )[0]
        assert initial["objects"] == []  # Pronoun-only source requires demand lookup.
        trigger = initial["trigger_evidence_handles"][0]
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def lookup():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                result = await session.call_tool(
                    "lookup_objects",
                    {"lookup": {"sources": [{"source": "S1", "names": ["Project Lantern"]}]}},
                )
                assert not result.is_error
                return result.structured_content

        found = asyncio.run(lookup())
        catalog = [
            *initial["object_catalog"],
            *found["context_delta"].get("object_catalog", {}).get("upsert", []),
        ]
        owner_handle = next(
            o["handle"] for o in catalog if o["canonical_name"] == "Project Lantern"
        )
        owner = next(
            o for o in found["context_delta"]["objects"]["upsert"] if o["object"] == owner_handle
        )
        old = owner["current_beliefs"][0]
        assert "August 7" in old["current_answer"]
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM objects.evidence_binding_decisions "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (str(tenant), str(later)),
                ).fetchone()[0]
                == 0
            )  # State issued before identity commitment.
        response = final(owner["object"])
        response["response"].pop("investigation_assessment", None)
        response["response"].pop("no_change_evidence_handles", None)
        if changed:
            response["response"]["objects"][0]["beliefs"][0].update(
                belief=old["belief"],
                stable_question=None,
                current_answer=text,
                admission_path="existing_consequence",
                basis_evidence_handles=[trigger],
            )
            belief = response["response"]["objects"][0]["beliefs"][0]
            belief.pop("stable_question")
            belief["contextual_objects"] = []
        else:
            response["response"]["objects"] = []
        response["identity_batch"] = {
            "sources": [
                {
                    "source": "S1",
                    "withdrawal_reason": None,
                    "decisions": {
                        "proposals": [
                            {
                                "action": "match",
                                "mention": {
                                    "text": "Our",
                                    "passage": "S1/P1",
                                    "occurrence": 1,
                                },
                                "targets": [found["sources"][0]["candidates"][0]["selector"]],
                                "support": [],
                                "author_fallback": False,
                                "reason": "The source concerns the existing project.",
                            }
                        ]
                    },
                }
            ],
            "finish": True,
        }
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())

        async def stage():
            async with native_client(command, environment) as session:
                result = await assess_fixture_support(
                    session,
                    await session.call_tool("stage_state_changes", {"submission": response}),
                )
                assert not result.is_error, result.structured_content
                assert result.structured_content["settled"]
                return {"reviewed_draft": result.structured_content["draft_digest"]}

        terminal = asyncio.run(stage())
        jsonschema.validate({"result": terminal}, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": terminal})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    model = CodexCliProvider(CodexCliConfig(), tool_runner=scripted)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    assert runner.run(viewer, (later,)).acknowledged
    assert len(calls) == 1
    with connection_factory() as connection:
        rows = connection.execute(
            "SELECT entry_id, entry_version, statement "
            "FROM semantic_runs.object_local_state_entry_versions ORDER BY entry_version"
        ).fetchall()
    assert len(rows) == (2 if changed else 1)
    assert len({row[0] for row in rows}) == 1
    assert ("August 9" if changed else "August 7") in rows[-1][2]
    assert runner.run(viewer, (later,)).replayed
    assert len(calls) == 1
