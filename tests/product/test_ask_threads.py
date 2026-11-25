"""Durable private conversations use native request custody, not browser grouping."""

import asyncio
import hashlib

import pytest

from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.answering.types import QuestionRequest
from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import SemanticExecutionConfig
from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.product.test_unified_ask import ask
from tests.product.test_unified_ask import request as http_request


def test_read_only_preview_saves_private_writing_with_native_correction_and_no_company_writes(
    scene, tmp_path
):
    import json

    from scripts.serve_company_preview import preview_host
    from tests.product.test_browser_product_e2e import invoke

    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer
    scene.app._app._ask._allow_execution = False
    host = preview_host(scene.app, tmp_path, company_writes=False)
    draft = {
        "thread_id": "preview-private-writing",
        "goal_id": scene.goals["Atlas"].goal_id,
        "draft": "Keep this exact thought — 東京",
        "revision": 0,
        "context": {"label": "Goal context", "text": "Exact original passage"},
    }

    def write(body, headers=scene.headers):
        return invoke(
            host, method="POST", path="/api/ask/threads/draft", headers=headers, body=body
        )

    assert write(draft, tuple(h for h in scene.headers if h[0] != b"x-fyralis-csrf"))[0] == 403
    code, _, raw = write(draft)
    assert code == 200, (code, raw)
    revision = json.loads(raw)["draft_revision"]
    assert write(draft | {"draft": "stale tab"})[0] == 409
    corrected = draft | {
        "draft": "Keep the original and this correction — 東京",
        "revision": revision,
    }
    assert write(corrected)[0] == 200
    cold = preview_host(scene.app, tmp_path, company_writes=False)
    code, _, raw = invoke(
        cold, method="GET", path="/api/ask/threads/preview-private-writing", headers=scene.headers
    )
    assert code == 200
    value = json.loads(raw)
    assert value["draft"] == corrected["draft"] and value["draft_context"] == draft["context"]
    for path in ("/api/goals", "/api/work", "/api/ask/threads/other"):
        assert invoke(host, method="POST", path=path, headers=scene.headers, body={})[0] == 403
    assert not scene.author.turns


def test_thread_page_shares_one_fresh_read_boundary_and_restores_withdrawn_answers(scene):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    async def journey():
        goal = scene.goals["Atlas"]
        parent = None
        for index in range(3):
            body = {
                "request_id": f"page-boundary-{index}",
                "thread_id": "page-boundary",
                "goal_id": goal.goal_id,
                "question": f"Explain Atlas readiness {index}.",
                "message_text": f"Explain Atlas readiness {index}.",
            }
            if parent:
                body["parent_request_id"] = parent
            parent = (await ask(scene.app, scene.headers, body))["conversation_id"]
        service = scene.runtime.answering
        reader = service.capability_reader
        assert reader is not None
        original = service.reauthorize
        observed = []

        def reauthorize(principal, released, **kwargs):
            observed.append(reader._authorized.get())
            return original(principal, released, **kwargs)

        service.reauthorize = reauthorize
        count = len(scene.author.turns)
        code, first = await http_request(scene.app, scene.headers, "/ask/threads/page-boundary")
        assert code == 200 and len(first["messages"]) == 3
        assert len(observed) == 3 and observed[0] is not None
        assert all(scope is observed[0] for scope in observed)
        first_scope = observed[0]
        with scene.runtime.answering.product_requests._connect() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[%s] WHERE tenant_id=%s AND evidence_id=%s",
                ("withdrawn", str(scene.viewer.tenant_id), str(scene.sources["Atlas"].evidence_id)),
            )
        observed.clear()
        code, hidden = await http_request(scene.app, scene.headers, "/ask/threads/page-boundary")
        assert code == 200 and all(
            m.get("saved_reply_unavailable") and not m.get("answer") for m in hidden["messages"]
        )
        assert len(observed) == 3 and observed[0] is not first_scope
        with scene.runtime.answering.product_requests._connect() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE tenant_id=%s AND evidence_id=%s",
                (str(scene.viewer.tenant_id), str(scene.sources["Atlas"].evidence_id)),
            )
        observed.clear()
        code, restored = await http_request(scene.app, scene.headers, "/ask/threads/page-boundary")
        assert code == 200 and restored["messages"] == first["messages"]
        assert observed[0] is not first_scope and len(scene.author.turns) == count

    asyncio.run(journey())


