"""Canonical Goal intent survives real native phase references without person substitution."""

import asyncio
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.goal_reasoning import GoalReasoningCoordinator
from fyralis.foundation import FrozenClock, TenantId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis_evaluation.goals.gap_cases import gap_config
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.providers.test_goal_gap_answer import answer, metadata
from tests.providers.test_native_goal_hardening import VisibleView
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.answer_basis import authored_answer
from tests.support.app_identity_ingestion import NoModel
from tests.support.native_mcp import client


@pytest.mark.parametrize("mistake", ["unknown", "wrong_kind", "cross_scope"])
def test_native_gap_next_preserves_canonical_person_without_reselection_and_cold(
    connection_factory, tenant, instant, monkeypatch, tmp_path, record_property, mistake
):
    viewer = principal(tenant)
    grants, sessions, receipts, authored = [], [], [], []
    config = gap_config().model_copy(update={"bootstrap_max_characters": 60_000})
    app = compose_runtime(
        connection_factory,
        NoModel(),
        goal_gap_config=config,
        clock=FrozenClock(instant),
        goal_declaration_authorizer=lambda p, o: GoalDeclarationGrant(actor_object_id=grants[0]),
        goal_gap_authorizer=lambda p, g: True,
        goal_gap_reader_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
    )
    company = register_object(app.objects, tenant, "Rook", "company", kind=ObjectKind.ORGANIZATION)
    document = register_object(app.objects, tenant, "Atlas readiness", "document")
    alex = register_object(app.objects, tenant, "Alex", "alex", kind=ObjectKind.PERSON)
    anne = register_object(app.objects, tenant, "Anne Baker", "anne", kind=ObjectKind.PERSON)
    foreign = register_object(
        app.objects, TenantId("another-company"), "Alex", "foreign", kind=ObjectKind.PERSON
    )
    grants.append(anne.object_id)
    profile = commit_evidence(
        app.evidence,
        tenant,
        source="identity-profile",
        item="alex",
        content="Alex identity profile.",
    )
    with connection_factory() as connection:
        connection.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(alex.object_id), [str(profile.evidence_id)]),
        )
    source = commit_evidence(
        app.evidence,
        tenant,
        source="readiness-paper",
        item="1",
        content="Atlas readiness: Alex leads Atlas certificate coordination at Rook. "
        "The certificate is unissued "
        "and its issuance date is unknown. The reported back-test cost is 275 MB per evaluation.",
    )
    # The selected Goal, not this document's bindings, owns the known Alex identity.
    bind_objects(app.objects, source, (document,), viewer)
    declaration = app.goal_declarations.create(
        viewer,
        CreateGoalRequest(
            command_id="identity-goal",
            owner_object_id=company.object_id,
            desired_state="Launch Atlas once its required certificate is issued.",
            grounded_object_ids=(alex.object_id, document.object_id),
        ),
    )
    goal = declaration.goal
    with connection_factory() as connection:
        bound = connection.execute(
            "SELECT object_id FROM objects.current_evidence_bindings binding JOIN "
            "objects.evidence_binding_objects object USING(tenant_id,binding_id) "
            "WHERE binding.evidence_id=%s",
            (source.evidence_id,),
        ).fetchall()
    assert bound == [(str(document.object_id),)]

    def forbidden(*args, **kwargs):
        raise AssertionError("No model/company provider or extra repair conversation")

    def driver(command, prompt, workspace, timeout, environment, abort):
        sessions.append(True)
        assert len(sessions) == 1

        async def actor():
            async with client(command, environment) as sdk:
                view = VisibleView()
                packet = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
                view.merge(packet)
                packet = (
                    await sdk.call_tool(
                        "search_goal_reasoning",
                        {"questions": ["Atlas certificate coordination Alex 275 MB"]},
                    )
                ).structured_content
                view.merge(packet)
                objects = view.catalog["objects"].values()
                old_alex = next(row["handle"] for row in objects if row["canonical_name"] == "Alex")
                old_company = next(
                    row["handle"] for row in objects if row["canonical_name"] == "Rook"
                )
                wrong_kind = next(
                    row["handle"] for row in objects if row["canonical_name"] == "Atlas readiness"
                )
                originals = {}
                for card in packet["original_sources"]:
                    token, original = card["continuation"], ""
                    while token is not None:
                        page = (
                            await sdk.call_tool(
                                "read_goal_source",
                                {
                                    "source": card["handle"],
                                    "continuation": token,
                                },
                            )
                        ).structured_content
                        original += page["content"]
                        token = page["continuation"]
                    originals[card["handle"]] = original
                basis = next(handle for handle, text in originals.items() if "275 MB" in text)
                assert "Alex leads" in originals[basis]
                gap = metadata()
                gap.update(
                    supporting_inquiries=[],
                    next_review_at=None,
                    review_reason=None,
                    review_basis_evidence=[],
                )
                gap["brief"].update(
                    position="The certificate is unissued; timing is unknown.",
                    basis_evidence=[basis],
                )
                gap["conditions"][0].update(
                    status="unknown",
                    summary="The certificate is unissued; timing is unknown.",
                    basis_evidence=[basis],
                    interventions=[
                        {
                            "person": old_alex,
                            "kind": "confirm",
                            "reason": "Alex leads Atlas certificate coordination.",
                            "action": "Confirm the issuer's expected date.",
                            "intended_effect": "Resolve certificate timing; do not invent a date.",
                            "priority": "uncertain",
                            "priority_reason": "No date is established.",
                            "basis_evidence": [basis],
                        }
                    ],
                )
                call = answer(gap)["calls"][0]
                call["segments"] = [
                    {
                        "text": "The certificate is unissued and its issuance date is unknown. "
                        "Alex leads coordination; reported back-test cost is 275 MB "
                        "per evaluation.",
                        "factual": True,
                        "citation_handles": [basis],
                        "state_entry_version_ids": [],
                    }
                ]
                mistaken = copy.deepcopy(call)
                mistaken["goal_gap"]["conditions"][0]["interventions"][0]["person"] = {
                    "unknown": "unissued-person",
                    "wrong_kind": wrong_kind,
                    "cross_scope": str(foreign.object_id),
                }[mistake]
                denied = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {
                            "result": authored_answer({"calls": [mistaken]}, view.schema),
                        },
                    )
                ).structured_content
                assert denied["status"] == "rejected", denied
                assert denied["reference_issue"]["kind"] == "Person", denied
                assert any(
                    row["handle"] == old_alex and row["canonical_name"] == "Alex"
                    for row in denied["reference_issue"]["eligible_references"]
                ), denied
                packet = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {
                            "result": authored_answer({"calls": [call]}, view.schema),
                        },
                    )
                ).structured_content
                assert packet["status"] == "pending", packet
                view.merge(packet)
                assert "goal_next_context" in view.context
                # Keep authored identity and source pointers. No Next Search/read or
                # selecting a convenient current Person is permitted in this actor.
                call.pop("goal_gap")
                call["segments"] = [
                    {
                        "text": "Proposed next question.",
                        "factual": False,
                        "citation_handles": [],
                        "state_entry_version_ids": [],
                    }
                ]
                call["goal_next"] = {
                    "status": "ready",
                    "recommendation": {
                        "type": "question",
                        "purpose": "factual",
                        "question": "When does Alex expect the Atlas certificate to be issued?",
                        "rationale": "Alex leads coordination; the date remains unknown. Reported "
                        "back-test cost is 275 MB per evaluation.",
                        "materiality": "Issuance is a launch prerequisite.",
                        "resolution_need": "Original issuer timing confirmation.",
                        "focus_objects": [old_company, old_alex],
                        "basis_evidence": [basis],
                        "reuse_investigation_id": None,
                        "novelty_reason": "No equivalent inquiry issued.",
                        "decision_request": None,
                    },
                }
                authored.append(
                    {"alex": old_alex, "company": old_company, "next": copy.deepcopy(call)}
                )
                if mistake == "unknown":
                    with connection_factory() as connection:
                        connection.execute(
                            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                            "WHERE evidence_id=%s",
                            (profile.evidence_id,),
                        )
                    try:
                        denied = (
                            await sdk.call_tool(
                                "submit_goal_reasoning",
                                {
                                    "result": authored_answer({"calls": [call]}, view.schema),
                                },
                            )
                        ).structured_content
                        assert denied["status"] == "rejected", denied
                    finally:
                        with connection_factory() as connection:
                            connection.execute(
                                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
                                "WHERE evidence_id=%s",
                                (profile.evidence_id,),
                            )
                final = (
                    await sdk.call_tool(
                        "submit_goal_reasoning",
                        {
                            "result": authored_answer({"calls": [call]}, view.schema),
                        },
                    )
                ).structured_content
                assert final["status"] == "completed", final

        asyncio.run(asyncio.wait_for(actor(), timeout=30))
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"),
        runner=forbidden,
        tool_runner=driver,
        mcp_tool_result_sink=receipts.append,
    )
    refresh = app.goal_gaps.request_refresh(viewer, goal.goal_id, "identity-continuity")
    coordinator = GoalReasoningCoordinator(
        provider, app.answering, app.semantic_loop, app.goal_gaps, app.goal_next
    )
    session = coordinator.pending(viewer, goal_ids=(goal.goal_id,))
    try:
        coordinator.run_session(session)
        assert session.completed
        next_id = session.result[0]["next"]["run_id"]
    finally:
        session.close()
    gap = app.goal_gaps._store.get_assessment(
        viewer,
        app.goal_gaps.inspect_refresh(viewer, goal.goal_id, refresh.refresh_id).assessment_id,
    )
    nxt = app.goal_next.read(viewer, goal.goal_id, next_id)
    gap_ids = {item.handle: item.object_id for item in gap.released.receipt.inputs.exposure.objects}
    next_row = app.goal_next._store.get(viewer, run_id=next_id)
    released_next = app.goal_next._store.released(next_row)
    next_ids = {
        item.handle: item.object_id
        for item in released_next.released.receipt.inputs.exposure.objects
    }
    assert (
        gap_ids[gap.released.answer.goal_gap.conditions[0].interventions[0].person]
        == alex.object_id
    )
    focus = {next_ids[handle] for handle in nxt.answer.goal_next.recommendation.focus_objects}
    assert focus == {
        company.object_id,
        alex.object_id,
    }
    assert anne.object_id not in focus
    person = gap.released.answer.goal_gap.conditions[0].interventions[0].person
    assert person.token == authored[0]["alex"]
    assert (
        next(handle.token for handle, object_id in next_ids.items() if object_id == alex.object_id)
        != authored[0]["alex"]
    )
    assert "unknown" in nxt.answer.goal_next.recommendation.rationale
    assert "275 MB" in nxt.answer.goal_next.recommendation.rationale
    results = [event for event in receipts if event.get("event") == "learning_tool_result"]
    transition = next(
        i
        for i, event in enumerate(results)
        if event.get("tool") == ("submit_goal_reasoning") and event["result"]["status"] == "pending"
    )
    assert all(event["tool"] == "submit_goal_reasoning" for event in results[transition + 1 :])
    record_property(
        "canonical_identity_preserved",
        json.dumps(
            {
                "focus": sorted(focus),
                "alex": alex.object_id,
                "not_substituted": anne.object_id,
            }
        ),
    )
    with connection_factory() as connection:
        dsn = connection.info.dsn
    data = tmp_path / "identity-cold.json"
    data.write_text(
        json.dumps(
            {
                "dsn": dsn,
                "principal": viewer.model_dump(mode="json"),
                "goal_id": goal.goal_id,
                "refresh_id": refresh.refresh_id,
                "assessment_id": gap.assessment_id,
                "next_id": next_id,
                "gap_answer": gap.released.answer.model_dump(mode="json"),
                "next_answer": nxt.answer.model_dump(mode="json"),
                "alex": str(alex.object_id),
                "anne": str(anne.object_id),
                "focus": sorted(focus),
            }
        )
    )
    code = """import json,sys,psycopg
from pathlib import Path
from fyralis.app import compose_runtime
from fyralis.foundation import PrincipalContext
from scripts.qualify_learning_saved_flow import ReplayCursor,SQL_PROOF,fingerprints
data=json.loads(Path(sys.argv[1]).read_text())
def connect():return psycopg.connect(data['dsn'],cursor_factory=ReplayCursor)
class NoModel:
 def __getattr__(self,name):
  def fail(*a,**k):raise AssertionError('No cold provider:'+name)
  return fail
app=compose_runtime(connect,NoModel(),goal_gap_authorizer=lambda p,g:True,
 goal_gap_reader_authorizer=lambda p,g:True,goal_next_authorizer=lambda p,g:True)
principal=PrincipalContext.model_validate_json(json.dumps(data['principal']))
before=fingerprints(connect)
gap=app.goal_gaps.run_refresh(principal,data['refresh_id'])
assert gap.status=='completed' and gap.assessment_id==data['assessment_id']
stored=app.goal_gaps._store.get_assessment(principal,data['assessment_id'])
assert stored.released.answer.model_dump(mode='json')==data['gap_answer']
gapids={item.handle:item.object_id for item in stored.released.receipt.inputs.exposure.objects}
assert gapids[stored.released.answer.goal_gap.conditions[0].interventions[0].person]==data['alex']
nxt=app.goal_next.read(principal,data['goal_id'],data['next_id'])
assert nxt.answer.model_dump(mode='json')==data['next_answer']
row=app.goal_next._store.get(principal,run_id=data['next_id'])
released=app.goal_next._store.released(row)
ids={item.handle:item.object_id for item in released.released.receipt.inputs.exposure.objects}
focus=sorted(ids[handle] for handle in nxt.answer.goal_next.recommendation.focus_objects)
assert focus==data['focus'] and data['alex'] in focus and data['anne'] not in focus
assert fingerprints(connect)==before and SQL_PROOF.get('write_attempts',0)==0
print(json.dumps({'passed':True,'providers':0,'writes':0,'unchanged_scopes':len(before),'focus':focus}))
"""
    cold = subprocess.run(
        [sys.executable, "-c", code, str(data)],
        check=True,
        capture_output=True,
        text=True,
        timeout=40,
        env={**os.environ, "PYTHONPATH": "src:.", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    proof = json.loads(cold.stdout.splitlines()[-1])
    assert proof["passed"] and proof["providers"] == proof["writes"] == 0
    assert proof["unchanged_scopes"] >= 140
    record_property("goal_identity_cold", json.dumps(proof))
