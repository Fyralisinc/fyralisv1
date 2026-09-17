"""A no-change terminal response must not bypass newly exposed existing State.

Scripted semantic choices prove sequencing and persistence, not live model recall.
"""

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
from fyralis.workflows import SharedIdentitySessions
from tests.evidence.conftest import candidate
from tests.support.app_joint_identity_state import setup
from tests.support.app_shared_identity_batch import CONFIG, decision
from tests.support.providers_question_review import reviewed_fixture
from tests.support.providers_shared_identity_core import final


@pytest.mark.parametrize("premature", [False, True])
@pytest.mark.parametrize("changed", [False, True])
def test_existing_state_precedes_even_no_change_judgment(
    connection_factory, tenant, premature, changed
):
    app, ids, viewer, _, seed = setup(connection_factory, tenant)
    assert seed.run(viewer, ids).acknowledged
    text = (
        "Project Lantern's delivery milestone moved to August 9."
        if changed
        else "Project Lantern's delivery milestone remains August 7."
    )
    source = candidate(tenant, "decisions", "later-milestone", "1", order=2, content=text)
    source = source.model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later = app.evidence.append_for_identity(source, "held:later").evidence.evidence_id
    calls = []

    def scripted(command, prompt, workspace, timeout, environment, abort=None):
        calls.append(prompt)
        # Do not pre-apply identity or obtain State from a privileged current_turn callback.
        initial = json.JSONDecoder().raw_decode(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1]
        )[0]
        assert initial["objects"] == []
        assert initial["required_state_review_entry_handles"] == []
        trigger = initial["trigger_evidence_handles"][0]
        sources = json.JSONDecoder().raw_decode(prompt.split("\nidentity_sources=", 1)[1])[0]
        identifier = next(
            c["object_id"] for c in sources[0]["candidates"] if c["name"] == "Project Lantern"
        )
        match = decision("match", "Project Lantern", text, (identifier,))
        match.update(
            targets=[identifier], local_id=None, name=None, kind=None, author_fallback=False
        )
        batch = {
            "sources": [
                {"source": "S1", "decisions": {"proposals": [match]}, "withdrawal_reason": None}
            ],
            "finish": True,
        }
        response = final()
        response["response"]["objects"] = []
        response["response"]["no_change_evidence_handles"] = [trigger]
        response["identity_batch"] = batch
        visible = None

        if len(calls) == 2:
            repair = json.loads(prompt.split("\nTERMINAL IDENTITY REPAIR\n", 1)[1])
            assert repair["rejection"]["error"] == "existing_state_not_reviewed"
            assert repair["rejection"]["state_ready"]
            assert "context_delta" not in repair["rejection"]  # Current context once.
            assert repair["remaining_terminal_repairs"] == 0
            visible = repair["current_context"]["objects"]
            assert repair["rejection"]["newly_exposed_state_entries"] == [
                visible[0]["current_beliefs"][0]["belief"]
            ]
            # No stale semantic response may publish between acceptance and reconsideration.
            with connection_factory() as conn:
                assert (
                    conn.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                    ).fetchone()[0]
                    == 1
                )
        elif not premature:
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

            async def read():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                    ) as client,
                    streamable_http_client(url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    result = await session.call_tool("apply_identity_decisions", {"batch": batch})
                    assert not result.is_error
                    assert result.structured_content["state_ready"]
                    visible_objects = result.structured_content["context_delta"]["objects"][
                        "upsert"
                    ]
                    focus = [row["object"] for row in visible_objects]
                    lookup = await session.call_tool(
                        "lookup_investigations",
                        {
                            "query": {
                                "question": "What is the delivery milestone?",
                                "focus_objects": focus,
                            }
                        },
                    )
                    assert not lookup.is_error
                    assert lookup.structured_content["reference_authority"] == "reuse_only"
                    rejected = await session.call_tool(
                        "lookup_investigations",
                        {
                            "query": {
                                "question": "What is the delivery milestone?",
                                "focus_objects": ["h_forged"],
                            }
                        },
                    )
                    assert not rejected.is_error
                    assert rejected.structured_content["status"] == "rejected"
                    assert "issued Object handles" in rejected.structured_content["reason"]
                    return visible_objects

            visible = asyncio.run(read())

        if visible is not None:
            owner = next(o for o in visible if o.get("canonical_name") == "Project Lantern")
            old = owner["current_beliefs"][0]
            assert "August 7" in old["current_answer"]
            assert isinstance(old["belief"], str)
            response["identity_batch"] = None
            if changed:
                response = final(owner["object"])
                response["identity_batch"] = None
                belief = response["response"]["objects"][0]["beliefs"][0]
                belief.update(
                    belief=old["belief"],
                    stable_question=None,
                    current_answer=text,
                    admission_path="existing_consequence",
                    basis_evidence_handles=[trigger],
                )
        response = reviewed_fixture(response, [trigger])
        if visible is not None:
            prefix = "mcp_servers.fyralis_search.url="
            url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

            async def review_changes():
                async with (
                    httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                    ) as client,
                    streamable_http_client(url, http_client=client) as streams,
                    ClientSession(*streams) as session,
                ):
                    await session.initialize()
                    staged = await session.call_tool(
                        "stage_state_changes", {"submission": response}
                    )
                    assert not staged.is_error
                    packet = staged.structured_content
                    if not changed:
                        assert packet["proposed_changes"] == []
                        assert any(
                            item["belief"] == old["belief"]
                            and item["review_kind"] == "source_check"
                            for item in packet["review_items"]
                        )
                    settled = await session.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "digest": packet["draft_digest"],
                                "replacements": [],
                                "acknowledgements": [
                                    {
                                        "review_id": item["review_id"],
                                        "reason": (
                                            "Explicit milestone date correction."
                                            if changed
                                            else "The source confirms the existing August 7 "
                                            "milestone; its scope and date are unchanged."
                                        ),
                                    }
                                    for item in packet["review_items"]
                                ],
                            }
                        },
                    )
                    assert not settled.is_error and settled.structured_content["settled"]
                    return {"reviewed_draft": settled.structured_content["draft_digest"]}

            response = asyncio.run(review_changes())
        response = {"result": response}
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        jsonschema.validate(response, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0, "", "")

    model = CodexCliProvider(CodexCliConfig(), tool_runner=scripted)
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), model, CONFIG
    )
    assert runner.run(viewer, (later,)).acknowledged
    assert len(calls) == (2 if premature else 1)
    with connection_factory() as conn:
        rows = conn.execute(
            "SELECT entry_id, entry_version, statement "
            "FROM semantic_runs.object_local_state_entry_versions ORDER BY entry_version"
        ).fetchall()
    assert len(rows) == (2 if changed else 1)
    assert len({r[0] for r in rows}) == 1
    assert ("August 9" if changed else "August 7") in rows[-1][2]
    assert runner.run(viewer, (later,)).replayed
    assert len(calls) == (2 if premature else 1)
