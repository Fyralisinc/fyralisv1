"""Authored native success/correction/abstention, not autonomous semantic qualification."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.human_inquiry_qualification import CHECKS, HumanInquiryDispatchGate, source_files
from fyralis.app.human_inquiry_worker import HumanInquiryWorker
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AnswerCall, AnswerSegment, SemanticTurnResponse
from fyralis.semantic_loop.investigations import PostgresInvestigationStore
from tests.capabilities.test_human_inquiry_loop import QUESTION, HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, AnswerIntake, NoModel, observed
from tests.retrieval.conftest import principal, register_object


class SelectiveLearning(HumanLearning):
    def __init__(self, *, useful_followup):
        super().__init__()
        self.useful_followup = useful_followup
        self.corrections = 0

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        def prepare_checked(seed):
            question = prepare(seed)

            def submit(output):
                need = question.current().human_need
                if need and need.answer_evidence_id:
                    # An unacknowledged mistake is correctable in this same native session.
                    unjustified = output.model_copy(
                        update={
                            "human_question": output.human_question.model_copy(
                                update={"value": None}
                            ),
                        }
                    )
                    with pytest.raises(ValueError, match="Justify this interruption"):
                        question.submit(unjustified)
                    self.corrections += 1
                    if not self.useful_followup or self.calls > 2:
                        output = output.model_copy(
                            update={
                                "human_question": None,
                                "reason": output.reason
                                + " No further contact: retain the attributed "
                                "account and wait for accessible records instead of asking again.",
                                "proposal": output.proposal.model_copy(
                                    update={
                                        "resolution_test": "Inspect the record when accessible; "
                                        "keep reported ownership attributed in the meantime.",
                                    }
                                ),
                            }
                        )
                return question.submit(output)

            return SimpleNamespace(
                current=question.current, explain=question.explain, submit=submit
            )

        return super().run_learning_pass_with_tools(request, select, prepare_checked, **kwargs)


class ColleagueReader:
    def deliberate(self, turn):
        report = next(e for e in turn.context.visible_evidence if "explicit owner" in e.content)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text="Maya reports: " + report.content,
                            factual=True,
                            citation_handles=(report.handle,),
                        ),
                    ),
                    coverage_statement="Attributed report; original release record not inspected.",
                ),
            )
        )


@pytest.mark.parametrize("useful_followup", [False, True])
def test_value_admission_reply_no_contact_correction_cited_read_and_cold_replay(
    connection_factory, tenant, instant, useful_followup, tmp_path
):
    learning = SelectiveLearning(useful_followup=useful_followup)
    actors = {}

    def grant(person, owner):
        actor = actors.get(str(person.principal_id))
        return GoalDeclarationGrant(actor_object_id=actor) if actor else None

    def compose(*, cold=False):
        return compose_runtime(
            connection_factory,
            NoModel() if cold else ColleagueReader(),
            identity_model=NoModel(),
            scientific_learning_model=NoModel() if cold else learning,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(instant),
        )

    app = compose()
    origin = principal(tenant)
    employee = origin.model_copy(update={"principal_id": PrincipalId("maya")})
    colleague = origin.model_copy(update={"principal_id": PrincipalId("colleague")})
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    maya = register_object(app.objects, tenant, "Maya", "engineer", kind=ObjectKind.PERSON)
    actors[str(employee.principal_id)] = maya.object_id
    # Existing company/participant State is the anchor; replies traverse actual native intake.
    observed(
        app,
        origin,
        company,
        "Alpen: Maya implemented the release; the issue was "
        "complete before release and the remaining prerequisite was not recorded.",
        "release-value-anchor",
        (maya,),
    )
    discovered = app.human_inquiries.discover(origin, "selective-discovery")
    first = app.human_inquiries.get_question(employee, discovered.outcomes[0].seed_id)
    assert first.question == QUESTION and first.human_question.value is not None
    assert len(app.human_inquiries.inbox(employee)) == 1
    with pytest.raises(PermissionError):
        app.human_inquiries.get_question(colleague, first.question_id)
    reply = HumanAnswer(
        command_id="first-reply",
        question_id=first.question_id,
        response_text="Alpen: Maya reports that the compatibility check needed a maintainer. "
        "She cannot supply the original release record.",
    )
    saved = app.human_inquiries.submit_answer(employee, reply)
    assert learning.calls == 1  # Saving never invokes inference.
    assert app.human_inquiries.submit_answer(employee, reply).replayed
    intake = AnswerIntake()
    intake.company_name = "Alpen"
    root = Path(__file__).resolve().parents[2]
    proof = tmp_path / "authored-gate-control.json"
    # Gate mechanics control, never a qualification receipt or inference authority.
    proof.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": dict.fromkeys(CHECKS, True),
                "source_files": source_files(root),
            }
        )
    )

    def worker(runtime):
        return HumanInquiryWorker(
            runtime.human_inquiries,
            SharedIdentityBatchRunner(runtime, intake, CONFIG),
            authorized=True,
            dispatch_gate=HumanInquiryDispatchGate(proof, root),
        )

    assert worker(app).run_once(origin)["items"][0]["status"] == "complete"
    assert learning.calls == 2 and learning.corrections == 1
    inbox = app.human_inquiries.inbox(employee)
    assert len(inbox) == int(useful_followup)
    inquiry = PostgresInvestigationStore(connection_factory).read_current(
        colleague,
        (first.investigation_id,),
    )[0]
    assert inquiry.status == "open" and reply.response_text in inquiry.working_state
    if useful_followup:
        assert inbox[0]["question"] == learning.followup_question
        from fyralis.semantic_loop import ScientificLearningSeedRequest

        _frontier, saved_seed = app.human_inquiries.requests.origin(
            tenant,
            str(discovered.learning_run_id),
        )
        seed = ScientificLearningSeedRequest.model_validate_json(json.dumps(saved_seed))
        # A foreign origin and an old writer both leave the current question alone.
        app.human_inquiries.requests.retire_unneeded(
            seed.model_copy(update={"principal": colleague}),
            first.investigation_id,
            inbox[0]["question_id"],
        )
        app.human_inquiries.requests.retire_unneeded(
            seed, first.investigation_id, first.question_id
        )
        assert len(app.human_inquiries.inbox(employee)) == 1
    else:
        assert "when accessible" in inquiry.next_needed
        with connection_factory() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM semantic_runs.human_requests WHERE tenant_id=%s",
                    (str(tenant),),
                ).fetchone()[0]
                == 1
            )  # No hidden pending delivery for the residual uncertainty.

    # Explicit correction still works after abstention, and keeps the original question binding.
    corrected = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="corrected-reply",
            question_id=first.question_id,
            corrects_evidence_id=saved.evidence_id,
            response_text="Alpen: Maya corrects her account: the compatibility check needed an "
            "explicit owner, not an unavailable maintainer. "
            "The original record remains unavailable.",
        ),
    )
    assert worker(app).run_once(origin)["items"][0]["status"] == "complete"
    assert learning.contexts[-1].human_need.answered_question == first.question
    assert learning.calls == 3 and learning.corrections == 2
    assert (
        app.human_inquiries.report_status(employee, corrected.evidence_id)["status"] == "complete"
    )
    assert not app.human_inquiries.inbox(employee)
    updated = PostgresInvestigationStore(connection_factory).read_current(
        colleague,
        (first.investigation_id,),
    )[0]
    assert updated.status == "open" and "explicit owner" in updated.working_state
    assert "when accessible" in updated.next_needed
    if useful_followup:
        # Retirement cannot refund previously issued contact or allow a verbatim repeat.
        from fyralis.semantic_loop import ScientificLearningFrontierRequest

        retired = app.human_inquiries.get_question(employee, inbox[0]["question_id"])
        assert app.human_inquiries.requests.metadata(tenant, retired.question_id)["revision"] > 1
        frontier = ScientificLearningFrontierRequest.model_validate_json(json.dumps(_frontier))
        app.human_inquiries.requests.daily_limit = 2  # Authored accounting control only.
        candidate = retired.model_copy(
            update={
                "question_id": "attention-accounting-control",
                "question": "How is a release-check owner chosen?",
                "human_question": retired.human_question.model_copy(
                    update={
                        "question": "How is a release-check owner chosen?",
                    }
                ),
            }
        )
        app.human_inquiries.requests.issue(frontier, seed, candidate)
        assert (
            app.human_inquiries.requests.metadata(
                tenant,
                candidate.question_id,
            )["state"]
            == "superseded"
        )
    read = QuestionRequest(
        tenant_id=tenant,
        principal=colleague,
        question_run_id=RunId("value-colleague-read"),
        question="What did Maya report about the compatibility check?",
        context_evidence_ids=(corrected.evidence_id,),
        context_object_ids=(company.object_id,),
    )
    released = app.answering.ask_with_receipt(read)
    assert "explicit owner" in released.answer.rendered_text
    assert released.answer.segments[0].citations[0].evidence_id == corrected.evidence_id
    calls = learning.calls
    cold = compose(cold=True)
    assert not worker(cold).run_once(origin)["items"]
    assert cold.human_inquiries.process_answer(
        origin,
        corrected.evidence_id,
        runner=SharedIdentityBatchRunner(cold, intake, CONFIG),
    ).result.replayed
    assert cold.answering.ask(read).replayed
    assert learning.calls == calls
    assert (
        cold.human_inquiries.get_question(employee, first.question_id).human_question.value
        == first.human_question.value
    )
