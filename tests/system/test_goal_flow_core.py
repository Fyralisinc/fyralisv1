"""One wire-only Goal handoff/correction → saved-assessment Ask → recovery journey.

Actors consume only emitted CLI/MCP records. The fixture controller owns seeding,
canonical oracles and temporary source access withdrawal; no live model is used.
"""

import asyncio
import copy
import json
import os
import subprocess
import sys

import pytest

from fyralis.answering import GoalNextDenied
from scripts.serve_company_preview import AskCalls
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_unified_ask import ask, request
from tests.retrieval.conftest import bind_objects, commit_evidence
from tests.support import pilot_cli_journey as wire
from tests.support.answer_basis import authored_answer
from tests.support.goal_ask_correction_loop import SECRET
from tests.support.goal_context_pages import collect_context
from tests.support.native_mcp import client

WITNESS = (
    "Rook Atlas core-handoff witness: Mara's dated scope confirmation remains "
    "unrecorded; no launch is recorded."
)
UNCITED = (
    "Rook Atlas scope core-uncited dependency: no reviewer acceptance or launch "
    "approval is recorded."
)


BASE_AUTHOR = wire.WireAuthor


class CoreWireAuthor(BASE_AUTHOR):
    """Only actual wire packets are available to this controlled author."""

    @staticmethod
    def product(packet):
        saved = packet["goal_saved_context"]
        assert {record["kind"] for record in saved["records"]} == {"assessment", "next"}
        assert all(record["freshness"] == "current" for record in saved["records"])
        assert "Scope confirmation remains unknown" in next(
            record["text"] for record in saved["records"] if record["kind"] == "assessment"
        )
        assert "dated scope confirmation" in next(
            record["text"] for record in saved["records"] if record["kind"] == "next"
        )
        original = next(
            row
            for row in packet["record_catalog"]["evidence"]
            if "core-handoff witness" in row.get("content", "")
        )
        result = BASE_AUTHOR.product(packet)
        result["calls"][0]["segments"] = [
            {
                "text": "The saved assessment keeps scope confirmation unknown. "
                "Ask Mara for dated scope confirmation before treating launch readiness "
                "as established; no launch is recorded.",
                "factual": True,
                "basis": [original["handle"]],
            }
        ]
        return result

    async def goals(self, command, environment):
        async with client(command, environment) as sdk:
            view = wire.VisibleView()
            packet = await collect_context(
                sdk, (await sdk.call_tool("read_goal_reasoning", {})).structured_content, view
            )
            packet = await collect_context(
                sdk,
                (
                    await sdk.call_tool(
                        "search_goal_reasoning",
                        {
                            "questions": ["Rook Atlas scope confirmation"],
                        },
                    )
                ).structured_content,
                view,
            )
            known = {}
            for card in packet["original_sources"]:
                page = (
                    await sdk.call_tool(
                        "read_goal_source",
                        {
                            "source": card["handle"],
                        },
                    )
                ).structured_content
                assert page.get("status") != "rejected", page
                text = page["content"]
                while page["continuation"] is not None:
                    page = (
                        await sdk.call_tool(
                            "read_goal_source",
                            {
                                "source": page["handle"],
                                "continuation": page["continuation"],
                            },
                        )
                    ).structured_content
                    text += page["content"]
                known[page["handle"]] = text
            basis = next(
                handle for handle, text in known.items() if "Mara must confirm scope" in text
            )
            old_witness = next(
                handle for handle, text in known.items() if "core-handoff witness" in text
            )
            assert any("core-uncited dependency" in text for text in known.values())
            mara = next(
                row["handle"]
                for row in view.context["eligible_intervention_people"]
                if row["name"] == "Mara"
            )
            owner = next(
                row["handle"]
                for row in view.catalog["objects"].values()
                if row["canonical_name"] == "Rook"
            )
            wrong_person = mara[:-1] + ("0" if mara[-1] != "0" else "1")
            draft = {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": known[basis],
                                "factual": True,
                                "basis": [basis],
                            }
                        ],
                        "coverage_statement": "Dated source reports; no launch established.",
                        "goal_gap": {
                            "brief": {
                                "title": "Launch Atlas",
                                "position": "Scope confirmation remains unknown; no launch is recorded.",
                                "basis_evidence": [basis],
                            },
                            "conditions": [
                                {
                                    "label": "Scope confirmation",
                                    "summary": "Scope confirmation remains unknown.",
                                    "status": "unknown",
                                    "basis_evidence": [basis],
                                    "interventions": [
                                        {
                                            "person": wrong_person,
                                            "kind": "confirm",
                                            "reason": "The source requires Mara's confirmation.",
                                            "action": "Confirm dated Atlas scope.",
                                            "intended_effect": "Resolve the scope input to launch readiness.",
                                            "priority": "next",
                                            "priority_reason": "Scope is unknown.",
                                            "basis_evidence": [basis],
                                        }
                                    ],
                                },
                                {
                                    "label": "Launch observation",
                                    "summary": "No launch is recorded.",
                                    "status": "unknown",
                                    "basis_evidence": [basis],
                                    "interventions": [],
                                },
                            ],
                            "supporting_inquiries": [],
                            "next_review_at": None,
                            "review_reason": None,
                            "review_basis_evidence": [],
                        },
                    }
                ]
            }
            original_draft = copy.deepcopy(draft)
            rejected = (
                await sdk.call_tool(
                    "submit_goal_reasoning",
                    {
                        "result": draft,
                    },
                )
            ).structured_content
            assert rejected["status"] == "rejected", rejected
            repair = rejected["reference_correction"]
            assert repair["invalid_reference"] == wrong_person
            choice = next(row["choice"] for row in repair["choices"] if row["handle"] == mara)
            repaired = (
                await sdk.call_tool(
                    "correct_goal_reasoning",
                    {
                        "choice": choice,
                    },
                )
            ).structured_content
            assert repaired["status"] == "pending", repaired
            assert draft == original_draft, "Client proposal was mutated in place"
            self.phases.append(
                {
                    "kind": "gap",
                    "rejected": rejected,
                    "repaired": repaired,
                    "original_draft": original_draft,
                }
            )
            await collect_context(sdk, repaired, view)
            assert view.context["goal_next_context"]
            # This source was read but not cited by Gap. Its old choice is retained in
            # model memory while the fresh Next catalog does not contain the original.
            assert old_witness not in view.catalog["evidence"]
            assert not any(
                "core-handoff-witness" in json.dumps(row)
                for row in view.catalog["evidence"].values()
            )
            next_result = (
                await sdk.call_tool(
                    "submit_goal_reasoning",
                    {
                        "result": authored_answer(
                            {
                                "calls": [
                                    {
                                        "tool": "answer",
                                        "segments": [
                                            {
                                                "text": known[old_witness],
                                                "factual": True,
                                                "basis": [old_witness],
                                            }
                                        ],
                                        "coverage_statement": "Scope confirmation and launch remain unrecorded.",
                                        "goal_next": {
                                            "status": "ready",
                                            "recommendation": {
                                                "type": "question",
                                                "purpose": "factual",
                                                "question": "Where is Mara's dated scope confirmation for Atlas?",
                                                "rationale": "Dated scope confirmation remains unrecorded.",
                                                "materiality": "Scope confirmation changes launch readiness.",
                                                "resolution_need": "An original dated scope confirmation.",
                                                "focus_objects": [owner],
                                                "basis_evidence": [old_witness],
                                                "reuse_investigation_id": None,
                                                "novelty_reason": "No equivalent issued inquiry.",
                                                "decision_request": None,
                                            },
                                        },
                                    }
                                ],
                            },
                            view.schema,
                        )
                    },
                )
            ).structured_content
            assert next_result["status"] == "completed", next_result
            self.phases.append(
                {
                    "kind": "next",
                    "result": next_result,
                    "old_witness": old_witness,
                    "no_explicit_read_after_handoff": True,
                }
            )
            return {}


