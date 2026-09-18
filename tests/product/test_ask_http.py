import asyncio
import json
from types import SimpleNamespace

from fyralis.foundation import TenantId
from fyralis.product import ProductAskHttpApp
from tests.retrieval.conftest import principal


def invoke(app, *, headers=(), body=None):
    sent = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(body or {}).encode()}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {"type": "http", "path": "/ask", "method": "POST", "headers": list(headers)},
            receive,
            send,
        )
    )
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_ask_requires_authentication_and_projects_only_released_answer():
    actor = principal(TenantId("product-ask"))

    class Answering:
        def __init__(self):
            self.requests = []

        def ask_with_receipt(self, request):
            self.requests.append(request)
            segment = SimpleNamespace(model_dump=lambda **_: {"text": "Atlas needs approval."})
            answer = SimpleNamespace(
                rendered_text="Atlas needs approval.",
                segments=(segment,),
                goal_id="atlas",
                replayed=False,
            )
            return SimpleNamespace(answer=answer)

    answering = Answering()
    app = ProductAskHttpApp(
        answering, authenticate=lambda headers: actor if headers.get("authorization") else None
    )
    assert invoke(app, body={"question": "Why?"}) == (
        401,
        {"error": "authentication_required"},
    )
    status, response = invoke(
        app,
        headers=((b"authorization", b"Bearer test"),),
        body={"question": "Why is Atlas blocked?", "goal_id": "atlas"},
    )
    assert status == 200
    assert response["answer"] == "Atlas needs approval."
    assert answering.requests[0].goal_id == "atlas"
