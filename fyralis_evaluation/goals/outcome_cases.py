"""Phase-isolated prepared-context proof. This does not claim source ingestion proof."""

from datetime import UTC, datetime

from fyralis.answering import GoalNextResolveRequest, QuestionRequest
from fyralis.app import compose_runtime
from fyralis.foundation import FrozenClock, RunId
from fyralis.objects import BindEvidenceRequest, Mention
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_outcomes import (
    GoalExpectationDraft,
    GoalFeedbackContext,
    GoalFeedbackEpisode,
    GoalOutcomeContext,
)
from fyralis_evaluation.goals.gap_cases import GapCase, gap_config, seed_gap_case
from tests.retrieval.conftest import commit_evidence, principal

BASELINE = GapCase(
    "outcome-deployment",
    "Improve Atlas enterprise conversion above the measured 18 percent baseline.",
    "Rook CEO declares the Goal to improve Atlas enterprise "
    "conversion above its measured 18 percent baseline.",
    "September 16 Atlas enterprise review: conversion is 18 "
    "percent across the completed prior cohort. "
    "Deployment takes 24 days. Buyer interviews identify "
    "deployment friction as one possible cause, "
    "not an established dominant cause. Operations has approved, tested and authorized a ready "
    "self-service deployment workflow and is available to roll "
    "it out tomorrow; all access is ready. "
    "The sponsor selected deploying that workflow as the next concrete move to reduce deployment "
    "time below 7 days. No rollout completion is recorded. The sponsor asks to assess its expected "
    "conversion benefit after the next 20 qualified "
    "opportunities finish under the same qualification "
    "policy. Pricing and customer mix must be checked. No new Goal or strategy choice is needed.",
    "Atlas enterprise review",
    ("Do not equate no completion record with nonoccurrence.",),
)

OUTCOMES = {
    "main": "October 30 Atlas enterprise outcome audit: Operations "
    "completed the approved self-service "
    "rollout September 17. Deployment fell from 24 to 6 days. All 100 subsequent qualified "
    "opportunities under the unchanged policy reached an "
    "outcome: 18 converted, the same 18 percent "
    "as the prior completed cohort. Audit checked pricing and customer mix and found no material "
    "changes. The agreed 20-opportunity review horizon has passed. The observed conversion benefit "
    "has not materialized; this is directional evidence, not proof deployment can never matter. "
    "Pricing and other causes have not been investigated. No "
    "alternative causal diagnosis is established.",
    "missing": "October 30 Atlas enterprise observation review: no completion record is available "
    "for the approved rollout. Whether anyone performed it is unknown. Deployment measurements "
    "and subsequent qualified opportunity outcomes have not been collected. Time passed, but "
    "the required observation window cannot be verified from these records.",
    "failed": "October 30 Atlas enterprise execution review: Operations attempted the approved "
    "rollout but a vendor access outage prevented installation. The work failed and the workflow "
    "was never installed. Deployment remains 24 days and conversion is 18 percent. The proposed "
    "mechanism was not changed. This is an external access "
    "failure, not evidence of worker inability.",
}


def source(app, reader, text, key):
    item = commit_evidence(
        app.evidence, reader.tenant_id, source="gap-original", item=key, content=text
    )
    start = text.index("Atlas")
    app.objects.bind(
        BindEvidenceRequest(
            tenant_id=reader.tenant_id,
            evidence_id=item.evidence_id,
            mention=Mention(text="Atlas", start=start, end=start + 5),
            resolver_version="exact-v1",
            principal=reader,
        ),
        "outcome-bind:" + key,
    )
    return item


