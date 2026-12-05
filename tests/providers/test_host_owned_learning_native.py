"""Native author never constructs publication IDs, versions or receipt declarations."""

import asyncio
import json
import os
import subprocess
import sys

import pytest

from fyralis.providers import CodexCliConfig
from tests.semantic_loop.conftest import evidence_ledger, object_registry  # noqa: F401
from tests.support.learning_authored_replay import SavedMcpLearningProvider
from tests.support.native_mcp import client
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime


@pytest.mark.parametrize("repeat_publication", [False, True])
def test_native_semantic_only_publication_finalization_and_cold_replay(
    connection_factory,
    instant,
    evidence_ledger,  # noqa: F811
    object_registry,  # noqa: F811
    tenant,
    tmp_path,
    repeat_publication,
):
    loop, frontier, seed = _runtime(
        connection_factory,
        instant,
        evidence_ledger,
        object_registry,
        tenant,
        ScientificModel(),
        fallback_owner=True,
    )
    seen = []
    observed = {}

    def driver(command, prompt, workspace, timeout, environment, abort=None):
        assert "target={capability_id,version}" not in prompt
        assert 'capability_id="new:<child change key>", version=1' not in prompt
        assert "select the exact issued C reference as target" in prompt
        decoder = json.JSONDecoder()
        discovery = None
        for index, character in enumerate(prompt):
            if character != "{":
                continue
            try:
                value, _ = decoder.raw_decode(prompt[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict) and "frontier_entries" in value:
                discovery = value
                break
        assert discovery is not None

        async def actor():
            async with client(command, environment) as sdk:
                publication_tool = next(
                    t
                    for t in (await sdk.list_tools()).tools
                    if t.name == "publish_learning_capabilities"
                )
                assert "capability_id=" not in publication_tool.description
                assert "issued C references" in publication_tool.description
                entries = discovery["frontier_entries"]
                selection = {
                    "seeds": [
                        {
                            "hypothesis": "Which reported release-review steps and handoffs "
                            "are established?",
                            "why_useful": "Preserve performed work without asserting "
                            "recurring reliability.",
                            "focus_object_ids": list(
                                dict.fromkeys(e["object_id"] for e in entries)
                            )[:2],
                            "source_entry_version_ids": [e["entry_version_id"] for e in entries],
                        }
                    ]
                }
                chosen = await sdk.call_tool("select_learning_questions", {"result": selection})
                assert not chosen.is_error, chosen.structured_content
                prepared = chosen.structured_content["prepared_question"]
                sid = chosen.structured_content["seed_ids"][0]
                ref = next(
                    e["entry_version_id"] for e in prepared["index"] if e["kind"] == "observed"
                )
                material = await sdk.call_tool(
                    "read_learning_material",
                    {
                        "seed_id": sid,
                        "entry_version_ids": [ref],
                    },
                )
                assert not material.is_error
                observed["selected_statement"] = material.structured_content["entries"][0][
                    "statement"
                ]
                support = [{"entry_version_id": ref}]
                authored = {
                    "changes": [
                        {
                            "key": "reported-review",
                            "operation": "create",
                            "provider_object_id": prepared["owners"][0]["object_id"],
                            "definition": {
                                "name": "Describe reported release review",
                                "outcome": "A source-qualified account of reported review work",
                                "unknowns": ["Reliability and later results remain unverified."],
                                "steps": [
                                    {
                                        "key": "report",
                                        "action": "Report the observed review work",
                                        "role": "Reported participant",
                                        "support": support,
                                    }
                                ],
                            },
                            "assessment": {
                                "basis": "reported_action",
                                "scope": "This dated report",
                                "observations": support,
                                "limits": ["Does not establish recurrence."],
                            },
                        }
                    ]
                }
                payload = {
                    "seed_id": sid,
                    "publication": authored,
                    "explanation": "The delivered report supports bounded performed work; "
                    "it does not establish recurring causal effectiveness or later success.",
                }
                reply = await sdk.call_tool("publish_learning_capabilities", payload)
                assert not reply.is_error, reply
                published = reply.structured_content
                assert published["status"] == "published", published
                assert all(
                    "capability_review" not in b["properties"]
                    for b in published["submission_schema"]["anyOf"]
                )
                seen.extend(published["capabilities"])
                if repeat_publication:
                    again = await sdk.call_tool("publish_learning_capabilities", payload)
                    assert again.structured_content["status"] == "published"
                    assert again.structured_content["capabilities"] == published["capabilities"]
                final = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": sid,
                        "result": {
                            "decision": "no_candidate",
                            "reason": "The bounded account is saved; no recurring causal "
                            "claim is warranted.",
                        },
                    },
                )
                assert final.structured_content["status"] == "accepted", final
                return {}

        result = asyncio.run(actor())
        if abort is not None:
            abort()
        from pathlib import Path

        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = SavedMcpLearningProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), runner=driver, tool_runner=driver
    )
    native = provider.run_learning_pass_with_tools

    def observe(request, select, prepare, **kwargs):
        def capture(seed_id):
            question = prepare(seed_id)
            observed["current"] = question.current
            return question

        return native(request, select, capture, **kwargs)

    provider.run_learning_pass_with_tools = observe
    loop._model = provider
    outcome = loop.run_pass_with_tools(frontier, seed)
    assert outcome.status == "completed" and len(seen) == 1
    with connection_factory() as c:
        database = c.info.dbname
        assert c.execute("SELECT count(*) FROM semantic_runs.capability_versions").fetchone() == (
            1,
        )
        records = [r[0] for r in c.execute("SELECT record FROM semantic_runs.capability_versions")]
    context = observed["current"]()
    selected = [
        entry
        for trajectory in context.trajectories
        for entry in trajectory.entries
        if entry.statement == observed["selected_statement"]
    ]
    assert len(selected) == 1

    def canonical(value):
        if isinstance(value, list):
            return [canonical(item) for item in value]
        if isinstance(value, dict):
            return {
                key: selected[0].entry_version_id
                if key == "entry_version_id"
                else context.owner_candidates[0].object_id
                if key == "provider_object_id"
                else canonical(item)
                for key, item in value.items()
            }
        return value

    assert records == [canonical(seen[0]["record"])]
    assert len(outcome.outcomes[0].capability_writes) == 1
    data = tmp_path / "cold.json"
    data.write_text(
        json.dumps(
            {
                "database": database,
                "instant": instant.isoformat(),
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcomes": outcome.model_dump(mode="json")["outcomes"],
            }
        )
    )
    script = """import json,sys,psycopg
from datetime import datetime
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import PostgresObjectLocalStateStore,PostgresInvestigationStore
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,ScientificLearningSeedRequest)
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
d=json.load(open(sys.argv[1]))
connect=lambda:psycopg.connect(dbname=d['database'],cursor_factory=ReplayCursor)
class NoModel:
    def __getattr__(self,name):
        def forbidden(*a,**k):raise AssertionError('Provider forbidden: '+name)
        return forbidden
clock=FrozenClock(datetime.fromisoformat(d['instant']))
states=PostgresObjectLocalStateStore(connect,clock=clock)
loop=PostgresScientificLearningLoop(connect,NoModel(),states,
    PostgresLearningStateWriter(connect,states,clock=clock),
    PostgresInvestigationStore(connect,clock=clock),clock=clock)
before=fingerprints(connect)
r=loop.run_pass_with_tools(ScientificLearningFrontierRequest.model_validate_json(json.dumps(d['frontier'])),
    ScientificLearningSeedRequest.model_validate_json(json.dumps(d['seed'])))
assert r.replayed and r.model_dump(mode='json')['outcomes']==d['outcomes']
assert fingerprints(connect)==before and SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'providers':0,'unchanged_scopes':len(before),'sql':dict(SQL_PROOF)}))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(data)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    proof = json.loads(result.stdout)
    assert proof["passed"] and proof["providers"] == 0
