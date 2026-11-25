import asyncio
import json
from types import SimpleNamespace

import pytest

from fyralis.foundation import ObjectId, TenantId
from fyralis.product import ProductAskHttpApp
from fyralis.semantic_loop import SemanticExecutionConfig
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


@pytest.mark.parametrize("allow_execution", [False, True])
def test_event_delivery_uses_the_same_authorized_answer_and_hides_revoked_content(allow_execution):
    from fyralis.answering import QuestionRequest

    actor = principal(TenantId("product-ask"))
    request = QuestionRequest(
        tenant_id=actor.tenant_id,
        principal=actor,
        question_run_id="product-ask:events",
        question="What is established?",
    )
    row = {
        "request_id": str(request.question_run_id),
        "status": "completed",
        "question_request": request.model_dump(mode="json"),
        "elapsed_ms": 12,
    }

    class Store:
        allowed = True

        def read(self, principal, request_id):
            assert principal == actor and request_id == row["request_id"]
            return row

        def answer(self, *_):
            if not self.allowed:
                raise PermissionError("revoked private source")
            return SimpleNamespace(
                rendered_text="Released answer.",
                segments=(),
                coverage_statement="bounded",
                matched_question=None,
                state_entry_version_id=None,
                answer_origin="synthesis",
                semantic_calls=1,
                searches=0,
                replayed=False,
            )

    store = Store()
    app = ProductAskHttpApp(
        SimpleNamespace(product_requests=store),
        authenticate=lambda _: actor,
        allow_execution=allow_execution,
    )

    async def run():
        sent = []

        async def send(message):
            sent.append(message)

        await app(
            {"type": "http", "path": "/ask/product-ask:events/events", "method": "GET"}, None, send
        )
        assert sent[0]["headers"][0] == (b"content-type", b"text/event-stream")
        return json.loads(sent[-1]["body"].decode().removeprefix("data: ").strip())

    assert asyncio.run(run())["answer"] == "Released answer."
    store.allowed = False
    denied = asyncio.run(run())
    assert denied == {"status": "failed", "error": "answer_unavailable"}


def test_disabled_ask_cannot_create_cancel_or_resume_pending_work():
    from tests.product.test_browser_product_e2e import invoke as http_invoke

    row = {"status": "pending", "request_id": "pending-original"}
    reads = []

    class Store:
        def read(self, principal, request_id):
            reads.append(request_id)
            return dict(row)

    actor = principal(TenantId("disabled-ask"))
    app = ProductAskHttpApp(
        SimpleNamespace(product_requests=Store()),
        authenticate=lambda _: actor,
        allow_execution=False,
    )
    for path in ("/ask", "/ask/pending-original/cancel", "/ask/pending-original/report"):
        assert http_invoke(app, method="POST", path=path)[0] == 403
    for path in ("/ask/pending-original", "/ask/pending-original/events"):
        assert http_invoke(app, method="GET", path=path)[0] == 422
    assert reads == ["pending-original", "pending-original"] and row["status"] == "pending"