def test_two_threads_cold_reopen_and_private_draft_revision(connection_factory):
    principal = PrincipalContext(
        tenant_id="thread-company", principal_id="founder", policy_version=1
    )
    store = PostgresProductRequests(connection_factory)
    for thread in ("one", "two"):
        request = QuestionRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            question_run_id=f"product-ask:{thread}",
            question=f"Question {thread}",
            user_message=f"Question {thread}",
            goal_id="goal-a",
            thread_id=thread,
            config=SemanticExecutionConfig(product_question=True),
        )
        digest = hashlib.sha256(thread.encode()).hexdigest()
        store.submit(request, digest, None)
        store.submit(request, digest, None)  # Exact request replay cannot add another turn.
    cold = PostgresProductRequests(connection_factory)
    assert {t["thread_id"] for t in cold.threads(principal, "goal-a")["threads"]} == {"one", "two"}
    assert cold.thread(principal, "one")["request_ids"] == ["product-ask:one"]
    assert cold.thread(principal, "two")["request_ids"] == ["product-ask:two"]
    selection = {"text": "Exact selected passage", "label": "Goal context"}
    cold.save_thread_draft(
        principal, "one", "goal-a", "Keep this exact thought 東京", 0, context=selection
    )
    assert cold.thread(principal, "one")["draft"] == "Keep this exact thought 東京"
    assert cold.thread(principal, "one")["draft_context"] == selection
    assert (
        cold.thread(principal.model_copy(update={"policy_version": 2}), "one")["draft_context"]
        == selection
    )
    with pytest.raises(ValueError, match="draft_changed"):
        cold.save_thread_draft(principal, "one", "goal-a", "stale tab", 0)
    other = principal.model_copy(update={"principal_id": "another-person"})
    assert cold.threads(other, "goal-a")["threads"] == []
    with pytest.raises(PermissionError):
        cold.thread(other, "one")


def test_native_thread_continuation_correction_cold_history_and_no_read_dispatch(scene):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: (
        p == scene.viewer and g.goal_id in {v.goal_id for v in scene.goals.values()}
    )

    async def journey():
        goal = scene.goals["Atlas"]
        first = None
        for index, text in enumerate(
            (
                "Atlas cannot move its Friday date. What remains?",
                "Explain the Atlas blocker.",
                "Correction: Atlas can move to Monday. What changes?",
            )
        ):
            body = {
                "request_id": f"thread-turn-{index}",
                "thread_id": "native-thread",
                "question": text,
                "message_text": text,
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            }
            if first:
                body["parent_request_id"] = first["conversation_id"]
            first = await ask(scene.app, scene.headers, body)
        count = len(scene.author.turns)
        status, view = await http_request(scene.app, scene.headers, "/ask/threads/native-thread")
        assert status == 200, view
        assert len(view["messages"]) == 3
        assert view["messages"][-1]["query"].startswith("Correction:")
        assert len(scene.author.turns) == count  # Reading never resumes/dispatches a model.
        row = scene.runtime.answering.product_requests.read(scene.viewer, first["conversation_id"])
        assert first["requested_at"] == row["created_at"].isoformat()
        assert "cannot move its Friday date" in row["question_request"]["question"]
        assert "cannot move its Friday date" in row["question_request"]["message_context"]
        assert row["question_request"]["user_message"].startswith("Correction:")
        assert "cannot move its Friday date" in scene.author.turns[-1].model_dump_json()
        # A forged Goal/thread link is rejected before another model execution.
        denied_body = {
            "request_id": "foreign-goal",
            "thread_id": "native-thread",
            "parent_request_id": first["conversation_id"],
            "question": "What does Boreal need?",
            "message_text": "What does Boreal need?",
            "goal_id": scene.goals["Boreal"].goal_id,
        }
        status, _ = await http_request(scene.app, scene.headers, "/ask", "POST", denied_body)
        assert status == 403 and len(scene.author.turns) == count
        # Source withdrawal protects the saved conversation and restoration reopens it without inference.
        with scene.runtime.answering.product_requests._connect() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[%s] WHERE tenant_id=%s AND evidence_id=%s",
                ("withdrawn", str(scene.viewer.tenant_id), str(scene.sources["Atlas"].evidence_id)),
            )
        status, withdrawn = await http_request(
            scene.app, scene.headers, "/ask/threads/native-thread"
        )
        assert status == 200
        assert all(
            m.get("saved_reply_unavailable") and not m.get("answer") for m in withdrawn["messages"]
        )
        with scene.runtime.answering.product_requests._connect() as c:
            c.execute(
                "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE tenant_id=%s AND evidence_id=%s",
                (str(scene.viewer.tenant_id), str(scene.sources["Atlas"].evidence_id)),
            )
        assert (await http_request(scene.app, scene.headers, "/ask/threads/native-thread"))[
            0
        ] == 200
        assert len(scene.author.turns) == count

    asyncio.run(journey())


def test_native_control_turns_reopen_without_inference_or_automatic_action(scene):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    async def journey():
        goal = scene.goals["Atlas"]
        body = {
            "request_id": "pin-proposal",
            "thread_id": "control-thread",
            "question": "Pin this goal",
            "message_text": "Pin this goal",
            "goal_id": goal.goal_id,
            "goal_version_id": goal.version_id,
        }
        result = await ask(scene.app, scene.headers, body)
        assert result["proposed_action"]["confirmation_required"] is True
        assert result["proposed_action"]["type"] == "set_goal_pin"
        assert not scene.author.turns
        result2 = await ask(scene.app, scene.headers, body)
        assert result2["proposed_action"] == result["proposed_action"]
        status, view = await http_request(scene.app, scene.headers, "/ask/threads/control-thread")
        assert status == 200 and len(view["messages"]) == 1
        assert view["messages"][0]["current_view"] is True
        row = scene.runtime.answering.product_requests.read(scene.viewer, result["conversation_id"])
        assert row["status"] == "completed" and row["control_request"] and row["answer"] is None
        assert (
            not scene.author.turns
        )  # No crash-recovery path can dispatch this read as a model request.

    asyncio.run(journey())


def test_threaded_explanation_preserves_current_question_without_report_interpretation(scene):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer
    from fyralis.semantic_loop import AnswerCall

    original = scene.author.deliberate

    def read_only_author(turn):
        response = original(turn)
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

    scene.author.deliberate = read_only_author

    async def journey():
        goal = scene.goals["Atlas"]
        body = {
            "request_id": "explain-readonly",
            "thread_id": "explain-thread",
            "mode": "quick_answer",
            "question": "Explain this Atlas goal.",
            "message_text": "Explain this Atlas goal.",
            "goal_id": goal.goal_id,
            "goal_version_id": goal.version_id,
        }
        result = await ask(scene.app, scene.headers, body)
        assert result["query"] == body["message_text"]
        assert not result.get("message_receipt")
        row = scene.runtime.answering.product_requests.read(scene.viewer, result["conversation_id"])
        assert row["question_request"]["display_message"] == body["message_text"]
        assert row["question_request"].get("user_message") is None
        assert all(turn.question_user_message is None for turn in scene.author.turns)

    asyncio.run(journey())


def test_older_saved_answer_adopts_private_draft_and_cold_continuation_without_rewriting_original(
    scene,
):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    async def journey():
        goal = scene.goals["Atlas"]
        original = await ask(
            scene.app,
            scene.headers,
            {
                "request_id": "older-origin",
                "question": "Atlas must keep Friday. What is missing?",
                "message_text": "Atlas must keep Friday. What is missing?",
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            },
        )
        count = len(scene.author.turns)
        status, _ = await http_request(
            scene.app,
            scene.headers,
            "/ask/threads/draft",
            "POST",
            {
                "thread_id": "adopted-origin",
                "goal_id": goal.goal_id,
                "origin_request_id": original["conversation_id"],
                "draft": "Keep my exact unfinished follow-up — 東京",
                "revision": 0,
            },
        )
        assert status == 200
        status, view = await http_request(scene.app, scene.headers, "/ask/threads/adopted-origin")
        assert status == 200 and view["draft"] == "Keep my exact unfinished follow-up — 東京"
        assert [message["conversation_id"] for message in view["messages"]] == [
            original["conversation_id"]
        ]
        assert len(scene.author.turns) == count
        status, _ = await http_request(
            scene.app,
            scene.headers,
            "/ask/threads/draft",
            "POST",
            {
                "thread_id": "wrong-origin",
                "goal_id": scene.goals["Boreal"].goal_id,
                "origin_request_id": original["conversation_id"],
                "draft": "Do not borrow Atlas",
                "revision": 0,
            },
        )
        assert status == 403 and len(scene.author.turns) == count
        continued = await ask(
            scene.app,
            scene.headers,
            {
                "request_id": "adopted-followup",
                "thread_id": "adopted-origin",
                "parent_request_id": original["conversation_id"],
                "question": "Who should clarify it?",
                "message_text": "Who should clarify it?",
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            },
        )
        assert continued["status"] == "completed"
        row = scene.runtime.answering.product_requests.read(
            scene.viewer, continued["conversation_id"]
        )
        assert "Atlas must keep Friday" in row["question_request"]["question"]
        assert (
            scene.runtime.answering.product_requests.read(
                scene.viewer, original["conversation_id"]
            )["question_request"].get("thread_id")
            is None
        )

    asyncio.run(journey())


def test_native_control_history_paginates_and_capacity_keeps_the_saved_thread_readable(scene):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    async def query_app(scope, receive, send):
        path, _, query = scope["path"].partition("?")
        await scene.app({**scope, "path": path, "query_string": query.encode()}, receive, send)

    async def journey():
        goal = scene.goals["Atlas"]
        ids = []
        for index in range(64):
            body = {
                "request_id": f"control-page-{index}",
                "thread_id": "paged-controls",
                "question": "Pin this goal",
                "message_text": "Pin this goal",
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            }
            if ids:
                body["parent_request_id"] = ids[-1]
            reply = await ask(scene.app, scene.headers, body)
            ids.append(reply["conversation_id"])
        status, page = await http_request(scene.app, scene.headers, "/ask/threads/paged-controls")
        seen = []
        while True:
            assert status == 200
            assert len(page["messages"]) == 8
            seen = [m["conversation_id"] for m in page["messages"]] + seen
            if not page["earlier_cursor"]:
                break
            status, page = await http_request(
                query_app,
                scene.headers,
                "/ask/threads/paged-controls?before=" + page["earlier_cursor"],
            )
        assert seen == ids and not scene.author.turns
        status, error = await http_request(
            scene.app,
            scene.headers,
            "/ask",
            "POST",
            {
                "request_id": "over-capacity",
                "thread_id": "paged-controls",
                "parent_request_id": ids[-1],
                "question": "Pin this goal",
                "message_text": "Pin this goal",
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            },
        )
        assert status == 409 and error["error"] == "conversation_context_limit"
        status, page = await http_request(scene.app, scene.headers, "/ask/threads/paged-controls")
        assert status == 200 and page["messages"][-1]["conversation_id"] == ids[-1]
        assert not scene.author.turns

    asyncio.run(journey())
