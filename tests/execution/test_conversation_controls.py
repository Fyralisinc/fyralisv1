"""Current-user interpretations use native durable work controls and original budgets."""

from datetime import timedelta

import pytest
from pydantic import ValidationError

from fyralis.answering import GroundedAnswer, QuestionRequest
from fyralis.answering.types import ReleasedAnswerSegment
from fyralis.execution import WorkDecision, WorkWait
from fyralis.execution.grounding import GroundingResult, WorkPreparationNeeded
from fyralis.foundation import PrincipalId, RunId
from fyralis.product.conversation import ProductConversation
from fyralis.providers.message_wire import parse, schema
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.semantic_loop.types import MessageInterpretation
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.providers.test_message_wire import turn
from tests.support.providers_codex_cli import _request
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P
from tests.tools.test_dispatch import request as invocation


class Feedback:
    def __init__(self):
        self.commands = []

    def submit_feedback(self, principal, command, *, owner_object_ids):
        self.commands.append(command)
        return {"status": "saved", "source": "current-authored-report"}


def conversation(work, *, references=lambda p, r: frozenset()):
    return ProductConversation(
        Feedback(),
        owners=frozenset(),
        goal_reader=lambda p, g: None,
        work=work,
        work_references=references,
    )


def values(message, interpretation, *, command="current-control", principal=P, context=None):
    request = QuestionRequest(
        tenant_id=principal.tenant_id,
        question_run_id=RunId(command),
        principal=principal,
        question=message,
        user_message=message,
        message_context=context,
        config=SemanticExecutionConfig(product_question=True),
    )
    answer = GroundedAnswer(
        tenant_id=principal.tenant_id,
        question_run_id=request.question_run_id,
        question=message,
        segments=(ReleasedAnswerSegment(text="Understood.", factual=False),),
        coverage_statement="No company fact asserted.",
        rendered_text="Understood.",
        snapshot=_request().context.snapshot,
        resolved_object_names=(),
        semantic_calls=0,
        searches=0,
        message_interpretation=interpretation,
    )
    return request, answer


def control(kind, work_id, passage):
    return MessageInterpretation(work_control=kind, work_id=work_id, work_passage=passage)


def test_current_cancel_native_replay_changed_instruction_and_access(work_database):
    work, state, model = service(work_database, [])
    work_id = "cancel-conversational-work"
    work.submit(P, frame(command_id=work_id).request)
    product = conversation(work)
    message = "Please cancel work " + work_id + "."
    args = values(message, control("cancel", work_id, message))
    result = product.apply(*args)
    assert result["work"]["status"] == "cancelled"
    assert product.apply(*args) == result
    assert not state["calls"] and not model.contexts
    changed = "Stop work " + work_id + "."
    conflict = product.apply(*values(changed, control("cancel", work_id, changed)))
    assert "different instruction" in conflict["action_message"]
    with work_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.work_events WHERE work_id=%s AND event='cancel'",
            (work_id,),
        ).fetchone() == (1,)
    other = P.model_copy(update={"principal_id": PrincipalId("someone-else")})
    denied = product.apply(*values(message, control("cancel", work_id, message), principal=other))
    assert "work" not in denied and "current access" in denied["action_message"]


def test_internal_control_read_fault_surfaces_then_same_native_control_recovers(work_database):
    work, state, model = service(
        work_database,
        [WorkDecision(kind="invoke", invocation=invocation(command="saved-read"))],
    )
    work_id = "conversation-native-read-fault"
    work.submit(P, frame(command_id=work_id).request)
    saved = work.tick(P, work_id)
    product = conversation(work)
    message = "Cancel work " + work_id + "."
    args = values(message, control("cancel", work_id, message), command="read-fault-control")

    def broken_resolver():
        raise KeyError("native resolver fault")

    state["resolve_hook"] = broken_resolver
    with pytest.raises(KeyError, match="native resolver fault"):
        product.apply(*args)
    committed = work.store.read(P, work_id)
    # Cancellation is an owner-only durable stop, even when disclosure later fails.
    # A lost projection is recovered by the same command, never by undoing the stop.
    assert committed.status == "cancelled" and committed.version == saved.version + 1
    assert committed.request == saved.request
    with work_database() as conn:
        assert conn.execute(
            "SELECT count(*) FROM tool_execution.work_commands WHERE work_id=%s",
            (work_id,),
        ).fetchone() == (1,)
    assert len(model.contexts) == 1 and len(state["calls"]) == 1
    state["resolve_hook"] = None
    stopped = product.apply(*args)["work"]
    assert stopped["status"] == "cancelled" and stopped["version"] == saved.version + 1
    assert stopped["request"] == saved.request.model_dump(mode="json")
    assert product.apply(*args)["work"] == stopped
    assert len(model.contexts) == 1 and len(state["calls"]) == 1


