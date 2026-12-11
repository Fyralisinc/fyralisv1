"""Conversational teaching records one cheap native instruction, never provider work."""

import json

import pytest

from fyralis.execution.preparation_contracts import PreparationFeedback
from fyralis.product.conversation import ProductConversation
from fyralis.providers.message_wire import parse, schema
from fyralis.semantic_loop.errors import SemanticModelProtocolError
from fyralis.semantic_loop.types import (
    MessageInterpretation,
    WorkflowControlBinding,
    WorkflowControlProposal,
)
from tests.execution.test_conversation_controls import Feedback, values
from tests.providers.test_message_wire import turn

WORKFLOW = "workflow:native-1"
DIGEST = "a" * 64


class Authoring:
    def __init__(self):
        self.reads, self.controls, self.begins, self.drafts = [], [], [], []
        self.projection = {"authoring_id": WORKFLOW, "revision": 2, "review_digest": DIGEST}

    def read(self, principal, authoring_id):
        assert authoring_id == WORKFLOW
        self.reads.append((principal, authoring_id))
        return self.projection

    def record_control(self, principal, authoring_id, **command):
        assert authoring_id == WORKFLOW
        if command["expected_revision"] != 2 or command["target_digest"] != DIGEST:
            raise ValueError("This review changed; read the current plan.")
        self.controls.append(command)
        return {**self.projection, "pending_instruction": command["passage"]}

    def begin(self, principal, command):
        self.begins.append(command)
        return self.projection

    def begin_draft(self, principal, command):
        self.drafts.append(command)
        return self.projection


def test_explicit_workflow_intent_creates_a_draft_from_the_signed_instruction():
    message = "Reconcile incoming deliveries using accepted quantities."
    request, answer = values(message, MessageInterpretation())
    authoring = Authoring()

    result = product(authoring).apply(
        request.model_copy(update={"message_assignment": "add_workflow"}), answer
    )

    assert result == {"workflow": authoring.projection}
    assert [draft.instruction for draft in authoring.drafts] == [message]
    assert authoring.drafts[0].context.question_run_id == str(request.question_run_id)
    assert not authoring.begins


def test_ordinary_ask_routes_a_current_workflow_draft_through_the_existing_command():
    text = "Could you turn this inspection check into a reusable workflow?"
    request, answer = values(text, creation("workflow", text))
    authoring = Authoring()
    assert product(authoring).apply(request, answer) == {"workflow": authoring.projection}
    assert [draft.instruction for draft in authoring.drafts] == [text]
    assert not authoring.begins


@pytest.mark.parametrize(
    "text",
    [
        'The runbook says "Create a workflow for the inspection."',
        "How do I create a workflow for inspections?",
        "If we get approval, create a workflow for inspections.",
        "Don't create a workflow for inspections.",
    ],
)
def test_ordinary_creation_requires_a_current_direct_instruction(text):
    authoring = Authoring()
    receipt = product(authoring).apply(*values(text, creation("workflow", text)))
    assert receipt.get("action_message") and not authoring.drafts


def creation(kind, text, *, outcome=None, pursue=False):
    return MessageInterpretation.model_validate(
        {
            "create_record": {
                "kind": kind,
                "passage": text,
                "desired_state": outcome,
                "pursue": pursue,
            },
        }
    )


def product(authoring, *, work=None, owned=True):
    return ProductConversation(
        Feedback(),
        owners=frozenset(),
        goal_reader=lambda *_: None,
        work=work,
        workflow_authoring=authoring,
        workflow_references=lambda p, r: frozenset({WORKFLOW}) if owned else frozenset(),
    )


def control(operation, message, **changes):
    return MessageInterpretation(
        workflow_control=WorkflowControlProposal(
            **{
                "operation": operation,
                "authoring_id": WORKFLOW,
                "expected_revision": 2,
                "target_digest": DIGEST,
                "passage": message,
                **changes,
            }
        )
    )


@pytest.mark.parametrize(
    "operation,message",
    [
        ("answer", "The owner is Maya."),
        ("answer", "Yes."),
        ("revise_case", "For this case, count the accepted quantity."),
        ("revise_method", "For future cases, count the accepted quantity."),
        ("approve_trial", "Please run this reviewed plan."),
        ("save_method", "Save this method for future cases."),
        ("cancel", "Stop this workflow."),
    ],
)
def test_current_owned_workflow_directive_records_only_a_pending_native_instruction(
    operation, message
):
    authoring = Authoring()
    result = product(authoring).apply(*values(message, control(operation, message)))
    assert result["workflow"]["authoring_id"] == WORKFLOW
    assert len(authoring.controls) == 1
    assert authoring.controls[0]["passage"] == message
    assert authoring.controls[0]["operation"] == operation


@pytest.mark.parametrize(
    "operation,message",
    [
        ("approve_trial", "yes"),
        ("approve_trial", "How do I run this plan?"),
        ("approve_trial", "> Run this plan."),
        ("save_method", "Do not save this method."),
        ("revise_method", "Use accepted quantity."),
        ("revise_case", "Use accepted quantity."),
        ("cancel", "If the check fails, stop this workflow."),
        ("answer", "Could we change the recipient."),
        ("save_method", "Save this report."),
    ],
)
def test_questions_quotes_hypotheticals_and_ambiguous_scope_do_not_record(operation, message):
    authoring = Authoring()
    result = product(authoring).apply(*values(message, control(operation, message)))
    assert "action_message" in result and not authoring.controls


