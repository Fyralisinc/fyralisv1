"""The complete correction loop crosses actual CLI packets and native tool publication."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.answering import GoalNextDenied
from scripts.serve_company_preview import AskCalls
from tests.product import test_goal_ask_correction_loop as journey
from tests.support.pilot_cli_journey import WireAuthor, environment


def test_current_cli_goal_ask_source_correction_reassessment_and_recovery(
    connection_factory,
    tenant,
    instant,
    postgres_database_url,
    tmp_path,
    monkeypatch,
    record_property,
):
    actors, scenes, product_replies = [], [], []

    def dispatch(*args, **kwargs):
        # Only the emitted CLI prompt selects its author; the dispatcher has no
        # semantic turn, prepared DTO, source store or runtime object access.
        prompt = args[1]
        actor = actors[1] if "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n" in prompt else actors[0]
        completed = actor.transport(*args, **kwargs)
        if "QUESTION_RECORDS_JSON\n" in prompt:
            command = args[0]
            product_replies.append(
                json.loads(Path(command[command.index("--output-last-message") + 1]).read_text())
            )
        return completed

    # Prove Search before assessment, then reuse saved assessment originals in
    # the complete correction journey. These are finite scripted CLI contacts.
    ledger = AskCalls(tmp_path / "wire-calls", calls=18, runner=dispatch)

    def build(*args, **kwargs):
        scene = environment(*args, **kwargs, ledger=ledger)
        actors.extend((scene.model, scene.identity))
        scenes.append(scene)
        # The real initial state has Goal intent but no saved assessment. Exercise
        # its Search through authenticated Product HTTP before the main journey.
        origin = "http://127.0.0.1:5269"
        browser = scene.browser(origin)
        status, headers, raw = journey.invoke(
            browser,
            method="POST",
            path="/session",
            headers=(
                (b"origin", origin.encode()),
                (b"authorization", ("Bearer " + journey.SECRET).encode()),
            ),
        )
        assert status == 201
        safe = (
            (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
            (b"origin", origin.encode()),
            (b"x-fyralis-csrf", json.loads(raw)["csrf_token"].encode()),
            (b"content-type", b"application/json"),
        )
        initial = asyncio.run(
            journey.ask(
                browser,
                safe,
                {
                    "request_id": "before-first-assessment",
                    "question": journey.QUESTION,
                    "message_text": journey.QUESTION,
                    "goal_id": scene.goal.goal_id,
                    "goal_version_id": scene.goal.version_id,
                },
            )
        )
        assert "Mara must confirm scope" in initial["segments"][0]["text"]
        assert initial["segments"][0]["citations"]
        assert scene.model.calls == len(scene.model.packets) == 2
        return scene

    monkeypatch.setattr(journey, "environment", build)
    try:
        # Reuse the unchanged native journey assertions and its separate-process
        # cold read. Its old semantic actor is replaced only for this new case.
        journey.test_goal_ask_source_report_reassessment_and_access_recovery(
            connection_factory,
            tenant,
            instant,
            postgres_database_url,
            tmp_path,
        )
        assert len(scenes) == 1
        model, source = actors
        assert all(isinstance(actor, WireAuthor) for actor in actors)
        assert [phase["condition"] for phase in model.phases if phase["kind"] == "gap"] == [
            "unknown",
            "satisfied",
            "unknown",
        ]
        assert len([phase for phase in model.phases if phase["kind"] == "next"]) == 3
        assert len(source.phases) == source.calls == 2
        assert all(phase["result"]["settled"] for phase in source.phases)
        assert len(model.packets) == 7 and all(row["kind"] == "product" for row in model.packets)
        assert [reply["calls"][0]["tool"] for reply in product_replies] == [
            "search_memory",
            "answer",
            "answer",
            "answer",
            "answer",
            "answer",
            "answer",
        ]
        assert product_replies[0]["calls"][0]["questions"] == ["Atlas scope confirmation"]
        first_product = model.packets[0]["packet"]
        assert all(
            row["signal_type"] == "human_goal_declaration.event.content"
            for row in first_product["record_catalog"]["evidence"]
        )
        assert any(
            "Mara must confirm scope" in row["content"]
            for row in model.packets[1]["packet"]["record_catalog"]["evidence"]
        )
        saved_product = model.packets[2]["packet"]
        assert {record["kind"] for record in saved_product["goal_saved_context"]["records"]} == {
            "assessment",
            "next",
        }
        assert any(
            "Mara must confirm scope" in row["content"]
            for row in saved_product["record_catalog"]["evidence"]
        )
        assert len(source.packets) == 2 and all(row["kind"] == "source" for row in source.packets)
        scene = scenes[0]
        assert len(scene.recovery) == 2
        lost_response = scene.recovery[0]
        assert lost_response["fault_reached"]
        assert lost_response["durable_complete"] and lost_response["routes_published"]
        assert lost_response["fresh_runner_replay"]["replayed"]
        assert lost_response["provider_contacts_during_replay"] == 0
        assert "Controlled lost source-publication acknowledgement" in lost_response["failure"]
        gap = scene.runtime.goal_gaps.get(scene.viewer, scene.goal.goal_id).current_gap
        with connection_factory() as connection:
            rows = connection.execute(
                "SELECT run_id FROM semantic_runs.goal_next_runs WHERE tenant_id=%s "
                "AND goal_id=%s AND frozen->'command'->>'expected_gap_assessment_id'=%s",
                (tenant, scene.goal.goal_id, gap.assessment_id),
            ).fetchall()
        assert len(rows) == 1
        next_id = rows[0][0]
        nxt = scene.runtime.goal_next.read(scene.viewer, scene.goal.goal_id, next_id)
        assert nxt.status == "completed" and nxt.answer.goal_next.recommendation.type == "question"
        completed = json.loads((tmp_path / "complete-loop.json").read_text())
        source_id = completed["final_question"]["segments"][0]["citations"][0]["evidence_id"]
        calls = (model.calls, source.calls)
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                "WHERE tenant_id=%s AND evidence_id=%s",
                (tenant, source_id),
            )
        try:
            with pytest.raises(GoalNextDenied):
                scene.runtime.goal_next.read(scene.viewer, scene.goal.goal_id, next_id)
        finally:
            with connection_factory() as connection:
                connection.execute(
                    "UPDATE evidence.items SET access_compartments='{}' "
                    "WHERE tenant_id=%s AND evidence_id=%s",
                    (tenant, source_id),
                )
        assert (
            scene.runtime.goal_next.read(
                scene.viewer,
                scene.goal.goal_id,
                next_id,
            ).answer
            == nxt.answer
        )
        assert (model.calls, source.calls) == calls
        seed = {
            "dsn": postgres_database_url,
            "tenant": str(tenant),
            "now": instant.isoformat(),
            "saved": scene.saved,
            "next_id": next_id,
            "next_answer": nxt.answer.model_dump(mode="json"),
        }
        seed_path = tmp_path / "cold-next.json"
        seed_path.write_text(json.dumps(seed))
        script = """