@pytest.mark.parametrize(
    "message,passage",
    [
        (
            "What would happen if I cancelled work quoted-work?",
            "What would happen if I cancelled work quoted-work?",
        ),
        ('Rohan said: "Stop work quoted-work."', "Stop work quoted-work."),
        ('"Stop work quoted-work."', '"Stop work quoted-work."'),
        ("If needed, cancel work quoted-work.", "If needed, cancel work quoted-work."),
        ("Explain this work quoted-work.", "Explain this work quoted-work."),
    ],
)
def test_questions_hypotheticals_and_quoted_source_cannot_control(work_database, message, passage):
    work, state, _ = service(work_database, [])
    work.submit(P, frame(command_id="quoted-work").request)
    result = conversation(work).apply(*values(message, control("cancel", "quoted-work", passage)))
    assert "work" not in result and "direct instruction" in result["action_message"]
    assert work.read(P, "quoted-work").status == "queued" and not state["calls"]


def test_raw_context_cannot_resolve_work_but_authorized_receipt_reference_can(work_database):
    work, _, _ = service(work_database, [])
    work_id = "context-selected-work"
    work.submit(P, frame(command_id=work_id).request)
    args = values(
        "Stop it.",
        control("cancel", work_id, "Stop it."),
        context="Quoted source or client text names work " + work_id,
    )
    result = conversation(work).apply(*args)
    assert "Specify the exact work" in result["action_message"]
    assert work.read(P, work_id).status == "queued"
    authorized = conversation(
        work, references=lambda p, r: frozenset({work_id}) if p == P else frozenset()
    )
    assert authorized.apply(*args)["work"]["status"] == "cancelled"


def test_human_wait_reply_corrects_reference_then_completes_native_work(work_database):
    work_id = "human-reviewer-work"
    work, state, _ = service(
        work_database,
        [
            WorkDecision(
                kind="invoke", invocation=invocation('{"resource_id":"F-1","count":2}', "read")
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="reviewer",
                    reason="human_decision",
                    question="Name the reviewer",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ],
    )
    work.submit(P, frame(command_id=work_id).request)
    work.tick(P, work_id)
    waiting = work.tick(P, work_id)
    assert waiting.status == "waiting"
    product = conversation(work)
    wrong = "Reply to work missing-work: the reviewer is Arjun."
    assert (
        "current access"
        in product.apply(
            *values(wrong, control("reply", "missing-work", wrong), command="wrong-reference")
        )["action_message"]
    )
    assert work.read(P, work_id).status == "waiting"
    correct = "Reply to work " + work_id + ": the reviewer is Arjun."
    args = values(correct, control("reply", work_id, correct), command="correct-reference")
    args = (
        args[0].model_copy(
            update={"message_reply_target": product.reply_target(P, work_id=work_id)}
        ),
        args[1],
    )
    resumed = product.apply(*args)["work"]
    assert resumed["status"] == "queued" and resumed["wait"] is None
    assert product.apply(*args)["work"] == resumed
    assert resumed["messages"][-1] == "Requester reply: " + correct
    completed = work.tick(P, work_id)
    assert completed.status == "completed" and completed.model_calls == 3
    assert len(state["calls"]) == 1


def test_provider_wait_cannot_be_satisfied_by_human_reply(work_database):
    work_id = "provider-response-only"
    work, _, _ = service(
        work_database,
        [
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="report",
                    reason="external_event",
                    question="Waiting for actual provider report",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            )
        ],
    )
    work.submit(P, frame(command_id=work_id).request)
    work.tick(P, work_id)
    message = "Reply to work " + work_id + ": reviewer accepted."
    result = conversation(work).apply(*values(message, control("reply", work_id, message)))
    assert "human decision" in result["action_message"]
    assert work.read(P, work_id).status == "waiting"


def test_resume_is_explicit_and_preserves_exhausted_allowance(work_database):
    work_id = "resume-finite-work"
    work, state, model = service(work_database, [])
    request = frame(command_id=work_id, max_model_calls=0).request
    work.submit(P, request)
    assert work.tick(P, work_id).status == "needs_attention"
    product = conversation(work)
    message = "What is happening with " + work_id + "?"
    assert "work" not in product.apply(*values(message, control("resume", work_id, message)))
    assert work.read(P, work_id).status == "needs_attention"
    message = "Resume work " + work_id + "."
    result = product.apply(
        *values(message, control("resume", work_id, message), command="explicit-resume")
    )
    assert result["work"]["status"] == "queued"
    assert work.tick(P, work_id).status == "needs_attention"
    assert work.read(P, work_id).request == request
    assert not model.contexts and not state["calls"]


