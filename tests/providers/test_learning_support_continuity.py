"""One provider-free SDK conversation: Learning -> capability -> Gap -> Next -> cold replay."""

import asyncio
import copy
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_goal_gap_answer import answer, metadata
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support.answer_basis import authored_answer
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client
from tests.support.observed_states import _seed_connected_observed_states


async def finish_visible_goals(sdk, *, deny_next=None):
    """Read three required facts once; Next must reuse them without rediscovery."""
    view = VisibleView()
    packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
    view.merge(packet)
    packet = (
        await sdk.call_tool(
            "search_goal_reasoning",
            {"questions": ["Atlas cobalt export certificate, coordinator and 275 MB?"]},
        )
    ).structured_content
    view.merge(packet)
    originals = {}
    for source in packet["original_sources"]:
        row = view.catalog["evidence"][source["handle"]]
        preview = row.get("preview", "").lower()
        if not any(text in preview for text in ["certificate", "275 mb", "readiness review"]):
            continue
        continuation, text = source["continuation"], ""
        while continuation is not None:
            page = (
                await sdk.call_tool(
                    "read_goal_source",
                    {
                        "source": source["handle"],
                        "continuation": continuation,
                    },
                )
            ).structured_content
            assert page.get("status") != "rejected", page
            text += page["content"]
            continuation = page["continuation"]
        originals[source["handle"]] = text
    basis = next(h for h, t in originals.items() if "cobalt export certificate" in t)
    role = next(h for h, t in originals.items() if "certificate coordinator" in t)
    cost = next(h for h, t in originals.items() if "275 MB" in t)
    sources = [basis, role, cost]
    gap = metadata()
    gap.update(
        supporting_inquiries=[], next_review_at=None, review_reason=None, review_basis_evidence=[]
    )
    gap["brief"].update(
        position="The certificate is unissued and timing unknown.", basis_evidence=[basis]
    )
    gap["conditions"][0].update(
        label="Certificate issuance",
        status="unknown",
        summary="The certificate is unissued and timing unknown.",
        basis_evidence=[basis],
    )
    if view.context.get("capability_context"):
        # Neither the bounded release program nor its reported episode supplies
        # the unknown issuer confirmation, so choose no applicable use.
        gap["conditions"][0]["capability_uses"] = []
    call = answer(gap)["calls"][0]
    call["segments"] = [
        {
            "text": (
                "The required cobalt export certificate is unissued; its delivery date is unknown."
            ),
            "factual": True,
            "basis": [basis],
        },
        {
            "text": "Maya is the certificate coordinator.",
            "factual": True,
            "basis": [role],
        },
        {
            "text": "The reported back-test cost is 275 MB per evaluation.",
            "factual": True,
            "basis": [cost],
        },
    ]
    call = authored_answer({"calls": [call]}, view.schema)["calls"][0]
    mistaken = copy.deepcopy(call)
    mistaken["segments"][0]["basis"] = ["unissued-original"]
    denied = (
        await sdk.call_tool("submit_goal_reasoning", {"result": {"calls": [mistaken]}})
    ).structured_content
    assert denied["status"] == "rejected" and denied["reference_issue"]["kind"] == "Evidence"
    packet = (
        await sdk.call_tool("submit_goal_reasoning", {"result": {"calls": [call]}})
    ).structured_content
    assert packet["status"] == "pending", packet
    view.merge(packet)
    assert "goal_next_context" in view.context
    assert len(packet["original_sources"]) <= 10
    aliases = packet.get("evidence_reference_aliases", {})
    assert set(sources) <= set(aliases), {
        "aliases": aliases,
        "next_sources": [
            (
                v["handle"],
                v["characters"],
                view.catalog["evidence"].get(v["handle"], {}).get("preview"),
            )
            for v in packet["original_sources"]
        ],
        "read_sources": [(h, len(t), t[:100]) for h, t in originals.items()],
    }
    cards = {v["handle"]: v for v in packet["original_sources"]}
    assert all(cards[aliases[h]]["complete"] for h in sources)
    # No Search or read here. Reuse the original authored citations verbatim.
    call.pop("goal_gap")
    call["segments"] = [
        {
            "text": "Proposed next question.",
            "factual": False,
            "basis": [],
        }
    ]
    focus = next(
        v["handle"] for v in view.catalog["objects"].values() if v["canonical_name"] == "Rook"
    )
    call["goal_next"] = {
        "status": "ready",
        "recommendation": {
            "type": "question",
            "purpose": "factual",
            "question": "When will the certificate be issued?",
            "rationale": "Certificate timing changes the launch commitment. Maya is its "
            "coordinator; the reported back-test cost is 275 MB per evaluation.",
            "materiality": "The certificate is a recorded prerequisite.",
            "resolution_need": "Original issuer timing confirmation.",
            "focus_objects": [focus],
            "basis_evidence": sources,
            "reuse_investigation_id": None,
            "novelty_reason": "No equivalent inquiry was issued.",
            "decision_request": None,
        },
    }
    call = authored_answer({"calls": [call]}, view.schema)["calls"][0]
    if deny_next is not None:
        # Fault injection is independent of the author's inputs: current rights
        # change after delivery. Earlier read/alias knowledge must grant nothing.
        with deny_next():
            denied = (
                await sdk.call_tool("submit_goal_reasoning", {"result": {"calls": [call]}})
            ).structured_content
        assert denied["status"] == "rejected", denied
        assert "authorized" in denied["reason"].lower(), denied
    packet = (
        await sdk.call_tool("submit_goal_reasoning", {"result": {"calls": [call]}})
    ).structured_content
    assert packet["status"] == "completed", packet
    return ["pending", "completed"]


