"""Provider-free action adapters execute real native Work and authoring journals."""

import json
from types import SimpleNamespace

import pytest

from fyralis.execution import WorkConflict
from fyralis.product.workspace_actions import WorkspaceActions
from tests.execution.test_modular_company_preparation import (
    run_until_wait_or_terminal,
)
from tests.execution.test_workflow_authoring_service import (
    AuthoringConflict,
    ProposalWorkModel,
    WorkflowDraft,
    begin,
    installed_authoring,
    preserve_and_retire_checkouts,
)


def test_native_work_preparation_submission_controls_and_settled_read(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    from datetime import timedelta

    from fyralis.execution import WorkDecision, WorkWait
    from fyralis.execution.contracts import WorkInput
    from fyralis.execution.preparation_contracts import PreparedCommand, preparation_digest
    from fyralis.foundation import AccessLabel
    from tests.execution.test_runner import frame
    from tests.execution.test_work import service
    from tests.tools.test_dispatch import NOW, P, request

    principal = P
    work, tool_state, _ = service(
        connection_factory,
        [
            WorkDecision(
                kind="invoke", invocation=request('{"resource_id":"F-1","count":2}', command="read")
            ),
            WorkDecision(
                kind="wait",
                wait=WorkWait(
                    key="review",
                    reason="human_decision",
                    question="Name the owner",
                    expires_at=NOW + timedelta(minutes=10),
                ),
            ),
            WorkDecision(kind="complete", evidence_commands=("read",)),
        ],
    )

    def compiled_preparation(actor, command):
        assert actor == principal
        assert command.context.question_run_id == command.command_id
        native = frame(command_id=command.command_id).request.model_copy(
            update={
                "outcome": command.outcome,
                "preparation_version": 1,
                "instruction_digest": preparation_digest(command),
            }
        )
        return PreparedCommand(
            native,
            (
                WorkInput(
                    key="original",
                    kind="evidence",
                    reference="fabricated-original",
                    version="1",
                    content_json='{"message":"Approved fabricated input"}',
                    access=AccessLabel(tenant_id=principal.tenant_id),
                ),
            ),
        )

    work.prepare_command_request = compiled_preparation
    work.authorize_input = lambda actor, item: (
        actor == principal and item.reference == "fabricated-original"
    )
    host = SimpleNamespace(work=work)
    actions = WorkspaceActions(work=work)

    from fyralis.execution import PreparationFeedback

    unavailable = WorkspaceActions(
        work=SimpleNamespace(
            prepare_intent_command=lambda p, c: PreparationFeedback(
                status="needs_clarification",
                message="Protected alternative label",
                alternatives=("private-source",),
            )
        )
    )
    feedback = unavailable.execute(
        principal,
        "work.prepare",
        {
            "instruction": "Choose a method",
            "outcome": "Read current records",
            "context": {"kind": "ask", "question_run_id": "mistaken"},
        },
        request_id="mistaken",
    )
    assert "private-source" not in str(feedback) and "Protected" not in str(feedback)
    assert "corrected request" in feedback["result"]["message"]
    unavailable.authorize(principal, "work.prepare", {}, feedback)
    args = {
        "instruction": "Read the approved fabricated original",
        "outcome": "Return the confirmed native reading",
        "context": {"kind": "ask", "question_run_id": "untrusted-client-placeholder"},
    }
    accepted = actions.execute(principal, "work.prepare", args, request_id="native-chat-work")
    request = accepted["result"]["request"]
    assert request["command_id"] == "native-chat-work"
    assert accepted["result"]["status"] == "queued"
    submitted = actions.execute(principal, "work.submit", request, request_id="next-chat-message")
    assert submitted["result"] == accepted["result"]
    actions.authorize(principal, "work.prepare", args, accepted)
    command = {
        "work_id": request["command_id"],
        "expected_version": accepted["result"]["version"],
        "kind": "cancel",
    }
    cancelled = actions.execute(principal, "work.control", command, request_id="explicit-cancel")
    assert cancelled["result"]["work"]["status"] == "cancelled"
    assert (
        actions.execute(principal, "work.control", command, request_id="explicit-cancel")
        == cancelled
    )
    with pytest.raises(WorkConflict):
        actions.execute(
            principal, "work.control", {**command, "kind": "resume"}, request_id="stale-resume"
        )
    with pytest.raises(WorkConflict, match="Terminal"):
        actions.execute(
            principal,
            "work.control",
            {
                **command,
                "expected_version": cancelled["result"]["work"]["version"],
                "kind": "resume",
            },
            request_id="current-resume",
        )
    actions.execute(
        principal,
        "work.prepare",
        {**args, "context": {"kind": "ask", "question_run_id": "new-explicit-work"}},
        request_id="new-explicit-work",
    )
    done = run_until_wait_or_terminal(host, principal, "new-explicit-work")
    assert done.status == "waiting" and done.wait is not None
    reply = {
        "work_id": "new-explicit-work",
        "expected_version": done.version,
        "kind": "reply",
        "wait_key": done.wait.key,
        "message": "Owner: Preparer.",
    }
    with pytest.raises(WorkConflict):
        actions.execute(
            principal, "work.control", {**reply, "wait_key": "wrong"}, request_id="wrong-wait"
        )
    actions.execute(principal, "work.control", reply, request_id="corrected-wait")
    done = run_until_wait_or_terminal(host, principal, "new-explicit-work")
    assert done.status == "completed"
    with pytest.raises(PermissionError):
        actions.authorize(principal, "work.prepare", args, accepted)
    result = actions.execute(
        principal, "work.read", {"work_id": "new-explicit-work"}, request_id="settled"
    )
    actions.authorize(principal, "work.read", {"work_id": "new-explicit-work"}, result)
    assert result["result"]["work"]["status"] == "completed"
    assert result["result"]["work"]["results"]
    assert len(tool_state["calls"]) == 1


def test_native_authoring_correction_exact_review_trial_and_cold_read(
    connection_factory,
    tmp_path,
    tenant,
    instant,
):
    _, host, principal, _, _, owner, model = installed_authoring(
        connection_factory,
        tmp_path,
        tenant,
        instant,
        mistaken_first=True,
    )
    actions = WorkspaceActions(authoring=owner)
    current = begin(owner, principal, "chat-authoring")
    aid = current["authoring_id"]

    def command(frame, identity, operation, **payload):
        args = {
            "authoring_id": aid,
            "expected_revision": frame["revision"],
            "operation": operation,
            "target_digest": frame.get("review_digest"),
            "payload": payload,
        }
        return actions.execute(principal, "workflow.command", args, request_id=identity)["result"]

    try:
        bad = command(current, "first", "advance")
        assert bad["phase"] == "blocked"
        assert any(item["code"] == "invalid_pointer" for item in bad["feedback"])
        revised = command(
            bad,
            "correct",
            "revise_method",
            message="Use the declared checkout_id output; keep both native checks.",
        )
        reviewed = command(revised, "review", "advance")
        assert reviewed["phase"] == "review"
        with pytest.raises(AuthoringConflict):
            command(bad, "stale-approval", "approve_trial", values=bad["values"])
        host.work.runner.model = ProposalWorkModel(
            WorkflowDraft.model_validate_json(json.dumps(reviewed["draft"]))
        )
        trial = command(
            reviewed, "approved-exact-review", "approve_trial", values=reviewed["values"]
        )
        assert trial["phase"] == "trial"
        from fyralis.app.whatsapp_questions import WhatsAppQuestionWorkerV1

        bridge_worker = WhatsAppQuestionWorkerV1.__new__(WhatsAppQuestionWorkerV1)
        bridge_worker.application = SimpleNamespace(work=host.work)
        bridge_worker.principal = principal
        projected = bridge_worker._workspace_projection({"result": trial})
        assert projected["work"]["request"]["command_id"] == trial["trial_work_id"]
        assert (
            command(reviewed, "approved-exact-review", "approve_trial", values=reviewed["values"])
            == trial
        )
        done = run_until_wait_or_terminal(host, principal, trial["trial_work_id"])
        assert done.status == "completed" and done.tool_calls == 4
        cold = WorkspaceActions(authoring=owner)
        result = cold.execute(
            principal, "workflow.read", {"authoring_id": aid}, request_id="cold-read"
        )
        assert result["result"]["phase"] == "save_review"
        cold.authorize(principal, "workflow.read", {"authoring_id": aid}, result)
        assert len(model.requests) == 2
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, principal)
