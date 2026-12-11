"""A signed session can reopen an exact requester reply while Work advances."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Event

from psycopg_pool import ConnectionPool

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.database_scope import reset_pool_connection
from fyralis.execution import WorkDecision, WorkWait
from fyralis.objects import ObjectKind
from fyralis.providers import ScriptedProvider
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_product_human_feedback import browser
from tests.retrieval.conftest import register_object
from tests.tools.test_dispatch import NOW, P


def test_signed_reply_reopens_while_work_advances_and_other_work_replies(
    postgres_database_url,
    monkeypatch,
):
    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=8,
        reset=reset_pool_connection,
    ) as pool:
        _check_work_reply(pool.connection, monkeypatch)


def _check_work_reply(connect, monkeypatch):
    runtime = compose_runtime(connect, ScriptedProvider(()))
    actor = register_object(
        runtime.objects, P.tenant_id, "Mara", "work-reply-requester", kind=ObjectKind.PERSON
    )
    policy = GoalHostPolicy(principal=P, actor_object_id=actor.object_id)
    request = frame(command_id="acme-renewal", outcome="Prepare the Acme renewal brief").request
    historical = frame(command_id="historical-transcript", outcome="Review the old brief").request
    message = "Mira should review the recovery commitments."
    detail_path = f"/work/{request.command_id}"
    latest_path = "/work/replies/latest"
    attention_path = "/workspace/attention"

    def host(key, question):
        svc, tools, model = service(
            connect,
            [
                WorkDecision(
                    kind="wait",
                    wait=WorkWait(
                        key=key,
                        reason="human_decision",
                        question=question,
                        expires_at=NOW + timedelta(minutes=10),
                    ),
                )
            ],
        )
        app, _, headers = browser(replace(runtime, work=svc), policy, shaurya_workspace=True)

        def signed_read(method, path, payload=None):
            status, _, data = invoke(
                app,
                method=method,
                path=path,
                headers=headers,
                body=payload,
            )
            return status, json.loads(data)

        return svc, tools, model, signed_read

    svc, tools, model, signed = host("reviewer", "Who should review the commitments?")
    svc.submit(P, request)
    svc.submit(P, historical)
    lease = svc.store.claim(P, historical.command_id, NOW, svc.lease_duration)
    assert lease is not None
    svc.store.save(
        P,
        lease,
        lease.frame.model_copy(update={"messages": (f"Requester reply: {message}",)}),
        "historical_message",
        NOW,
        release=True,
    )
    status, detail = signed("GET", f"/work/{historical.command_id}")
    assert status == 200 and detail["last_reply"] is None
    assert detail["work"]["messages"] == [f"Requester reply: {message}"]
    assert signed("GET", latest_path) == (200, {"handoff": None})

    waiting = svc.tick(P, request.command_id)
    assert waiting.wait is not None and waiting.wait.key == "reviewer"
    status, inbox = signed("GET", attention_path)
    assert status == 200
    (item,) = inbox["items"]
    assert item["target"] == {"kind": "work", "work_id": request.command_id}
    assert item["title"] == waiting.wait.question and item["unread"]
    assert svc.read_saved(P, request.command_id).version == waiting.version
    mark_path = f"{attention_path}/{item['item_id']}/read"
    assert signed("POST", mark_path)[0] == 200
    assert signed("GET", attention_path)[1]["items"][0]["unread"] is False
    command = {
        "command_id": "send-reviewer",
        "kind": "reply",
        "message": message,
        "wait_key": "reviewer",
        "expected_version": waiting.version,
    }
    assert signed("POST", f"{detail_path}/control", command | {"wait_key": "old"})[0] == 409
    assert signed("GET", attention_path)[1]["items"][0]["item_id"] == item["item_id"]
    assert signed("GET", latest_path) == (200, {"handoff": None})
    status, saved = signed("POST", f"{detail_path}/control", command)
    assert status == 200 and saved["kind"] == "work"
    committed = saved["acknowledgement"]["committed_version"]
    assert committed == waiting.version + 1
    receipt = {"message": message, "committed_version": committed}

    def check_handoff(reader, work_status, version):
        status, detail = reader("GET", detail_path)
        assert status == 200 and detail["last_reply"] == receipt
        assert (detail["work"]["status"], detail["work"]["version"]) == (work_status, version)
        assert detail["work"]["messages"].count(f"Requester reply: {message}") == 1
        assert reader("GET", latest_path) == (
            200,
            {
                "handoff": {
                    "work_id": request.command_id,
                    "pursuit_id": None,
                    "outcome": request.outcome,
                    "status": work_status,
                    "current_version": version,
                    "last_reply": receipt,
                }
            },
        )

    check_handoff(signed, "queued", committed)
    assert signed("GET", attention_path) == (200, {"items": []})
    assert signed("POST", f"{detail_path}/control", command) == (200, saved)
    assert len(model.contexts) == 1 and tools["calls"] == []

    cold, cold_tools, cold_model, reopened = host("date", "When is the next review?")
    check_handoff(reopened, "queued", committed)
    assert not cold_model.contexts and not cold_tools["calls"]
    entered, resume = Event(), Event()
    decide = cold_model.next

    def wait_until_observed(context):
        entered.set()
        assert resume.wait(30), "The requester did not finish reading the running receipt"
        return decide(context)

    monkeypatch.setattr(cold_model, "next", wait_until_observed)
    with ThreadPoolExecutor(max_workers=1) as worker:
        tick = worker.submit(cold.tick, P, request.command_id)
        try:
            assert entered.wait(30)
            running = cold.read_saved(P, request.command_id)
            assert running.version > committed
            check_handoff(reopened, "running", running.version)
        finally:
            resume.set()
        current = tick.result(timeout=30)
    assert current.wait is not None and current.wait.key == "date"
    check_handoff(reopened, "waiting", current.version)
    (next_item,) = reopened("GET", attention_path)[1]["items"]
    assert next_item["target"] == item["target"] and next_item["item_id"] != item["item_id"]
    assert next_item["unread"]
    status, replayed = reopened("POST", f"{detail_path}/control", command)
    assert status == 200 and replayed["acknowledgement"] == saved["acknowledgement"]
    assert len(cold_model.contexts) == 1 and cold_tools["calls"] == []

    other, _, _, second = host("acceptance", "Which version should the reviewer use?")
    next_wait = other.tick(P, historical.command_id)
    other_message = "Use revision four."
    status, newer = second(
        "POST",
        f"/work/{historical.command_id}/control",
        {
            "command_id": "select-old-brief",
            "kind": "reply",
            "message": other_message,
            "wait_key": "acceptance",
            "expected_version": next_wait.version,
        },
    )
    assert status == 200
    other_version = newer["acknowledgement"]["committed_version"]
    assert reopened("GET", latest_path) == (
        200,
        {
            "handoff": {
                "work_id": historical.command_id,
                "pursuit_id": None,
                "outcome": historical.outcome,
                "status": "queued",
                "current_version": other_version,
                "last_reply": {"message": other_message, "committed_version": other_version},
            }
        },
    )
    assert reopened("GET", detail_path)[1]["last_reply"] == receipt
