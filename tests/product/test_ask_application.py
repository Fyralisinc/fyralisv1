"""Native worker and HTTP share admission, durable claims and current authority."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

from fyralis.product.ask import ProductAskApplication, ProductAskRequest
from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.product.test_unified_ask import request as http_request


def application(scene):
    return scene.app._app._ask


def turn(key, text="What does Atlas need?"):
    return ProductAskRequest(
        request_id=key,
        thread_id="shared-native-chat",
        question=text,
        message_text=text,
    )


def test_sync_accept_native_run_cold_read_and_http_delivery_share_authority(scene):
    app = application(scene)
    issued = turn("shared-worker").model_copy(
        update={
            "attachment_evidence_ids": (scene.sources["Atlas"].evidence_id,),
        }
    )
    before = len(scene.author.turns)
    accepted = app.accept(scene.viewer, issued)
    assert accepted.status == 202, accepted.payload
    request_id = accepted.payload["conversation_id"]
    assert request_id == "product-ask:shared-worker"
    assert len(scene.author.turns) == before
    assert app.accept(scene.viewer, issued) == accepted
    assert app.read(scene.viewer, request_id) == accepted
    # A new application instance recovers the same native journal without HTTP.
    cold = ProductAskApplication(scene.runtime.answering, conversation=app._conversation)
    completed = cold.run(scene.viewer, request_id)
    assert completed.status == 200 and completed.payload["status"] == "completed", completed
    assert "scope confirmation" in completed.payload["answer"]
    saved = app.questions.read(scene.viewer, request_id)
    assert saved["question_request"]["context_evidence_ids"] == [
        str(scene.sources["Atlas"].evidence_id)
    ]
    calls = len(scene.author.turns)
    assert cold.run(scene.viewer, request_id) == completed
    status, web = asyncio.run(http_request(scene.app, scene.headers, "/ask/" + request_id))
    assert status == 200 and web == completed.payload
    assert len(scene.author.turns) == calls
    with scene.runtime.answering.product_requests._connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[%s] WHERE tenant_id=%s AND evidence_id=%s",
            ("withdrawn", str(scene.viewer.tenant_id), str(scene.sources["Atlas"].evidence_id)),
        )
    denied = cold.read(scene.viewer, request_id)
    assert denied.status in {403, 422} and "answer" not in denied.payload
    status, web = asyncio.run(http_request(scene.app, scene.headers, "/ask/" + request_id))
    assert status == denied.status and web == denied.payload
    with scene.runtime.answering.product_requests._connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE tenant_id=%s AND evidence_id=%s",
            (str(scene.viewer.tenant_id), str(scene.sources["Atlas"].evidence_id)),
        )
    assert cold.read(scene.viewer, request_id) == completed
    assert len(scene.author.turns) == calls


def test_concurrent_native_workers_and_http_use_durable_claim_without_foreign_loop_tasks(scene):
    app = application(scene)
    issued = turn("shared-concurrent")
    accepted = app.accept(scene.viewer, issued)
    assert accepted.status == 202, accepted
    request_id = accepted.payload["conversation_id"]
    scene.author.block = True
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(app.run, scene.viewer, request_id)
        assert scene.author.entered.wait(5)
        try:
            second = executor.submit(app.run, scene.viewer, request_id).result(timeout=5)
            assert second.status == 202, second
            status, web = asyncio.run(http_request(scene.app, scene.headers, "/ask/" + request_id))
            assert status == 202 and web["status"] in {"pending", "running"}
            assert len(scene.author.turns) == 1
        finally:
            scene.author.release.set()
        completed = first.result(timeout=10)
    assert completed.status == 200 and completed.payload["status"] == "completed", completed
    assert len(scene.author.turns) == 2  # One native author search and one grounded answer.
    assert app.read(scene.viewer, request_id) == completed


def test_sync_controls_preserve_disabled_execution_and_native_cancel(scene):
    app = application(scene)
    accepted = app.accept(scene.viewer, turn("shared-cancel"))
    assert accepted.status == 202
    request_id = accepted.payload["conversation_id"]
    app._allow_execution = False
    assert app.accept(scene.viewer, turn("disabled")).status == 403
    assert app.run(scene.viewer, request_id).status == 422
    assert app.cancel(scene.viewer, request_id).status == 403
    app._allow_execution = True
    cancelled = app.cancel(scene.viewer, request_id)
    assert cancelled.status == 200 and cancelled.payload["status"] == "cancelled", cancelled
    assert app.run(scene.viewer, request_id) == cancelled
    assert not scene.author.turns


def test_native_routed_clarification_then_corrected_parent_turn_cold_execution(scene):
    from fyralis.execution import AskTurnIntent
    from fyralis.semantic_loop import AnswerCall

    original_author = scene.author.deliberate

    def grounded_author(native_turn):
        response = original_author(native_turn)
        # The host has already interpreted this turn; the answer author only
        # supplies the grounded answer, rather than a second interpretation.
        return response.model_copy(
            update={
                "calls": tuple(
                    call.model_copy(update={"message_interpretation": None})
                    if isinstance(call, AnswerCall)
                    else call
                    for call in response.calls
                )
            }
        )

    scene.author.deliberate = grounded_author

    calls = []

    def interpret(*, message, context):
        calls.append((message, context))
        if message == "Help with this":
            return AskTurnIntent(route="clarify", reply="Which project should I inspect?")
        return AskTurnIntent(route="answer", search_question="Atlas readiness")

    app = application(scene)
    app._interpret_turn = interpret
    first = app.accept(scene.viewer, turn("route-clarify", "Help with this"))
    assert first.status == 202 and not calls and not scene.author.turns
    clarified = app.run(scene.viewer, first.payload["conversation_id"])
    assert clarified.status == 200
    assert clarified.payload["answer"] == "Which project should I inspect?"
    assert len(calls) == 1 and not scene.author.turns
    followup = turn("route-corrected").model_copy(
        update={"parent_request_id": first.payload["conversation_id"]}
    )
    accepted = app.accept(scene.viewer, followup)
    assert accepted.status == 202 and len(calls) == 1
    cold = ProductAskApplication(scene.runtime.answering, conversation=app._conversation)
    cold._interpret_turn = interpret
    completed = cold.run(scene.viewer, accepted.payload["conversation_id"])
    assert completed.status == 200 and completed.payload["status"] == "completed", completed
    assert "scope confirmation" in completed.payload["answer"]
    assert len(calls) == 2 and len(scene.author.turns) == 2
    assert "Which project should I inspect?" in calls[-1][1]["conversation"]
    assert cold.run(scene.viewer, accepted.payload["conversation_id"]) == completed
    assert len(calls) == 2 and len(scene.author.turns) == 2
