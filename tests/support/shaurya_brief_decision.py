"""Issue one actor-addressed local review choice in an isolated Shaurya fixture."""

from dataclasses import replace
from datetime import timedelta

from fyralis.app.authority_bindings import AuthorityBindingService, AuthorityBindingWriteRequest
from fyralis.app.decisions import DecisionService, DecisionWriteRequest
from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationGrant,
    GoalDeclarationService,
)
from fyralis.semantic_loop import AuthorityBinding, Decision, DecisionOption
from tests.retrieval.conftest import commit_evidence

QUESTION = "Which shift should review the dispatch acceptance gap?"


def issue_dispatch_review(host):
    runtime = host.runtime
    principal = host.principals[host.owner]
    actor = host.policies[host.owner].actor_object_id
    assert actor is not None
    clock = host.work.staff_cases.host.clock
    now = clock.now()
    basis = commit_evidence(
        runtime.evidence,
        principal.tenant_id,
        source="synthetic-shaurya-brief",
        item="review-choice",
        content=(
            "Synthetic exercise only. The meeting chair is asked to choose when Dispatch "
            "should review the acceptance gap. This choice only sets the local review time."
        ),
        source_created_at=now,
    )

    def declare(who, owner):
        if who == principal and owner == actor:
            return GoalDeclarationGrant(actor_object_id=actor)
        return None

    declaration = GoalDeclarationService(runtime.connect, authorizer=declare, clock=clock)
    goal = declaration.create(
        principal,
        CreateGoalRequest(
            command_id="shaurya-brief:review-goal",
            owner_object_id=actor,
            desired_state="Review the signed dispatch acceptance gap in the synthetic exercise.",
            grounded_object_ids=(host.policies[host.owner].capability_provider_object_id,),
        ),
    ).goal

    def authorized(who, candidate):
        return (
            who == principal
            and candidate.goal_id == goal.goal_id
            and (candidate.owner_object_id == actor and candidate.tenant_id == principal.tenant_id)
        )

    binding_service = AuthorityBindingService(
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        store=runtime.authority_bindings,
        authorizer=authorized,
    )
    authority = binding_service.write(
        principal,
        AuthorityBindingWriteRequest(
            command_id="shaurya-brief:review-authority",
            expected_version=0,
            binding=AuthorityBinding(
                binding_id="shaurya-brief:review-authority",
                subject_object_id=actor,
                scope="decision",
                target_goal_ids=(goal.goal_id,),
                rationale="Choose the review time for this synthetic dispatch exception.",
                basis_evidence_ids=(basis.evidence_id,),
                valid_to=now + timedelta(hours=2),
            ),
        ),
    )
    decision_service = DecisionService(
        retrieval=runtime.retrieval,
        goals=runtime.goals,
        authorities=runtime.authority_bindings,
        decisions=runtime.decisions,
        delegations=runtime.delegations,
        authorizer=authorized,
        clock=clock,
    )
    decision = decision_service.create(
        principal,
        DecisionWriteRequest(
            command_id="shaurya-brief:review-choice",
            expected_version=0,
            decision=Decision(
                decision_id="shaurya-brief:review-choice",
                question=QUESTION,
                blocking_reason="The review of the signed acceptance discrepancy needs a time.",
                authority_binding_id=authority.binding_id,
                required_scope="decision",
                related_goal_ids=(goal.goal_id,),
                options=(
                    DecisionOption(option_id="morning", description="Review this morning."),
                    DecisionOption(option_id="afternoon", description="Review this afternoon."),
                ),
                basis_evidence_ids=(basis.evidence_id,),
            ),
        ),
    )
    # The normal Goal product reader requires an explicitly configured evidence owner.
    # Workflows keep their separate source permissions.
    host.policies[host.owner] = host.policies[host.owner].model_copy(
        update={
            "human_report_owner_object_ids": frozenset({actor}),
        }
    )
    host.runtime = replace(runtime, decision_service=decision_service)
    return decision
