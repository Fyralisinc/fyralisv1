"""Authenticated ordinary Ask → grounded admission → saved plan → native work recovery."""

import asyncio
import json
from dataclasses import replace

from fyralis.app import GoalHostPolicy
from fyralis.execution import WorkPreparer, WorkWorker
from fyralis.execution.contracts import (
    CompletionCheck,
    WorkDecision,
    WorkInput,
    WorkPlan,
    WorkPlanStep,
)
from fyralis.execution.grounding import (
    CompanyReferenceCandidate,
    CompanyReferenceResolver,
    GroundedReference,
    GroundedWorkAdmission,
    GroundedWorkPolicy,
)
from fyralis.foundation import AccessLabel, EvidenceId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AnswerCall
from fyralis.semantic_loop.types import MessageInterpretation
from fyralis.tools import ToolResource
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.product.test_product_human_feedback import browser
from tests.retrieval.conftest import commit_evidence, register_object
from tests.tools.test_dispatch import REF, request


def grounded_host(clarifications, connect, decisions):
    runtime, model, viewer, goal, _, feedback, _ = clarifications()
    actor = feedback._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    original = commit_evidence(
        runtime.evidence,
        viewer.tenant_id,
        source="grounded-ask-native-directory",
        item="current",
        content="F-1 has two reviewers named Rohan: Rohan Shah and Rohan Patel.",
    )
    case = register_object(runtime.objects, viewer.tenant_id, "F-1", "ask-grounded-case")
    candidates = []
    for key, native, name in (
        ("case", "F-1", "F-1"),
        ("person", "U1", "Rohan Shah"),
        ("person", "U2", "Rohan Patel"),
    ):
        obj = (
            case
            if key == "case"
            else register_object(
                runtime.objects,
                viewer.tenant_id,
                name,
                "ask-person-" + native,
                kind=ObjectKind.PERSON,
            )
        )
        candidates.append(
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key=key,
                    connection_id="jira" if key == "case" else "slack",
                    native_kind="issue" if key == "case" else "user",
                    native_id=native,
                    canonical_id=str(obj.object_id),
                    source_reference=str(original.evidence_id),
                    source_version=original.stable_payload_digest,
                    access=original.candidate.access,
                ),
                aliases=(name,) if key == "case" else (name, "Rohan"),
                context_ids=frozenset() if key == "case" else frozenset({"F-1"}),
            )
        )
    counts = {"resolve": 0, "build": 0, "allowed": True}

    def current(p, ref):
        readable = runtime.evidence.get(p.tenant_id, original.evidence_id, p)
        return (
            p == viewer
            and readable is not None
            and readable.stable_payload_digest == ref.source_version
            and any(item.reference == ref for item in candidates)
        )

    directory = CompanyReferenceResolver(
        candidates=lambda p: tuple(candidates),
        current=current,
        policy_id="read-review-finding",
        policy_version=1,
        kind="execute",
        required_keys=("case", "person"),
    )

    def resolve(p, message, outcome, kind):
        counts["resolve"] += 1
        return directory(p, message, outcome, kind)

    def build(p, command, message, outcome, refs):
        counts["build"] += 1
        return frame(
            command_id=command,
            outcome=outcome,
            planning_required=True,
            resource_ids=frozenset({refs[0].native_id}),
            checks=(
                CompletionCheck(
                    key="finding",
                    description="Read the selected current finding",
                    tool=REF,
                    resource_ids=frozenset({"F-1"}),
                    pointer="/text",
                    equals_json='"F-1:2"',
                ),
            ),
            max_model_calls=3,
            max_tool_calls=1,
        ).request

    installed_policy = GroundedWorkPolicy(
        "read-review-finding",
        1,
        "execute",
        build,
        lambda p, r, refs: counts["allowed"] and all(current(p, ref) for ref in refs),
    )
    admission = GroundedWorkAdmission(
        connect, policies=lambda p: (installed_policy,), resolve=resolve
    )

    def work(decisions):
        svc, state, execution = service(connect, decisions)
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
        preparer = WorkPreparer(grounded=admission)
        svc.prepare, svc.authorize, svc.labels = preparer, preparer.authorize, admission.labels
        source_input = WorkInput(
            key="grounding-directory",
            kind="evidence",
            reference=str(original.evidence_id),
            version=original.stable_payload_digest,
            content_json=json.dumps({"text": original.candidate.content}),
            access=original.candidate.access,
        )
        svc.inputs = lambda p, r: (source_input,)
        svc.authorize_input = lambda p, item: (
            item == source_input
            and runtime.evidence.get(p.tenant_id, original.evidence_id, p) == original
        )
        return svc, state, execution

    svc, state, execution = work(decisions)
    runtime = replace(runtime, work=svc, goal_clarifications=feedback)
    interpretations = {}
    original_deliberate = model.deliberate

    def deliberate(turn):
        answer = original_deliberate(turn)
        interpretation = interpretations.get(turn.question_user_message)
        if interpretation is not None:
            answer = answer.model_copy(
                update={
                    "calls": tuple(
                        call.model_copy(update={"message_interpretation": interpretation})
                        if isinstance(call, AnswerCall)
                        else call
                        for call in answer.calls
                    )
                }
            )
        return answer

    model.deliberate = deliberate
    return (
        runtime,
        model,
        viewer,
        goal,
        policy,
        svc,
        state,
        execution,
        work,
        counts,
        interpretations,
    )


