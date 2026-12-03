"""The current-understanding page reads native data without reasoning."""

import asyncio
import json

import httpx2 as httpx
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy
from fyralis.product import ProductGoalBrowserHttpApp
from tests.app.test_contextual_reports import reports as reports


def test_authenticated_understanding_has_explicit_scope_and_no_inference(reports):
    app, viewer, first, second, subject, _ = reports
    from tests.capabilities.test_inquiry_loop import observed

    source, _ = observed(app, viewer, subject, "Line 2: a reported check.", "read-original")
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=app.goal_clarifications._authorizer(
            viewer, first.object_id
        ).actor_object_id,
        human_report_owner_object_ids=frozenset({first.object_id}),
    )
    host = ProductGoalBrowserHttpApp(
        app,
        policy=policy,
        origin="http://test",
        secure_cookie=False,
        bearer_secret=SecretStr("understanding-native-secret-0000000001"),
    )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=host), base_url="http://test"
        ) as client:
            login = await client.post(
                "/session",
                headers={
                    "Origin": "http://test",
                    "Authorization": "Bearer understanding-native-secret-0000000001",
                },
            )
            assert login.status_code == 201, login.text
            result = await client.get(
                "/understanding",
                params={"owner_object_id": first.object_id, "subject_object_id": subject.object_id},
            )
            assert result.status_code == 200, result.text
            assert result.json()["entries"]
            assert (await client.get("/evidence/" + str(source.evidence_id))).status_code == 200
            assert result.json()["subject_name"] == "Line 2"
            assert "not an exhaustive" in result.json()["coverage"]
            denied = await client.get(
                "/understanding", params={"owner_object_id": second.object_id}
            )
            assert denied.status_code == 403

    asyncio.run(exercise())


def test_contextual_ask_cited_answer_and_saved_scope_withdrawal(
    reports, connection_factory, instant
):
    from fyralis.app import UnderstandingContext, compose_runtime, read_understanding
    from fyralis.foundation import FrozenClock
    from fyralis.product.ask import ProductAskHttpApp
    from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
    from tests.capabilities.test_inquiry_loop import CONFIG, observed

    app, viewer, first, _, subject, _ = reports
    source, _ = observed(
        app,
        viewer,
        subject,
        "Line 2: the operator checks the maintenance handover before use.",
        "handover",
    )

    class Reader:
        calls = 0

        def deliberate(self, turn):
            from fyralis.semantic_loop import SearchCall

            self.calls += 1
            records = [
                *turn.context.visible_evidence,
                *(e for page in turn.search_results for e in page.results.visible_evidence),
            ]
            record = next((e for e in records if "maintenance handover" in e.content), None)
            if record is None:
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("maintenance handover",)),)
                )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=record.content, factual=True, citation_handles=(record.handle,)
                            ),
                        ),
                        coverage_statement="One observed report, with limited source coverage.",
                    ),
                )
            )

    selection = UnderstandingContext(
        owner_object_id=first.object_id, subject_object_id=subject.object_id
    )
    original_read = read_understanding(app, viewer, selection, frozenset({first.object_id}))
    assert original_read.entries
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(source.evidence_id),),
        )
    assert not read_understanding(app, viewer, selection, frozenset({first.object_id})).entries
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(source.evidence_id),),
        )
    assert (
        read_understanding(app, viewer, selection, frozenset({first.object_id})).entries
        == original_read.entries
    )
    model = Reader()
    runtime = compose_runtime(
        connection_factory, model, semantic_config=CONFIG, clock=FrozenClock(instant)
    )
    owners = frozenset({first.object_id})
    from unittest.mock import Mock

    conversation = Mock(workflow_authoring=None, reply_target=None)
    http = ProductAskHttpApp(
        runtime.answering,
        authenticate=lambda _: viewer,
        object_reader=runtime.objects,
        understanding_reader=lambda p, c: read_understanding(runtime, p, c, owners),
        understanding_owner_object_ids=owners,
        conversation=conversation,
    )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=http), base_url="http://test"
        ) as client:
            response = await client.post(
                "/ask",
                json={
                    "question": "What does the operator check?",
                    "request_id": "context-native",
                    "mode": "quick_answer",
                    "understanding_context": {
                        "owner_object_id": str(first.object_id),
                        "subject_object_id": str(subject.object_id),
                    },
                },
            )
            for _ in range(100):
                if response.status_code != 202:
                    break
                await asyncio.sleep(0.05)
                response = await client.get("/ask/product-ask:context-native")
            assert response.status_code == 200, response.text
            assert response.json()["segments"][0]["citations"][0]["evidence_id"] == str(
                source.evidence_id
            )
            calls = model.calls
            identifier = response.json()["conversation_id"]
            followup = {
                "request_id": "thread-subject-followup",
                "thread_id": "subject-followup",
                "parent_request_id": identifier,
                "mode": "quick_answer",
                "question": "What does the operator check?",
                "message_text": "What does the operator check?",
            }
            http._understanding_owners = frozenset()
            denied = await client.post("/ask", json=followup)
            assert denied.status_code == 403, denied.text
            assert (await client.get("/ask/" + identifier)).status_code == 403
            assert model.calls == calls
            http._understanding_owners = owners
            restored = await client.get("/ask/" + identifier)
            assert restored.status_code == 200, restored.text
            assert restored.json()["segments"] == response.json()["segments"]
            assert model.calls == calls
            continued = await client.post("/ask", json=followup)
            assert continued.status_code in {200, 202}, continued.text
            if continued.status_code == 202:
                events = await client.get("/ask/" + continued.json()["conversation_id"] + "/events")
                continued_body = json.loads(events.text.split("data: ")[-1])
            else:
                continued_body = continued.json()
            assert continued_body["status"] == "completed", continued_body
            http._understanding_owners = frozenset()
            followup.update(
                request_id="second-thread-followup",
                parent_request_id=continued_body["conversation_id"],
            )
            calls = model.calls
            assert (
                await client.get("/ask/" + continued_body["conversation_id"])
            ).status_code == 403
            denied = await client.post("/ask", json=followup)
            assert denied.status_code == 403, denied.text
            assert model.calls == calls
            conversation.apply.assert_not_called()

    asyncio.run(exercise())


def test_contextual_ask_rejects_foreign_scope_before_inference(reports):
    app, viewer, first, second, subject, _ = reports
    policy = GoalHostPolicy(
        principal=viewer, product_goal_owner_object_ids=frozenset({first.object_id})
    )
    host = ProductGoalBrowserHttpApp(
        app,
        policy=policy,
        origin="http://test",
        secure_cookie=False,
        bearer_secret=SecretStr("understanding-native-secret-0000000001"),
    )

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=host), base_url="http://test"
        ) as client:
            session = await client.post(
                "/session",
                headers={
                    "Origin": "http://test",
                    "Authorization": "Bearer understanding-native-secret-0000000001",
                },
            )
            response = await client.post(
                "/ask",
                headers={"Origin": "http://test", "x-fyralis-csrf": session.json()["csrf_token"]},
                json={
                    "question": "What is known?",
                    "understanding_context": {
                        "owner_object_id": str(second.object_id),
                        "subject_object_id": str(subject.object_id),
                    },
                },
            )
            assert response.status_code == 403, response.text

    asyncio.run(exercise())
