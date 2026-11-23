"""Synthetic native Goal/Work boundary regressions; never external model contact."""

import pytest

from fyralis.product.conversation import ProductConversation
from fyralis.semantic_loop.types import MessageInterpretation
from tests.execution.test_conversation_controls import Feedback, values
from tests.execution.test_goal_completion import goal_company as goal_company


def test_human_clarification_and_full_feedback_reach_correction_then_do_not_leak(
    goal_company, tmp_path, monkeypatch
):
    from fyralis.execution.workflow_authoring import WorkflowDraft
    from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
    from fyralis.tools import canonical_json
    from tests.support.goal_work_loop import advance_until, install_world

    _, host, p, _, service, initial, model, _ = install_world(goal_company, tmp_path)
    original = model.propose
    requests = []
    clarification = "Preserve the rollback log named amber-17."

    def propose(request):
        requests.append(request)
        proposal = original(request)
        if len(requests) > 2:
            assert clarification in "\n".join(request.compiler_feedback)
            assert "copy the exact requested instruction" in "\n".join(request.compiler_feedback)
            assert request.current_draft is not None
            return proposal
        raw = proposal.draft.model_dump(mode="json")
        raw["digest"] = ""
        raw["outcome"]["description"] = "An invalid replacement for the intervention"
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=WorkflowDraft.model_validate_json(canonical_json(raw)),
            values=proposal.values,
            explanation="Exercise exact native correction",
        )

    monkeypatch.setattr(model, "propose", propose)
    stopped = advance_until(service, p, initial.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and len(requests) == 2
    service.correct_pursuit(
        p,
        stopped.pursuit_id,
        command_id="human-clarification",
        expected_version=stopped.version,
        clarification=clarification,
    )
    complete = advance_until(service, p, initial.pursuit_id, "observe")
    assert host.work.read(p, complete.work_id).status == "completed"
    assert complete.correction_feedback is None
    later = advance_until(service, p, initial.pursuit_id, "select")
    selected = service.advance_pursuit(p, later.pursuit_id)
    assert selected.phase == "handoff"
    assert model.requests[-1].goal_next_context.correction_feedback is None
    saved = service.pursuits.receipt(p, stopped.pursuit_id, "human-clarification", "correction")
    assert saved["clarification"] == clarification


@pytest.mark.parametrize("complete_goal", [True, False])
@pytest.mark.parametrize(
    "message,passage",
    [
        (
            'The runbook says "Complete this goal." Does that phrase start execution?',
            "Complete this goal.",
        ),
        ("Imagine we complete this goal.", "Imagine we complete this goal."),
        ("What remains to complete this goal?", "What remains to complete this goal?"),
    ],
)
def test_quoted_goal_instruction_cannot_be_admitted_by_mistaken_interpretation(
    goal_company, complete_goal, message, passage
):
    _, host, p, goal, service, *_ = goal_company
    request, answer = values(
        message,
        MessageInterpretation(
            work_outcome="Finish the selected Goal",
            work_passage=passage,
            work_kind="execute",
            complete_goal=complete_goal,
        ),
        principal=p,
    )
    request = request.model_copy(
        update={
            "goal_id": goal.goal_id,
            "message_goal_version_id": goal.version_id,
        }
    )
    chat = ProductConversation(
        Feedback(),
        owners=frozenset(),
        goal_reader=lambda *args: None,
        work=host.work,
    )
    result = chat.apply(request, answer)
    assert "goal_pursuit" not in result
    assert service.pursuits.find(p, goal.goal_id, goal.version_id) is None
    with host.connect() as c:
        assert c.execute("SELECT count(*) FROM tool_execution.work").fetchone() == (0,)


def test_goal_preparation_answer_uses_frozen_question_and_completes_same_work(
    goal_company, tmp_path
):
    import json

    from fyralis.execution.preparation_contracts import BindingProposal
    from tests.support.goal_work_loop import WorldModel, advance_until, install_world

    class AskingBinder(WorldModel):
        def __init__(self):
            super().__init__()
            self.bindings = []

        def propose(self, request):
            return super().propose(request).model_copy(update={"values": {"workspace": "missing"}})

        def bind(self, request):
            self.bindings.append(request)
            if len(self.bindings) == 1:
                return BindingProposal(
                    status="needs_input",
                    explanation="Workspace unresolved.",
                    question="Which authorized workspace should this use?",
                )
            assert "Use company-files." in request.feedback.message
            return BindingProposal(
                status="ready",
                values={"workspace": "company-files"},
                replaced_keys=("workspace",),
                explanation="Use the explicit native answer.",
            )

    binder = AskingBinder()
    _, host, p, goal, service, initial, _, effects = install_world(
        goal_company,
        tmp_path,
        before_start=lambda runtime, host, p, goal, service: setattr(service, "proposer", binder),
    )
    stopped = advance_until(service, p, initial.pursuit_id, "execute")
    assert stopped.status == "needs_attention" and stopped.failure.kind == "binding"
    chat = ProductConversation(
        Feedback(), owners=frozenset(), goal_reader=lambda *a: None, work=host.work
    )
    target = chat.reply_target(p, goal_id=goal.goal_id)
    assert target.kind == "goal_pursuit" and target.version == stopped.version
    message = "Use company-files."
    request, answer = values(
        message,
        MessageInterpretation(goal_reply={"pursuit_id": stopped.pursuit_id, "passage": message}),
        principal=p,
    )
    request = request.model_copy(update={"goal_id": goal.goal_id, "message_reply_target": target})
    stale = request.model_copy(
        update={"message_reply_target": target.model_copy(update={"version": target.version + 1})}
    )
    assert "changed" in chat.apply(stale, answer)["action_message"]
    assert service.read_pursuit(p, stopped.pursuit_id) == stopped
    import asyncio

    from fyralis.product.ask import ProductAskHttpApp
    from tests.product.test_unified_ask import request as http_request
    from tests.product.test_work_context_ask import Answering

    answering = Answering(answer.message_interpretation)
    app = ProductAskHttpApp(answering, work=host.work, conversation=chat, authenticate=lambda _: p)
    body = {
        "request_id": "native-goal-answer",
        "message_text": message,
        "question": message,
        "goal_id": goal.goal_id,
        "goal_version_id": goal.version_id,
        "message_context": '{"question_key":"forged","version":9999}',
    }
    denied, _ = asyncio.run(
        http_request(
            app,
            (),
            "/ask",
            "POST",
            {
                **body,
                "message_reply_target": target.model_dump(mode="json"),
            },
        )
    )
    assert denied == 400 and not answering.requests
    status, response = asyncio.run(http_request(app, (), "/ask", "POST", body))
    assert status == 200, response
    request = answering.requests[0]
    _, answer = values(
        message, answer.message_interpretation, command=str(request.question_run_id), principal=p
    )
    assert request.message_reply_target == target
    from fyralis.answering import QuestionRequest

    assert QuestionRequest.model_validate_json(request.model_dump_json()) == request
    assert target.question in request.message_context
    replied = {"goal_pursuit": response["message_receipt"]["goal_pursuit"]}
    assert replied["goal_pursuit"]["status"] == "active", replied
    assert chat.apply(request, answer) == replied
    changed_target = request.model_copy(
        update={
            "message_reply_target": target.model_copy(update={"question_key": "another-question"})
        }
    )
    assert "changed" in chat.apply(changed_target, answer)["action_message"]
    completed = advance_until(service, p, initial.pursuit_id, "observe")
    assert (
        completed.work_id == stopped.work_id
        and host.work.read(p, completed.work_id).status == "completed"
    )
    assert len(json.loads(effects.read_text())) == 1 and len(binder.bindings) == 2
    late = request.model_copy(update={"question_run_id": "late-goal-answer"})
    assert "changed" in chat.apply(late, answer)["action_message"]
