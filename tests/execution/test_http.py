import asyncio
import json
from types import SimpleNamespace

from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.work import ProductWorkHttpApp
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database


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