def test_goal_handoff_correction_saved_assessment_ask_and_recovery(
    connection_factory,
    tenant,
    instant,
    postgres_database_url,
    tmp_path,
    monkeypatch,
    record_property,
):
    actors = []

    def dispatch(*args, **kwargs):
        return actors[0].transport(*args, **kwargs)

    ledger = AskCalls(tmp_path / "calls", calls=3, runner=dispatch)
    monkeypatch.setattr(wire, "WireAuthor", CoreWireAuthor)
    scene = wire.environment(connection_factory, tenant, instant, ledger=ledger)
    actors.extend((scene.model, scene.identity))
    owner = scene.runtime.objects.get(tenant, scene.saved["owner_id"], scene.viewer)
    actor = scene.runtime.objects.get(tenant, scene.saved["actor_id"], scene.viewer)
    extras = []
    for item, content, mentioned in (
        ("core-handoff-witness", WITNESS, (owner, actor)),
        ("core-uncited", UNCITED, (owner,)),
    ):
        evidence = commit_evidence(
            scene.runtime.evidence, tenant, source="core-flow-scope", item=item, content=content
        )
        bind_objects(scene.runtime.objects, evidence, mentioned, scene.viewer)
        extras.append(evidence)
    untouched = scene.protected()
    origin = "http://127.0.0.1:5271"
    app = scene.browser(origin)
    code, headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=(
            (b"origin", origin.encode()),
            (b"authorization", ("Bearer " + SECRET).encode()),
        ),
    )
    assert code == 201
    safe = (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", origin.encode()),
        (b"x-fyralis-csrf", json.loads(raw)["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )
    receipts = {}

    async def journey():
        goal_path = "/goals/" + scene.goal.goal_id
        code, result = await request(
            app,
            safe,
            goal_path + "/brief/refresh",
            "POST",
            {
                "command_id": "goal-flow-core",
                "expected_goal_version_id": scene.goal.version_id,
            },
        )
        assert code == 200 and result["next_status"] == "completed", result
        code, focus = await request(app, safe, goal_path + "/focus")
        assert code == 200
        assert [row["label"] for row in focus["gap"]["conditions"]] == [
            "Scope confirmation",
            "Launch observation",
        ]
        intervention = focus["gap"]["conditions"][0]["interventions"][0]
        assert intervention["person_id"] == scene.saved["actor_id"]
        assert focus["gap"]["conditions"][1]["summary"] == "No launch is recorded."
        assert focus["latest_next"]["answer"]["goal_next"]["recommendation"]["type"] == "question"
        before_calls = scene.model.calls
        answer = await ask(
            app,
            safe,
            {
                "request_id": "core-saved-assessment-ask",
                "question": "Using the saved assessment and next step, what should I ask Mara "
                "and why? Do not refresh the Goal or start work.",
                "message_text": "Using the saved assessment and next step, what should I ask Mara "
                "and why? Do not refresh the Goal or start work.",
                "goal_id": scene.goal.goal_id,
                "goal_version_id": scene.goal.version_id,
            },
        )
        assert scene.model.calls == before_calls + 1
        assert "saved assessment keeps scope confirmation unknown" in answer["answer"]
        assert not answer.get("message_receipt", {}).get("report")
        calls = (scene.model.calls, scene.identity.calls)
        code, replay = await request(app, safe, "/ask/" + answer["conversation_id"])
        assert code == 200 and replay["segments"] == answer["segments"]
        assert (scene.model.calls, scene.identity.calls) == calls
        code, after = await request(app, safe, goal_path + "/focus")
        assert code == 200 and after["gap"]["assessment_id"] == focus["gap"]["assessment_id"]
        assert after["latest_next"]["run_id"] == focus["latest_next"]["run_id"]
        next_id = focus["latest_next"]["run_id"]
        cited = {
            citation["evidence_id"]
            for segment in answer["segments"]
            for citation in segment["citations"]
        }
        uncited = extras[1]
        assert uncited.evidence_id not in cited
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                "WHERE evidence_id=%s",
                (uncited.evidence_id,),
            )
        try:
            with pytest.raises(GoalNextDenied):
                scene.runtime.goal_next.read(scene.viewer, scene.goal.goal_id, next_id)
            code, hidden = await request(app, safe, "/ask/" + answer["conversation_id"])
            assert code == 422 and hidden == {"error": "answer_unavailable"}
        finally:
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments='{}' WHERE evidence_id=%s",
                    (uncited.evidence_id,),
                )
        code, restored = await request(app, safe, "/ask/" + answer["conversation_id"])
        assert code == 200 and restored["segments"] == answer["segments"]
        assert (scene.model.calls, scene.identity.calls) == calls
        receipts.update(
            goal=focus, answer=answer, next_id=next_id, uncited_dependency_withdrawal_denied=True
        )

    asyncio.run(journey())
    assert scene.protected() == untouched and scene.identity.calls == 0
    assert scene.model.calls == 2
    assert len(scene.model.phases) == 2 and len(scene.model.packets) == 1
    packet = scene.model.packets[0]
    assert packet["kind"] == "product" and packet["packet"]["goal_saved_context"]
    seed = {
        "dsn": postgres_database_url,
        "tenant": str(tenant),
        "now": instant.isoformat(),
        "saved": scene.saved,
        "goal": receipts["goal"],
        "answer": receipts["answer"],
    }
    source = tmp_path / "cold-input.json"
    source.write_text(json.dumps(seed))
    script = r"""
import json,sys,psycopg
from datetime import datetime
from pathlib import Path
from fyralis.foundation import TenantId
from tests.support.pilot_cli_journey import environment
from tests.product.test_unified_ask import request
import asyncio
seed=json.loads(Path(sys.argv[1]).read_text())
connect=lambda:psycopg.connect(seed['dsn'],options='-c default_transaction_read_only=on')
scene=environment(connect,TenantId(seed['tenant']),datetime.fromisoformat(seed['now']),
                  saved=seed['saved'],disabled=True)
with connect() as c: assert c.execute('SHOW transaction_read_only').fetchone()[0]=='on'
before=scene.protected()
gap=scene.runtime.goal_gaps.get(scene.viewer,scene.goal.goal_id,include_connections=False)
assert gap.current_gap.assessment_id==seed['goal']['gap']['assessment_id']
nxt=scene.runtime.goal_next.read(scene.viewer,scene.goal.goal_id,seed['goal']['latest_next']['run_id'])
assert nxt.answer.model_dump(mode='json')==seed['goal']['latest_next']['answer']
row=scene.runtime.answering.product_requests.read(scene.viewer,seed['answer']['conversation_id'])
answer=scene.runtime.answering.product_requests.answer(scene.runtime.answering,scene.viewer,row)
assert answer is not None
from fyralis.semantic_loop import strip_citations
projected=[]
for segment in answer.segments:
 issued=tuple(c.handle.token for c in segment.citations)
 text=strip_citations(segment.text,issued_references=issued)
 projected.append(segment.model_copy(update={'text':text}).model_dump(mode='json'))
assert projected==seed['answer']['segments']
assert scene.model.calls==scene.identity.calls==0 and scene.protected()==before
print(json.dumps({'exact_gap':True,'exact_next':True,'exact_ask':True,'providers':0,'writes':0,'sql_readonly':True}))
"""
    completed = subprocess.run(
        [sys.executable, "-c", script, str(source)],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    cold = json.loads(completed.stdout.splitlines()[-1])
    assert cold == {
        "exact_gap": True,
        "exact_next": True,
        "exact_ask": True,
        "providers": 0,
        "writes": 0,
        "sql_readonly": True,
    }
    usage = json.loads((tmp_path / "calls/usage.json").read_text())
    assert len(scene.model.route_calls) == 1
    assert usage["physical_calls"] == 3 and usage["unknown_input_calls"] == 0
    receipt = {
        "scripted_cli_contacts": 3,
        "real_model_calls": 0,
        "llm_reviewers": 0,
        "goal_reference_correction": True,
        "draft_siblings_preserved": True,
        "prior_uncited_original_used_without_explicit_reread": True,
        "ordinary_saved_assessment_ask": True,
        "saved_http_replay": True,
        "uncited_dependency_withdrawal_restoration": True,
        "cold": cold,
    }
    (tmp_path / "goal-flow-core.json").write_text(json.dumps(receipt, indent=2))
    record_property("goal_flow_core", json.dumps(receipt))
