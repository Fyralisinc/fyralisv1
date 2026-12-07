"""Selected Work crosses Ask through current native custody, never quoted authority.

Semantic replies and the saved-answer journal are controlled here. Work admission,
read authorization, wait state, controls and recovery use the actual local SQL service.
"""

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.execution import WorkDecision, WorkInput, WorkWait
from fyralis.foundation import AccessLabel
from fyralis.product.ask import ProductAskHttpApp
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.semantic_loop.types import MessageInterpretation
from tests.execution.test_conversation_controls import control, conversation, values
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.product.test_unified_ask import request
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P


class Answering:
    product_requests = None
    product_config = SemanticExecutionConfig()

    def __init__(self, interpretation=None):
        self.requests = []
        self.interpretation = interpretation or MessageInterpretation()

    def ask_product(self, req, **_kwargs):
        self.requests.append(req)
        return values(
            req.user_message,
            self.interpretation,
            command=str(req.question_run_id),
            principal=req.principal,
        )[1]


def test_late_interpreted_reply_cannot_bind_a_newer_native_question(work_database):
    work_id = "question-changes-during-ask"
    svc, _, _ = service(
        work_database,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="first-question",
                    reason="human_decision",
                    question="Name the reviewer",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="second-question",
                    reason="human_decision",
                    question="Name the release owner",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            ),
        ],
    )
    svc.submit(P, frame(command_id=work_id).request)
    first = svc.tick(P, work_id)
    text = "Reply to work " + work_id + ": Mina is the reviewer."

    class Delayed(Answering):
        def ask_product(self, req, **kwargs):
            assert req.message_reply_target.question_key == "first-question"
            svc.control(
                P,
                work_id,
                command_id="earlier-answer",
                expected_version=first.version,
                kind="reply",
                wait_key=first.wait.key,
                message="Earlier explicit requester answer.",
            )
            assert svc.tick(P, work_id).wait.key == "second-question"
            return super().ask_product(req, **kwargs)

    answering = Delayed(control("reply", work_id, text))
    status, response = asyncio.run(
        request(app_for(answering, svc), (), "/ask", "POST", body(work_id, message=text))
    )
    assert status == 200, response
    assert "work" not in response["message_receipt"]
    current = svc.read(P, work_id)
    assert current.status == "waiting" and current.wait.key == "second-question"
    assert text not in "\n".join(current.messages)


def setup_work(work_database, work_id="selected-native-job", *, wait=False):
    svc, state, model = service(
        work_database,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="reviewer",
                    reason="human_decision",
                    question="Name the reviewer",
                    expires_at=NOW + timedelta(minutes=5),
                ),
            )
        ]
        if wait
        else [],
    )
    permitted = {"input": True}
    svc.authorize_input = lambda *_: permitted["input"]
    saved = svc.submit(
        P,
        frame(command_id=work_id).request,
        inputs=(
            WorkInput(
                key="source",
                kind="evidence",
                reference="native-selected-source",
                version="v1",
                content_json='{"original":"retained"}',
                access=AccessLabel(tenant_id=P.tenant_id),
            ),
        ),
    )
    if wait:
        saved = svc.tick(P, work_id)
    return svc, state, model, saved, permitted


def app_for(answering, svc, *, converse=None):
    return ProductAskHttpApp(
        answering,
        authenticate=lambda _: P,
        work=svc,
        conversation=converse if converse is not None else conversation(svc),
    )


def body(work_id, message="Why is this work waiting?", **extra):
    return {
        "request_id": "selected-work-context",
        "question": message,
        "message_text": message,
        "work_id": work_id,
        "message_context": '{"work_id":"different-job","status":"completed","waiting_for":null}',
        **extra,
    }


def test_selection_uses_native_wait_over_quoted_status_without_executing(work_database):
    svc, state, model, saved, _ = setup_work(work_database, wait=True)
    answering = Answering()
    status, response = asyncio.run(
        request(
            app_for(answering, svc),
            (),
            "/ask",
            "POST",
            body(saved.request.command_id),
        )
    )
    assert status == 200, response
    issued = answering.requests[0]
    assert issued.message_work_id == saved.request.command_id
    native_context = issued.message_context.split("\n\nQuoted context:", 1)[0]
    native = json.loads(native_context.split("\n", 1)[1])
    assert native["work_id"] == saved.request.command_id
    assert native["status"] == "waiting" and native["waiting_for"] == "Name the reviewer"
    assert native["version"] == saved.version
    assert '"status":"completed"' in issued.message_context
    assert svc.read(P, saved.request.command_id) == saved
    assert not state["calls"] and len(model.contexts) == 1


@pytest.mark.parametrize("denial", ["missing", "source"])
def test_unavailable_selection_blocks_before_any_answer_generation(work_database, denial):
    svc, state, model, saved, permitted = setup_work(work_database)
    answering = Answering()
    if denial == "source":
        permitted["input"] = False
    selected = "missing-selected-job" if denial == "missing" else saved.request.command_id
    status, response = asyncio.run(
        request(
            app_for(answering, svc),
            (),
            "/ask",
            "POST",
            body(selected),
        )
    )
    assert status == 403, response
    assert not answering.requests and not state["calls"] and not model.contexts
    permitted["input"] = True
    assert svc.read(P, saved.request.command_id) == saved


