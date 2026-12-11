"""Exact saved observed-State semantics through native authoring/publication/cold replay.

The author is scripted, not a live-model quality claim. Its observed inputs come only
from the delivered prompt/SDK. Independent assertions grade the resulting meaning.
Fixture Evidence envelopes are synthetic wrappers of exact saved State, not raw intake proof.
"""

import asyncio
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.providers import CodexCliConfig
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import (
    PostgresInvestigationStore,
    PostgresObjectLocalStateStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.blockscout_semantics import (
    assert_blockscout_meaning,
    case,
    operating_publication,
)
from tests.support.learning_authored_replay import (
    SavedMcpLearningProvider,
    current_authored_arguments,
)
from tests.support.native_mcp import client


def seed_observations(connect, instant, tenant):
    clock = FrozenClock(instant.replace(month=10, day=30))
    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, evidence, clock=clock)
    viewer = principal(tenant)
    company = register_object(
        objects,
        tenant,
        "Alpen saved-State qualification",
        "semantic-company",
        kind=ObjectKind.ORGANIZATION,
    )
    retrieval = PostgresRetrieval(connect)
    states = PostgresObjectLocalStateStore(connect, clock=clock)
    journal = PostgresRunJournal(connect, clock=clock)
    for row in case()["observations"]:
        name = {"S5": "bitcoin-fullnode", "S73": "mainnet0", "S78": "Blockscout"}[
            row["entry_version_id"]
        ]
        owner = register_object(
            objects, tenant, name, "semantic-" + row["entry_version_id"], kind=ObjectKind.SYSTEM
        )
        item = commit_evidence(
            evidence,
            tenant,
            source="saved-state-fixture",
            item=row["entry_version_id"],
            content=f"Qualification envelope for {company.canonical_name}:\n{row['statement']}",
            locator="fixture://alpen-observed-state/" + row["entry_version_id"],
        )
        bind_objects(objects, item, (owner, company), viewer)
        run = RunId("semantic-observation-" + row["entry_version_id"])
        context = retrieval.bootstrap(
            tenant,
            viewer,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION, scope_id=run, trigger_evidence_id=item.evidence_id
            ),
        )
        journal.begin_or_load(
            SemanticRunRequest(
                tenant_id=tenant,
                semantic_run_id=run,
                principal=viewer,
                mode=RunMode.ASSIMILATE,
                capabilities=frozenset({RunCapability.OBJECT_STATE}),
                context=context,
            )
        )
        mutation = make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            dimension=row["dimension"],
            entry_id="semantic-entry-" + row["entry_version_id"],
            entry_version=1,
            entry_version_id="semantic-version-" + row["entry_version_id"],
            statement=row["statement"],
            basis_evidence_ids=(item.evidence_id,),
            grounded_object_ids=(owner.object_id, company.object_id),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        effect = make_object_local_state_entry_effect(
            effect_ordinal=1,
            object_id=owner.object_id,
            expected_object_version=owner.object_version,
            expected_state_version=0,
            expected_prior_effect_digest=None,
            supporting_evidence_ids=(item.evidence_id,),
            grounded_object_ids=(owner.object_id, company.object_id),
            entry_mutations=(mutation,),
            active_entry_version_ids=(mutation.entry_version_id,),
            access_scope_digest=context.snapshot.access_scope_digest,
            formation_context=ObjectLocalStateFormationContext(
                turn_request_digest="a" * 64,
                model_evidence_ids=(item.evidence_id,),
                trigger_evidence_ids=(item.evidence_id,),
            ),
        )
        states.apply_effects(tenant, run, viewer, (effect,))
    snapshot = retrieval.freeze_snapshot(tenant, viewer, "semantic-learning")
    frontier = ScientificLearningFrontierRequest(
        tenant_id=tenant,
        principal=viewer,
        learning_run_id="blockscout-native-semantic",
        learning_scope="saved-blockscout",
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=tenant,
        principal=viewer,
        learning_scope=frontier.learning_scope,
        snapshot=snapshot,
        fallback_owner_object_id=company.object_id,
    )
    return clock, viewer, states, frontier, seed