def test_ask_requires_authentication_and_projects_only_released_answer():
    actor = principal(TenantId("product-ask"))

    class Answering:
        product_requests = None
        product_config = SemanticExecutionConfig()

        def __init__(self):
            self.requests = []

        def ask_product(self, request, **kwargs):
            self.requests.append(request)
            segment = SimpleNamespace(model_dump=lambda **_: {"text": "Atlas needs approval."})
            answer = SimpleNamespace(
                rendered_text="Atlas needs approval.",
                segments=(segment,),
                goal_id="atlas",
                replayed=False,
                answer_origin="synthesis",
                matched_question=None,
                state_entry_version_id=None,
                coverage_statement="bounded fixture",
                semantic_calls=1,
                searches=0,
            )
            return answer

    answering = Answering()
    visible = [True]
    reads = []

    def read_person(tenant_id, object_id, viewer):
        reads.append((tenant_id, object_id, viewer))
        return SimpleNamespace(canonical_name="Simanta Gautam") if visible[0] else None

    app = ProductAskHttpApp(
        answering,
        authenticate=lambda headers: actor if headers.get("authorization") else None,
        actor_object_id=ObjectId("configured-person"),
        object_reader=SimpleNamespace(get=read_person),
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
    assert response["mode"] == "quick_answer"
    assert response["conversation_id"].startswith("product-ask:")
    assert response["query"] == "Why is Atlas blocked?"
    assert response["answer"] == "Atlas needs approval."
    assert answering.requests[0].goal_id == "atlas"
    assert answering.requests[0].context_object_ids == ()
    assert answering.requests[0].question == "Why is Atlas blocked?"
    assert answering.requests[0].actor_context is None
    assert answering.requests[0].actor_object_id is None
    from fyralis.product.questions import ProductQuestionCoordinator

    transported = ProductQuestionCoordinator(answering).request(
        actor,
        request_id="text-channel",
        question="Why is Atlas blocked?",
        context_evidence_ids=("manufacturing-original",),
    )
    assert transported.context_evidence_ids == ("manufacturing-original",)
    assert transported.config == answering.requests[0].config
    assert transported.config.prompt_version == "product-ask-v37-source-wording"
    assert answering.requests[0].config.product_question
    assert answering.requests[0].config.search_max_results == 24
    assert answering.requests[0].config.search_max_characters == 16_000
    assert reads == [(actor.tenant_id, ObjectId("configured-person"), actor)]

    visible[0] = False
    assert invoke(
        app,
        headers=((b"authorization", b"Bearer test"),),
        body={"question": "What am I being asked?"},
    ) == (403, {"error": "navigation_denied"})
    assert len(answering.requests) == 1
    visible[0] = True
    assert (
        invoke(
            app,
            headers=((b"authorization", b"Bearer test"),),
            body={"question": "What am I being asked?"},
        )[0]
        == 200
    )
    assert len(answering.requests) == 2
    assert '"Simanta Gautam" (Object configured-person)' in answering.requests[-1].actor_context
    assert "premise is not proof of a recorded request" in answering.requests[-1].actor_context
    assert "proposal made by this person" in answering.requests[-1].actor_context


def test_navigation_reauthorizes_goal_and_does_not_call_model():
    actor = principal(TenantId("product-ask-navigation"))

    class Answering:
        product_requests = None
        product_config = SemanticExecutionConfig()

        def ask_product(self, request, **kwargs):
            raise AssertionError("navigation must not spend a model call")

    reads = []
    app = ProductAskHttpApp(
        Answering(),
        authenticate=lambda _headers: actor,
        goal_reader=lambda principal, goal_id: reads.append((principal, goal_id)),
    )
    status, response = invoke(
        app,
        body={"question": "Show me Atlas", "goal_id": "atlas", "mode": "navigate"},
    )
    assert status == 200
    assert response["mode"] == "navigate"
    assert response["visual_result"] == {"type": "goal_focus", "goal_id": "atlas"}
    assert reads == [(actor, "atlas")]


def test_visual_queries_project_authorized_attention_without_model_calls():
    actor = principal(TenantId("product-ask-visual"))

    class Answering:
        product_requests = None
        product_config = SemanticExecutionConfig()

        def ask_product(self, request, **kwargs):
            raise AssertionError("visual query must not spend a model call")

    projection = {
        "type": "goal_attention",
        "goal_ids": ["atlas", "acme"],
        "emphasis_goal_ids": ["acme"],
    }
    app = ProductAskHttpApp(
        Answering(),
        authenticate=lambda _headers: actor,
        personal_reader=lambda _principal: projection,
    )
    status, response = invoke(
        app,
        body={
            "question": "What needs attention?",
            "mode": "visual_query",
            "visual_type": "goal_attention",
        },
    )
    assert status == 200
    assert response["visual_result"] == {
        "type": "goal_attention",
        "goal_ids": ["atlas", "acme"],
        "emphasis_goal_ids": ["acme"],
    }


def test_action_mode_proposes_version_pinned_command_without_mutation():
    actor = principal(TenantId("product-ask-action"))

    class Answering:
        product_requests = None
        product_config = SemanticExecutionConfig()

        def ask_product(self, request, **kwargs):
            raise AssertionError("action proposal must not spend a model call")

    app = ProductAskHttpApp(
        Answering(),
        authenticate=lambda _headers: actor,
        goal_reader=lambda _principal, _goal_id: SimpleNamespace(
            goal=SimpleNamespace(version_id="atlas-v3")
        ),
    )
    status, response = invoke(
        app,
        body={
            "question": "Pin Atlas",
            "goal_id": "atlas",
            "mode": "action",
            "action": {"type": "set_goal_pin", "pinned": True},
        },
    )
    assert status == 200
    assert response["proposed_action"] == {
        "type": "set_goal_pin",
        "goal_id": "atlas",
        "goal_version_id": "atlas-v3",
        "pinned": True,
        "confirmation_required": True,
    }


def test_auto_mode_selects_bounded_visual_navigation_and_action_contracts():
    actor = principal(TenantId("product-ask-auto"))

    class Answering:
        product_requests = None
        product_config = SemanticExecutionConfig()

        def ask_product(self, request, **kwargs):
            raise AssertionError("unambiguous product intents must not spend a model call")

    projection = {"type": "goal_attention", "goal_ids": ["atlas"], "emphasis_goal_ids": []}
    goal = SimpleNamespace(
        goal=SimpleNamespace(version_id="atlas-v3"),
        gap=SimpleNamespace(assessment_id="atlas-gap-2"),
    )
    app = ProductAskHttpApp(
        Answering(),
        authenticate=lambda _headers: actor,
        goal_reader=lambda _principal, _goal_id: goal,
        personal_reader=lambda _principal: projection,
    )

    status, attention = invoke(app, body={"question": "What needs attention?"})
    assert status == 200
    assert attention["mode"] == "visual_query"
    assert attention["visual_result"]["goal_ids"] == ["atlas"]

    status, navigation = invoke(
        app,
        body={"question": "Focus this Goal", "goal_id": "atlas"},
    )
    assert status == 200
    assert navigation["mode"] == "navigate"

    status, action = invoke(
        app,
        body={"question": "Pin this Goal", "goal_id": "atlas"},
    )
    assert status == 200
    assert action["mode"] == "action"
    assert action["proposed_action"]["type"] == "set_goal_pin"
    assert action["proposed_action"]["pinned"] is True

    status, refresh = invoke(
        app,
        body={"question": "Refresh Next", "goal_id": "atlas"},
    )
    assert status == 200
    assert refresh["mode"] == "action"
    assert refresh["proposed_action"] == {
        "type": "refresh_goal_next",
        "goal_id": "atlas",
        "goal_version_id": "atlas-v3",
        "gap_assessment_id": "atlas-gap-2",
        "confirmation_required": True,
    }


def test_auto_mode_falls_back_to_grounded_answer_for_ambiguous_language():
    actor = principal(TenantId("product-ask-auto-answer"))

    class Answering:
        product_requests = None
        product_config = SemanticExecutionConfig()

        def __init__(self):
            self.requests = []

        def ask_product(self, request, **kwargs):
            self.requests.append(request)
            answer = SimpleNamespace(
                rendered_text="Atlas is waiting on Legal.",
                segments=(),
                goal_id="atlas",
                replayed=False,
                answer_origin="synthesis",
                matched_question=None,
                state_entry_version_id=None,
                coverage_statement="bounded fixture",
                semantic_calls=1,
                searches=0,
            )
            return answer

    answering = Answering()
    app = ProductAskHttpApp(answering, authenticate=lambda _headers: actor)
    status, response = invoke(
        app,
        body={"question": "Should we pin Atlas while Legal reviews it?", "goal_id": "atlas"},
    )
    assert status == 200
    assert response["mode"] == "quick_answer"
    assert response["answer"] == "Atlas is waiting on Legal."
    assert len(answering.requests) == 1


def test_conversation_message_boundaries_fail_before_inference():
    actor = principal(TenantId("message-boundary"))
    app = ProductAskHttpApp(SimpleNamespace(product_requests=None), authenticate=lambda _: actor)
    for body in (
        {"question": "Explain this.", "message_text": "A statement only in quoted context."},
        {
            "question": "Explain this.",
            "message_text": "Explain this.",
            "goal_version_id": "orphan-version",
        },
    ):
        status, result = invoke(app, body=body)
        assert status == 400 and result["error"] == "invalid_ask_request"
    assert invoke(app, body={"question": "Explain this.", "message_text": "Explain this."}) == (
        422,
        {"error": "conversation_unavailable"},
    )


def test_conversational_shortcuts_use_current_message_not_quoted_history():
    from fyralis.product.ask import ProductAskRequest

    message = "Pin this goal"
    request = ProductAskRequest(
        question=message
        + "\n\nReading context (earlier dialogue):\nUpdate: the rollout is complete.",
        message_text=message,
        goal_id="goal:selected",
    ).resolved()
    assert (
        request.mode == "action" and request.action.type == "set_goal_pin" and request.action.pinned
    )
    mixed = "Pin this goal and note that production promotion is pending."
    resolved = ProductAskRequest(
        question=mixed, message_text=mixed, goal_id="goal:selected"
    ).resolved()
    assert (
        resolved.mode == "quick_answer"
        and resolved.action is None
        and resolved.message_text == mixed
    )