def test_saved_selection_denial_restores_same_work_without_regeneration(work_database):
    svc, state, model, saved, permitted = setup_work(work_database)
    native, answer = values(
        "What does this job need?",
        MessageInterpretation(),
        command="product-ask:saved-selected",
    )
    native = native.model_copy(update={"message_work_id": saved.request.command_id})
    row = {
        "request_id": str(native.question_run_id),
        "status": "completed",
        "question_request": native.model_dump(mode="json"),
        "release_receipt": None,
        "elapsed_ms": 1,
    }
    answer_reads = []

    def saved_answer(*args):
        answer_reads.append(args)
        return answer

    answering = Answering()
    # No generation/run operation is exposed by this saved reader.
    answering.product_requests = SimpleNamespace(read=lambda *_: row, answer=saved_answer)
    app = app_for(answering, svc)
    path = "/ask/" + row["request_id"]
    permitted["input"] = False
    denied = asyncio.run(request(app, (), path))
    assert denied[0] == 403 and not answer_reads
    assert "Understood" not in json.dumps(denied[1])
    permitted["input"] = True
    status, response = asyncio.run(request(app, (), path))
    assert status == 200, response
    assert response["message_receipt"]["work"] == saved.model_dump(mode="json")
    assert response["answer"] == answer.rendered_text and len(answer_reads) == 1
    assert svc.read(P, saved.request.command_id) == saved
    assert not answering.requests and not model.contexts and not state["calls"]


def test_current_directive_routes_only_selected_native_work(work_database):
    svc, state, model, saved, _ = setup_work(work_database, work_id="selected-stop-job")
    message = "Stop it."
    answering = Answering(control("cancel", saved.request.command_id, message))
    app = app_for(answering, svc, converse=conversation(svc))
    status, response = asyncio.run(
        request(
            app,
            (),
            "/ask",
            "POST",
            body(saved.request.command_id, message),
        )
    )
    assert status == 200, response
    assert response["message_receipt"]["work"]["status"] == "cancelled"
    assert svc.read(P, saved.request.command_id).status == "cancelled"
    assert not state["calls"] and not model.contexts
    with work_database() as connection:
        assert connection.execute(
            "SELECT count(*) FROM tool_execution.work_commands WHERE work_id=%s",
            (saved.request.command_id,),
        ).fetchone() == (1,)


@pytest.mark.parametrize(
    "message,passage",
    [
        ('Rohan said: "Stop it."', "Stop it."),
        ("> Stop it.", "> Stop it."),
        ("If the review fails, stop it.", "If the review fails, stop it."),
    ],
)
def test_selected_reference_never_turns_quoted_or_conditional_text_into_a_command(
    work_database,
    message,
    passage,
):
    svc, state, model, saved, _ = setup_work(work_database, work_id="selected-quote-job")
    answering = Answering(control("cancel", saved.request.command_id, passage))
    status, response = asyncio.run(
        request(
            app_for(answering, svc, converse=conversation(svc)),
            (),
            "/ask",
            "POST",
            body(saved.request.command_id, message),
        )
    )
    assert status == 200, response
    assert "direct instruction" in response["message_receipt"]["action_message"]
    assert svc.read(P, saved.request.command_id) == saved
    assert not state["calls"] and not model.contexts


def test_selected_work_is_reauthorized_after_waiting_for_inference_capacity(work_database):
    svc, state, model, saved, permitted = setup_work(work_database, work_id="selected-queued-job")

    async def run():
        observed_lookup = asyncio.Event()
        loop = asyncio.get_running_loop()
        calls = []

        def store_run(*_args, **kwargs):
            calls.append(kwargs)
            loop.call_soon_threadsafe(observed_lookup.set)
            return None

        def store_read(principal, request_id):
            assert (principal, request_id) == (P, "pending-selected")
            return {
                "status": "pending",
                "question_request": {"message_work_id": saved.request.command_id},
                "control_request": None,
            }

        answering = Answering()
        answering.product_requests = SimpleNamespace(read=store_read, run=store_run)
        app = app_for(answering, svc)
        app._run_slots = asyncio.Semaphore(0)
        task = app._start_request(P, "pending-selected", work_id=saved.request.command_id)
        await asyncio.wait_for(observed_lookup.wait(), timeout=5)
        permitted["input"] = False
        app._run_slots.release()
        with pytest.raises(PermissionError):
            await task
        assert len(calls) == 1 and calls[0]["lookup_only"] is True

    asyncio.run(run())
    permitted["input"] = True
    assert svc.read(P, saved.request.command_id) == saved
    assert not state["calls"] and not model.contexts


def test_model_cannot_redirect_a_selected_reference_to_another_job(work_database):
    svc, state, model, saved, _ = setup_work(work_database, work_id="selected-target-job")
    other = svc.submit(P, frame(command_id="other-target-job").request)
    message = "Stop it."
    answering = Answering(control("cancel", other.request.command_id, message))
    submitted = body(saved.request.command_id, message)
    submitted["message_context"] = "Quoted job reference: " + other.request.command_id
    status, response = asyncio.run(
        request(
            app_for(answering, svc, converse=conversation(svc)),
            (),
            "/ask",
            "POST",
            submitted,
        )
    )
    assert status == 200, response
    assert "Specify the exact work" in response["message_receipt"]["action_message"]
    assert svc.read(P, saved.request.command_id) == saved
    assert svc.read(P, other.request.command_id) == other
    assert not state["calls"] and not model.contexts
