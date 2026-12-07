"""Product socket delivery uses the protected reader, including just-finished work."""

import asyncio
import hashlib
import json
from types import SimpleNamespace

import pytest

from fyralis.answering import QuestionRequest
from fyralis.foundation import TenantId
from fyralis.product.ask import ProductAskHttpApp, ProductAskRequest
from fyralis.semantic_loop import SemanticExecutionConfig
from tests.retrieval.conftest import principal


@pytest.mark.parametrize("origin", ["stored_state", "synthesis"])
@pytest.mark.parametrize("delivery", ["post", "events"])
def test_fresh_delivery_rechecks_authority_and_restoration_reads_without_rerun(origin, delivery):
    actor = principal(TenantId("delivery-authority"))
    request = QuestionRequest(
        tenant_id=actor.tenant_id,
        principal=actor,
        question_run_id="product-ask:delivery",
        question="What is established?",
    )
    answer = SimpleNamespace(
        rendered_text="Private established answer.",
        segments=(),
        coverage_statement="bounded",
        matched_question=None,
        state_entry_version_id="selected-state" if origin == "stored_state" else None,
        answer_origin=origin,
        semantic_calls=int(origin == "synthesis"),
        searches=0,
        replayed=False,
    )

    class Store:
        allowed = True
        executions = 0
        answer_reads = 0

        def __init__(self):
            self.row = {
                "request_id": str(request.question_run_id),
                "status": "pending",
                "question_request": request.model_dump(mode="json"),
                "elapsed_ms": 12,
                "control_request": None,
                "release_receipt": {} if origin == "synthesis" else None,
                "body_digest": hashlib.sha256(
                    ProductAskRequest(question=request.question, request_id="delivery")
                    .resolved()
                    .model_copy(update={"request_id": None})
                    .model_dump_json()
                    .encode()
                ).hexdigest(),
            }

        def read(self, viewer, request_id):
            assert viewer == actor and request_id == self.row["request_id"]
            return dict(self.row)

        def submit(self, *_):
            return self.read(actor, self.row["request_id"])

        def run(self, *_args, lookup_only=False):
            assert lookup_only, "This fixture must not fall through to another generation"
            self.executions += 1
            self.row = {**self.row, "status": "completed"}
            # The protected source changed after release, before its socket projection.
            self.allowed = False
            return answer

        def answer(self, *_):
            self.answer_reads += 1
            if not self.allowed:
                raise PermissionError("source revoked after completion")
            return answer

    store = Store()
    service = SimpleNamespace(
        product_requests=store,
        product_config=SemanticExecutionConfig(),
        freeze_product_request=lambda _: None,
    )
    app = ProductAskHttpApp(service, authenticate=lambda _: actor)

    async def invoke(path, method="GET", body=None):
        sent = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(body or {}).encode()}

        async def send(message):
            sent.append(message)

        await app({"type": "http", "path": path, "method": method, "headers": []}, receive, send)
        return sent

    async def exercise():
        denied = (
            await invoke("/ask", "POST", {"question": request.question, "request_id": "delivery"})
            if delivery == "post"
            else (await invoke("/ask/product-ask:delivery/events"))
        )
        assert store.answer_reads == 1
        assert b"Private established answer" not in b"".join(m.get("body", b"") for m in denied)
        if delivery == "post":
            assert denied[0]["status"] == 403
        else:
            assert json.loads(denied[-1]["body"].decode().removeprefix("data: ")) == {
                "status": "failed",
                "error": "answer_unavailable",
            }
        store.allowed = True
        restored = await invoke("/ask/product-ask:delivery")
        assert restored[0]["status"] == 200
        assert json.loads(restored[-1]["body"])["answer"] == answer.rendered_text
        assert store.executions == 1 and store.answer_reads == 2

    asyncio.run(exercise())


@pytest.mark.parametrize("phase", ["headers", "waiting", "final"])
def test_disconnected_sse_stops_socket_writes_without_cancelling_durable_task(monkeypatch, phase):
    actor = principal(TenantId("delivery-disconnect"))
    request = QuestionRequest(
        tenant_id=actor.tenant_id,
        principal=actor,
        question_run_id="product-ask:disconnect",
        question="What is established?",
    )
    row = {
        "request_id": str(request.question_run_id),
        "status": "running",
        "question_request": request.model_dump(mode="json"),
    }
    store = SimpleNamespace(read=lambda *_: dict(row), answer=lambda *_: None)
    app = ProductAskHttpApp(SimpleNamespace(product_requests=store), authenticate=lambda _: actor)

    async def exercise():
        finish, sent = asyncio.Event(), []

        async def durable():
            if phase != "final":
                await finish.wait()
            row["status"] = "completed"
            return "released"

        task = asyncio.create_task(durable())
        app._start_request = lambda *_: task

        async def poll(*_args, **_kwargs):
            await asyncio.sleep(0)
            return set(), {task}

        monkeypatch.setattr(asyncio, "wait", poll)

        async def send(message):
            sent.append(message)
            if message["type"] == (
                "http.response.start" if phase == "headers" else "http.response.body"
            ):
                raise OSError("client disconnected")

        try:
            await app(
                {
                    "type": "http",
                    "path": "/ask/product-ask:disconnect/events",
                    "method": "GET",
                    "headers": [],
                },
                None,
                send,
            )
            assert not task.cancelled()
            if phase != "final":
                assert not task.done()
            assert [message["type"] for message in sent] == (
                ["http.response.start"]
                if phase == "headers"
                else ["http.response.start", "http.response.body"]
            )
        finally:
            finish.set()
            assert await task == "released"
        assert row["status"] == "completed"

    asyncio.run(exercise())
