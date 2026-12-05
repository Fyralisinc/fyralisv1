import asyncio
import json
from dataclasses import replace

import pytest

from fyralis.app import GoalHostPolicy
from fyralis.execution import WorkDecision, WorkPreparer, WorkTemplate
from fyralis.foundation import AccessLabel
from fyralis.semantic_loop import AnswerCall
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolResource
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.product.test_product_human_feedback import browser
from tests.tools.test_dispatch import request as invocation


@pytest.mark.parametrize("authorized", [True, False])
def test_ordinary_ask_prepares_native_work_replays_and_returns_actual_result(
    clarifications, connection_factory, authorized
):
    runtime, model, viewer, goal, _, feedback, _ = clarifications()
    actor = feedback._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    svc, state, execution = service(
        connection_factory,
        [
            WorkDecision(
                kind="invoke",
                invocation=invocation('{"resource_id":"F-1","count":2}', command="finding"),
            ),
            WorkDecision(kind="complete", evidence_commands=("finding",)),
        ],
    )
    state["connection"] = state["connection"].model_copy(update={"tenant_id": viewer.tenant_id})
    state["grant"] = state["grant"].model_copy(
        update={"tenant_id": viewer.tenant_id, "principal_id": viewer.principal_id}
    )
    state["resources"] = (
        ToolResource(
            connection_id="jira",
            resource_id="F-1",
            role="input",
            label=AccessLabel(tenant_id=viewer.tenant_id),
        ),
    )
    template = WorkTemplate(frame(resource_ids=frozenset({"F-1"})).request, "execute")
    preparer = WorkPreparer(lambda p: (template,) if p == viewer else ())
    svc.prepare = preparer
    svc.authorize = lambda p, r: authorized and preparer.authorize(p, r)
    original = model.deliberate
    message = "Read finding F-1 for review."

    def deliberate(turn):
        answer = original(turn)
        if turn.question_user_message == message:
            answer = answer.model_copy(
                update={
                    "calls": tuple(
                        c.model_copy(
                            update={
                                "message_interpretation": MessageInterpretation(
                                    work_outcome=message, work_passage=message, work_kind="execute"
                                )
                            }
                        )
                        if isinstance(c, AnswerCall)
                        else c
                        for c in answer.calls
                    )
                }
            )
        return answer

    model.deliberate = deliberate
    runtime.goal_gaps._reader_authorizer = policy.product_goal_authorizer
    runtime = replace(runtime, work=svc, goal_clarifications=feedback)
    app, _, headers = browser(runtime, policy)

    async def call(path, method="GET", body=None):
        sent = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(body or {}).encode()}

        async def send(item):
            sent.append(item)

        await app(
            {"type": "http", "method": method, "path": path, "headers": list(headers)},
            receive,
            send,
        )
        raw = b"".join(i.get("body", b"") for i in sent[1:])
        if raw.startswith(b"data: "):
            raw = raw[6:].strip()
        return sent[0]["status"], json.loads(raw)

    async def workflow():
        status, answer = await call(
            "/ask",
            "POST",
            {
                "request_id": "ask-work-native",
                "question": message,
                "message_text": message,
                "goal_id": goal.goal_id,
                "goal_version_id": goal.version_id,
            },
        )
        if status == 202:
            status, answer = await call("/ask/" + answer["conversation_id"] + "/events")
        assert status == 200 and answer["status"] == "completed", answer
        if not authorized:
            receipt = answer["message_receipt"]
            assert "work" not in receipt and receipt["work_proposal"]["status"] == "not_authorized"
            assert not state["calls"] and not execution.contexts
            return
        work = answer["message_receipt"]["work"]
        assert work["status"] == "queued" and work["request"]["resource_ids"] == ["F-1"]
        calls = model.calls
        work_id = work["request"]["command_id"]
        svc.tick(viewer, work_id)
        svc.tick(viewer, work_id)
        status, replay = await call("/ask/" + answer["conversation_id"])
        current = replay["message_receipt"]["work"]
        assert status == 200 and current["status"] == "completed" and model.calls == calls
        assert json.loads(current["results"][0]["data_json"])["text"] == "F-1:2"
        assert len(state["calls"]) == 1 and len(execution.contexts) == 2

    asyncio.run(workflow())
