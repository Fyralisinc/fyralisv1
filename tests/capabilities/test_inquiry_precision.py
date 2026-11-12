"""Authored precision case through native intake, inquiry, correction, Ask and recovery.

The fixture supplies semantic judgments; emitted-policy tests separately check the model contract.
No paid provider or claim of autonomous semantic improvement is involved.
"""

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime, read_understanding
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_clarifications import HumanFeedbackRequest
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.app.understanding import UnderstandingContext
from fyralis.foundation import EvidenceId, FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SemanticTurnResponse,
    reconciliation_request,
)
from fyralis.semantic_loop.capability_inquiries import CapabilityHumanQuestion
from fyralis.semantic_loop.learning_assessment import LearningObservation
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningProposal,
    LearningSeedProposal,
)
from fyralis_evaluation.learning_meaning_fixture import fixture_output
from tests.capabilities.test_contextual_walkthrough import WalkthroughIntake
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel
from tests.retrieval.conftest import principal, register_object
from tests.support.semantic_loop_native_learning_effect import capability_review, native_effect

INITIAL = (
    "Alpen: Maya prepares Line 2 handover using the output sheet and operator conversation. "
    "The sheet does not explain what remains before handover."
)
REPLY = (
    "Alpen: Maya says Complete records target quantity. After grade changes, Noor reconciles "
    "labels against the order before Maya hands over. On Tuesday they caught a label mismatch "
    "in conversation. Maya does not identify its line or run, or confirm a readiness call. "
    "She does not know whether a written or approved procedure exists."
)
CORRECTION = (
    "Alpen: Maya corrects her earlier account: Tuesday's mismatch involved Line 3 run R17. "
    "She still cannot confirm it was marked Complete or that Noor made a readiness call. "
    "No procedure record or approval has been verified."
)
ACCOUNTS = (
    INITIAL,
    INITIAL + " " + REPLY,
    INITIAL
    + " Maya reports the grade-change label check and quantity meaning of Complete. "
    + CORRECTION,
)
QUESTION = "How do recorded completion and handover readiness relate in Maya's work?"
FOLLOWUPS = (
    "What does Complete on the output sheet mean for your handover? Please correct the premise.",
    "Which line and run did Tuesday's label mismatch involve? "
    "Please correct the premise if needed.",
    "For Line 3 run R17, what does the original output sheet record about completion?",
)


class PrecisionIntake(WalkthroughIntake):
    def __init__(self):
        super().__init__()
        self.feedback = []

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        if kwargs["repair_feedback"] is not None:
            self.feedback.append(kwargs["repair_feedback"]["code"])
            assert self.feedback[-1] == "new_context_requires_review"
            assert len(self.feedback) <= 2
        # Reuse the working fixture's native lookup/selection correction on new context.
        output = super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )
        packet = reconciliation_request(current(), identity_pending=True)
        source = next(
            e.content for e in packet.evidence if e.handle == packet.trigger_evidence_handles[0]
        )
        stage = (INITIAL, REPLY, CORRECTION).index(source)
        if kwargs["repair_feedback"] is not None:
            for decision in output["response"]["investigation_decisions"]:
                decision.update(working_state=ACCOUNTS[stage], next_needed=FOLLOWUPS[stage])
            return output
        row = output["response"]["objects"][0]["beliefs"][0]
        question = "What does Maya report about completion and handover?"
        prior = next((b for o in packet.objects for b in o.beliefs if b.topic == question), None)
        row.update(
            belief=prior.belief.token if prior else None,
            stable_question=question,
            current_answer=ACCOUNTS[stage],
            inherit_prior_support=prior is not None,
        )
        return output


class PrecisionLearning:
    def __init__(self):
        self.calls = 0
        self.focuses = []

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        stage = self.calls
        self.calls += 1
        self.focuses.append(request.human_need.focus_object_ids)
        prior = next(iter(request.resumable_investigations), None)
        seeds = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=QUESTION,
                        why_useful="Clarify quantity reporting versus handover readiness.",
                        focus_object_ids=request.human_need.focus_object_ids,
                        source_entry_version_ids=tuple(
                            sorted(e.entry_version_id for e in request.frontier_entries)
                        ),
                        resume_investigation_id=prior.investigation_id if prior else None,
                    ),
                )
            )
        )
        for seed in seeds:
            question = prepare(seed)
            context = question.current()
            entry = next(
                e for t in context.trajectories for e in t.entries if "Maya" in e.statement
            )
            recipient = next(p for p in context.question_recipients if p.object_name == "Maya")
            if stage:
                # Both replies and linked corrections retain the question actually answered,
                # even after a newer follow-up has been issued for the same investigation.
                assert context.human_need.answered_question == FOLLOWUPS[0]
                originals = [
                    e.content for p in context.source_read_pages for e in p.context.evidence
                ]
                assert (REPLY if stage == 1 else CORRECTION) in originals
            result = fixture_output(
                context,
                decision="investigation",
                grounding_trajectory_ids=tuple(t.trajectory_id for t in context.trajectories),
                basis_entry_version_ids=(entry.entry_version_id,),
                proposal=LearningProposal(text=QUESTION, resolution_test=FOLLOWUPS[stage]),
                reason=ACCOUNTS[stage],
            ).model_copy(
                update={
                    "capability_review": capability_review(context),
                    "human_question": CapabilityHumanQuestion(
                        question=FOLLOWUPS[stage],
                        condition=FOLLOWUPS[stage],
                        recipient_object_id=recipient.object_id,
                        routing_reason="Maya prepares handover and can clarify her own account.",
                        value={
                            "expected_understanding": FOLLOWUPS[stage],
                            "why_it_matters": "Distinguish recorded quantity from readiness without attributing Tuesday's event to an unsupported run.",
                            "why_ask_now": "Maya can clarify her firsthand account; available records do not supply this remaining detail.",
                        },
                        routing_observations=(
                            LearningObservation(
                                entry_version_id=entry.entry_version_id,
                                quote=entry.statement,
                            ),
                        ),
                    ),
                }
            )
            question.explain(result.reason)
            context = question.current()
            effect = native_effect(result, context)
            effect["human_question"] = result.human_question.model_dump(mode="json")
            decoded, issues = decode_learning_effect({"result": effect}, context)
            assert decoded is not None and not issues, issues
            question.submit(decoded)


