"""One company, actual current transports, native writes and no physical model provider."""

import asyncio
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from fyralis.app.pilot_worker import PilotAutomationLoop
from fyralis.app.runtime_settings import AutomationSettings, RuntimeSettings, RuntimeSettingsService
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import ScientificLearningFrontierRequest, ScientificLearningSeedRequest
from fyralis.semantic_loop.errors import SemanticRunConflict
from scripts.serve_company_preview import AskCalls
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_unified_ask import ask, request
from tests.support import pilot_cli_journey as journey
from tests.support.native_mcp import LearningMaterialClient, client

LEARNED_QUESTION = "Is Atlas launch readiness established?"
RESOLUTION = "Original scope and launch-readiness confirmation."
ASK = "What is known about Atlas, and what should we verify next?"
BASE_AUTHOR = journey.WireAuthor


class ConnectedAuthor(BASE_AUTHOR):
    def run_learning_pass_with_tools(self, *args, **kwargs):
        return CodexCliProvider.run_learning_pass_with_tools(self, *args, **kwargs)

    def transport(self, command, prompt, workspace, timeout, **kwargs):
        if "CONTINUOUS LEARNING PASS" not in prompt:
            return super().transport(command, prompt, workspace, timeout, **kwargs)
        self.calls += 1
        assert not self.disabled, "Saved Learning recovery attempted another model contact"
        frontier = journey._packet(prompt, "FROZEN FRONTIER\n")
        self.packets.append({"kind": "learning", "packet": frontier})
        with ThreadPoolExecutor(max_workers=1) as process:
            process.submit(
                asyncio.run,
                self.learn(command, kwargs["child_environment"], frontier),
            ).result(timeout=timeout)
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        return self.finish_transport(command, {}, schema, kwargs)

    async def learn(self, command, environment, frontier):
        rows = frontier["frontier_entries"]
        assert rows and all(row["statement"] for row in rows)
        async with client(command, environment) as raw:
            sdk = LearningMaterialClient(raw, [])
            seed = {
                "hypothesis": LEARNED_QUESTION,
                "why_useful": "A scope report does not establish successful launch readiness.",
                "source_entry_version_ids": [r["entry_version_id"] for r in rows],
                "focus_object_ids": list(dict.fromkeys(r["object_id"] for r in rows)),
            }
            previous = next(
                (
                    i
                    for i in frontier["resumable_investigations"]
                    if i["question"] == LEARNED_QUESTION
                ),
                None,
            )
            if previous is not None:
                seed["resume_investigation_id"] = previous["investigation_id"]
            selected = await sdk.call_tool(
                "select_learning_questions", {"result": {"seeds": [seed]}}
            )
            packet = selected.structured_content
            assert not selected.is_error and packet.get("prepared_question"), packet
            view = packet["prepared_question"]
            seed = view["seed_id"]
            entries = []
            eligible = view["eligible_entry_version_ids"]
            for offset in range(0, len(eligible), 6):
                material = await sdk.call_tool(
                    "read_learning_material",
                    {
                        "seed_id": seed,
                        "entry_version_ids": eligible[offset : offset + 6],
                    },
                )
                assert not material.is_error, material
                entries.extend(material.structured_content["entries"])
            assert entries and any("Atlas" in row["statement"] for row in entries)
            reuse = None
            if view["inquiry"] is None:
                lookup = (
                    await sdk.call_tool(
                        "lookup_investigations",
                        {
                            "query": {
                                "seed_id": seed,
                                "question": LEARNED_QUESTION,
                                "resolution_need": RESOLUTION,
                            }
                        },
                    )
                ).structured_content
                items = lookup.get("items", [])
                reuse = next(
                    (
                        item
                        for item in items
                        if item["question"] == LEARNED_QUESTION
                        and item["resolution_need"] == RESOLUTION
                    ),
                    None,
                )
                assert not items or reuse is not None, lookup
            effect = {
                "decision": "investigation",
                "reason": "The reported scope is supported; actual launch readiness is unverified.",
                "observations": [{"entry_version_id": r["entry_version_id"]} for r in entries],
                "related_entry_version_ids": [],
                "next_needed": RESOLUTION,
            }
            if reuse is not None:
                effect["reuse_investigation_id"] = reuse["investigation_id"]
            elif view["inquiry"] is None:
                effect["novelty_reason"] = "The authorized lookup issued no equivalent inquiry."
            if "capability_review" in json.dumps(view["submission_schema"]):
                effect["capability_review"] = {
                    "disposition": "not_supported",
                    "reason": "A scope report does not demonstrate an executable capability.",
                    "observations": [{"entry_version_id": r["entry_version_id"]} for r in entries],
                    "capabilities": [],
                }
            # A real mistaken field must receive feedback, then the same meaning completes.
            rejected = await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": seed,
                    "explanation": effect["reason"],
                    "result": {**effect, "host_completion": True},
                },
            )
            assert rejected.structured_content["status"] == "rejected"
            accepted = await sdk.call_tool(
                "submit_learning_result",
                {
                    "seed_id": seed,
                    "explanation": effect["reason"],
                    "result": effect,
                },
            )
            assert accepted.structured_content["status"] == "accepted", accepted
            self.phases.append(
                {
                    "kind": "learning",
                    "material": entries,
                    "feedback": rejected.structured_content,
                    "accepted": accepted.structured_content,
                }
            )

    async def choose_next(self, sdk, view, recommendation):
        candidates = view.context["question_uncertainties"]
        inquiry = next(row for row in candidates if row["question"] == LEARNED_QUESTION)
        return {
            **recommendation,
            "question": LEARNED_QUESTION,
            "resolution_need": RESOLUTION,
            "reuse_investigation_id": inquiry["investigation_id"],
            "novelty_reason": None,
        }

    @staticmethod
    def product(packet):
        answer = BASE_AUTHOR.product(packet)
        if packet["CURRENT_USER_MESSAGE"] == ASK:
            saved = packet["goal_saved_context"]["records"]
            assert LEARNED_QUESTION in json.dumps([r for r in saved if r["kind"] == "next"])
            answer["calls"][0]["segments"].append(
                {
                    "text": "The next useful check is: " + LEARNED_QUESTION,
                    "factual": False,
                    "basis": [],
                }
            )
        return answer