import json,sys,psycopg
from pathlib import Path
from datetime import datetime
from fyralis.foundation import TenantId
from tests.support.pilot_cli_journey import environment
d=json.loads(Path(sys.argv[1]).read_text())
connect=lambda:psycopg.connect(d['dsn'],options='-c default_transaction_read_only=on')
scene=environment(connect,TenantId(d['tenant']),datetime.fromisoformat(d['now']),
                  saved=d['saved'],disabled=True)
before=scene.protected()
nxt=scene.runtime.goal_next.read(scene.viewer,scene.goal.goal_id,d['next_id'])
assert nxt.answer.model_dump(mode='json')==d['next_answer']
assert scene.model.calls==scene.identity.calls==0 and scene.protected()==before
print(json.dumps({'providers':0,'writes':0,'exact_next':True,'sql_readonly':True}))
"""
        cold = subprocess.run(
            [sys.executable, "-c", script, str(seed_path)],
            check=True,
            capture_output=True,
            text=True,
            timeout=45,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        cold_next = json.loads(cold.stdout)
        assert cold_next["exact_next"] and cold_next["providers"] == cold_next["writes"] == 0
        usage = json.loads((tmp_path / "wire-calls/usage.json").read_text())
        assert model.calls + source.calls == 12 and len(model.route_calls) == 6
        assert usage["physical_calls"] == model.calls + source.calls + len(model.route_calls) == 18
        assert usage["in_flight_calls"] == usage["unknown_input_calls"] == 0
        receipt = {
            "scripted_cli_contacts": usage["physical_calls"],
            "initial_search_contacts": 1,
            "initial_view_contains_intent_only": True,
            "preassessment_product_packets": 2,
            "saved_journey_product_packets": 5,
            "saved_assessment_reuses_original_without_search": True,
            "real_model_calls": 0,
            "actual_product_packets": len(model.packets),
            "actual_atomic_source_packets": len(source.packets),
            "actual_goal_mcp_gap_next_sessions": 3,
            "gap_conditions": ["unknown", "satisfied", "unknown"],
            "learning_calls": 0,
            "llm_reviewers": 0,
            "journey_receipt": "complete-loop.json",
            "source_recovery_boundary": "post_commit_response_delivery",
            "source_recovery_receipt": "native-source-recovery.json",
            "cold_next": cold_next,
        }
        (tmp_path / "wire-proof.json").write_text(json.dumps(receipt, indent=2))
        record_property("full_cli_journey", json.dumps(receipt))
    finally:
        if scenes:
            (tmp_path / "native-source-recovery.json").write_text(
                json.dumps(scenes[0].recovery, indent=2)
            )
        ledger.close()
