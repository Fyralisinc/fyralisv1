"""One complete product conversation crosses source custody, processing and reassessment."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from tests.product.test_browser_product_e2e import invoke
from tests.product.test_unified_ask import ask, request
from tests.support.goal_ask_correction_loop import (
    CORRECTION,
    QUESTION,
    SECRET,
    UPDATE,
    environment,
)


def test_goal_ask_source_report_reassessment_and_access_recovery(
    connection_factory,
    tenant,
    instant,
    postgres_database_url,
    tmp_path,
):
    env = environment(connection_factory, tenant, instant)
    origin = "http://127.0.0.1:5269"
    app = env.browser(origin)
    status, headers, raw = invoke(
        app,
        method="POST",
        path="/session",
        headers=((b"origin", origin.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    safe = (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"origin", origin.encode()),
        (b"x-fyralis-csrf", json.loads(raw)["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    )
    baseline = env.protected()
    receipts = {}
    goal_path = "/goals/" + env.goal.goal_id

    async def exercise():
        async def focus():
            code, data = await request(app, safe, goal_path + "/focus")
            assert code == 200, data
            return data

        async def refresh(command):
            code, data = await request(
                app,
                safe,
                goal_path + "/brief/refresh",
                "POST",
                {"command_id": command, "expected_goal_version_id": env.goal.version_id},
            )
            assert code == 200 and data["refresh"]["status"] == "completed", data
            return await focus()

        async def message(text, key):
            started = time.monotonic()
            result = await ask(
                app,
                safe,
                {
                    "request_id": key,
                    "question": text,
                    "message_text": text,
                    "goal_id": env.goal.goal_id,
                    "goal_version_id": env.goal.version_id,
                },
            )
            receipts[key] = {
                "native_http_elapsed_ms": (time.monotonic() - started) * 1000,
                "response": result,
            }
            return result

        first = await refresh("initial-assessment")
        assert first["gap"]["conditions"][0]["status"] == "unknown"
        initial = await message(QUESTION, "initial-question")
        citation = initial["segments"][0]["citations"][0]["evidence_id"]
        code, source = await request(app, safe, "/evidence/" + citation)
        assert code == 200 and "Mara must confirm scope" in source["content"]
        receipts["original_source"] = source

        for index, text in enumerate((UPDATE, CORRECTION)):
            contributed = await message(text, "human-report-" + str(index))
            report = contributed["message_receipt"]["report"]
            assert report["status"] == "saved_for_processing"
            code, original = await request(app, safe, "/evidence/" + report["evidence_id"])
            assert code == 200 and original["content"].startswith(text)
            evidence = env.runtime.evidence.get(tenant, report["evidence_id"], env.viewer)
            assert dict(evidence.candidate.attributes)["actor_object_id"] == env.saved["actor_id"]
            assert evidence.candidate.author_locator == "person-object:" + env.saved["actor_id"]
            pending = await focus()
            assert pending["gap"]["freshness"] == "stale"
            assert pending["goal"]["version_id"] == env.goal.version_id
            if index == 0:

                def lost_ack(point):
                    if point == "after_batch_receipt":
                        raise RuntimeError("Controlled lost source-publication acknowledgement")

                failed = env.maintenance(lost_ack).run_once(
                    env.viewer, goal_ids=(env.goal.goal_id,)
                )
                assert failed.status == "failed" and env.identity.calls == 1
                receipts["lost_ack"] = failed.model_dump(mode="json")
            processed = env.maintenance().run_once(env.viewer, goal_ids=(env.goal.goal_id,))
            assert processed.status == "completed" and processed.refreshes_requested == 1, processed
            assert env.identity.calls == index + 1
            current = await refresh("after-report-" + str(index))
            assert current["gap"]["freshness"] == "current"
            assert current["gap"]["conditions"][0]["status"] == (
                "satisfied" if index == 0 else "unknown"
            )
            assert report["evidence_id"] in current["gap"]["conditions"][0]["evidence_ids"]
            assert current["goal"]["version_id"] == env.goal.version_id
            receipts["updated-goal-" + str(index)] = current
            question = await message(QUESTION, "question-after-report-" + str(index))
            assert text in question["segments"][0]["text"]

        saved = question
        source_id = saved["segments"][0]["citations"][0]["evidence_id"]
        calls = (env.model.calls, env.identity.calls)
        with connection_factory() as connection:
            (access,) = connection.execute(
                "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s", (source_id,)
            ).fetchone()
            connection.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] "
                "WHERE evidence_id=%s",
                (source_id,),
            )
        code, hidden = await request(app, safe, "/evidence/" + source_id)
        assert code in {403, 404} and CORRECTION not in json.dumps(hidden)
        code, hidden_answer = await request(app, safe, "/ask/" + saved["conversation_id"])
        assert code == 422 and hidden_answer == {"error": "answer_unavailable"}
        code, hidden_events = await request(
            app, safe, "/ask/" + saved["conversation_id"] + "/events"
        )
        assert code == 200 and hidden_events == {"status": "failed", "error": "answer_unavailable"}
        code, hidden_retry = await request(
            app, safe, "/ask/" + saved["conversation_id"] + "/report", "POST", {}
        )
        assert code == 422 and hidden_retry == {"error": "answer_unavailable"}
        hidden_goal = await focus()
        assert hidden_goal["gap"]["freshness"] == "unavailable"
        assert hidden_goal["gap"]["text"] is None
        with connection_factory() as connection:
            connection.execute(
                "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
                (access, source_id),
            )
        code, recovered = await request(app, safe, "/ask/" + saved["conversation_id"])
        assert code == 200 and recovered["segments"] == saved["segments"]
        restored = await focus()
        assert restored["gap"]["assessment_id"] == current["gap"]["assessment_id"]
        assert restored["gap"]["conditions"] == current["gap"]["conditions"]
        assert (env.model.calls, env.identity.calls) == calls
        # Unexpected host faults retain the existing error boundary and no saved disclosure.
        authorize = env.runtime.answering.reauthorize

        def host_fault(*_args, **_kwargs):
            raise RuntimeError("Controlled saved-read host fault")

        env.runtime.answering.reauthorize = host_fault
        code, fault = await request(app, safe, "/ask/" + saved["conversation_id"])
        assert code == 500 and CORRECTION not in json.dumps(fault)
        env.runtime.answering.reauthorize = authorize
        code, recovered = await request(app, safe, "/ask/" + saved["conversation_id"])
        assert code == 200 and recovered["segments"] == saved["segments"]
        assert (env.model.calls, env.identity.calls) == calls
        receipts["access_recovery"] = {
            "source_denial": hidden,
            "answer_denial": hidden_answer,
            "restored_assessment_id": restored["gap"]["assessment_id"],
            "no_new_authoring": True,
        }
        receipts["final_question"] = saved
        receipts["final_gap"] = restored["gap"]

        code, _ = await request(app, (), goal_path + "/focus")
        assert code == 401
        code, _ = await request(
            app,
            tuple(h for h in safe if h[0] != b"x-fyralis-csrf"),
            goal_path + "/brief/refresh",
            "POST",
            {"command_id": "bad-csrf", "expected_goal_version_id": env.goal.version_id},
        )
        assert code == 403 and (env.model.calls, env.identity.calls) == calls

    asyncio.run(exercise())
    assert env.protected() == baseline
    seed = {
        "dsn": postgres_database_url,
        "tenant": str(tenant),
        "now": instant.isoformat(),
        "saved": env.saved,
        "expected_gap": receipts["final_gap"],
        "question_id": receipts["final_question"]["conversation_id"],
        "expected_segments": receipts["final_question"]["segments"],
        "protected": baseline,
    }
    path = tmp_path / "cold.json"
    path.write_text(json.dumps(seed))
    script = """