def test_source_learning_goal_ask_share_one_native_company_and_recover(
    connection_factory,
    tenant,
    instant,
    tmp_path,
    monkeypatch,
    postgres_database_url,
):
    # The existing transport actor is extended; no seeded State or Learning outcome shortcut.
    monkeypatch.setattr(journey, "WireAuthor", ConnectedAuthor)
    settings = RuntimeSettingsService(
        tmp_path / "connected-settings.json",
        tenant,
        lambda _: True,
        defaults=RuntimeSettings(
            automation=AutomationSettings(
                enabled=True,
                run_work=False,
                learning_every_batches=1,
            )
        ),
    )
    actors = []

    def dispatch(*args, **kwargs):
        actor = actors[1] if "BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n" in args[1] else actors[0]
        return actor.transport(*args, **kwargs)

    ledger = AskCalls(tmp_path / "calls", calls=20, runner=dispatch)
    env = journey.environment(
        connection_factory,
        tenant,
        instant,
        runtime_settings=settings,
        ledger=ledger,
    )
    from fyralis.evidence import resolve_native_signal_type
    from fyralis.foundation import EvidenceId

    initial_source = env.runtime.evidence.get(
        tenant,
        EvidenceId(env.saved["source_id"]),
        env.viewer,
    )
    assert (
        resolve_native_signal_type(
            initial_source.candidate.source_instance_id,
            initial_source.candidate.attributes,
        )
        == "rook_fixture.slack.content"
    )
    actors.extend((env.model, env.identity))
    app, safe = _session(env)
    records = []
    automation = PilotAutomationLoop(
        env.runtime,
        env.viewer,
        settings.active.settings.automation,
        authorized=True,
        record=records.append,
    )
    assert automation.run_once()["learning"]["status"] == "not_due"

    async def exercise(number, report_text):
        report = await ask(
            app,
            safe,
            {
                "request_id": "connected-source-" + str(number),
                "question": report_text,
                "message_text": report_text,
                "goal_id": env.goal.goal_id,
                "goal_version_id": env.goal.version_id,
            },
        )
        assert report["message_receipt"]["report"]["status"] == "saved_for_processing", report

        def lost_ack(point):
            if point == "after_batch_receipt":
                raise RuntimeError("Controlled lost connected source acknowledgement")

        if number == 1:
            failed = env.maintenance(lost_ack).run_once(env.viewer, goal_ids=(env.goal.goal_id,))
            assert failed.status == "failed" and env.identity.calls == 1
        processed = env.maintenance().run_once(env.viewer, goal_ids=(env.goal.goal_id,))
        assert processed.status == "completed" and env.identity.calls == number, processed
        observed = {}
        recovered_batch_id = env.recovery[-1]["native_outcome"]["batch"]["batch_id"]
        for batch_id in processed.batch_ids or (recovered_batch_id,):
            batch = env.runtime.assimilation_batches.get_batch(tenant, batch_id)
            for update in batch.terminal_outcome.object_state_receipt.updates:
                state = env.runtime.object_states.load_version(
                    tenant,
                    env.viewer,
                    update.object_id,
                    update.state_version,
                )
                observed.update(
                    {
                        e.entry_version_id: e.statement
                        for e in state.active_entries
                        if e.formation_mode == "observed"
                    }
                )
        assert observed
        learned = automation.run_once()["learning"]
        assert learned["status"] == "completed", learned
        assert learned["through_batch_count"] == number and learned["seed_outcomes"]
        outcome = learned["seed_outcomes"][0]
        assert outcome["disposition"] == "investigation"
        with connection_factory() as connection:
            saved_effect = connection.execute(
                "SELECT response_json FROM semantic_runs.attempts WHERE tenant_id=%s "
                "AND semantic_run_id=%s AND status='completed' ORDER BY attempt_number DESC LIMIT 1",
                (tenant, outcome["seed_id"]),
            ).fetchone()[0]
            units = connection.execute(
                "SELECT batch_ids FROM semantic_runs.background_learning_jobs "
                "WHERE tenant_id=%s AND job_id=%s",
                (tenant, learned["job_id"]),
            ).fetchone()[0]
        selected = {
            o["entry_version_id"]: o["quote"]
            for case in saved_effect["assessment"]["cases"]
            for o in case["observations"]
        }
        assert observed.items() <= selected.items()
        assert units == ["batch:" + batch_id]
        inquiry = env.runtime.investigations.read_current(env.viewer, outcome["investigation_ids"])[
            0
        ]
        assert inquiry.question == LEARNED_QUESTION and inquiry.status == "open"
        code, refreshed = await request(
            app,
            safe,
            "/goals/" + env.goal.goal_id + "/brief/refresh",
            "POST",
            {
                "command_id": "connected-refresh-" + str(number),
                "expected_goal_version_id": env.goal.version_id,
            },
        )
        assert code == 200 and refreshed["refresh"]["status"] == "completed", refreshed
        gap = env.runtime.goal_gaps.get(env.viewer, env.goal.goal_id).current_gap
        with connection_factory() as connection:
            next_id = connection.execute(
                "SELECT run_id FROM semantic_runs.goal_next_runs WHERE tenant_id=%s "
                "AND goal_id=%s AND frozen->'gap'->>'assessment_id'=%s",
                (tenant, env.goal.goal_id, gap.assessment_id),
            ).fetchone()[0]
        nxt = env.runtime.goal_next.read(env.viewer, env.goal.goal_id, next_id)
        assert (
            nxt.answer.goal_next.recommendation.reuse_investigation_id == inquiry.investigation_id
        )
        answer = await ask(
            app,
            safe,
            {
                "request_id": "connected-ask-" + str(number),
                "question": ASK,
                "message_text": ASK,
                "goal_id": env.goal.goal_id,
                "goal_version_id": env.goal.version_id,
            },
        )
        assert any(LEARNED_QUESTION in r["text"] for r in answer["segments"])
        assert answer["segments"][0]["citations"]
        assert report_text in answer["segments"][0]["text"]
        return learned, answer

    try:
        first_learning, first_answer = asyncio.run(exercise(1, journey.UPDATE))
        learned, answer = asyncio.run(exercise(2, journey.CORRECTION))
        assert (
            first_learning["seed_outcomes"][0]["investigation_ids"]
            == learned["seed_outcomes"][0]["investigation_ids"]
        )
    except Exception:
        with connection_factory() as connection:
            attempts = connection.execute(
                "SELECT to_jsonb(a) FROM semantic_runs.attempts a"
            ).fetchall()
        (tmp_path / "connected-failure.json").write_text(
            json.dumps(
                {
                    "attempts": attempts,
                    "packets": env.model.packets,
                    "phases": env.model.phases,
                    "source_phases": env.identity.phases,
                },
                default=str,
            )
        )
        raise
    phases = [p for p in env.model.phases if p["kind"] == "learning"]
    assert len(phases) == 2
    calls = env.model.calls, env.identity.calls
    env.model.disabled = env.identity.disabled = True
    status, old_answer = asyncio.run(
        request(
            app,
            safe,
            "/ask/" + first_answer["conversation_id"],
        )
    )
    assert status == 200 and old_answer["segments"] == first_answer["segments"]
    reference = env.runtime.scientific_learning_loop.completed_input(
        ScientificLearningFrontierRequest(
            tenant_id=tenant,
            principal=env.viewer,
            learning_run_id=learned["learning_run_id"],
            learning_scope=learned["learning_scope"],
            observed_through_sequence=learned["observed_through_sequence"],
        ),
        ScientificLearningSeedRequest(
            tenant_id=tenant,
            principal=env.viewer,
            learning_scope=learned["learning_scope"],
            snapshot=RetrievalSnapshot.model_validate_json(json.dumps(learned["snapshot"])),
            observed_through_sequence=learned["observed_through_sequence"],
        ),
    )
    assert automation.run_once()["learning"]["status"] == "not_due"
    status, replay = asyncio.run(request(app, safe, "/ask/" + answer["conversation_id"]))
    assert status == 200 and replay["segments"] == answer["segments"]
    source = answer["segments"][0]["citations"][0]["evidence_id"]
    with connection_factory() as connection:
        access = connection.execute(
            "SELECT access_compartments FROM evidence.items WHERE tenant_id=%s AND evidence_id=%s",
            (tenant, source),
        ).fetchone()[0]
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (tenant, source),
        )
    status, hidden = asyncio.run(request(app, safe, "/ask/" + answer["conversation_id"]))
    assert status == 422 and hidden == {"error": "answer_unavailable"}
    status, older = asyncio.run(request(app, safe, "/ask/" + first_answer["conversation_id"]))
    assert status == 200 and older["segments"] == first_answer["segments"]
    assert (
        env.runtime.investigations.read_current(
            env.viewer,
            learned["seed_outcomes"][0]["investigation_ids"],
        )[0].status
        == "unavailable"
    )
    with pytest.raises((PermissionError, SemanticRunConflict)):
        env.runtime.scientific_learning_loop.authorize_completed_input(env.viewer, reference)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=%s "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (access, tenant, source),
        )
    status, restored = asyncio.run(request(app, safe, "/ask/" + answer["conversation_id"]))
    assert status == 200 and restored["segments"] == answer["segments"]
    env.runtime.scientific_learning_loop.authorize_completed_input(env.viewer, reference)
    assert calls == (env.model.calls, env.identity.calls)
    cold = tmp_path / "connected-cold.json"
    cold.write_text(
        json.dumps(
            {
                "dsn": postgres_database_url,
                "tenant": str(tenant),
                "instant": instant.isoformat(),
                "saved": env.saved,
                "answer": answer,
                "learning_input": reference.model_dump(mode="json"),
            }
        )
    )
    script = """
import asyncio,json,sys,psycopg
from pathlib import Path
from datetime import datetime
from fyralis.foundation import TenantId
from fyralis.semantic_loop import LearningRunInput
from tests.system.test_connected_company_flow import ConnectedAuthor,journey,_session
from tests.product.test_unified_ask import request
data=json.loads(Path(sys.argv[1]).read_text())
journey.WireAuthor=ConnectedAuthor
connect=lambda:psycopg.connect(data['dsn'],options='-c default_transaction_read_only=on')
env=journey.environment(connect,TenantId(data['tenant']),datetime.fromisoformat(data['instant']),
                        saved=data['saved'],disabled=True)
app,headers=_session(env)
status,answer=asyncio.run(request(app,headers,'/ask/'+data['answer']['conversation_id']))
assert status==200 and answer['segments']==data['answer']['segments']
env.runtime.scientific_learning_loop.authorize_completed_input(
    env.viewer,LearningRunInput.model_validate_json(json.dumps(data['learning_input'])))
assert env.model.calls==env.identity.calls==0
print(json.dumps({'saved_answer':'exact','completed_learning':'authorized','provider_calls':0}))
"""
    replay = subprocess.run(
        [sys.executable, "-c", script, str(cold)],
        check=True,
        text=True,
        capture_output=True,
        timeout=45,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert json.loads(replay.stdout)["provider_calls"] == 0
    (tmp_path / "connected-result.json").write_text(
        json.dumps(
            {
                "learning": learned,
                "answer": answer,
                "native_phases": env.model.phases,
                "physical_providers": 0,
                "reviewers": 0,
            },
            default=str,
        )
    )


def _session(env):
    origin = "http://127.0.0.1:5269"
    app = env.browser(origin)
    status, headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=(
            (b"origin", origin.encode()),
            (b"authorization", ("Bearer " + journey.SECRET).encode()),
        ),
    )
    assert status == 201
    return app, (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", origin.encode()),
        (b"x-fyralis-csrf", json.loads(raw)["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )
