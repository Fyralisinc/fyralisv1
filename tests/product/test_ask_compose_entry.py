"""Private composer hydration must not require rendering past company answers."""

import asyncio

import pytest

from tests.product.test_pilot_journey_boundaries import scene as scene
from tests.product.test_unified_ask import ask, request


def test_draft_metadata_preserves_writing_and_native_parent_then_continues_normally(
    scene, monkeypatch
):
    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer

    async def query(scope, receive, send):
        path, _, qs = scope["path"].partition("?")
        await scene.app({**scope, "path": path, "query_string": qs.encode()}, receive, send)

    async def journey():
        goal = scene.goals["Atlas"]
        parent = None
        for index in range(2):
            body = {
                "request_id": f"compose-{index}",
                "thread_id": "compose",
                "goal_id": goal.goal_id,
                "question": f"Explain Atlas readiness {index}.",
                "message_text": f"Explain Atlas readiness {index}.",
            }
            if parent:
                body["parent_request_id"] = parent
            parent = (await ask(scene.app, scene.headers, body))["conversation_id"]
        store = scene.runtime.answering.product_requests

        def forbid_goal_projection(*args, **kwargs):
            raise AssertionError("Private Ask must not assemble a Goal assessment or graph")

        async def forbid_reply_read(*args, **kwargs):
            raise AssertionError("Draft hydration must not read saved answer bodies")

        with monkeypatch.context() as patch:
            patch.setattr(scene.runtime.goal_gaps, "get", forbid_goal_projection)
            patch.setattr(scene.runtime.goal_graphs, "read", forbid_goal_projection)
            patch.setattr(scene.app._app._ask, "_request_response", forbid_reply_read)
            code, saved = await request(
                scene.app,
                scene.headers,
                "/ask/threads/draft",
                "POST",
                {
                    "thread_id": "compose",
                    "goal_id": goal.goal_id,
                    "draft": "Keep this exact thought — 東京",
                    "revision": 0,
                    "context": {"label": "Goal context", "text": "Exact selected passage"},
                },
            )
            assert code == 200, saved
            code, draft = await request(query, scene.headers, "/ask/threads/compose?draft=1")
            assert code == 200, draft
            code, listing = await request(
                query, scene.headers, "/ask/threads?goal_id=" + goal.goal_id
            )
            assert code == 200 and listing["threads"][0]["thread_id"] == "compose"
            patch.setattr(scene.runtime.goal_graphs, "_reader_authorizer", lambda *_: False)
            assert (await request(query, scene.headers, "/ask/threads/compose?draft=1"))[0] == 403
        assert code == 200, draft
        assert draft["messages"] == [] and draft["draft"] == "Keep this exact thought — 東京"
        assert draft["draft_context"]["text"] == "Exact selected passage"
        assert (
            draft["latest_request_id"] == parent and draft["latest_request_status"] == "completed"
        )
        # Private writing follows the same person, not historical reply policy stamps.
        same_person = scene.viewer.model_copy(update={"policy_version": 2})
        assert store.thread(same_person, "compose", include_latest=True)["draft"] == draft["draft"]
        with pytest.raises(PermissionError):
            store.thread(
                scene.viewer.model_copy(update={"principal_id": "another-person"}),
                "compose",
                include_latest=True,
            )
        assert (
            await request(query, scene.headers, "/ask/threads/compose?draft=1&before=" + parent)
        )[0] == 400
        count = len(scene.author.turns)
        reply = await ask(
            scene.app,
            scene.headers,
            {
                "request_id": "compose-followup",
                "thread_id": "compose",
                "parent_request_id": draft["latest_request_id"],
                "goal_id": goal.goal_id,
                "question": "What should Atlas clarify next?",
                "message_text": "What should Atlas clarify next?",
            },
        )
        assert reply["status"] == "completed" and len(scene.author.turns) > count
        code, full = await request(scene.app, scene.headers, "/ask/threads/compose")
        assert code == 200 and len(full["messages"]) == 3
        assert "latest_request_id" not in full  # Existing full-thread wire remains unchanged.

    asyncio.run(journey())


def test_draft_metadata_reads_pending_custody_without_starting_inference(scene):
    import hashlib

    from fyralis.answering.types import QuestionRequest
    from fyralis.semantic_loop import SemanticExecutionConfig

    scene.runtime.goal_graphs._reader_authorizer = lambda p, g: p == scene.viewer
    goal = scene.goals["Atlas"]
    pending = QuestionRequest(
        tenant_id=scene.viewer.tenant_id,
        principal=scene.viewer,
        question_run_id="product-ask:compose-pending",
        question="Explain Atlas readiness.",
        user_message="Explain Atlas readiness.",
        goal_id=goal.goal_id,
        thread_id="compose-pending",
        config=SemanticExecutionConfig(product_question=True),
    )
    scene.runtime.answering.product_requests.submit(
        pending, hashlib.sha256(b"pending").hexdigest(), None
    )

    async def query(scope, receive, send):
        path, _, qs = scope["path"].partition("?")
        await scene.app({**scope, "path": path, "query_string": qs.encode()}, receive, send)

    async def journey():
        code, metadata = await request(query, scene.headers, "/ask/threads/compose-pending?draft=1")
        assert code == 200 and metadata["latest_request_status"] == "pending"
        assert (
            metadata["latest_request_id"] == "product-ask:compose-pending"
            and metadata["messages"] == []
        )
        assert not scene.author.turns

    asyncio.run(journey())
