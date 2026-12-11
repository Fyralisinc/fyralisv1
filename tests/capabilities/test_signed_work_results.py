"""Scoped signed work with an independent, unfinished research question."""

from dataclasses import replace

import pytest

from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop.capability_inquiries import CapabilityHumanQuestion
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel, observed
from tests.retrieval.conftest import principal, register_object


class HeldResearch(HumanLearning):
    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        if request.human_need is not None:
            return super().run_learning_pass_with_tools(request, select, prepare, **kwargs)

        prepared = []

        def select_both(result):
            (first,) = result.seeds
            second = first.model_copy(
                update={
                    "ordinal": 2,
                    "hypothesis": "Which historical release tasks require a review budget?",
                    "why_useful": "This historical process question can wait for further research.",
                }
            )
            return select(result.model_copy(update={"seeds": (first, second)}))[:1]

        def prepare_first(seed_id):
            tool = prepare(seed_id)
            prepared.append(tool)
            return tool

        super().run_learning_pass_with_tools(request, select_both, prepare_first, **kwargs)
        (first,) = prepared
        assert first.checkpoint_budget is not None
        first.checkpoint_budget({"tool": "verified_provider_call_limit", "arguments": {}})


class ResumableFinanceReview(HumanLearning):
    def __init__(self):
        super().__init__(question="Check the register for the missing settlement posting.")
        self.pause_next_reply = True
        self.resumed = ()

    def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
        follow = (
            request.human_need is not None and request.human_need.answer_evidence_id is not None
        )
        saved = kwargs.get("resume_seed_ids")
        if follow and saved is not None:
            self.resumed = saved

            def select(_result):
                return saved

        def wrap(seed_id):
            tool = prepare(seed_id)

            def submit(output):
                if not follow:
                    question = CapabilityHumanQuestion.model_validate(
                        {
                            **output.human_question.model_dump(),
                            "observation_to_record": "Report the posted amount or the last verified register.",
                            "work_kind": "finance_review",
                        }
                    )
                    return tool.submit(output.model_copy(update={"human_question": question}))
                if self.pause_next_reply:
                    self.pause_next_reply = False
                    assert tool.checkpoint_budget is not None
                    return tool.checkpoint_budget({"tool": "provider_deadline", "arguments": {}})
                return tool.submit(output.model_copy(update={"human_question": None}))

            return replace(tool, submit=submit)

        return super().run_learning_pass_with_tools(request, select, wrap, **kwargs)


@pytest.fixture
def signed_work(connection_factory, tenant, instant, request):
    owner = principal(tenant)
    employee = owner.model_copy(update={"principal_id": PrincipalId("maya-signed")})
    people = {}
    learning = (
        request.param()
        if hasattr(request, "param")
        else HeldResearch(
            question="Can you confirm the missing release verification and report the record?"
        )
    )

    def grant(viewer, scope):
        if scope != people.get("company"):
            return None
        if viewer == employee:
            return GoalDeclarationGrant(actor_object_id=people["maya"])
        if viewer == owner:
            return GoalDeclarationGrant(
                actor_object_id=people["approver"], may_assign_field_observation=True
            )
        return None

    def compose():
        return compose_runtime(
            connection_factory,
            NoModel(),
            identity_model=NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=grant,
            clock=FrozenClock(instant),
        )

    app = compose()
    company = register_object(
        app.objects, tenant, "Alpen", "signed-work-company", kind=ObjectKind.ORGANIZATION
    )
    maya = register_object(app.objects, tenant, "Maya", "signed-work-maya", kind=ObjectKind.PERSON)
    approver = register_object(
        app.objects, tenant, "Approver", "signed-work-reviewer", kind=ObjectKind.PERSON
    )
    people.update(company=company.object_id, maya=maya.object_id, approver=approver.object_id)
    observed(
        app,
        owner,
        company,
        "Alpen: Maya signed two previous release checks. The current release check is missing.",
        "signed-work-history",
        (maya,),
    )
    return app, compose, owner, employee, learning


def test_completed_question_is_delivered_and_answered_while_sibling_stays_paused(signed_work):
    app, compose, owner, employee, _learning = signed_work
    outcome = app.human_inquiries.discover(owner, "signed-work-budget-checkpoint")
    assert outcome.status == "budget_paused" and len(outcome.paused_seed_ids) == 1
    (completed,) = outcome.outcomes
    (inquiry,) = completed.investigation_ids

    restored = compose()
    (card,) = restored.human_inquiries.inbox(employee)
    assert (card["question_id"], card["investigation_id"]) == (completed.seed_id, inquiry)
    replay = restored.human_inquiries.discover(owner, "signed-work-budget-checkpoint")
    assert replay.replayed and replay.paused_seed_ids == outcome.paused_seed_ids
    assert [(item.seed_id, item.investigation_ids) for item in replay.outcomes] == [
        (completed.seed_id, (inquiry,))
    ]
    assert len(restored.human_inquiries.inbox(employee)) == 1
    with pytest.raises(PermissionError):
        restored.human_inquiries.submit_answer(
            owner,
            HumanAnswer(
                command_id="wrong",
                question_id=completed.seed_id,
                response_text="Review is complete.",
            ),
        )
    answer = HumanAnswer(
        command_id="maya-result",
        question_id=completed.seed_id,
        response_text="Alpen: Maya signed the missing release verification.",
    )
    receipt = restored.human_inquiries.submit_answer(employee, answer)
    assert receipt.investigation_id == inquiry
    assert restored.human_inquiries.submit_answer(employee, answer).replayed


@pytest.mark.parametrize("signed_work", [ResumableFinanceReview], indirect=True)
def test_signed_finance_result_resumes_same_review_without_generic_intake(
    signed_work, connection_factory
):
    app, compose, owner, employee, learning = signed_work
    outcome = app.human_inquiries.discover(owner, "finance-review")
    (question,) = outcome.outcomes
    (inquiry,) = question.investigation_ids
    (card,) = app.human_inquiries.inbox(employee)
    assert card["human_question"]["work_kind"] == "finance_review"
    answer = HumanAnswer(
        command_id="finance-result",
        question_id=question.seed_id,
        response_text="Alpen: Maya checked today's bank register. The new posting is still unverified.",
    )
    receipt = app.human_inquiries.submit_answer(employee, answer)

    def process(runtime):
        return runtime.human_inquiries.process_answer(
            owner,
            receipt.evidence_id,
            runner=SharedIdentityBatchRunner(runtime, NoModel(), CONFIG),
        )

    assert process(app).result.status == "budget_paused"
    assert app.human_inquiries.report_status(employee, receipt.evidence_id)["status"] == "pending"

    restored = compose()
    review = process(restored)
    assert review.result.status == "completed" and learning.resumed
    assert review.investigation_id == receipt.investigation_id == inquiry
    ((state, sources),) = restored.investigations.read_current_with_state_evidence(
        owner, (inquiry,)
    )
    assert receipt.evidence_id in sources and answer.response_text in str(state)
    with connection_factory() as connection:
        routes = connection.execute(
            "SELECT status FROM evidence.route_outbox WHERE tenant_id=%s AND evidence_id=%s",
            (str(owner.tenant_id), receipt.evidence_id),
        ).fetchall()
    assert routes == [("published",)]
    calls = learning.calls
    assert process(restored).result.replayed and learning.calls == calls
    assert (
        restored.human_inquiries.submit_answer(employee, answer).evidence_id == receipt.evidence_id
    )