import json,sys,psycopg
from datetime import datetime
from pathlib import Path
from fyralis.foundation import TenantId
from tests.support.goal_ask_correction_loop import environment
seed=json.loads(Path(sys.argv[1]).read_text())
connect=lambda:psycopg.connect(seed['dsn'],options='-c default_transaction_read_only=on')
env=environment(connect,TenantId(seed['tenant']),datetime.fromisoformat(seed['now']),saved=seed['saved'])
gap=env.runtime.goal_gaps.get(env.viewer,seed['saved']['goal_id']).current_gap
assert gap.model_dump(mode='json')==seed['expected_gap']
row=env.runtime.answering.product_requests.read(env.viewer,seed['question_id'])
answer=env.runtime.answering.product_requests.answer(env.runtime.answering,env.viewer,row)
assert [s.model_dump(mode='json') for s in answer.segments]==seed['expected_segments']
assert env.model.calls==0 and env.identity.calls==0 and env.protected()==seed['protected']
print(json.dumps({'cold_readonly':True,'exact_gap':True,'exact_answer':True,'providers':0,'writes':0}))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(path)],
        check=True,
        capture_output=True,
        text=True,
        timeout=45,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    receipts["cold_recovery"] = json.loads(result.stdout)
    receipts["proof"] = {
        "physical_providers": 0,
        "llm_reviewers": 0,
        "learning_calls": 0,
        "protected_unchanged": True,
        "goal_version_unchanged": True,
        "semantic_calls": env.model.calls,
        "identity_calls": env.identity.calls,
    }
    (tmp_path / "complete-loop.json").write_text(json.dumps(receipts, indent=2))
    if destination := os.getenv("FYRALIS_GOAL_ASK_NATIVE_RECEIPTS"):
        target = Path(destination)
        target.mkdir(parents=True, exist_ok=False)
        shutil.copy2(tmp_path / "complete-loop.json", target / "complete-loop.json")