def test_report_precision_reply_correction_cited_read_and_restart(
    connection_factory,
    tenant,
    instant,
):
    learning = PrecisionLearning()

    def grant(p, owner):
        return (
            GoalDeclarationGrant(actor_object_id=maya.object_id)
            if owner == company.object_id and str(p.principal_id) == "maya"
            else None
        )

    app = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=learning,
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
        goal_clarification_authorizer=grant,
        capability_inquiry_authorizer=grant,
    )
    company = register_object(app.objects, tenant, "Alpen", "alpen", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    line = register_object(app.objects, tenant, "Line 2", "line2", kind=ObjectKind.SYSTEM)
    viewer = principal(tenant)
    employee = viewer.model_copy(update={"principal_id": PrincipalId("maya")})
    allowed = frozenset({company.object_id})
    intake = PrecisionIntake()
    runner = SharedIdentityBatchRunner(app, intake, CONFIG)
    saved = app.goal_clarifications.submit_feedback(
        employee,
        HumanFeedbackRequest(
            command_id="precision-explanation",
            text=INITIAL,
            owner_object_id=company.object_id,
            subject_object_ids=(line.object_id,),
        ),
        owner_object_ids=allowed,
    )
    original_id = EvidenceId(saved["evidence_id"])
    app.human_inquiries.ingest_report(viewer, original_id, runner=runner)
    first = app.human_inquiries.review_report(viewer, original_id)
    assert first.question_id and first.investigation_id
    assert app.human_inquiries.get_question(employee, first.question_id).question == FOLLOWUPS[0]
    with pytest.raises(PermissionError):
        app.human_inquiries.submit_answer(
            viewer,
            HumanAnswer(
                command_id="wrong-person",
                question_id=first.question_id,
                response_text=REPLY,
            ),
        )
    reply = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="precision-reply",
            question_id=first.question_id,
            response_text=REPLY,
        ),
    )
    second = app.human_inquiries.process_answer(viewer, reply.evidence_id, runner=runner)
    assert second.investigation_id == first.investigation_id
    inquiry = app.investigations.read_current(viewer, (first.investigation_id,))[0]
    assert inquiry.next_needed == FOLLOWUPS[1]
    assert "does not identify its line or run" in inquiry.working_state
    assert "does not know whether a written or approved procedure exists" in inquiry.working_state
    assert learning.focuses == [(line.object_id,), (line.object_id,)]

    correction = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="precision-correction",
            response_text=CORRECTION,
            question_id=first.question_id,
            corrects_evidence_id=reply.evidence_id,
        ),
    )
    correction_id = correction.evidence_id
    third = app.human_inquiries.process_answer(viewer, correction_id, runner=runner)
    assert third.investigation_id == first.investigation_id
    current = app.investigations.read_current(viewer, (first.investigation_id,))[0]
    assert current.next_needed == FOLLOWUPS[2]
    assert "Line 3 run R17" in current.working_state
    understanding = read_understanding(
        app, employee, UnderstandingContext(owner_object_id=company.object_id), allowed
    )
    assert any(e.statement == ACCOUNTS[2] for e in understanding.entries)
    assert app.evidence.get(tenant, reply.evidence_id, viewer).candidate.content == REPLY

    class Reader:
        def deliberate(self, turn):
            source = next(e for e in turn.context.visible_evidence if e.content == CORRECTION)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=CORRECTION,
                                factual=True,
                                citation_handles=(source.handle,),
                            ),
                        ),
                        coverage_statement="Attributed correction; approval is unverified.",
                    ),
                )
            )

    reading = compose_runtime(
        connection_factory, Reader(), semantic_config=CONFIG, clock=FrozenClock(instant)
    )
    colleague = viewer.model_copy(update={"principal_id": PrincipalId("colleague")})
    request = QuestionRequest(
        tenant_id=tenant,
        principal=colleague,
        question_run_id=RunId("precision-read"),
        question="Which run did Maya identify, and is this an approved procedure?",
        context_evidence_ids=(correction_id,),
    )
    answer = reading.answering.ask(request)
    assert answer.segments[0].citations[0].evidence_id == correction_id
    assert "Line 3 run R17" in answer.segments[0].text
    assert "No procedure record or approval has been verified" in answer.segments[0].text
    cold = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
        goal_clarification_authorizer=grant,
        capability_inquiry_authorizer=grant,
    )
    cold_runner = SharedIdentityBatchRunner(cold, NoModel(), CONFIG)
    assert cold.human_inquiries.process_answer(
        viewer, reply.evidence_id, runner=cold_runner
    ).result.replayed
    assert cold.human_inquiries.process_answer(
        viewer, correction_id, runner=cold_runner
    ).result.replayed
    assert cold.answering.ask(request).replayed
    assert learning.calls == 3
    assert intake.calls == 3 + len(intake.feedback)
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
