"""An unreadable historical reply never hides separately authorized current work."""

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.answering import QuestionRequest
from fyralis.answering.errors import QuestionNotAnswered
from fyralis.product.ask import ProductAskHttpApp
from fyralis.product.conversation import ProductConversation
from tests.retrieval.conftest import principal


@pytest.mark.parametrize("kind", ["workflow", "work"])
def test_saved_work_recovers_without_releasing_invalid_reply_or_regenerating(kind, tenant):
    p = principal(tenant)
    state = {"access": True, "internal_fault": False, "reads": 0}
    current = {"authoring_id": "workflow:current", "revision": 8, "phase": "trial"}

    def read(actor, identity):
        assert actor == p
        assert identity == ("workflow:current" if kind == "workflow" else "work:current")
        state["reads"] += 1
        if state["internal_fault"]:
            raise RuntimeError("native read fault must remain visible")
        if not state["access"]:
            raise PermissionError("Current source access denied")
        return current if kind == "workflow" else SimpleNamespace(model_dump=lambda **kw: current)

    conversation = ProductConversation.__new__(ProductConversation)
    conversation.workflow_authoring = SimpleNamespace(read=read)
    conversation.work = SimpleNamespace(read=read)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=p,
        question_run_id="saved-operational-receipt",
        question=(
            "Prepare the requested work.\n\nReading context (internal): saved workflow reference"
        ),
        user_message="Prepare the requested work.",
        config={"product_question": True},
    )
    reference = (
        {"authoring_id": "workflow:current", "private_stale": "do not expose"}
        if kind == "workflow"
        else {"request": {"command_id": "work:current"}}
    )
    row = {
        "request_id": "saved-operational-receipt",
        "status": "completed",
        "question_request": request.model_dump(mode="json"),
        "message_receipt": {
            kind: reference,
            "report": {"private": "do not expose"},
            "action_message": "Unverified old prose",
        },
    }

    def saved_read(actor, identity):
        assert actor == p and identity == row["request_id"]
        return row

    def unavailable(*args):
        raise QuestionNotAnswered("Historical signature is still rejected")

    app = ProductAskHttpApp(
        SimpleNamespace(product_requests=SimpleNamespace(read=saved_read, answer=unavailable)),
        authenticate=lambda headers: p,
        conversation=conversation,
    )

    def get():
        async def run():
            sent = []

            async def receive():
                return {"type": "http.request", "body": b""}

            async def send(value):
                sent.append(value)

            await app(
                {
                    "type": "http",
                    "method": "GET",
                    "path": "/ask/" + row["request_id"],
                    "headers": [],
                },
                receive,
                send,
            )
            return sent[0]["status"], json.loads(sent[1]["body"])

        return asyncio.run(run())

    status, response = get()
    assert status == 200 and response["saved_reply_unavailable"]
    assert response["query"] == request.user_message
    assert response["answer"] == "" and response["segments"] == []
    assert response["message_receipt"][kind] == current
    assert set(response["message_receipt"]) == {kind, "action_message"}
    assert "do not expose" not in json.dumps(response)
    assert "Unverified old prose" not in json.dumps(response)
    state["access"] = False
    assert get()[0] in {403, 422}
    state["access"] = True
    assert get()[1]["message_receipt"][kind] == current
    state["internal_fault"] = True
    assert get()[0] == 500
    # This fake exposes no proposal, command, model or publication operation at all.
    assert state["reads"] == 4


def test_valid_saved_reply_displays_the_employee_message_without_model_context(tenant):
    p = principal(tenant)
    request = QuestionRequest(
        tenant_id=tenant,
        principal=p,
        question_run_id="valid-saved-work",
        question="Prepare the new report.\n\nReading context (internal): saved workflow reference",
        user_message="Prepare the new report.",
        config={"product_question": True},
    )
    answer = SimpleNamespace(
        segments=(), rendered_text="The report is ready.", state_entry_version_id="state:1",
        coverage_statement="Current work", matched_question=None, answer_origin="synthesis",
        semantic_calls=0, searches=0, replayed=True,
        snapshot=SimpleNamespace(frozen_at=datetime(2026, 10, 26, tzinfo=UTC)),
    )
    row = {
        "request_id": "valid-saved-work", "status": "completed", "elapsed_ms": 1,
        "question_request": request.model_dump(mode="json"),
    }
    app = ProductAskHttpApp(
        SimpleNamespace(product_requests=SimpleNamespace(
            read=lambda *args: row, answer=lambda *args: answer,
        )),
        authenticate=lambda headers: p,
    )

    async def run():
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(value):
            sent.append(value)

        await app(
            {"type": "http", "method": "GET", "path": "/ask/valid-saved-work", "headers": []},
            receive, send,
        )
        return sent[0]["status"], json.loads(sent[1]["body"])

    status, response = asyncio.run(run())
    assert status == 200
    assert response["query"] == request.user_message
    assert response["answer"] == answer.rendered_text
    assert "Reading context" not in json.dumps(response)


def test_invalid_saved_reply_without_operational_receipt_keeps_original_rejection(tenant):
    p = principal(tenant)
    row = {"request_id": "only-reply", "status": "completed", "message_receipt": {}}

    def unavailable(*args):
        raise QuestionNotAnswered("No operational receipt can be reauthorized")

    app = ProductAskHttpApp(
        SimpleNamespace(
            product_requests=SimpleNamespace(read=lambda *args: row, answer=unavailable)
        ),
        authenticate=lambda headers: p,
    )

    async def run():
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(value):
            sent.append(value)

        await app(
            {"type": "http", "method": "GET", "path": "/ask/only-reply", "headers": []},
            receive,
            send,
        )
        return sent[0]["status"]

    assert asyncio.run(run()) == 422
