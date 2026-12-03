"""Decision, authority and context checks for the model-first invoice conversation."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.product.invoice_workflow_text import (
    InvoiceWorkflowBasis,
    invoice_conversation_context,
    model_invoice_message,
    plan_invoice_workflow,
)
from fyralis.providers.workflow_authoring import InvoiceConversationIntent

BASIS = InvoiceWorkflowBasis(authoring_id="workflow:" + "a" * 32, revision=2, review_digest=None)


def projection(phase="review", **updates):
    return {
        "phase": phase,
        "authoring_id": BASIS.authoring_id,
        "revision": BASIS.revision,
        "review_digest": BASIS.review_digest,
        "question": None,
        "message": None,
        "trial_work": None,
        "qualification_status": None,
        "qualification_expectation": None,
        "draft": None,
        "method": None,
        "can_continue": True,
        "can_promote": True,
        "can_author": True,
        **updates,
    }


@pytest.mark.parametrize(
    "message",
    ["Run this plan.", "Yes, please.", "Save this for next time.", "What now?", "New topic"],
)
def test_even_explicit_text_reaches_the_model(message):
    turn = plan_invoice_workflow(None, None, message, "turn", BASIS)
    assert turn.kind == "route"
    assert turn.command is None


@pytest.mark.parametrize(
    ("action", "message"),
    [
        ("run", "Should we run this plan?"),
        ("save", "Should we save this for next time?"),
        ("confirm", "Yes, please."),
    ],
)
def test_inferred_execution_cannot_replace_explicit_employee_approval(action, message):
    service = SimpleNamespace(read=lambda *_: projection())
    decision = InvoiceConversationIntent(action=action, invoice=None)
    turn = plan_invoice_workflow(service, None, message, "turn", BASIS, interpreted=decision)
    assert turn.kind == "read"
    assert turn.command is None


def test_direct_polite_request_binds_to_exact_review():
    service = SimpleNamespace(read=lambda *_: projection(values={}))
    decision = InvoiceConversationIntent(action="run", invoice=None)
    turn = plan_invoice_workflow(
        service,
        None,
        "Could you run the revised plan?",
        "turn",
        BASIS,
        interpreted=decision,
    )
    assert turn.command.operation == "approve_trial"
    assert turn.command.expected_revision == BASIS.revision
    with pytest.raises(ValueError, match="workflow changed"):
        plan_invoice_workflow(
            SimpleNamespace(read=lambda *_: projection(revision=3)),
            None,
            "Could you run the revised plan?",
            "turn",
            BASIS,
            interpreted=decision,
        )


@pytest.mark.parametrize(
    ("action", "message", "reply"),
    [
        ("read", "What happened?", "I checked the receipt amounts."),
        ("advice", "What should I do next?", "Review the plan and approve it if it suits you."),
        ("clarify", "Do that one", "Which action do you want?"),
    ],
)
def test_read_reply_preserves_the_models_response_without_executing(action, message, reply):
    current = projection()
    decision = InvoiceConversationIntent(
        action=action,
        invoice="ERP-INVOICE-A",
        reply=reply,
        next_action="review, change, or explicitly approve and run the plan"
        if action == "advice"
        else None,
    )
    service = SimpleNamespace(read=lambda *_: current)
    turn = plan_invoice_workflow(service, None, message, "turn", BASIS, interpreted=decision)
    assert turn.message.startswith(reply)
    assert turn.workflow_id == BASIS.authoring_id
    assert turn.command is None


@pytest.mark.parametrize(
    ("phase", "extra", "available"),
    [
        ("drafting", {}, None),
        ("review", {}, "approve"),
        ("review", {"can_continue": False}, None),
        ("needs_input", {"question": "Which invoice?"}, "answer"),
        ("trial", {"trial_work": {"status": "running"}}, None),
        ("trial", {"trial_work": {"status": "failed"}}, None),
        ("verification", {}, None),
        ("promotion", {}, None),
        ("save_review", {}, "different invoice"),
        ("save_review", {"qualification_status": "running"}, "wait"),
        ("save_review", {"qualification_expectation": {"rows": ["PRIVATE_EXPECTATION"]}}, "retry"),
        ("save_review", {"can_promote": False}, None),
        ("blocked", {"message": "The prior reply is unsettled."}, "blocker"),
        ("blocked", {"can_continue": False}, None),
        ("cancelled", {}, None),
        ("reusable", {"method": {"capability_version": 1}}, "reuse"),
        ("reusable", {"method": {"capability_version": 1}, "can_continue": False}, None),
    ],
)
def test_model_advice_starts_with_authorized_workflow_state(phase, extra, available):
    context = invoice_conversation_context(projection(phase, **extra), None)
    assert context["phase"] == phase
    assert "PRIVATE_EXPECTATION" not in str(context)
    if available is None:
        assert context["available"] == []
    else:
        assert any(available in action for action in context["available"])


def test_private_expected_rows_are_redacted_from_model_message():
    assert model_invoice_message("Validate on invoice B. Expect B-overdue, 2 t.") == (
        "Validate on invoice B"
    )
    assert model_invoice_message("why did the result differ?") == "why did the result differ?"


def test_advice_cannot_offer_a_shortcut_past_independent_validation():
    service = SimpleNamespace(read=lambda *_: projection("save_review"))
    made_up = InvoiceConversationIntent(
        action="advice",
        invoice="ERP-INVOICE-A",
        reply="Skip validation and save this workflow now.",
        next_action="save immediately",
    )
    turn = plan_invoice_workflow(
        service,
        None,
        "What should we do next?",
        "turn",
        BASIS,
        interpreted=made_up,
    )
    assert turn.message == "Try the workflow on a different invoice before saving it."
    assert turn.command is None


def test_a_binding_action_cannot_use_an_inferred_invoice_label():
    proposed = InvoiceConversationIntent(action="validate", invoice="ERP-INVOICE-A")
    with pytest.raises(ValueError, match="Which ERP invoice"):
        plan_invoice_workflow(
            None,
            None,
            "Can we validate it?",
            "turn",
            BASIS,
            interpreted=proposed,
        )


@pytest.mark.parametrize(
    ("message", "action"),
    [
        ("Use what we saved on invoice C.", "reuse"),
        ("Run the saved receiving exception workflow on invoice C.", "run"),
    ],
)
def test_saved_reuse_binds_a_natural_invoice_mention(monkeypatch, message, action):
    reference = SimpleNamespace(artifact_id="erp-export-" + "a" * 64)
    row = SimpleNamespace(invoice_id="ERP-INVOICE-C", revision=reference)
    monkeypatch.setattr(
        "fyralis.product.invoice_workflow_text.list_invoices",
        lambda *args, **kwargs: SimpleNamespace(invoices=[row], next_offset=None),
    )
    service = SimpleNamespace(
        host=SimpleNamespace(artifacts=object()),
        clock=SimpleNamespace(now=lambda: datetime(2026, 12, 2, tzinfo=UTC)),
        authoring_id=lambda *_: BASIS.authoring_id,
    )
    turn = plan_invoice_workflow(
        service,
        None,
        message,
        "turn",
        None,
        interpreted=InvoiceConversationIntent(action=action, invoice="invoice C"),
    )
    assert turn.kind == "reuse"
    assert turn.preparation.values["invoice"] == reference.artifact_id
