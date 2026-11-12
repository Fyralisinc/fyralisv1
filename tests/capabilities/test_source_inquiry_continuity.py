"""Ordinary source updates change the pending evidence step without inventing a reply."""

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_requests import HumanInteraction
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    HumanInquiryNeed,
    SemanticTurnResponse,
    reconciliation_request,
)
from scripts.support.alpen_inquiry_inputs import current_checkpoint, review_current
from tests.capabilities.test_human_inquiry_loop import NEED, HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, AnswerIntake, NoModel, observed
from tests.retrieval.conftest import principal, register_object


@pytest.mark.parametrize("changes_need", [False, True])
def test_ordinary_source_revises_same_open_inquiry_and_only_obsolete_contact(
    connection_factory, tenant, instant, changes_need
):
    learning = HumanLearning()
    actors = {}

    class Reader:
        def deliberate(self, turn):
            report = next(
                e for e in turn.context.visible_evidence if "compatibility sign-off" in e.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=report.content, factual=True, citation_handles=(report.handle,)
                            ),
                        ),
                        coverage_statement="Attributed update; execution remains unverified.",
                    ),
                )
            )

    def grant(p, _owner):
        actor = actors.get(str(p.principal_id))
        return GoalDeclarationGrant(actor_object_id=actor) if actor else None

    def compose(model=learning, reader=None):
        return compose_runtime(
            connection_factory,
            reader or Reader(),
            identity_model=NoModel(),
            scientific_learning_model=model,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(instant),
        )

    app = compose()
    viewer = principal(tenant)
    employee = viewer.model_copy(update={"principal_id": PrincipalId("maya")})
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    actors[str(employee.principal_id)] = maya.object_id
    initial, _context = observed(
        app,
        viewer,
        company,
        "Alpen: Maya implemented this release; its unrecorded prerequisite remains unknown.",
        "source-continuity-anchor",
        (maya,),
    )
    first = app.human_inquiries.discover(viewer, "source-continuity")
    question = app.human_inquiries.get_question(employee, first.outcomes[0].seed_id)
    assert len(app.human_inquiries.inbox(employee)) == 1

    class Intake(AnswerIntake):
        company_name = "Alpen"

        def propose_atomic_joint_batch(self, turn, sources, search, lookup, current, **kwargs):
            result = super().propose_atomic_joint_batch(
                turn, sources, search, lookup, current, **kwargs
            )
            lookup_inquiry = kwargs["lookup_investigations"]
            found = lookup_inquiry(
                {"question": question.question, "resolution_need": question.resolution_need}
            )
            matching = next(
                i for i in found["items"] if i["investigation_id"] == question.investigation_id
            )
            before = reconciliation_request(current(), identity_pending=True)
            lookup_inquiry(
                {
                    "select_investigation_id": matching["investigation_id"],
                    "evidence_handles": [before.trigger_evidence_handles[0].token],
                    "reason": "The original update addresses the existing prerequisite inquiry.",
                }
            )
            packet = reconciliation_request(current(), identity_pending=True)
            result["response"]["investigation_decisions"] = [
                {
                    "investigation": i.handle.token,
                    "disposition": "keep_open",
                    "reason": "An ordinary source changes the account; this is not a reply.",
                    "evidence_handles": [packet.trigger_evidence_handles[0].token],
                    "working_state": (
                        "Maya reports compatibility sign-off was the prerequisite."
                        if changes_need
                        else "Maya reiterates that the release prerequisite is unknown."
                    ),
                    "next_needed": learning.followup_need if changes_need else NEED,
                    "durability": None,
                }
                for i in packet.activated_investigations
            ]
            return result

    source = app.evidence.append_for_identity(
        initial.candidate.model_copy(
            update={
                "source_item_key": "ordinary-release-update",
                "revision_key": "1",
                "revision_order": 1,
                "source_locator": "slack://export/release/20",
                "attributes": (
                    ("slack_thread_timestamp", "10"),
                    ("native_signal_type", "slack.conversations.message.text"),
                ),
                "content": (
                    "Alpen: Maya reports that compatibility sign-off was required before release."
                    if changes_need
                    else "Alpen: Maya reiterates that the release prerequisite is unknown."
                ),
            }
        ),
        "ordinary-release-update",
    ).evidence
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("current-source-review"))
    states = app.object_states.load(tenant, viewer, snapshot, (company.object_id,))
    need = HumanInquiryNeed(
        requested_outcome="Understand the release prerequisite and how it is communicated.",
        materiality="The new source changes what completion meant.",
        source_entry_version_ids=tuple(
            e.entry_version_id
            for t in states.targets
            if t.current
            for e in t.current.active_entries
        ),
        focus_object_ids=(company.object_id,),
        resume_investigation_id=question.investigation_id,
        answer_evidence_id=source.evidence_id,
    )
    checkpoint = current_checkpoint(app, viewer, need)
    intake = Intake()
    done = SharedIdentityBatchRunner(app, intake, CONFIG).run(viewer, (source.evidence_id,))
    assert done.acknowledged
    inquiry = app.investigations.read_current(viewer, (question.investigation_id,))[0]
    assert inquiry.status == "open"
    assert ("compatibility" if changes_need else "unknown") in inquiry.working_state
    assert inquiry.next_needed == (learning.followup_need if changes_need else NEED)
    inbox = app.human_inquiries.inbox(employee)
    assert len(inbox) == (0 if changes_need else 1)
    if not changes_need:
        assert inbox[0]["question_id"] == question.question_id
        return
    obsolete = app.human_inquiries.card(employee, question.question_id)
    assert obsolete["state"] == "superseded"
    with pytest.raises(ValueError, match="no longer open"):
        app.human_inquiries.interact(
            employee,
            question.question_id,
            HumanInteraction(
                command_id="obsolete-snooze",
                action="snooze",
                expected_revision=obsolete["revision"],
            ),
        )
    # A real native review can issue the new useful evidence step; the old request must
    # not occupy the outstanding slot. Existing source is never submitted as a human reply.
    with pytest.raises(PermissionError, match="checkpoint changed"):
        review_current(app, viewer, need, checkpoint, "ordinary-source-reconsideration")
    assert learning.calls == 1
    fresh = current_checkpoint(app, viewer, need)
    assert "compatibility" in str(fresh["states"]) and fresh != checkpoint
    updated = review_current(app, viewer, need, fresh, "ordinary-source-reconsideration")
    assert updated.investigation_id == question.investigation_id
    assert any(
        "compatibility sign-off" in e.statement
        for trajectory in learning.contexts[-1].trajectories
        for e in trajectory.entries
    )
    assert updated.question == learning.followup_question
    inbox = app.human_inquiries.inbox(employee)
    assert [row["question_id"] for row in inbox] == [updated.question_id]
    # Previously issued contact still counts; its supersession is not a refunded slot.
    assert app.human_inquiries.card(employee, question.question_id)["revision"] == 2
    # Historical question identity and its exact text remain readable after supersession.
    assert app.human_inquiries.get_question(employee, question.question_id) == question
    colleague = viewer.model_copy(update={"principal_id": PrincipalId("colleague")})
    read = QuestionRequest(
        tenant_id=tenant,
        principal=colleague,
        question_run_id=RunId("ordinary-source-reader"),
        question="What did Maya report about the compatibility check?",
        context_evidence_ids=(source.evidence_id,),
        context_object_ids=(company.object_id,),
    )
    answer = app.answering.ask(read)
    assert "compatibility sign-off" in answer.segments[0].text
    assert answer.segments[0].citations
    cold = compose(NoModel(), NoModel())
    assert cold.human_inquiries.review(
        viewer, need, "ordinary-source-reconsideration"
    ).result.replayed
    assert cold.human_inquiries.inbox(employee) == inbox
    assert cold.answering.ask(read).replayed

    class Forbidden(Intake):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            raise AssertionError("Cold native intake must replay without a model")

    assert (
        SharedIdentityBatchRunner(cold, Forbidden(), CONFIG)
        .run(viewer, (source.evidence_id,))
        .replayed
    )
    late = HumanAnswer(
        command_id="late-original-reply",
        question_id=question.question_id,
        response_text="Alpen: Maya confirms compatibility sign-off was the prerequisite.",
    )
    saved = cold.human_inquiries.submit_answer(employee, late)
    assert saved.question_id == question.question_id
    assert cold.human_inquiries.submit_answer(employee, late).replayed
    assert cold.human_inquiries.inbox(employee) == inbox
