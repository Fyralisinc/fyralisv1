"""Synthetic company world. Scripted models exercise native contracts, not semantic quality."""

import json
from datetime import timedelta

from fyralis.app.goal_declarations import ReviseGoalRequest
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.preparation_contracts import (
    CompletionCheckTemplate,
    LiteralValue,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
)
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowCheckCoverage,
    WorkflowChecks,
    WorkflowContext,
    WorkflowDraft,
    WorkflowLimits,
    WorkflowMethod,
    WorkflowOutcome,
    WorkflowRule,
    WorkflowSource,
    WorkflowStep,
)
from fyralis.foundation import AccessLabel, Contract, HandleKind
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalNextAction,
    GoalNextAnswer,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_assessment import GoalAchievementAssessment
from fyralis.semantic_loop.goal_outcomes import (
    GoalExpectationDraft,
    GoalOutcomeAnswer,
    GoalOutcomeLayer,
)
from fyralis.tools import ToolBinding, ToolInvocation, ToolRef, ToolResource, canonical_json
from fyralis.tools.reconciliation import ConfirmedReadback
from tests.retrieval.conftest import commit_evidence

APPLY = ToolRef(tool_id="synthetic.apply_intervention", version=1)
CHECK = ToolRef(tool_id="synthetic.verify_intervention", version=1)


class Input(Contract):
    resource_id: str
    work_id: str


class Output(Contract):
    done: bool


class WorldModel:
    def __init__(self):
        self.requests = []
        self.decisions = []

    def deliberate(self, request):
        self.requests.append(request)
        visible = [
            *request.context.visible_evidence,
            *(e for r in request.search_results for e in r.results.visible_evidence),
        ]
        required = (
            {
                make_run_handle(
                    request.context.tenant_id,
                    request.context.snapshot,
                    HandleKind.EVIDENCE,
                    str(s.evidence_id),
                )
                for s in request.goal_assessment_context.sources
                if s.role == "observation"
            }
            if request.goal_assessment_context is not None
            else set()
        )
        source = next(
            e
            for e in visible
            if e.content.startswith("Synthetic CRM original:")
            and (not required or e.handle in required)
        )
        achieved = "conversion=26%" in source.content
        gap = next_answer = outcome = None
        if request.goal_outcome_context is not None:
            outcome = GoalOutcomeAnswer(
                execution_outcome="completed",
                execution_summary="Native execution completed.",
                execution_basis=(source.handle,),
                immediate_effect=GoalOutcomeLayer(
                    status="supported",
                    summary="The operational change was measured.",
                    basis_evidence=(source.handle,),
                ),
                parent_effect=GoalOutcomeLayer(
                    status="supported" if achieved else "not_supported",
                    summary="Conversion is 26%." if achieved else "Conversion remains 18%.",
                    basis_evidence=(source.handle,),
                ),
                observation_sufficiency="Same measured qualified population.",
                concurrent_changes="No other recorded changes.",
                disposition="settle",
                disposition_reason="The synthetic independent review is complete.",
            )
        elif request.goal_next_context is not None:
            later = bool(request.goal_feedback_context and request.goal_feedback_context.episodes)
            statement = (
                "Improve qualification using the buyer review."
                if later
                else "Reduce deployment friction using the approved route."
            )
            next_answer = GoalNextAnswer(
                status="ready",
                recommendation=GoalNextAction(
                    statement=statement,
                    intended_effect="Improve buyer qualification."
                    if later
                    else "Reduce deployment time.",
                    rationale="Latest original measurements establish the remaining opportunity.",
                    constraints="Only synthetic local resources; no company delivery.",
                    subject_handles=(),
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=(source.handle,),
                    expectation=GoalExpectationDraft(
                        parent_effect="Conversion rises to at least 25%.",
                        observation_basis="Compare independently measured qualified opportunities.",
                    ),
                ),
            )
        elif request.allow_goal_gap:
            gap = GoalGapAnswerDetails(
                brief=GoalGapBrief(
                    title="Improve enterprise conversion",
                    position="Conversion is 26%." if achieved else "Conversion remains 18%.",
                    basis_evidence=(source.handle,),
                ),
                achievement=GoalAchievementAssessment(
                    status="achieved" if achieved else "not_achieved",
                    rationale="The independent CRM measurement meets the declared target."
                    if achieved
                    else "The declared 25% conversion target remains unmet.",
                    basis_evidence=(source.handle,),
                ),
            )
        if next_answer is not None and getattr(self, "recommendation", None) is not None:
            next_answer = self.recommendation(request, source, next_answer)
        if gap is not None and getattr(self, "achievement_for", None) is not None:
            gap = self.achievement_for(request, source, gap)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=source.content, factual=True, citation_handles=(source.handle,)
                        ),
                    ),
                    coverage_statement="Scripted synthetic control.",
                    goal_gap=gap,
                    goal_next=next_answer,
                    goal_outcome=outcome,
                ),
            )
        )

    def propose(self, request):
        template = PreparationTemplate(
            slots=(PreparationSlot(key="workspace", type="reference", reference_kind="workspace"),),
            resources=(ResourceSelector(slot="workspace"),),
            checks=(
                CompletionCheckTemplate(
                    key="done",
                    description="Verify the exact intervention.",
                    tool=CHECK,
                    pointer="/done",
                    expected=LiteralValue(value=True),
                    resources=(ResourceSelector(slot="workspace"),),
                ),
            ),
        )
        draft = WorkflowDraft(
            draft_id=request.draft_id,
            name="One-off synthetic intervention",
            provider_object_id=request.provider_object_id,
            outcome=WorkflowOutcome(
                description=request.instruction, outputs=("Verified local intervention",)
            ),
            context=WorkflowContext(
                applicability=("This exact synthetic Next",),
                sources=(
                    WorkflowSource(
                        reference=request.draft_id, kind="instruction", passage=request.instruction
                    ),
                ),
            ),
            method=WorkflowMethod(
                steps=(
                    WorkflowStep(
                        key="apply", action="Apply the synthetic intervention.", tools=(APPLY,)
                    ),
                    WorkflowStep(
                        key="verify",
                        action="Read back its actual local effect.",
                        tools=(CHECK,),
                        depends_on=("apply",),
                    ),
                ),
                rules=(
                    WorkflowRule(
                        key="verified",
                        description="Verify execution.",
                        enforcement="check",
                        target="done",
                        explanation="Actual native readback.",
                    ),
                ),
            ),
            checks=WorkflowChecks(
                coverage=(
                    WorkflowCheckCoverage(
                        rule_key="verified", check_key="done", profile_id="synthetic-completion"
                    ),
                )
            ),
            limits=WorkflowLimits(
                scope="Only the synthetic workspace",
                effects=("read", "write"),
                stop_conditions=("Stop outside current authority.",),
            ),
            preparation=template,
        )
        return WorkflowAuthoringProposal(
            kind="draft",
            draft=draft,
            explanation="Bounded one-off execution.",
            values={"workspace": "company-files"},
        )

    def next(self, context):
        self.decisions.append(context)
        frame = context.frame
        assert context.pursuit_allowance is not None
        bindings = frame.request.step_bindings
        if not frame.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason=frame.request.outcome,
                    steps=tuple(
                        WorkPlanStep(
                            key=binding.key,
                            action="Apply" if binding.tools[0] == APPLY else "Verify",
                            depends_on=(bindings[index - 1].key,) if index else (),
                        )
                        for index, binding in enumerate(bindings)
                    ),
                    completion_keys=("done",),
                    unknowns=(),
                ),
            )
        results = frame.results
        if any(r.status != "completed" for r in results):
            self.error = "Native result failed: " + repr([(r.status, r.feedback) for r in results])
            raise AssertionError(self.error)
        if any(
            m.startswith(("Invalid work decision", "Completion evidence does not"))
            for m in frame.messages
        ):
            self.error = "Native feedback: " + repr(frame.messages[-2:])
            raise AssertionError(self.error)
        # WorkFrameView carries bounded records; two small results fit inline.
        for binding in bindings:
            tool = binding.tools[0]
            if any(r.tool == tool and r.status == "completed" for r in results):
                continue
            return WorkDecision(
                kind="invoke",
                step_key=binding.key,
                invocation=ToolInvocation(
                    command_id="apply" if tool == APPLY else "check",
                    tool=tool,
                    arguments_json=canonical_json(
                        {"resource_id": "company-files", "work_id": frame.request.command_id}
                    ),
                ),
            )
        return WorkDecision(
            kind="complete",
            evidence_commands=tuple(r.command_id for r in results if r.tool == CHECK),
        )


