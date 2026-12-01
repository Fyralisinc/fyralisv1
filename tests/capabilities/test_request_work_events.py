"""Planned native outgoing action/wait/reply returns to the same capability inquiry."""

import json
from datetime import timedelta

import pytest

from fyralis.app.capability_request_work import RequestWorkCommand, RequestWorkEvidenceCommand
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.execution import WorkDecision, WorkInput, WorkPlan, WorkPlanStep, WorkWait
from fyralis.execution.events import ExternalEvent, ExternalExpectation, WorkEventService
from fyralis.execution.grounding import (
    CompanyReferenceCandidate,
    CompanyReferenceResolver,
    GroundedReference,
)
from fyralis.foundation import AccessLabel
from tests.capabilities.test_operations_service import CONFIRMED, OperationalIntake
from tests.capabilities.test_operations_service import operations_env as operations_env
from tests.capabilities.test_request_work import assess, install
from tests.execution.test_runner import Script
from tests.support.app_shared_identity_batch import CONFIG
from tests.tools.test_dispatch import request


@pytest.mark.parametrize("confirmed", [False, True])
def test_planned_question_verified_native_reply_restart_and_same_inquiry_learning(
    operations_env, confirmed
):
    e = operations_env
    services, state, _, _ = install(e, external=True)
    r = assess(e)
    bridge, work = e.app.capability_request_work, services["work"]
    refs = tuple(
        CompanyReferenceCandidate(
            reference=GroundedReference(
                key="person",
                connection_id="jira",
                native_kind="person",
                native_id=native,
                canonical_id=str(obj.object_id),
                source_reference=str(e.private.evidence_id),
                source_version=e.private.stable_payload_digest,
                access=AccessLabel(tenant_id=e.tenant),
            ),
            aliases=("Maya",),
        )
        for native, obj in (("native-maya", e.actors["Maya"]), ("other-maya", e.actors["loader"]))
    )
    resolver = CompanyReferenceResolver(
        candidates=lambda p: refs,
        current=lambda p, ref: (
            e.app.evidence.get(p.tenant_id, e.private.evidence_id, p) is not None
        ),
        policy_id="request-question",
        policy_version=1,
        kind="execute",
        required_keys=("person",),
    )
    prepare = work.prepare

    def grounded_prepare(p, command_id, message, outcome, kind):
        resolved = resolver(p, message, outcome, kind)
        assert resolved.status == "resolved" and resolved.references[0].native_id == "native-maya"
        return prepare(p, command_id, message, outcome, kind)

    work.prepare = grounded_prepare
    state["grant"] = state["grant"].model_copy(
        update={
            "tenant_id": e.tenant,
            "principal_id": e.planner.principal_id,
        }
    )
    frame = bridge.launch(
        e.planner,
        r.request_id,
        RequestWorkCommand(
            command_id="planned-human-question",
            expected_version=r.version,
            purpose="gap",
        ),
    )
    work_id = frame.request.command_id
    work.runner.model = Script(
        [
            WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Obtain the issued request-bound planner confirmation",
                    steps=(
                        WorkPlanStep(
                            key="ask",
                            action="Ask the exact named planner and await the original answer",
                        ),
                    ),
                    completion_keys=("answer",),
                    unknowns=r.assessment.assessment.missing_conditions,
                ),
            ),
            WorkDecision(kind="invoke", step_key="ask", invocation=request(command="ask-maya")),
            WorkDecision(
                kind="wait",
                step_key="ask",
                wait=WorkWait(
                    key="maya-answer",
                    reason="external_event",
                    question=r.assessment.human_question.question,
                    expires_at=e.instant + timedelta(minutes=30),
                ),
            ),
        ]
    )
    planned = work.tick(e.planner, work_id)
    assert len(planned.plan_history) == 1 and not state["calls"]
    work.tick(e.planner, work_id)
    waiting = work.tick(e.planner, work_id)
    assert waiting.status == "waiting" and len(state["calls"]) == 1
    action = waiting.results[-1]
    native = json.loads(action.data_json)["native_id"]
    events = WorkEventService(
        work,
        authorize_event=lambda p, event: True,
        authorize_expectation=lambda p, f, expected: (
            expected.expected_actor_ids == frozenset({"native-maya"})
        ),
    )
    expectation = ExternalExpectation(
        expectation_id="request-maya",
        wait_key=waiting.wait.key,
        originating_action_id=action.command_id,
        connection_id="jira",
        conversation_id="F-1",
        thread_id=native,
        native_request_id=native,
        expected_actor_ids=frozenset({"native-maya"}),
        expires_at=waiting.wait.expires_at,
    )
    events.register(e.planner, work_id, expectation, expected_version=waiting.version)
    candidate = e.stock.candidate.model_copy(
        update={
            "source_item_key": "event-maya-answer",
            "revision_key": "r1",
            "content": (
                "CementCo: "
                + CONFIRMED
                + " Planner confirms this request's allocation and booking."
            )
            if confirmed
            else "CementCo: Stock is present, but this request's allocation "
            "and booking are still unknown.",
            "author_locator": "person-object:" + str(e.actors["Maya"].object_id),
            "source_locator": "fixture://captured-native/maya-answer",
        }
    )
    source = e.app.evidence.append_for_identity(candidate, "capture-native-maya-answer").evidence
    original = WorkInput(
        key="event:maya-answer",
        kind="evidence",
        reference=str(source.evidence_id),
        version=source.stable_payload_digest,
        content_json=json.dumps({"text": candidate.content}),
        access=candidate.access,
    )
    event = ExternalEvent(
        connection_id="jira",
        native_event_id="maya-answer",
        actor_id="native-maya",
        conversation_id="F-1",
        thread_id=native,
        in_reply_to_id=native,
        occurred_at=e.instant,
        received_at=e.instant,
        inputs=(original,),
    )
    unrelated = event.model_copy(
        update={"native_event_id": "other-thread", "thread_id": "other-thread"}
    )
    assert events.ingest(e.planner, unrelated).status == "pending"
    intake = OperationalIntake()
    command = RequestWorkEvidenceCommand(
        command_id="learn-native-reply",
        expected_version=r.version,
        work_id=work_id,
        evidence_id=source.evidence_id,
    )
    with pytest.raises(PermissionError):
        bridge.learn(
            e.planner,
            r.request_id,
            command,
            runner=SharedIdentityBatchRunner(e.app, intake, CONFIG),
        )
    assert intake.calls == 0
    # Recreate the composition from the same native work/inbox rows; no resend or reset.
    e.app = e.compose(work_factory=services["factory"])
    bridge, work = e.app.capability_request_work, e.app.work
    events = WorkEventService(
        work,
        authorize_event=lambda p, event: True,
        authorize_expectation=lambda p, f, expected: True,
    )
    delivered = events.ingest(e.planner, event)
    assert delivered.status == "delivered" and delivered.work_id == work_id
    assert delivered.frame.model_calls == waiting.model_calls
    assert delivered.frame.request == waiting.request
    assert delivered.frame.plan_needs_revision
    assert events.replay(e.planner, "jira", "maya-answer").status == "delivered"
    assert len(state["calls"]) == 1
    learned = bridge.learn(
        e.planner, r.request_id, command, runner=SharedIdentityBatchRunner(e.app, intake, CONFIG)
    ).request
    assert learned.status == ("ready" if confirmed else "needs_information")
    assert learned.assessment.assessment.capability.version == (2 if confirmed else 1)
    if not confirmed:
        assert learned.assessment.assessment.missing_conditions
        assert learned.assessment.human_question is not None and learned.commitment is None
    assert learned.assessment.investigation_id == r.assessment.investigation_id
    assert source.evidence_id in learned.evidence_ids
    assert len(bridge.list(e.planner, r.request_id)) == 1
    assert events.replay(e.planner, "jira", "maya-answer").status == "delivered"