def test_saved_blockscout_meaning_native_correction_publication_and_cold(
    connection_factory,
    instant,
    tenant,
    tmp_path,
    record_property,
):
    clock, viewer, states, frontier, seed = seed_observations(connection_factory, instant, tenant)
    events, rejected_row_counts = [], []
    sessions = []

    def observe(event):
        events.append(event)
        if (
            event.get("event") == "learning_tool_result"
            and event.get("tool") == "publish_learning_capabilities"
            and event["result"].get("status") == "rejected"
        ):
            with connection_factory() as c:
                rejected_row_counts.append(
                    c.execute("SELECT count(*) FROM semantic_runs.capability_versions").fetchone()[
                        0
                    ]
                )

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        sessions.append(prompt)
        assert "Operating function, episode, evidence status" in prompt
        discovery, _ = json.JSONDecoder().raw_decode(
            prompt.split("FROZEN FRONTIER\n", 1)[1].lstrip()
        )

        async def act():
            async with client(command, environment) as sdk:
                tools = {t.name: t for t in (await sdk.list_tools()).tools}
                tool = tools["publish_learning_capabilities"]
                assert "reconcile" in tool.description.lower()
                assert "partial progress" in json.dumps(tool.input_schema)
                offered = discovery["frontier_entries"]
                chosen = await sdk.call_tool(
                    "select_learning_questions",
                    current_authored_arguments(
                        "select_learning_questions",
                        {
                            "result": {
                                "seeds": [
                                    {
                                        "ordinal": 1,
                                        "hypothesis": (
                                            "What Blockscout database/handoff work and partial "
                                            "downstream progress do these observations support?"
                                        ),
                                        "why_useful": "Map supported work and outcome limits.",
                                        "focus_object_ids": [offered[0]["object_id"]],
                                        "source_entry_version_ids": [
                                            e["entry_version_id"] for e in offered
                                        ],
                                        "target_entry_version_id": None,
                                        "resume_investigation_id": None,
                                    }
                                ]
                            }
                        },
                    ),
                )
                assert not chosen.is_error, chosen
                prepared = chosen.structured_content["prepared_question"]
                sid = chosen.structured_content["seed_ids"][0]
                assert "operating function" in json.dumps(prepared["capability_publication_schema"])
                rows = await sdk.call_tool(
                    "read_learning_material",
                    {
                        "seed_id": sid,
                        "entry_version_ids": [e["entry_version_id"] for e in prepared["index"]],
                    },
                )
                assert not rows.is_error, rows
                material = rows.structured_content["entries"]
                source = next(e for e in material if "RDS resource" in e["statement"])
                assert "publicly exposed" in source["statement"]
                provider = next(
                    e["object_id"] for e in prepared["owners"] if e.get("is_company_fallback")
                )
                catalog = await sdk.call_tool(
                    "read_learning_capabilities", {"seed_id": sid, "query": {}}
                )
                assert not catalog.is_error, catalog
                publication = operating_publication(provider, source["entry_version_id"])
                # Current native authors supply meaning; replay identity is host-bound.
                publication.pop("command_id")
                mistaken = copy.deepcopy(publication)
                mistaken["changes"][0]["definition"]["steps"][0]["support"][0][
                    "entry_version_id"
                ] = "S999999"
                account = (
                    "The operating function is database application and a setup handoff. "
                    "Another participant later reported public mainnet0 explorer routes; retain "
                    "that progress in the episode. Functional validation and the causal/accepted "
                    "completion of this handoff remain unverified. The fullnode restart is "
                    "separate; reliability and current availability remain unverified."
                )
                denied = await sdk.call_tool(
                    "publish_learning_capabilities",
                    {"seed_id": sid, "publication": mistaken, "explanation": account},
                )
                assert denied.structured_content["status"] == "rejected", denied
                assert "S999999" in json.dumps(denied.structured_content)
                published = await sdk.call_tool(
                    "publish_learning_capabilities", {"seed_id": sid, "publication": publication}
                )
                assert published.structured_content["status"] == "published", published
                (record,) = published.structured_content["capabilities"]
                from fyralis.semantic_loop.capabilities import CapabilityRecord

                assert_blockscout_meaning(
                    CapabilityRecord.model_validate_json(json.dumps(record["record"]))
                )
                settled = await sdk.call_tool(
                    "submit_learning_result",
                    {
                        "seed_id": sid,
                        "result": {
                            "decision": "no_candidate",
                            "reason": "Preserve the source-qualified partial "
                            "work without inferring recurrence, causation or current availability.",
                            "read_coverage": {
                                "mode": "bounded",
                                "limits": [
                                    "These observations only; no exhaustive/current-state claim."
                                ],
                            },
                        },
                    },
                )
                assert settled.structured_content["status"] == "accepted", settled

        asyncio.run(act())
        if abort is not None:
            abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = SavedMcpLearningProvider(
        CodexCliConfig(executable="/providers-disabled/codex"),
        tool_runner=runner,
        mcp_tool_result_sink=observe,
    )
    loop = PostgresScientificLearningLoop(
        connection_factory,
        provider,
        states,
        PostgresLearningStateWriter(connection_factory, states, clock=clock),
        PostgresInvestigationStore(connection_factory, clock=clock),
        clock=clock,
    )
    outcome = loop.run_pass_with_tools(frontier, seed)
    assert outcome.status == "completed" and len(sessions) == 1
    assert outcome.outcomes[0].disposition == "no_candidate"
    assert rejected_row_counts == [0]
    (reference,) = outcome.outcomes[0].capability_writes
    (view,) = loop.capabilities.get_many(viewer, (reference,))
    assert_blockscout_meaning(view.record)
    with connection_factory() as c:
        database = c.info.dbname
        assert c.execute("SELECT count(*) FROM semantic_runs.capability_versions").fetchone() == (
            1,
        )
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (0,)
        rows = c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall()
    assert {r[0] for r in rows} == {x["statement"] for x in case()["observations"]}
    inputs = tmp_path / "semantic-cold.json"
    inputs.write_text(
        json.dumps(
            {
                "database": database,
                "instant": clock.now().isoformat(),
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcome": outcome.model_dump(mode="json"),
                "record": view.record.model_dump(mode="json"),
            }
        )
    )
    script = tmp_path / "semantic-cold.py"
    script.write_text("""import json,sys,psycopg
from datetime import datetime
from pathlib import Path
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import (PostgresObjectLocalStateStore,
    PostgresInvestigationStore,CapabilityReference)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,ScientificLearningSeedRequest)
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
from tests.support.blockscout_semantics import assert_blockscout_meaning
data=json.loads(Path(sys.argv[1]).read_text())
connect=lambda:psycopg.connect(dbname=data['database'],cursor_factory=ReplayCursor)
class NoModel:
    def __getattr__(self,name):
        def forbidden(*a,**k):raise AssertionError('Cold model forbidden: '+name)
        return forbidden
clock=FrozenClock(datetime.fromisoformat(data['instant']))
states=PostgresObjectLocalStateStore(connect,clock=clock)
loop=PostgresScientificLearningLoop(connect,NoModel(),states,
    PostgresLearningStateWriter(connect,states,clock=clock),
    PostgresInvestigationStore(connect,clock=clock),clock=clock)
before=fingerprints(connect)
frontier=ScientificLearningFrontierRequest.model_validate_json(json.dumps(data['frontier']))
seed=ScientificLearningSeedRequest.model_validate_json(json.dumps(data['seed']))
outcome=loop.run_pass_with_tools(frontier,seed)
assert outcome.replayed and outcome.model_dump(mode='json')['outcomes']==data['outcome']['outcomes']
reference=CapabilityReference(capability_id=data['record']['capability_id'],version=data['record']['version'])
(view,)=loop.capabilities.get_many(seed.principal,(reference,))
assert view.record.model_dump(mode='json')==data['record']
assert_blockscout_meaning(view.record)
assert fingerprints(connect)==before
assert not SQL_PROOF.get('write_attempts',0)
print(json.dumps({'passed':True,'providers':0,'writes':0,'unchanged_scopes':len(before),'sql':dict(SQL_PROOF)}))
""")
    result = subprocess.run(
        [sys.executable, str(script), str(inputs)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    cold = json.loads(result.stdout)
    assert cold["passed"] and cold["providers"] == cold["writes"] == 0
    record_property("blockscout_semantic_cold", json.dumps(cold))