def install_world(
    case,
    tmp_path,
    *,
    before_start=None,
    configured_model=None,
    instruction="Complete this goal.",
    success_criteria=None,
    pin_baseline=True,
):
    runtime, host, p, original_goal, service, *_ = case
    goal = runtime.goal_declarations.revise(
        p,
        ReviseGoalRequest(
            command_id="abstract-goal",
            goal_id=original_goal.goal_id,
            expected_version_id=original_goal.version_id,
            success_criteria=success_criteria,
            desired_state=(
                "Raise enterprise conversion from the measured 18% baseline to at least 25%."
            ),
        ),
    ).goal
    model = configured_model or WorldModel()
    if configured_model is None:
        runtime.answering._semantic_runner._model = model
        host.work.runner.model = model
        runtime.goal_next._authorizer = lambda p, g: True
        runtime.goal_outcomes._authorizer = lambda p, g: True
        runtime.goal_gaps._config = runtime.goal_gaps._config.model_copy(
            update={"max_search_rounds": 0}
        )
        service.provider_free, service.proposer = True, model
        service.oneoff_profiles = (
            TrustedVerificationProfile(
                profile_id="synthetic-completion",
                tool=CHECK,
                pointer="/done",
                semantics="Read actual persisted synthetic intervention identity.",
            ),
        )
    state_file = tmp_path / "business-effects.json"
    state_file.write_text("{}")

    def resolve(ctx, args):
        return (
            ToolResource(
                connection_id=host.connection_id,
                resource_id=args.resource_id,
                role="target",
                revision="1",
                label=AccessLabel(tenant_id=p.tenant_id),
            ),
        )

    def apply(ctx, args):
        values = json.loads(state_file.read_text())
        values.setdefault(args.work_id, ctx.command_id)
        state_file.write_text(json.dumps(values))
        return Output(done=True)

    def check(ctx, args):
        return Output(done=args.work_id in json.loads(state_file.read_text()))

    additions = (
        ToolBinding(
            APPLY,
            "Apply one synthetic intervention locally.",
            "write",
            host.connection_id,
            Input,
            Output,
            resolve,
            apply,
            reconcile=lambda ctx, args: ConfirmedReadback(check(ctx, args)),
        ),
        ToolBinding(
            CHECK,
            "Verify the exact persisted local intervention.",
            "read",
            host.connection_id,
            Input,
            Output,
            lambda c, a: tuple(r.model_copy(update={"role": "input"}) for r in resolve(c, a)),
            check,
        ),
    )
    for binding in additions:
        host.dispatcher.register(binding)
    host.bindings = (*host.bindings, *additions)
    host.grant_local_tools(p, (p,), valid_until=host.clock.now() + timedelta(days=1))
    if before_start is not None:
        before_start(runtime, host, p, goal, service)
    state = service.start_pursuit(
        p, "pursue-conversion", instruction, goal.goal_id, goal.version_id
    )
    first = commit_evidence(
        runtime.evidence,
        p.tenant_id,
        source="synthetic-crm",
        item="baseline",
        content=(
            "Synthetic CRM original: conversion=18%; qualified population=100; "
            "deployment=24 days; approved local workflow available."
        ),
    )
    if pin_baseline:
        service.supply_pursuit_sources(
            p, state.pursuit_id, command_id="baseline-source", evidence_ids=(first.evidence_id,)
        )
    return runtime, host, p, goal, service, state, model, state_file


