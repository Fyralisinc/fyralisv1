"""One provider-free SDK conversation: Learning -> capability -> Gap -> Next -> cold replay."""

import asyncio
import copy
import json
import os
import subprocess
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import pytest

from fyralis.app.goal_reasoning import GoalReasoningCoordinator, GoalReasoningSession
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import PostgresInvestigationStore, PostgresObjectLocalStateStore
from fyralis.semantic_loop.learning import PostgresLearningStateWriter
from fyralis.semantic_loop.scientific_learning import PostgresScientificLearningLoop
from scripts.qualify_learning_saved_flow import fingerprints
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_goal_gap_answer import answer, metadata
from tests.providers.test_native_goal_hardening import VisibleView
from tests.support.answer_basis import authored_answer
from tests.support.learning_authored_replay import current_authored_arguments
from tests.support.native_mcp import client
from tests.support.semantic_loop_scientific_learning import _runtime


async def finish_visible_goals(sdk):
    """Scripted author uses only the returned MCP view and complete original pages."""
    view = VisibleView()
    packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
    statuses = []
    known_originals = {}
    for stage in ("gap", "next"):
        view.merge(packet)
        assert bool(view.context.get("goal_next_context")) == (stage == "next")
        assert view.context["remaining_search_rounds"] > 0
        packet = (
            await sdk.call_tool(
                "search_goal_reasoning", {"questions": ["Atlas cobalt certificate readiness?"]}
            )
        ).structured_content
        assert packet["status"] == "pending", packet
        assert len(json.dumps(packet, ensure_ascii=False)) <= 100_000
        view.merge(packet)
        assert view.context["remaining_search_rounds"] == 0
        assert "search_memory" not in view.context["allowed_tools"]
        for old, current in packet.get("evidence_reference_aliases", {}).items():
            if old in known_originals:
                known_originals[current] = known_originals[old]
        originals = {}
        for source in packet["original_sources"]:
            continuation = source["continuation"]
            text = known_originals.get(source["handle"], "")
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
            known_originals[source["handle"]] = text
        basis = next(h for h, text in originals.items() if "cobalt export certificate" in text)
        gap = metadata()
        gap.update(
            supporting_inquiries=[],
            next_review_at=None,
            review_reason=None,
            review_basis_evidence=[],
        )
        gap["brief"].update(
            position="The certificate is unissued; timing remains unknown.", basis_evidence=[basis]
        )
        gap["conditions"][0].update(
            label="Certificate issuance",
            status="unknown",
            summary="The required certificate is unissued; timing remains unknown.",
            basis_evidence=[basis],
        )
        if view.context.get("capability_context"):
            # The learned release route does not establish issuer timing. This
            # scripted author explicitly chooses no applicable capability here.
            gap["conditions"][0]["capability_uses"] = []
        call = answer(gap)["calls"][0]
        call["segments"][0].update(
            text="Tests and Legal approval are complete. The required cobalt export certificate "
            "is unissued and its date is unknown; no actual Atlas launch is recorded.",
            citation_handles=[basis],
            state_entry_version_ids=[],
        )
        if stage == "next":
            call.pop("goal_gap")
            call["segments"] = [
                {
                    "text": "Proposed next question.",
                    "factual": False,
                    "citation_handles": [],
                    "state_entry_version_ids": [],
                }
            ]
            focus = next(
                row["handle"]
                for row in view.catalog["objects"].values()
                if row["canonical_name"] == "Rook"
            )
            call["goal_next"] = {
                "status": "ready",
                "recommendation": {
                    "type": "question",
                    "purpose": "factual",
                    "question": "When will the certificate be issued?",
                    "rationale": "Its timing changes the next launch commitment.",
                    "materiality": "The certificate is a recorded launch prerequisite.",
                    "resolution_need": "Original issuer confirmation of timing.",
                    "focus_objects": [focus],
                    "basis_evidence": [basis],
                    "reuse_investigation_id": None,
                    "novelty_reason": "No equivalent inquiry was issued.",
                    "decision_request": None,
                },
            }
        packet = (
            await sdk.call_tool(
                "submit_goal_reasoning", {"result": authored_answer({"calls": [call]}, view.schema)}
            )
        ).structured_content
        assert packet["status"] != "rejected", packet
        statuses.append(packet["status"])
    assert statuses == ["pending", "completed"]
    return statuses