def test_client_context_cannot_issue_a_reference_but_explicit_current_id_can():
    authoring = Authoring()
    p = product(authoring, owned=False)
    message = "Run this reviewed plan."
    result = p.apply(*values(message, control("approve_trial", message), context=WORKFLOW))
    assert "Open the saved workflow" in result["action_message"] and not authoring.controls
    explicit = "Run this reviewed plan " + WORKFLOW + "."
    assert "workflow" in p.apply(*values(explicit, control("approve_trial", explicit)))
    stale = p.apply(*values(explicit, control("approve_trial", explicit, expected_revision=1)))
    assert "review changed" in stale["action_message"] and len(authoring.controls) == 1


def test_wire_optional_old_bytes_closed_verbatim_and_single_operation():
    assert "workflow_control" not in MessageInterpretation().model_dump_json()
    message = "For future cases, count accepted quantity."
    payload = control("revise_method", message).model_dump(mode="json")
    binding = WorkflowControlBinding(
        authoring_id=WORKFLOW,
        expected_revision=2,
        target_digest=DIGEST,
        description="Quantity reconciliation method",
    )
    request = turn(message).model_copy(update={"question_workflow_controls": (binding,)})
    wire = {"workflow_control": {"operation": "revise_method", "passage": message}}
    assert parse(request, wire).workflow_control.operation == "revise_method"
    assert "workflow_control" in schema(request)["required"]
    with pytest.raises(SemanticModelProtocolError, match="not_verbatim"):
        parse(request.model_copy(update={"question_user_message": "Explain the workflow."}), wire)
    with pytest.raises(ValueError):
        MessageInterpretation.model_validate_json(json.dumps({**payload, "work_outcome": "Run"}))
    with pytest.raises(ValueError):
        MessageInterpretation.model_validate_json(
            json.dumps({**payload, "report_kind": "correction", "report_passages": [message]})
        )


def test_saved_workflow_read_only_rehydrates_authorized_projection():
    authoring = Authoring()
    result = product(authoring).read(None, {"workflow": {"authoring_id": WORKFLOW}})
    assert result["workflow"] == authoring.projection
    assert len(authoring.reads) == 1 and not authoring.controls and not authoring.begins


def test_unavailable_projection_recovers_but_internal_read_fault_is_not_absence():
    authoring = Authoring()
    p = product(authoring)
    saved = {"workflow": {"authoring_id": WORKFLOW}}
    original = authoring.read

    def denied(*args):
        raise PermissionError("Source revoked")

    authoring.read = denied
    assert "workflow" not in p.read(None, saved)
    authoring.read = original
    assert p.read(None, saved)["workflow"] == authoring.projection

    def broken(*args):
        raise KeyError("Native resolver fault")

    authoring.read = broken
    with pytest.raises(KeyError, match="resolver fault"):
        p.read(None, saved)


@pytest.mark.parametrize(
    "status,slot,expected_begin",
    [
        ("unavailable", "method", True),
        ("needs_clarification", "method", True),
        ("denied", "method", False),
        ("unavailable", "workspace", False),
    ],
)
def test_missing_ambiguous_method_teaches_but_denial_does_not(status, slot, expected_begin):
    class Work:
        prepare = None

        def prepare_intent_command(self, principal, command):
            return PreparationFeedback(
                status=status, slot=slot, message="Native preparation feedback"
            )

        def prepare_intent(self, *args, **kwargs):
            pytest.fail("Preflight feedback cannot cause another preparation or action")

    authoring = Authoring()
    message = "Reconcile supplier exceptions from my files."
    result = product(authoring, work=Work()).apply(
        *values(
            message,
            MessageInterpretation(
                work_outcome="Prepare supplier exceptions",
                work_kind="execute",
                work_passage=message,
                complete_goal=True,
            ),
        )
    )
    assert bool(authoring.begins) is expected_begin
    assert ("workflow" in result) is expected_begin
    if expected_begin:
        assert authoring.begins[0].instruction == message
        assert authoring.begins[0].outcome == "Prepare supplier exceptions"


@pytest.mark.parametrize("expiry", [None, "2026-12-03", "2026-12-03T18:00:00Z"])
def test_unsupported_maintenance_preserves_its_deadline_and_does_not_author_one_off(expiry):
    class Work:
        prepare = None

        def prepare_intent_command(self, principal, command):
            assert command.kind == "maintain_outcome"
            return PreparationFeedback(
                status="unavailable", slot="method", message="No applicable saved method."
            )

    authoring = Authoring()
    end = expiry or "2026-12-03"
    message = f"Keep the ticket current until {end}."
    result = product(authoring, work=Work()).apply(
        *values(
            message,
            MessageInterpretation(
                work_outcome="Monitor the exact ticket",
                work_kind="maintain_outcome",
                work_passage=message,
                work_values={"ends_at": expiry} if expiry else {},
            ),
        )
    )
    assert not authoring.begins and "workflow" not in result and "work" not in result
    assert "monitoring method" in result["work_proposal"]["message"]
    assert ("timezone" in result["work_proposal"]["message"]) == (expiry != "2026-12-03T18:00:00Z")
