"""Actual native author source assessment -> State -> inquiry -> reply/correction -> saved read."""

import asyncio
import json
import subprocess
from pathlib import Path

from jsonschema import Draft202012Validator

from fyralis.answering import QuestionRequest, ReleasedQuestionAnswer
from fyralis.app import compose_runtime
from fyralis.app.capability_inquiries import HumanAnswer
from fyralis.app.goal_clarifications import HumanFeedbackRequest
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, FrozenClock, PrincipalId, RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    SemanticToolName,
    SemanticTurnResponse,
    reconciliation_request,
)
from tests.capabilities.test_human_inquiry_loop import HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel
from tests.providers.test_state_source_support import BAD, GOOD, ORIGINAL
from tests.retrieval.conftest import principal, register_object
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client, short_context

QUESTION = "Which line and run did Maya's reported completion/readiness gap concern?"
TITLE = "What gap did Maya report, and which occurrence was involved?"
REPLY = (
    "CementCo: Maya identifies the incident as Packing Line 3 run R17. She reports Noor checked "
    "the label before handover; procedure approval and formal readiness are unverified."
)
CORRECTION = (
    "CementCo: Maya corrects her answer: it was Packing Line 3 run R18, not R17. Noor checked the"
    " label; procedure approval and formal readiness remain unverified."
)


class NativeAuthor(CodexCliProvider):
    def __init__(self, connect):
        super().__init__(CodexCliConfig(), tool_runner=self.transport)
        self.contacts = 0
        self.connect = connect

    def propose_atomic_joint_batch(self, request, *args, **kwargs):
        self.context = short_context(
            reconciliation_request(request, identity_pending=True), args[0]
        )
        return super().propose_atomic_joint_batch(request, *args, **kwargs)

    def transport(self, command, prompt, workspace, timeout, environment, abort=None):
        assert "SOURCE SUPPORT BEFORE STATE PUBLICATION" in prompt
        self.contacts += 1
        context = self.context
        owner = next(o for o in context.objects if o.canonical_name == "CementCo")
        basis = context.trigger_evidence_handles[0].token
        text = next(e.content for e in context.evidence if e.handle.token == basis)
        prior = next((b for b in owner.beliefs if b.topic == TITLE), None)
        initial = text == ORIGINAL
        answer = BAD["statement"] if initial else "Maya reports: " + text
        row = {
            "decision": "current",
            "current_answer": answer,
            "admission_path": "direct_durable",
            "consequence": "Changes handover interpretation.",
            "basis_evidence_handles": [basis],
            "contextual_objects": [],
            **(
                {"belief": prior.belief.token, "inherit_prior_support": True}
                if prior
                else {
                    "stable_question": BAD["dimension"] if initial else TITLE,
                }
            ),
        }
        proposal = {
            "identity_batch": None,
            "response": {
                "kind": "finalize",
                "objects": [{"object": owner.object.token, "beliefs": [row], "remove": []}],
                "open_investigations": [],
                "investigation_decisions": [],
            },
        }
        if SemanticToolName.UPDATE_GOAL in context.allowed_tools:
            proposal["response"]["goal_updates"] = []

        async def author():
            async with client(command, environment) as sdk:
                staged = await sdk.call_tool("stage_state_changes", {"submission": proposal})
                packet = staged.structured_content
                assert packet.get("source_support_required") and not packet["settled"], packet
                if initial:
                    with self.connect() as c:
                        assert c.execute(
                            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                        ).fetchone() == (0,)
                    item = packet["source_support_checks"][0]
                    refused = await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "support_checks": [
                                    {
                                        "target": item["target"],
                                        "assessment": "unsupported",
                                        "evidence": [basis],
                                        "reason": (
                                            "The original gives Maya's work context, not the "
                                            "occurrence's line."
                                        ),
                                    }
                                ]
                            }
                        },
                    )
                    assert not refused.structured_content["settled"]
                    staged = await sdk.call_tool(
                        "amend_state_changes",
                        {
                            "amendment": {
                                "updates": [
                                    {
                                        "target": draft_choice(
                                            refused.structured_content, label=BAD["dimension"]
                                        ),
                                        "fields": {
                                            "stable_question": TITLE,
                                            "current_answer": GOOD,
                                        },
                                    }
                                ]
                            }
                        },
                    )
                checked = await assess_fixture_support(sdk, staged)
                assert checked.structured_content["settled"], checked.structured_content
                return {"result": {"done": True}}

        value = asyncio.run(author())
        Draft202012Validator(
            json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        ).validate(value)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(value))
        return subprocess.CompletedProcess(command, 0, "", "")