@pytest.mark.parametrize("revoke_then_restore", [False, True])
def test_required_support_survives_real_capability_pressure_then_immediate_next_and_cold(
    maintained, instant, tmp_path, record_property, monkeypatch, revoke_then_restore
):
    app, goal_model, reader, goal = maintained
    # The discovery-only maintained fixture uses256 characters. Match the saved
    # production Alpen60k setup; do not enlarge an active/frozen allowance.
    for service in (app.goal_gaps, app.goal_next):
        service._config = service._config.model_copy(update={"bootstrap_max_characters": 60_000})
    owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
    required_ids = set()
    role_id = None
    for tag, text in [
        ("role", "At Rook, Maya is the Atlas certificate coordinator; timing is unknown."),
        ("cost", "At Rook, the Atlas reported back-test cost is 275 MB per evaluation."),
    ]:
        evidence = commit_evidence(
            app.evidence, reader.tenant_id, source="invariant-" + tag, item="1", content=text
        )
        bind_objects(app.objects, evidence, (owner,), reader)
        required_ids.add(evidence.evidence_id)
        if tag == "role":
            role_id = evidence.evidence_id
    with app.connect() as connection:
        (certificate_id,) = connection.execute(
            "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s "
            "AND source_instance_id='gap-original' AND source_item_key='readiness'",
            (str(reader.tenant_id),),
        ).fetchone()
    required_ids.add(certificate_id)
    saved = json.loads(
        (Path(__file__).parents[1] / "fixtures/learning_contract/normal.json").read_text()
    )
    sessions, replies, native_events = [], [], []

    @contextmanager
    def deny_next():
        read = app.evidence.visible_ids
        with monkeypatch.context() as denied:
            denied.setattr(
                app.evidence,
                "visible_ids",
                lambda tenant, ids, principal: read(tenant, ids, principal) - {role_id},
            )
            yield

    def forbidden(*args, **kwargs):
        raise AssertionError("No model/company provider or additional repair session")

    def driver(command, prompt, workspace, timeout, environment, abort):
        sessions.append(True)
        assert len(sessions) == 1
        assert provider.config.learning_goal_timeout_seconds == 1000
        assert 0 < timeout <= provider.config.learning_goal_timeout_seconds
        discovery = json.JSONDecoder().raw_decode(prompt.split("FROZEN FRONTIER\n", 1)[1])[0]
        entries = discovery["frontier_entries"]
        observations = [
            o
            for c in saved["steps"][-1]["arguments"]["result"]["assessment"]["cases"]
            for o in c["observations"]
        ]
        mapping = {
            old["entry_version_id"]: next(
                item["entry_version_id"] for item in entries if item["statement"] == old["quote"]
            )
            for old in observations
        }
        mapping["O2"] = next(
            item["object_id"]
            for item in entries
            if item["statement"].startswith("Release Readiness Workflow currently uses")
        )

        def visible_references(value):
            if isinstance(value, dict):
                return {k: visible_references(v) for k, v in value.items()}
            if isinstance(value, list):
                return [visible_references(v) for v in value]
            return mapping.get(value, value) if isinstance(value, str) else value

        async def actor():
            async with client(command, environment) as sdk:
                prepared = None
                for step in saved["steps"]:
                    payload = visible_references(
                        current_authored_arguments(step["tool"], step["arguments"])
                    )
                    if step["tool"] == "select_learning_questions":
                        payload["result"]["seeds"][0]["source_entry_version_ids"] = [
                            v["entry_version_id"] for v in entries
                        ]
                    if step["tool"] == "publish_learning_capabilities":
                        payload["publication"].pop("command_id", None)
                        change = payload["publication"]["changes"][0]
                        for key in ("capability_id", "expected_version"):
                            change.pop(key, None)
                        change["provider_object_id"] = next(
                            v["object_id"] for v in prepared["owners"] if v["object_name"] == "Rook"
                        )
                        paths = [
                            v
                            for v in entries
                            if v["statement"].startswith(
                                "Release Readiness Workflow currently uses"
                            )
                        ]
                        assert len(paths) == 13
                        change["assessment"]["observations"] = [
                            {"entry_version_id": v["entry_version_id"]} for v in paths
                        ]
                    if step["tool"] == "submit_learning_result":
                        payload["result"].pop("capability_review", None)
                    reply = await sdk.call_tool(step["tool"], payload)
                    assert not reply.is_error, reply
                    packet = reply.structured_content
                    assert packet.get("status") == step["original_status"], packet
                    replies.append((step["tool"], packet.get("status")))
                    if step["tool"] == "select_learning_questions":
                        prepared = packet["prepared_question"]
                        mapping[saved["steps"][1]["arguments"]["seed_id"]] = packet["seed_ids"][0]
                return await finish_visible_goals(
                    sdk, deny_next=deny_next if revoke_then_restore else None
                )

        assert asyncio.run(actor()) == ["pending", "completed"]
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex", timeout_seconds=200),
        runner=forbidden,
        tool_runner=driver,
        mcp_tool_result_sink=native_events.append,
    )
    from fyralis.foundation import FrozenClock
    from fyralis.semantic_loop import PostgresInvestigationStore
    from fyralis.semantic_loop.learning import PostgresLearningStateWriter
    from fyralis.semantic_loop.scientific_learning import (
        PostgresScientificLearningLoop,
        ScientificLearningFrontierRequest,
        ScientificLearningSeedRequest,
    )

    _viewer, _workflow, _projects, states = _seed_connected_observed_states(
        app.connect, instant, app.evidence, app.objects, reader.tenant_id, owner_count=13
    )
    snapshot = app.retrieval.freeze_snapshot(
        reader.tenant_id, reader, "operational-invariant-frontier"
    )
    frontier = ScientificLearningFrontierRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        learning_run_id="operational-invariant-learning",
        learning_scope="company",
    )
    seed = ScientificLearningSeedRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        learning_scope="company",
        snapshot=snapshot,
        fallback_owner_object_id=goal.owner_object_id,
    )
    loop = PostgresScientificLearningLoop(
        app.connect,
        provider,
        states,
        PostgresLearningStateWriter(app.connect, states, clock=FrozenClock(instant)),
        PostgresInvestigationStore(app.connect, clock=FrozenClock(instant)),
        clock=FrozenClock(instant),
    )
    assert seed.principal == reader
    refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "shared-visible-hardening")
    coordinator = GoalReasoningCoordinator(
        provider, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    session = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
    try:
        outcome = loop.run_pass_with_tools(frontier, seed, goal_reasoning=session)
        assert outcome.status == "completed" and session.completed
        assert len(outcome.outcomes) == 1 and len(sessions) == 1
        assert session.result[0]["gap"]["status"] == "completed"
        assert session.result[0]["next"]["status"] == "completed"
        next_id = session.result[0]["next"]["run_id"]
        (learning_input,) = session.learning_run_inputs
    finally:
        session.close()
    assert goal_model.requests == []
    assert replies[-2:] == [
        ("publish_learning_capabilities", "published"),
        ("submit_learning_result", "accepted"),
    ]
    assessed = app.goal_gaps.inspect_refresh(reader, goal.goal_id, refresh.refresh_id)
    assessment_id = assessed.assessment_id
    gap_row = app.goal_gaps._store.get_assessment(reader, assessment_id)
    frozen_gap = app.goal_gaps._store.get_refresh(reader, refresh.refresh_id).frozen_request
    next_row = app.goal_next._store.get(reader, run_id=next_id)
    assert frozen_gap.question_request.learning_run_inputs == (learning_input,)
    assert app.goal_next._store.frozen(next_row).question.learning_run_inputs == (learning_input,)
    assert {
        citation.evidence_id
        for segment in gap_row.released.answer.segments
        for citation in segment.citations
    } == required_ids
    assert {
        citation.evidence_id
        for segment in app.goal_next.read(reader, goal.goal_id, next_id).answer.segments
        for citation in segment.citations
    } == required_ids
    goal_results = [
        event
        for event in native_events
        if event.get("event") == "learning_tool_result"
        and event.get("tool")
        in {
            "read_goal_reasoning",
            "read_goal_source",
            "search_goal_reasoning",
            "submit_goal_reasoning",
        }
    ]
    transition = next(
        i
        for i, event in enumerate(goal_results)
        if event["tool"] == "submit_goal_reasoning" and event["result"].get("status") == "pending"
    )
    # This checks actual server operations, not only the scripted actor's intent.
    assert [event["tool"] for event in goal_results[transition + 1 :]] == (
        ["submit_goal_reasoning"] * (2 if revoke_then_restore else 1)
    )
    with app.connect() as connection:
        database = connection.info.dbname
        capabilities = [
            r[0]
            for r in connection.execute(
                "SELECT record FROM semantic_runs.capability_versions "
                "ORDER BY capability_id,version"
            )
        ]
    assert len(capabilities) == 1
    from fyralis.semantic_loop import CapabilityReference

    views = loop.capabilities.get_many(
        reader,
        (
            CapabilityReference(
                capability_id=capabilities[0]["capability_id"], version=capabilities[0]["version"]
            ),
        ),
    )
    optional_ids = set(loop.capabilities.source_evidence_ids(reader, views))
    assert len(optional_ids) == 13 and not optional_ids & required_ids
    next_question = app.goal_next._store.frozen(next_row).question
    first_optional = min(next_question.context_evidence_ids.index(eid) for eid in optional_ids)
    assert required_ids <= set(next_question.context_evidence_ids[:first_optional])
    assert next_question.config.bootstrap_max_characters == 60_000
    assert (
        capabilities[0]["definition"]["name"]
        == (saved["expected_capabilities"][0]["definition"]["name"])
    )
    inputs = tmp_path / "shared-cold.json"
    inputs.write_text(
        json.dumps(
            {
                "database": database,
                "instant": instant.isoformat(),
                "principal": reader.model_dump(mode="json"),
                "goal_id": goal.goal_id,
                "frontier": frontier.model_dump(mode="json"),
                "seed": seed.model_dump(mode="json"),
                "outcome": outcome.model_dump(mode="json"),
                "capabilities": capabilities,
                "refresh_id": refresh.refresh_id,
                "assessment_id": assessment_id,
                "next_id": next_id,
                "gap_answer": gap_row.released.answer.model_dump(mode="json"),
                "next_answer": app.goal_next.read(reader, goal.goal_id, next_id).answer.model_dump(
                    mode="json"
                ),
            }
        )
    )
    script = tmp_path / "shared-cold.py"
    script.write_text("""import json,sys,psycopg
from datetime import datetime
from fyralis.app import compose_runtime
from fyralis.app.goal_reasoning import GoalReasoningSession,goal_update_steps
from fyralis.foundation import FrozenClock,PrincipalContext
from fyralis.semantic_loop import (PostgresObjectLocalStateStore,
    PostgresInvestigationStore,CapabilityReference)
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import (PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,ScientificLearningSeedRequest)
from fyralis_evaluation.goals.gap_cases import gap_config
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
data=json.load(open(sys.argv[1]))
connect=lambda:psycopg.connect(dbname=data['database'],cursor_factory=ReplayCursor)
class NoModel:
    def __getattr__(self,name):
        def forbidden(*a,**kw):raise AssertionError('No cold provider: '+name)
        return forbidden
clock=FrozenClock(datetime.fromisoformat(data['instant']))
states=PostgresObjectLocalStateStore(connect,clock=clock)
loop=PostgresScientificLearningLoop(connect,NoModel(),states,
    PostgresLearningStateWriter(connect,states,clock=clock),
    PostgresInvestigationStore(connect,clock=clock),clock=clock)
before=fingerprints(connect)
result=loop.run_pass_with_tools(ScientificLearningFrontierRequest.model_validate_json(json.dumps(data['frontier'])),
    ScientificLearningSeedRequest.model_validate_json(json.dumps(data['seed'])))
assert result.replayed and result.model_dump(mode='json')['outcomes']==data['outcome']['outcomes']
reader=PrincipalContext.model_validate_json(json.dumps(data['principal']))
references=tuple(CapabilityReference(capability_id=r['capability_id'],version=r['version'])
    for r in data['capabilities'])
records=[v.record.model_dump(mode='json') for v in loop.capabilities.get_many(reader,references)]
assert records==data['capabilities']
app=compose_runtime(connect,NoModel(),goal_gap_config=gap_config(),
    goal_gap_authorizer=lambda p,g:True,goal_graph_reader_authorizer=lambda p,g:True,
    goal_next_authorizer=lambda p,g:True,goal_gap_worker_authorizer=lambda p:True)
session=GoalReasoningSession(app.answering,app.semantic_loop,
    goal_update_steps(app.goal_gaps,app.goal_next,reader,(data['refresh_id'],)))
assert session.completed and session.turn is None
session.close()
gap=app.goal_gaps._store.get_assessment(reader,data['assessment_id']).released.answer
assert gap.model_dump(mode='json')==data['gap_answer']
next_result=app.goal_next.read(reader,data['goal_id'],data['next_id'])
assert next_result.answer.model_dump(mode='json')==data['next_answer']
assert fingerprints(connect)==before
assert SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'providers':0,'unchanged_scopes':len(before),'sql':dict(SQL_PROOF)}))
""")
    cold = subprocess.run(
        [sys.executable, str(script), str(inputs)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    proof = json.loads(cold.stdout.splitlines()[-1])
    assert proof["passed"] and proof["providers"] == 0 and proof["unchanged_scopes"] >= 140
    record_property("shared_learning_goal_cold", json.dumps(proof))