def caller(app, headers):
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
        raw = b"".join(item.get("body", b"") for item in sent[1:])
        if raw.startswith(b"data: "):
            raw = raw[6:].strip()
        return sent[0]["status"], json.loads(raw)

    return call


async def ask(call, goal, message, key):
    body = {
        "request_id": key,
        "question": message,
        "message_text": message,
        "goal_id": goal.goal_id,
        "goal_version_id": goal.version_id,
    }
    status, answer = await call("/ask", "POST", body)
    if status == 202:
        status, answer = await call("/ask/" + answer["conversation_id"] + "/events")
    assert status == 200 and answer["status"] == "completed", answer
    return answer, body


def plan():
    return WorkDecision(
        kind="plan",
        plan=WorkPlan(
            version=1,
            reason="Read the grounded finding for the selected reviewer",
            steps=(WorkPlanStep(key="read", action="Read and verify the exact finding"),),
            completion_keys=("finding",),
        ),
    )


def test_grounded_authenticated_ask_clarifies_plans_resumes_and_replays_without_regeneration(
    clarifications, connection_factory
):
    (
        runtime,
        model,
        viewer,
        goal,
        policy,
        svc,
        state,
        execution,
        restart,
        counts,
        interpretations,
    ) = grounded_host(clarifications, connection_factory, [plan()])
    ambiguous = "Read F-1 for Rohan."
    corrected = "Read F-1 for Rohan Shah."
    for message in (ambiguous, corrected):
        interpretations[message] = MessageInterpretation(
            work_outcome=message, work_passage=message, work_kind="execute"
        )
    app, _, headers = browser(runtime, policy)
    call = caller(app, headers)

    async def workflow():
        first, _ = await ask(call, goal, ambiguous, "ask-grounded-ambiguous")
        assert first["message_receipt"]["work_proposal"]["status"] == "needs_clarification"
        assert "person" in first["message_receipt"]["work_proposal"]["message"]
        assert counts["resolve"] == 1 and counts["build"] == 0
        assert not execution.contexts and not state["calls"]
        admitted, body = await ask(call, goal, corrected, "ask-grounded-corrected")
        saved = admitted["message_receipt"]["work"]
        assert saved["request"]["admission_id"] and saved["request"]["resource_ids"] == ["F-1"]
        assert saved["status"] == "queued" and not saved["plan_history"]
        assert counts["resolve"] == 2 and counts["build"] == 1
        calls = model.calls
        work_id = saved["request"]["command_id"]
        worker = WorkWorker(
            svc,
            principal=lambda tenant, actor: (
                viewer if (tenant, actor) == (viewer.tenant_id, viewer.principal_id) else None
            ),
        )
        planned = worker.run_once(limit=1)[0]
        assert planned.plan_history == (plan().plan,) and planned.model_calls == 1
        assert planned.tool_calls == 0 and not state["calls"]
        with connection_factory() as conn:
            persisted = conn.execute(
                "SELECT frame_json::jsonb->'plan_history' FROM tool_execution.work "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s",
                (str(viewer.tenant_id), str(viewer.principal_id), work_id),
            ).fetchone()[0]
        assert persisted[0]["version"] == 1
        recovered, remote, continued = restart(
            [
                WorkDecision(
                    kind="invoke",
                    step_key="read",
                    invocation=request('{"resource_id":"F-1","count":2}', command="finding"),
                ),
                WorkDecision(kind="complete", evidence_commands=("finding",)),
            ]
        )
        resumed_worker = WorkWorker(recovered, principal=lambda tenant, actor: viewer)
        assert resumed_worker.run_once(limit=1)[0].tool_calls == 1
        completed = resumed_worker.run_once(limit=1)[0]
        assert completed.status == "completed" and completed.model_calls == 3
        assert (
            completed.request == planned.request and completed.plan_history == planned.plan_history
        )
        assert not resumed_worker.run_once(limit=1)
        assert len(execution.contexts) == 1 and len(continued.contexts) == 2
        assert len(remote["calls"]) == 1 and model.calls == calls
        new_app, _, new_headers = await asyncio.to_thread(
            browser, replace(runtime, work=recovered), policy
        )
        recovered_call = caller(new_app, new_headers)
        status, receipt = await recovered_call("/ask/" + admitted["conversation_id"])
        assert status == 200 and receipt["message_receipt"]["work"]["status"] == "completed"
        result = receipt["message_receipt"]["work"]["results"][0]
        assert json.loads(result["data_json"]) == {"text": "F-1:2"}
        status, replayed = await recovered_call("/ask", "POST", body)
        assert status == 200 and replayed["message_receipt"]["work"]["status"] == "completed"
        assert model.calls == calls and counts["resolve"] == 2 and counts["build"] == 1
        for change in (
            {"max_model_calls": 999},
            {"max_tool_calls": 999},
            {"checks": [saved["request"]["checks"][0] | {"equals_json": '"forged"'}]},
            {
                "resource_ids": ["F-1", "public"],
                "checks": [saved["request"]["checks"][0] | {"resource_ids": ["public"]}],
            },
        ):
            status, denied = await recovered_call("/work", "POST", saved["request"] | change)
            assert status == 403 and denied["error"] == "work_denied"
        assert recovered.read(viewer, work_id) == completed
        assert len(remote["calls"]) == 1 and len(continued.contexts) == 2

    asyncio.run(workflow())