def test_guarded_native_intake_neutral_inquiry_reply_correction_and_cold_read(
    connection_factory,
    tenant,
    instant,
):
    learner = HumanLearning(
        question=QUESTION,
        need="Identify or correct the occurrence's line and run.",
        followup_question=(
            "What source establishes completion and readiness for the reported occurrence?"
        ),
        followup_need="Find the actual completion and readiness record without assuming approval.",
    )

    def grant(p, owner):
        return (
            GoalDeclarationGrant(actor_object_id=maya.object_id)
            if p == employee and owner == company.object_id
            else None
        )

    app = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=learner,
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
        capability_inquiry_authorizer=grant,
        goal_clarification_authorizer=grant,
    )
    company = register_object(
        app.objects, tenant, "CementCo", "company", kind=ObjectKind.ORGANIZATION
    )
    maya = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    line = register_object(app.objects, tenant, "Packing Line 2", "line2", kind=ObjectKind.SYSTEM)
    viewer = principal(tenant)
    employee = viewer.model_copy(update={"principal_id": PrincipalId("maya")})
    saved = app.goal_clarifications.submit_feedback(
        employee,
        HumanFeedbackRequest(
            command_id="guarded-source",
            text=ORIGINAL,
            owner_object_id=company.object_id,
            subject_object_ids=(line.object_id,),
        ),
        owner_object_ids=frozenset({company.object_id}),
    )
    evidence = EvidenceId(saved["evidence_id"])
    model = NativeAuthor(connection_factory)
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    app.human_inquiries.ingest_report(viewer, evidence, runner=runner)
    first = app.human_inquiries.review_report(viewer, evidence)
    assert first.investigation_id and first.question_id
    assert app.human_inquiries.get_question(employee, first.question_id).question == QUESTION
    with connection_factory() as c:
        assert c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall() == [(GOOD,)]
    reply = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(command_id="guarded-reply", question_id=first.question_id, response_text=REPLY),
    )
    assert (
        app.human_inquiries.process_answer(
            viewer, reply.evidence_id, runner=runner
        ).investigation_id
        == first.investigation_id
    )

    class Reader:
        def deliberate(self, turn):
            source = next(e for e in turn.context.visible_evidence if e.content == REPLY)
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=source.content, factual=True, citation_handles=(source.handle,)
                            ),
                        ),
                        coverage_statement="An attributed account; approval remains unverified.",
                    ),
                )
            )

    reading = compose_runtime(
        connection_factory, Reader(), semantic_config=CONFIG, clock=FrozenClock(instant)
    )
    colleague = viewer.model_copy(update={"principal_id": PrincipalId("colleague")})
    released = reading.answering.ask_with_receipt(
        QuestionRequest(
            tenant_id=tenant,
            principal=colleague,
            question_run_id=RunId("guarded-cited-read"),
            question="Which occurrence did Maya identify?",
            context_evidence_ids=(reply.evidence_id,),
        )
    )
    assert released.answer.segments[0].citations[0].evidence_id == reply.evidence_id
    correction = app.human_inquiries.submit_answer(
        employee,
        HumanAnswer(
            command_id="guarded-correction",
            question_id=first.question_id,
            response_text=CORRECTION,
            corrects_evidence_id=reply.evidence_id,
        ),
    )
    assert (
        app.human_inquiries.process_answer(
            viewer, correction.evidence_id, runner=runner
        ).investigation_id
        == first.investigation_id
    )
    assert model.contacts == 3  # One existing author conversation per intake, no reviewer contacts.
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM semantic_runs.investigations").fetchone() == (1,)
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("check-corrected-state"))
    current = (
        app.object_states.load(tenant, viewer, snapshot, (company.object_id,)).targets[0].current
    )
    assert current.active_entries[0].statement.endswith(CORRECTION)
    cold = compose_runtime(
        connection_factory,
        NoModel(),
        identity_model=NoModel(),
        scientific_learning_model=NoModel(),
        semantic_config=CONFIG,
        clock=FrozenClock(instant),
        capability_inquiry_authorizer=grant,
        goal_clarification_authorizer=grant,
    )
    blocked = SharedIdentityBatchRunner(cold, NoModel(), CONFIG)
    assert cold.human_inquiries.review_report(viewer, evidence).result.replayed
    for source in (reply.evidence_id, correction.evidence_id):
        assert cold.human_inquiries.process_answer(viewer, source, runner=blocked).result.replayed
    exact = ReleasedQuestionAnswer.model_validate_json(released.model_dump_json())
    cold.answering.reauthorize(colleague, exact, require_current_coverage=False)
    assert model.contacts == 3