def advance_until(service, p, pursuit_id, phase, *, maximum=16):
    for _ in range(maximum):
        state = service.read_pursuit(p, pursuit_id)
        if state.phase == phase or state.status != "active":
            return state
        service.advance_pursuit(p, pursuit_id)
    raise AssertionError("Synthetic loop did not converge within its fixed native bound")


def seed_published_inquiry(runtime, p, goal, model, *, coordinator=None):
    """Exercise a real publication effect before the next ordinary Goal assessment."""
    from fyralis.app.goal_gap_inquiries import read_inquiry_admission
    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import GoalGapInquiryProposal
    from fyralis.semantic_loop.goal_gap import GoalInquiryAnswer

    deliberate = model.deliberate
    identifier = []

    def with_inquiry(turn):
        result = deliberate(turn)
        if (
            not turn.allow_goal_gap
            or turn.goal_next_context is not None
            or turn.goal_outcome_context is not None
        ):
            return result
        answer = next(
            (
                call
                for call in result.calls
                if isinstance(call, AnswerCall) and call.goal_gap is not None
            ),
            None,
        )
        if answer is None:
            return result
        gap = answer.goal_gap
        basis = answer.segments[0].citation_handles
        if not identifier:
            gap = gap.model_copy(
                update={
                    "supporting_inquiries": (
                        GoalGapInquiryProposal(
                            question=(
                                "What does the current independently measured cohort establish?"
                            ),
                            materiality=(
                                "This establishes whether the declared outcome is achieved."
                            ),
                            resolution_need=("Read the original current fixed cohort measurement."),
                            focus_objects=(
                                make_run_handle(
                                    p.tenant_id,
                                    turn.context.snapshot,
                                    HandleKind.OBJECT,
                                    str(goal.owner_object_id),
                                ),
                            ),
                            basis_evidence=basis,
                            novelty_reason="An independently measured cohort is required.",
                        ),
                    )
                }
            )
        elif identifier[0] in {i.investigation_id for i in turn.question_uncertainties}:
            gap = gap.model_copy(
                update={
                    "supporting_inquiries": tuple(
                        item
                        for item in gap.supporting_inquiries
                        if item.reuse_investigation_id != identifier[0]
                    ),
                    "answered_inquiries": (
                        GoalInquiryAnswer(
                            investigation_id=identifier[0],
                            answer=answer.segments[0].text,
                            basis_evidence=basis,
                        ),
                    ),
                }
            )
        return result.model_copy(
            update={
                "calls": tuple(
                    call.model_copy(update={"goal_gap": gap}) if call is answer else call
                    for call in result.calls
                )
            }
        )

    model.deliberate = with_inquiry
    from contextlib import nullcontext

    pursuit = coordinator.pursuits.find(p, goal.goal_id, goal.version_id) if coordinator else None
    scope = coordinator.dispatch_scope(p, pursuit.pursuit_id) if pursuit else nullcontext()
    with scope:
        status = runtime.goal_gaps.refresh(p, goal.goal_id, "seed-publication-inquiry")
    assert status.status == "completed"
    admission = read_inquiry_admission(runtime.goal_gaps._connect, p, status.assessment_id)
    assert admission.status == "admitted" and len(admission.questions) == 1
    identifier.append(admission.questions[0].investigation_id)
    return identifier[0]
