import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.execution import WorkDecision, WorkWait
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.work import ProductWorkHttpApp
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, request


async def call(app, path, method="GET", body=None, authenticated=True):
    sent = []

    async def receive():
        return {
            "type": "http.request",
            "body": json.dumps(body).encode() if body is not None else b"",
        }

    async def send(message):
        sent.append(message)

    await app(
        {
            "type": "http",
            "path": path,
            "method": method,
            "headers": [(b"authorization", b"fixture")] if authenticated else [],
        },
        receive,
        send,
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_native_http_submission_replay_control_and_ask_share_work_service(work_database):
    from tests.tools.test_dispatch import P

    svc, _, model = service(work_database, [])

    def auth(headers):
        return P if headers.get("authorization") == "fixture" else None

    app = ProductWorkHttpApp(svc, authenticate=auth)
    req = frame(command_id="http-work").request

    async def workflow():
        assert (await call(app, "/work", "POST", req.model_dump(mode="json"), authenticated=False))[
            0
        ] == 401
        status, receipt = await call(app, "/work", "POST", req.model_dump(mode="json"))
        assert status == 202 and receipt["work"]["status"] == "queued"
        assert (await call(app, "/work", "POST", req.model_dump(mode="json")))[1] == receipt
        assert (await call(app, "/work/http-work"))[1] == receipt
        control = dict(
            command_id="stop", expected_version=receipt["work"]["version"], kind="cancel"
        )
        status, stopped = await call(app, "/work/http-work/control", "POST", control)
        assert status == 200 and stopped["work"]["status"] == "cancelled"
        assert (await call(app, "/work/http-work/control", "POST", control))[1] == stopped
        ask = ProductAskHttpApp(SimpleNamespace(), authenticate=auth, work=svc)
        asked = req.model_copy(update={"command_id": "ask-work"})
        status, accepted = await call(
            ask,
            "/ask",
            "POST",
            dict(mode="work", question=asked.outcome, work=asked.model_dump(mode="json")),
        )
        assert status == 202 and accepted["work"]["request"]["command_id"] == "ask-work"
        assert not model.contexts

    asyncio.run(workflow())


def test_internal_read_key_error_is_not_missing_and_corrected_read_allows_same_work_control(
    work_database,
):
    svc, state, model = service(
        work_database,
        [WorkDecision(kind="invoke", invocation=request(command="saved-read"))],
    )
    work_id = "http-native-read-fault"
    svc.submit(P, frame(command_id=work_id).request)
    saved = svc.tick(P, work_id)
    app = ProductWorkHttpApp(svc, authenticate=lambda headers: P)

    def broken_resolver():
        raise KeyError("native resolver fault")

    async def workflow():
        assert await call(app, "/work/actually-missing-work") == (
            404,
            {"error": "work_unavailable"},
        )
        state["resolve_hook"] = broken_resolver
        with pytest.raises(KeyError, match="native resolver fault"):
            await call(app, "/work/" + work_id)
        assert svc.store.read(P, work_id) == saved
        assert len(model.contexts) == 1 and len(state["calls"]) == 1
        state["resolve_hook"] = None
        status, current = await call(app, "/work/" + work_id)
        assert status == 200 and current["work"] == saved.model_dump(mode="json")
        command = dict(command_id="explicit-stop", expected_version=saved.version, kind="cancel")
        status, stopped = await call(app, "/work/" + work_id + "/control", "POST", command)
        assert status == 200 and stopped["work"]["status"] == "cancelled"
        assert stopped["work"]["request"] == saved.request.model_dump(mode="json")
        assert len(model.contexts) == 1 and len(state["calls"]) == 1

    asyncio.run(workflow())


@pytest.mark.parametrize("reason", ["external_event", "human_decision"])
def test_authenticated_http_reply_requires_exact_current_human_wait(work_database, reason):
    work_id = "http-reply-" + reason
    svc, state, model = service(
        work_database,
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', "read")
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="reviewer",
                    reason=reason,
                    question="Waiting for the reviewer response",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ],
    )
    app = ProductWorkHttpApp(
        svc,
        authenticate=lambda headers: P if headers.get("authorization") == "fixture" else None,
    )

    async def workflow():
        status, _ = await call(
            app, "/work", "POST", frame(command_id=work_id).request.model_dump(mode="json")
        )
        assert status == 202
        svc.tick(P, work_id)
        waiting = svc.tick(P, work_id)
        assert waiting.status == "waiting"
        control = {
            "command_id": "reply",
            "expected_version": waiting.version,
            "kind": "reply",
            "wait_key": waiting.wait.key,
            "message": "The reviewer is Arjun",
        }
        path = "/work/" + work_id + "/control"
        assert (await call(app, path, "POST", control, authenticated=False))[0] == 401
        status, response = await call(app, path, "POST", control)
        if reason == "external_event":
            assert status == 409 and response["error"] == "work_version_conflict"
            assert svc.read(P, work_id) == waiting
            assert len(model.contexts) == 2 and len(state["calls"]) == 1
            return
        assert status == 200 and response["work"]["status"] == "queued"
        assert (await call(app, path, "POST", control))[1] == response
        completed = svc.tick(P, work_id)
        assert completed.status == "completed" and completed.model_calls == 3
        assert len(state["calls"]) == 1
        assert (await call(app, path, "POST", control))[1]["work"]["status"] == "completed"
        assert svc.read(P, work_id).version == completed.version

    asyncio.run(workflow())


def test_comparison_feedback_is_actionable_and_preserves_success_and_denial(work_database):
    svc, _, model = service(work_database, [])
    app = ProductWorkHttpApp(svc, authenticate=lambda headers: P)

    async def flow():
        status, body = await call(app, "/work/improvements/not-installed")
        assert status == 503 and body["error"] == "improvement_unavailable"
        assert "not configured" in body["message"]

        def read(actor, identifier):
            assert actor == P
            if identifier == "denied":
                raise PermissionError("Private evaluation")
            if identifier != "installed":
                raise ValueError("Unknown comparison")
            return SimpleNamespace(model_dump=lambda **kwargs: {"comparison_id": identifier})

        app.improvement = read
        status, body = await call(app, "/work/improvements/wrong")
        assert status == 422 and body["error"] == "comparison_unavailable"
        assert "Choose an installed comparison" in body["message"]
        status, body = await call(app, "/work/improvements/installed")
        assert status == 200 and body["improvement"] == {"comparison_id": "installed"}
        assert (await call(app, "/work/improvements/denied"))[0] == 403
        assert not model.contexts

    asyncio.run(flow())