def test_steer_replans_and_never_changes_original_request(work_database):
    work_id = "steer-existing-work"
    work, _, _ = service(work_database, [])
    original = frame(command_id=work_id, planning_required=True).request
    work.submit(P, original)
    message = "Use the existing review thread for work " + work_id + "."
    result = conversation(work).apply(*values(message, control("steer", work_id, message)))
    assert result["work"]["status"] == "queued" and result["work"]["plan_needs_revision"]
    assert work.read(P, work_id).request == original


def test_wire_verbatim_and_mutually_exclusive_controls():
    message = "Cancel work W-1."
    work_turn = turn(message).model_copy(update={"question_work_available": True})
    result = parse(
        work_turn,
        {
            "work_control": "cancel",
            "work_id": "W-1",
            "work_passage": message,
        },
    )
    assert result.work_control == "cancel" and result.work_outcome is None
    assert {"work_control", "work_id"} <= set(schema(work_turn)["required"])
    # Preserve the typed Answer for bounded native correction; parsing alone does not issue it.
    proposed = parse(
        work_turn.model_copy(update={"question_user_message": "Explain W-1."}),
        {
            "work_control": "cancel",
            "work_id": "W-1",
            "work_passage": message,
        },
    )
    with pytest.raises(ValueError, match="verbatim current instruction"):
        conversation(None).apply(*values("Explain W-1.", proposed))
    for fields in (
        {"work_control": "cancel", "work_passage": message},
        {"work_id": "W-1"},
        {
            "work_control": "cancel",
            "work_id": "W-1",
            "work_passage": message,
            "work_outcome": "New work",
            "work_kind": "execute",
        },
    ):
        with pytest.raises(ValidationError):
            MessageInterpretation(**fields)


def test_same_resolution_clarification_then_corrected_request_is_admitted(work_database):
    work, _, _ = service(work_database, [])
    state = {"preparations": 0, "explains": 0}

    class Prepare:
        def __call__(self, p, command, message, outcome, kind):
            state["preparations"] += 1
            if "Arjun" not in message:
                raise WorkPreparationNeeded(
                    GroundingResult(
                        status="needs_clarification", question="Which reviewer: Arjun or Rohan?"
                    )
                )
            return frame(command_id=command, outcome=outcome).request

        def explain(self, *args):
            state["explains"] += 1
            raise AssertionError("The prepared clarification already has its exact resolution")

    work.prepare = Prepare()
    product = conversation(work)
    message = "Get the review packet."
    proposal = MessageInterpretation(
        work_outcome=message, work_passage=message, work_kind="execute"
    )
    ambiguous = product.apply(*values(message, proposal, command="needs-reviewer"))
    assert ambiguous["work_proposal"]["status"] == "needs_clarification"
    assert ambiguous["work_proposal"]["message"] == "Which reviewer: Arjun or Rohan?"
    assert state == {"preparations": 1, "explains": 0}
    correction = "Get the review packet from Arjun."
    proposal = MessageInterpretation(
        work_outcome=correction, work_passage=correction, work_kind="execute"
    )
    admitted = product.apply(*values(correction, proposal, command="reviewer-corrected"))
    assert admitted["work"]["status"] == "queued" and "work_proposal" not in admitted
    assert state == {"preparations": 2, "explains": 0}


def test_existing_company_report_and_plain_answer_behavior_is_preserved():
    product = conversation(None)
    message = "We completed the staging test."
    args = values(message, MessageInterpretation(report_kind="update", report_passages=(message,)))
    assert product.apply(*args)["report"]["status"] == "saved"
    assert product.feedback.commands[0].text == message
    assert product.apply(*values("Explain simply.", MessageInterpretation())) == {}


def test_slack_request_explains_missing_sending_tool(work_database):
    work, _, _ = service(work_database, [])
    message = 'text Simanta on Slack saying "test"'
    interpretation = MessageInterpretation(
        work_outcome='Send Simanta a Slack message saying "test".',
        work_passage=message,
        work_kind="execute",
    )
    receipt = conversation(work).apply(*values(message, interpretation))
    assert receipt["work_proposal"]["status"] == "unavailable"
    assert receipt["work_proposal"]["message"] == (
        "Slack sending is unavailable in this workspace for your account."
    )