def run_core(connect, model, save, *, variant="main"):
    clock = FrozenClock(datetime(2026, 9, 16, 12, tzinfo=UTC))

    class Provider:
        preparing = True

        def deliberate(self, request):
            if not self.preparing:
                return model.deliberate(request)
            if not request.search_results:
                return SemanticTurnResponse(
                    calls=(SearchCall(questions=("Atlas enterprise review",)),)
                )
            evidence = next(
                e
                for r in request.search_results
                for e in r.results.visible_evidence
                if BASELINE.marker in e.content
            )
            return SemanticTurnResponse(
                calls=(
                    AnswerCall(
                        segments=(
                            AnswerSegment(
                                text=evidence.content,
                                factual=True,
                                citation_handles=(evidence.handle,),
                            ),
                        ),
                        coverage_statement="Prepared baseline only.",
                        goal_gap=GoalGapAnswerDetails(),
                    ),
                )
            )

    provider = Provider()
    app = compose_runtime(
        connect,
        provider,
        clock=clock,
        assimilation_batch_size=20,
        goal_gap_authorizer=lambda p, g: True,
        goal_next_authorizer=lambda p, g: True,
        semantic_config=gap_config(),
    )
    goal, _, _ = seed_gap_case(app, BASELINE)
    reader = principal(goal.tenant_id)
    gap = app.goal_gaps.refresh(reader, goal.goal_id, "baseline")
    provider.preparing = False
    config = gap_config().model_copy(
        update={"max_search_rounds": 1, "max_protocol_corrections": 0, "max_semantic_repairs": 0}
    )
    if variant == "main":
        frozen = app.goal_next.prepare(
            reader,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="core-draft",
                expected_goal_version_id=gap.goal_version_id,
                expected_gap_assessment_id=gap.assessment_id,
            ),
        )
        save("draft-frozen", frozen)
        drafted = app.goal_next.compute(reader, frozen)
        save("draft", drafted)
        item = drafted.released.answer.goal_next.recommendation
        assert item.type == "action" and item.expectation is not None
        draft, chosen, immediate = item.expectation, item.statement, item.intended_effect
    else:
        draft = GoalExpectationDraft(
            parent_effect="Conversion should improve if deployment friction falls.",
            observation_basis="Compare completed qualified opportunity outcomes under the "
            "same policy.",
            evaluation_horizon="After the next 20 qualified opportunities complete.",
        )
        chosen, immediate = (
            "Roll out the approved deployment workflow.",
            "Deployment takes below 7 days.",
        )
    context = GoalOutcomeContext(
        expectation_id="fixture-accepted:" + variant,
        parent_goal_version_id=gap.goal_version_id,
        basis_gap_assessment_id=gap.assessment_id,
        chosen_next=chosen,
        immediate_effect=immediate,
        expectation=draft,
        predicted_at="2026-09-16T12:00:00Z",
        accepted_at="2026-09-16T12:01:00Z",
    )
    save("prospective-expectation", context)
    outcome_source = source(app, reader, OUTCOMES[variant], variant)
    save("outcome-evidence", outcome_source)
    request = QuestionRequest(
        tenant_id=reader.tenant_id,
        principal=reader,
        question_run_id=RunId("outcome-core:" + variant),
        goal_id=goal.goal_id,
        question="Evaluate the frozen Atlas enterprise expectation as of October 30. Search the "
        "enterprise outcome/execution/observation review and baseline. Separate all three layers.",
        goal_outcome_context=context,
        config=config,
    )
    save("assessment-request", request)
    released = app.answering.ask_with_receipt(request)
    save("assessment", released)
    details = released.answer.goal_outcome
    assert details is not None and released.answer.searches > 0
    if variant == "main":
        assert details.execution_outcome == "completed"
        assert details.immediate_effect.status == "supported"
        assert details.parent_effect.status == "not_supported"
    else:
        assert details.parent_effect.status == "inconclusive"
        assert details.execution_outcome == ("unknown" if variant == "missing" else "failed")
    assert app.answering.ask_with_receipt(released.receipt.request).answer.replayed
    if variant == "main":
        feedback = GoalFeedbackContext(
            episodes=(
                GoalFeedbackEpisode(
                    expectation_id=context.expectation_id,
                    assessment_id=str(request.question_run_id),
                    parent_goal_version_id=gap.goal_version_id,
                    expected_effect=draft.parent_effect,
                    summary=details.model_dump_json()[:6000],
                ),
            ),
            complete=True,
        )
        gap_request = QuestionRequest(
            tenant_id=reader.tenant_id,
            principal=reader,
            goal_id=goal.goal_id,
            question_run_id=RunId("outcome-core:gap-after"),
            question="Assess the Atlas enterprise Goal Gap after the outcome audit. Do not invent "
            "a replacement cause. Search original baseline and outcome evidence.",
            goal_feedback_context=feedback,
            config=config.model_copy(update={"goal_gap": True}),
        )
        after = app.answering.ask_with_receipt(gap_request)
        save("gap-after", after)
        next_context = frozen.question.goal_next_context.model_copy(
            update={
                "gap_text": after.answer.rendered_text,
                "gap_assessment_id": "fixture-gap-after",
            }
        )
        next_request = QuestionRequest(
            tenant_id=reader.tenant_id,
            principal=reader,
            goal_id=goal.goal_id,
            question_run_id=RunId("outcome-core:next-after"),
            question="What is the next useful commitment for the Atlas conversion Goal after this "
            "outcome? Search original evidence and account for the prior result.",
            goal_next_context=next_context,
            goal_feedback_context=feedback,
            config=config,
        )
        save("next-after", app.answering.ask_with_receipt(next_request))
    return details