@pytest.mark.parametrize("production_root", [False, True, "paged"])
def test_shared_sdk_learning_capability_gap_next_and_fresh_cold_replay(
    maintained, instant, tmp_path, record_property, monkeypatch, production_root
):
    app, goal_model, reader, goal = maintained
    saved = json.loads(
        (Path(__file__).parents[1] / "fixtures/learning_contract/normal.json").read_text()
    )
    if production_root:
        from fyralis.app import compose_runtime
        from tests.support.semantic_loop_scientific_learning import ScientificModel

        priming, frontier, seed = _runtime(
            app.connect,
            instant,
            app.evidence,
            app.objects,
            reader.tenant_id,
            ScientificModel(),
            fallback_owner=True,
        )

        class NativeProvider:
            provider = None

            def run_learning_pass_with_tools(self, *args, **kwargs):
                return self.provider.run_learning_pass_with_tools(*args, **kwargs)

            def run_goal_reasoning_with_tools(self, *args, **kwargs):
                return self.provider.run_goal_reasoning_with_tools(*args, **kwargs)

        forwarding = NativeProvider()
        app = compose_runtime(
            app.connect,
            goal_model,
            clock=FrozenClock(instant),
            scientific_learning_model=forwarding,
            semantic_config=priming._config,
            goal_gap_config=app.goal_gaps._config,
            goal_gap_authorizer=lambda p, g: True,
            goal_graph_reader_authorizer=lambda p, g: True,
            goal_next_authorizer=lambda p, g: True,
            goal_gap_worker_authorizer=lambda p: True,
        )
    sessions, replies, corrections = [], [], []
    material_pages, selection_corrections = [], []
    if production_root == "paged":
        from fyralis.providers.codex_search_mcp import CodexSearchMcpServer

        class TightLearningServer(CodexSearchMcpServer):
            def __init__(self, *args, **kwargs):
                tools = kwargs.get("learning_pass_tools")
                if tools is not None:
                    kwargs["learning_pass_tools"] = {
                        **tools,
                        "_material_delivery_config": lambda _: {"characters": 20_000},
                    }
                super().__init__(*args, **kwargs)

        monkeypatch.setattr("fyralis.providers.codex_cli.CodexSearchMcpServer", TightLearningServer)
    callback_work, handoff_work, save_checks = [], [], []
    active_operations = []
    original_prepare = app.goal_next.prepare
    original_advance = GoalReasoningSession._advance
    original_prepare_question = GoalReasoningSession._prepare_question
    original_conversation = app.semantic_loop.conversation
    original_finish = app.goal_next._store.finish
    capabilities_reader = app.answering.capability_reader
    assert capabilities_reader is not None
    closure_loads = []

    def observe(operation, invoke, *args, **kwargs):
        work = []
        active_operations.append(work)
        try:
            return invoke(*args, **kwargs)
        finally:
            active_operations.pop()
            callback_work.append((operation, work))

    def prepare(*args, **kwargs):
        return observe("Next.prepare", original_prepare, *args, **kwargs)

    def advance(session, *args, **kwargs):
        return observe("native.advance", original_advance, session, *args, **kwargs)

    def prepare_question(session, question):
        before = len(closure_loads)
        result = original_prepare_question(session, question)
        if question.goal_next_context is not None:
            handoff_work.append(closure_loads[before:])
        return result

    def conversation(request):
        # Held preparation is consumed before entering a model wait; no authority
        # grant from the preceding synchronous callback may survive that handoff.
        assert capabilities_reader._authorized.get() is None
        assert capabilities_reader._records.get() is None
        return original_conversation(request)

    def finish(principal, released):
        assert capabilities_reader._authorized.get() is None
        assert capabilities_reader._records.get() is None
        result = original_finish(principal, released)
        save_checks.append(len(closure_loads))
        return result

    # The observer counts actual durable Learning closure loads below the memo,
    # across the caller chain. The SDK author never receives this observer.
    for name in ("_load_observed_input_digest", "_load_completed_input_digest"):
        original = getattr(PostgresScientificLearningLoop, name)

        def load(self, principal, reference, *, _name=name, _original=original):
            closure_loads.append((_name, reference.learning_run_id, reference.context_digest))
            for operation in active_operations:
                operation.append((_name, reference.learning_run_id, reference.context_digest))
            return _original(self, principal, reference)

        monkeypatch.setattr(PostgresScientificLearningLoop, name, load)
    monkeypatch.setattr(app.goal_next, "prepare", prepare)
    monkeypatch.setattr(GoalReasoningSession, "_advance", advance)
    monkeypatch.setattr(GoalReasoningSession, "_prepare_question", prepare_question)
    monkeypatch.setattr(app.semantic_loop, "conversation", conversation)
    monkeypatch.setattr(app.goal_next._store, "finish", finish)

    def forbidden(*args, **kwargs):
        raise AssertionError("No model/company provider or additional repair session")

    def driver(command, prompt, workspace, timeout, environment, abort):
        sessions.append(True)
        assert len(sessions) == 1 and 0 < timeout <= 1000
        assert provider.config.learning_goal_timeout_seconds == 1000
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
            async with client(command, environment) as raw_sdk:
                from tests.support.native_mcp import LearningMaterialClient

                if production_root == "paged":
                    original_call = raw_sdk.call_tool

                    async def correct_selection(name, arguments, **kwargs):
                        response = await original_call(name, arguments, **kwargs)
                        if name == "select_learning_questions":
                            assert response.structured_content["status"] == "material_page"
                            assert response.structured_content["continuation"]
                            rejected = await original_call(name, {"result": {"seeds": []}})
                            assert rejected.structured_content["status"] == "rejected"
                            assert "already acknowledged" in rejected.structured_content["reason"]
                            selection_corrections.append(rejected.structured_content)
                        return response

                    monkeypatch.setattr(raw_sdk, "call_tool", correct_selection)
                sdk = LearningMaterialClient(raw_sdk, material_pages)
                for step in saved["steps"]:
                    payload = visible_references(
                        current_authored_arguments(step["tool"], step["arguments"])
                    )
                    if step["tool"] == "publish_learning_capabilities":
                        payload["publication"].pop("command_id", None)
                        for change in payload["publication"]["changes"]:
                            for key in ("capability_id", "expected_version"):
                                change.pop(key, None)
                    if step["tool"] == "submit_learning_result":
                        payload["result"].pop("capability_review", None)
                    if step["tool"] == "publish_learning_capabilities":
                        wrong = copy.deepcopy(payload)
                        wrong["publication"]["changes"][0]["assessment"]["basis"] = "proven"
                        rejected = await sdk.call_tool(step["tool"], wrong)
                        assert not rejected.is_error, rejected
                        feedback = rejected.structured_content
                        assert feedback["status"] == "rejected", feedback
                        assert feedback["remaining_corrections"] > 0, feedback
                        issue = next(
                            issue
                            for issue in feedback["issues"]
                            if issue["path"].endswith("/assessment/basis")
                        )
                        assert issue["code"] == "enum", issue
                        assert (
                            payload["publication"]["changes"][0]["assessment"]["basis"]
                            in issue["expected"]
                        ), issue
                        corrections.append(feedback)
                    reply = await sdk.call_tool(step["tool"], payload)
                    assert not reply.is_error, reply
                    packet = reply.structured_content
                    assert packet.get("status") == step["original_status"], packet
                    replies.append((step["tool"], packet.get("status")))
                    if step["tool"] == "publish_learning_capabilities":
                        query = next(
                            visible_references(
                                current_authored_arguments(s["tool"], s["arguments"])
                            )["query"]
                            for s in saved["steps"]
                            if s["tool"] == "read_learning_capabilities"
                        )
                        for _ in range(2):
                            catalog = await sdk.call_tool(
                                "read_learning_capabilities",
                                {"seed_id": payload["seed_id"], "query": query},
                            )
                            assert not catalog.is_error, catalog.structured_content
                            reused = catalog.structured_content
                            assert reused["capability_context_update"] == "reuse", reused
                            assert reused["capabilities"] == [], reused
                            assert reused["capability_references"], reused
                        exact = await sdk.call_tool(
                            "read_learning_capabilities",
                            {
                                "seed_id": payload["seed_id"],
                                "query": {"references": reused["capability_references"]},
                            },
                        )
                        assert not exact.is_error, exact
                        assert exact.structured_content["capabilities"] == packet["capabilities"]
                    if step["tool"] == "select_learning_questions":
                        mapping[saved["steps"][1]["arguments"]["seed_id"]] = packet["seed_ids"][0]
                return await finish_visible_goals(sdk)

        async def bounded_actor():
            return await asyncio.wait_for(actor(), timeout=30)

        assert asyncio.run(bounded_actor()) == ["pending", "completed"]
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(
            executable="/providers-disabled/codex",
            timeout_seconds=200,
        ),
        runner=forbidden,
        tool_runner=driver,
    )
    if production_root:
        forwarding.provider = provider
        loop = app.scientific_learning_loop
        assert loop is not None and loop.capabilities is app.answering.capability_reader
    else:
        loop, frontier, seed = _runtime(
            app.connect,
            instant,
            app.evidence,
            app.objects,
            reader.tenant_id,
            provider,
            fallback_owner=True,
        )
    assert seed.principal == reader
    refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "shared-visible-hardening")
    coordinator = GoalReasoningCoordinator(
        provider, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    if production_root:
        from fyralis.app.learning_worker import BackgroundLearningWorker
        from fyralis.semantic_loop.scientific_learning import NativeLearningPassOutcome
        from tests.support.app_background_learning import _batches

        _batches(app.connect, reader, 1, 5)
        worker = BackgroundLearningWorker(
            app.connect, loop, app.retrieval, clock=FrozenClock(instant)
        )
        captured = []
        pending = coordinator.pending

        def capture(*args, **kwargs):
            result = pending(*args, **kwargs)
            captured.append(result)
            return result

        monkeypatch.setattr(coordinator, "pending", capture)
        result = coordinator.run_cycle(
            worker,
            reader,
            limit=1,
            goal_ids=(goal.goal_id,),
            max_passes=1,
            fallback_owner_object_id=seed.fallback_owner_object_id,
        )
        assert result["status"] == "running", result
        assert result["next_learning_run_id"]
        session = captured[0]
        outcome = NativeLearningPassOutcome.model_validate_json(
            json.dumps(result["passes"][0]["learning_pass"])
        )
        from fyralis.semantic_loop.scientific_learning import ScientificLearningFrontierRequest

        frontier = ScientificLearningFrontierRequest(
            tenant_id=reader.tenant_id,
            principal=reader,
            learning_scope=result["learning_scope"],
            learning_run_id=outcome.learning_run_id,
            observed_through_sequence=result["observed_through_sequence"],
        )
        from fyralis.retrieval import RetrievalSnapshot
        from fyralis.semantic_loop.scientific_learning import ScientificLearningSeedRequest

        seed = ScientificLearningSeedRequest(
            tenant_id=reader.tenant_id,
            principal=reader,
            learning_scope=result["learning_scope"],
            snapshot=RetrievalSnapshot.model_validate_json(json.dumps(result["snapshot"])),
            observed_through_sequence=result["observed_through_sequence"],
            fallback_owner_object_id=seed.fallback_owner_object_id,
        )
    else:
        session = coordinator.pending(reader, limit=1, goal_ids=(goal.goal_id,))
        outcome = loop.run_pass_with_tools(frontier, seed, goal_reasoning=session)
    try:
        assert outcome.status == "completed" and session.completed
        assert len(outcome.outcomes) == 1 and len(sessions) == 1
        assert session.result[0]["gap"]["status"] == "completed"
        assert session.result[0]["next"]["status"] == "completed"
        next_id = session.result[0]["next"]["run_id"]
        (learning_input,) = session.learning_run_inputs
    finally:
        session.close()
    assert goal_model.requests == []
    assert len(corrections) == 1
    prepares = [work for operation, work in callback_work if operation == "Next.prepare"]
    assert len(prepares) == 1 and prepares[0], callback_work
    # Repeated whole-input loads inside one unchanged Next preparation were the
    # live14 regression; each unique closure may be loaded once in this boundary.
    assert max(Counter(prepares[0]).values()) == 1, callback_work
    assert handoff_work == [[]], handoff_work
    # Bound the complete native callbacks too, including the separate fresh
    # segments around the canonical Gap save and completed Next release.
    advances = [work for operation, work in callback_work if operation == "native.advance"]
    assert len(advances) == 3, callback_work
    assert all(len(work) <= bound for work, bound in zip(advances, (1, 5, 2), strict=True)), (
        callback_work
    )
    assert len(save_checks) == 1 and len(closure_loads) > save_checks[0], closure_loads
    assert capabilities_reader._authorized.get() is None
    assert capabilities_reader._records.get() is None
    record_property("native_callback_primitive_work", json.dumps(callback_work))
    if production_root == "paged":
        assert material_pages and all(page["characters"] <= 20_000 for page in material_pages)
        assert len(selection_corrections) == 1
        record_property("learning_delivery_pages", json.dumps(material_pages))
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
    # Reintroduce the former duplicate Goal read as well as fragmented authority.
    # Current prepare deliberately removed that duplicate consumer; disabling its
    # outer boundary alone therefore no longer reproduces the old regression.
    # Count real durable loads through the caller chain, not synthetic counters.
    with monkeypatch.context() as mutant:
        mutant.setattr(app.answering, "authorization_boundary", nullcontext)
        current_goal = app.goal_next._gaps.get

        def duplicate_goal_read(*args, **kwargs):
            current_goal(*args, **kwargs)
            return current_goal(*args, **kwargs)

        mutant.setattr(app.goal_next._gaps, "get", duplicate_goal_read)
        app.goal_next.prepare(reader, goal.goal_id, app.goal_next._store.frozen(next_row).command)
    operation, fragmented = callback_work[-1]
    assert operation == "Next.prepare"
    assert max(Counter(fragmented).values()) > 1, callback_work
    record_property("fragmented_callback_detected", json.dumps(fragmented))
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
app=compose_runtime(connect,NoModel(),scientific_learning_model=NoModel(),clock=clock,
    goal_gap_config=gap_config(),goal_gap_authorizer=lambda p,g:True,
    goal_graph_reader_authorizer=lambda p,g:True,goal_next_authorizer=lambda p,g:True,
    goal_gap_worker_authorizer=lambda p:True)
loop=app.scientific_learning_loop
assert loop is not None
before=fingerprints(connect)
result=loop.run_pass_with_tools(ScientificLearningFrontierRequest.model_validate_json(json.dumps(data['frontier'])),
    ScientificLearningSeedRequest.model_validate_json(json.dumps(data['seed'])))
assert result.replayed and result.model_dump(mode='json')['outcomes']==data['outcome']['outcomes']
reader=PrincipalContext.model_validate_json(json.dumps(data['principal']))
references=tuple(CapabilityReference(capability_id=r['capability_id'],version=r['version'])
    for r in data['capabilities'])
records=[v.record.model_dump(mode='json') for v in loop.capabilities.get_many(reader,references)]
assert records==data['capabilities']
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
        check=False,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
    proof = json.loads(cold.stdout.splitlines()[-1])
    assert proof["passed"] and proof["providers"] == 0 and proof["unchanged_scopes"] >= 140
    record_property("shared_learning_goal_cold", json.dumps(proof))


def test_native_phase_checkpoint_defers_goal_and_explicit_resume_cold_replays(
    maintained, instant, tmp_path, record_property
):
    app, goal_model, reader, goal = maintained
    saved = json.loads(
        (Path(__file__).parents[1] / "fixtures/learning_contract/normal.json").read_text()
    )
    account = saved["steps"][3]["arguments"]["explanation"]
    clock, contacts, paused_packets, held_fingerprints = [0.0], [], [], []
    chosen = []
    held_observation = []

    def forbidden(*args, **kwargs):
        raise AssertionError("No paid model, company API or implicit repair contact")

    def references(entries):
        observations = [
            observation
            for case in saved["steps"][-1]["arguments"]["result"]["assessment"]["cases"]
            for observation in case["observations"]
        ]
        mapping = {
            old["entry_version_id"]: next(
                row["entry_version_id"] for row in entries if row["statement"] == old["quote"]
            )
            for old in observations
        }
        mapping["O2"] = next(
            row["object_id"]
            for row in entries
            if row["statement"].startswith("Release Readiness Workflow currently uses")
        )
        return mapping

    def remap(value, mapping):
        if isinstance(value, dict):
            return {key: remap(item, mapping) for key, item in value.items()}
        if isinstance(value, list):
            return [remap(item, mapping) for item in value]
        return mapping.get(value, value) if isinstance(value, str) else value

    def observer(event):
        # Independent host observer; its state never selects an actor action.
        result = event.get("result", {})
        if event.get("event") == "learning_tool_result" and result.get("status") in {
            "budget_paused",
            "deferred",
        }:
            held_fingerprints.append(fingerprints(app.connect))

    def driver(command, prompt, workspace, timeout, environment, abort):
        contacts.append(True)
        assert 0 < timeout <= 1000

        async def actor():
            async with client(command, environment) as sdk:
                if len(contacts) == 1:
                    discovery = json.JSONDecoder().raw_decode(
                        prompt.split("FROZEN FRONTIER\n", 1)[1]
                    )[0]
                    payload = remap(
                        current_authored_arguments(
                            "select_learning_questions", saved["steps"][0]["arguments"]
                        ),
                        references(discovery["frontier_entries"]),
                    )
                    selected = (
                        await sdk.call_tool("select_learning_questions", payload)
                    ).structured_content
                    chosen.extend(selected["seed_ids"])
                    assert len(chosen) == 1 and selected["prepared_question"]
                    observation = next(
                        row
                        for row in discovery["frontier_entries"]
                        if row["entry_version_id"]
                        == payload["result"]["seeds"][0]["source_entry_version_ids"][0]
                    )
                    held_observation.append(observation["statement"])
                    explained = (
                        await sdk.call_tool(
                            "finish_learning_explanation",
                            {
                                "seed_id": chosen[0],
                                "explanation": account,
                            },
                        )
                    ).structured_content
                    assert explained["status"] == "explanation_saved", explained
                    clock[0] = 401
                    for _ in range(2):
                        held = (
                            await sdk.call_tool(
                                "submit_learning_result",
                                {
                                    "seed_id": chosen[0],
                                    "explanation": "Must remain queued.",
                                    "result": {
                                        "decision": "no_candidate",
                                        "reason": "Must remain queued.",
                                        "capability_review": {
                                            "disposition": "not_supported",
                                            "reason": "Must remain queued.",
                                            "observations": [
                                                {
                                                    "entry_version_id": observation[
                                                        "entry_version_id"
                                                    ],
                                                }
                                            ],
                                        },
                                    },
                                },
                            )
                        ).structured_content
                        assert held["status"] == "budget_paused", held
                        assert held["session_time_budget"] == {
                            "limit_seconds": 1000,
                            "elapsed_seconds": 401,
                            "remaining_seconds": 599,
                        }
                        paused_packets.append(held)
                    for _ in range(2):
                        deferred = (
                            await sdk.call_tool("read_goal_reasoning", {})
                        ).structured_content
                        assert deferred["status"] == "deferred", deferred
                    return
                assert len(contacts) == 2 and "RESUME CHECKPOINTED RESEARCH" in prompt
                restored = (
                    await sdk.call_tool(
                        "prepare_learning_question",
                        {
                            "seed_id": chosen[0],
                            "view": "restore",
                        },
                    )
                ).structured_content
                assert restored["working_explanation"] == account
                entries = list(restored.get("selected_entries", []))
                delivered = {row["entry_version_id"] for row in entries}
                remaining = [
                    row["entry_version_id"]
                    for row in restored["index"]
                    if row["kind"] == "observed" and row["entry_version_id"] not in delivered
                ]
                for offset in range(0, len(remaining), 6):
                    material = await sdk.call_tool(
                        "read_learning_material",
                        {
                            "seed_id": chosen[0],
                            "entry_version_ids": remaining[offset : offset + 6],
                        },
                    )
                    assert not material.is_error, material
                    entries.extend(material.structured_content["entries"])
                assert restored["budget_checkpoint"] == {
                    "reason": "time_budget",
                    "pending_tool": {
                        "tool": "provider_deadline",
                        "arguments": {
                            "phase": "learning",
                            "limit_seconds": 400,
                            "pending_tool": {
                                "tool": "submit_learning_result",
                                "arguments": {
                                    "seed_id": chosen[0],
                                    "explanation": "Must remain queued.",
                                    "result": {
                                        "decision": "no_candidate",
                                        "reason": "Must remain queued.",
                                        "capability_review": {
                                            "disposition": "not_supported",
                                            "reason": "Must remain queued.",
                                            "observations": [
                                                {
                                                    "entry_version_id": next(
                                                        row["entry_version_id"]
                                                        for row in entries
                                                        if row["statement"] == held_observation[0]
                                                    )
                                                }
                                            ],
                                        },
                                    },
                                },
                            },
                        },
                    },
                }
                mapping = references(entries)
                mapping[saved["steps"][1]["arguments"]["seed_id"]] = chosen[0]
                for step in saved["steps"][2:]:
                    payload = remap(
                        current_authored_arguments(step["tool"], step["arguments"]), mapping
                    )
                    result = await sdk.call_tool(step["tool"], payload)
                    assert (
                        not result.is_error
                        and result.structured_content.get("status") == (step["original_status"])
                    ), result
                assert await finish_visible_goals(sdk) == ["pending", "completed"]

        async def bounded_actor():
            await asyncio.wait_for(actor(), timeout=30)

        asyncio.run(bounded_actor())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex", timeout_seconds=200),
        runner=forbidden,
        tool_runner=driver,
        mcp_tool_result_sink=observer,
    )
    loop, frontier, seed = _runtime(
        app.connect,
        instant,
        app.evidence,
        app.objects,
        reader.tenant_id,
        provider,
        fallback_owner=True,
    )
    refresh = app.goal_gaps.request_refresh(reader, goal.goal_id, "phase-checkpoint-shared")
    coordinator = GoalReasoningCoordinator(
        provider, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    session = coordinator.pending(reader, goal_ids=(goal.goal_id,))
    try:
        with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
            paused = loop.run_pass_with_tools(frontier, seed, goal_reasoning=session)
        # The actor keeps only its issued Q choices. Independent durable assertions
        # compare canonical IDs; those private IDs never feed the author actions.
        with app.connect() as connection:
            canonical_chosen = [
                row[0]
                for row in connection.execute(
                    "SELECT seed_id FROM semantic_runs.learning_seeds "
                    "WHERE tenant_id=%s AND learning_run_id=%s ORDER BY seed_ordinal",
                    (reader.tenant_id, frontier.learning_run_id),
                ).fetchall()
            ]
            canonical_observation = connection.execute(
                "SELECT entry_version_id FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND statement=%s",
                (reader.tenant_id, held_observation[0]),
            ).fetchone()[0]
        assert len(canonical_chosen) == len(chosen) == 1
        assert paused.status == "budget_paused" and paused.paused_seed_ids == tuple(
            canonical_chosen
        )
        assert not paused.outcomes and paused.provider_sessions == 1
        assert not session.completed and session.turn is None and session.deferred
        assert not session.learning_run_inputs
    finally:
        session.close()
    assert len(held_fingerprints) == 4
    assert all(value == held_fingerprints[0] for value in held_fingerprints)
    checkpoint = paused_packets[0]["checkpoint"]
    assert paused_packets[1]["checkpoint"] == checkpoint
    assert checkpoint["reason"] == "time_budget"
    assert checkpoint["paused_seed_ids"] == canonical_chosen
    assert checkpoint["pending_tool"] == {
        "tool": "provider_deadline",
        "arguments": {
            "phase": "learning",
            "limit_seconds": 400,
            "pending_tool": {
                "tool": "submit_learning_result",
                "arguments": {
                    "seed_id": canonical_chosen[0],
                    "explanation": "Must remain queued.",
                    "result": {
                        "decision": "no_candidate",
                        "reason": "Must remain queued.",
                        "capability_review": {
                            "disposition": "not_supported",
                            "reason": "Must remain queued.",
                            "observations": [{"entry_version_id": canonical_observation}],
                        },
                    },
                },
            },
        },
    }
    with app.connect() as connection:
        database = connection.info.dbname
        assert connection.execute(
            "SELECT status,budget_checkpoint,budget_checkpoints FROM semantic_runs.learning_passes"
        ).fetchone() == ("budget_paused", checkpoint, [checkpoint])
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.capability_versions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_gap_assessments"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_next_runs"
        ).fetchone() == (0,)
    data = {
        "database": database,
        "instant": instant.isoformat(),
        "principal": reader.model_dump(mode="json"),
        "goal_id": goal.goal_id,
        "frontier": frontier.model_dump(mode="json"),
        "seed": seed.model_dump(mode="json"),
        "outcome": paused.model_dump(mode="json"),
        "refresh_id": refresh.refresh_id,
        "checkpoint": checkpoint,
        "account": account,
    }

    def cold(label):
        inputs = tmp_path / (label + ".json")
        inputs.write_text(json.dumps(data))
        result = subprocess.run(
            [sys.executable, "-m", "tests.support.native_learning_checkpoint_cold", str(inputs)],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
        )
        proof = json.loads(result.stdout.splitlines()[-1])
        assert proof["passed"] and proof["providers"] == 0 and proof["unchanged_scopes"] >= 140
        record_property(label, json.dumps(proof))

    cold("native_phase_paused_cold")
    # A fresh runtime may resume only by this explicit second scripted contact.
    frozen_clock = FrozenClock(instant)
    states = PostgresObjectLocalStateStore(app.connect, clock=frozen_clock)
    restarted = PostgresScientificLearningLoop(
        app.connect,
        provider,
        states,
        PostgresLearningStateWriter(app.connect, states, clock=frozen_clock),
        PostgresInvestigationStore(app.connect, clock=frozen_clock),
        clock=frozen_clock,
    )
    session = coordinator.pending(reader, goal_ids=(goal.goal_id,))
    clock[0] = 0
    try:
        with patch("fyralis.providers.codex_cli.monotonic", side_effect=lambda: clock[0]):
            completed = restarted.run_pass_with_tools(
                frontier, seed, resume_budget_paused=True, goal_reasoning=session
            )
        assert completed.status == "completed" and completed.provider_sessions == 2
        assert session.completed and len(contacts) == 2
        next_id = session.result[0]["next"]["run_id"]
    finally:
        session.close()
    assessed = app.goal_gaps.inspect_refresh(reader, goal.goal_id, refresh.refresh_id)
    gap = app.goal_gaps._store.get_assessment(reader, assessed.assessment_id)
    with app.connect() as connection:
        capabilities = [
            row[0]
            for row in connection.execute(
                "SELECT record FROM semantic_runs.capability_versions "
                "ORDER BY capability_id,version"
            )
        ]
    assert len(capabilities) == 1 and goal_model.requests == []
    data.update(
        outcome=completed.model_dump(mode="json"),
        assessment_id=assessed.assessment_id,
        next_id=next_id,
        capabilities=capabilities,
        gap_answer=gap.released.answer.model_dump(mode="json"),
        next_answer=app.goal_next.read(reader, goal.goal_id, next_id).answer.model_dump(
            mode="json"
        ),
    )
    cold("native_phase_resumed_cold")