def test_denied_grounded_action_preserves_same_message_report_and_plain_answer(
    clarifications, connection_factory
):
    (runtime, _model, viewer, goal, policy, _, state, execution, _, counts, interpretations) = (
        grounded_host(clarifications, connection_factory, [])
    )
    report = "We completed the previous review."
    request_text = "Read F-1 for Rohan Shah."
    mixed = report + " " + request_text
    interpretations[mixed] = MessageInterpretation(
        report_kind="update",
        report_passages=(report,),
        work_outcome=request_text,
        work_passage=request_text,
        work_kind="execute",
    )
    interpretations["Explain simply."] = MessageInterpretation()
    counts["allowed"] = False
    app, _, headers = browser(runtime, policy)
    call = caller(app, headers)

    async def workflow():
        answer, _ = await ask(call, goal, mixed, "grounded-mixed-report")
        receipt = answer["message_receipt"]
        assert receipt["work_proposal"]["status"] == "denied" and "work" not in receipt
        assert receipt["report"]["status"] == "saved_for_processing"
        original = runtime.evidence.get(
            viewer.tenant_id, EvidenceId(receipt["report"]["evidence_id"]), viewer
        )
        assert original.candidate.content == mixed
        resolved = counts["resolve"]
        plain, _ = await ask(call, goal, "Explain simply.", "grounded-plain-answer")
        assert not plain.get("message_receipt")
        assert counts["resolve"] == resolved and not execution.contexts and not state["calls"]

    asyncio.run(workflow())
