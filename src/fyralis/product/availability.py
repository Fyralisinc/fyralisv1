"""Browser operation metadata derived from the existing trusted host policy."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fyralis.app import GoalHostPolicy, RuntimeApplication


def product_availability(
    runtime: "RuntimeApplication", policy: "GoalHostPolicy"
) -> tuple[dict[str, bool], tuple[dict[str, str], ...]]:
    """Describe configured operations; native commands still authorize each request.

    An outer read-only host intersects these permissions with its own restrictions.
    Owner options never come from browser input or an unfiltered company catalog.
    """

    def configured(service: str, authorizer: str = "_authorizer") -> bool:
        return getattr(getattr(runtime, service, None), authorizer, None) is not None

    owner_options = []
    for owner_id in sorted(policy.declaration_owner_object_ids, key=str):
        if (
            not configured("goal_declarations")
            or policy.declaration_authorizer(policy.principal, owner_id) is None
        ):
            continue
        owner = runtime.objects.get(policy.principal.tenant_id, owner_id, policy.principal)
        if owner is not None:
            owner_options.append({"object_id": str(owner_id), "name": owner.canonical_name})
    human = policy.actor_object_id is not None
    operations = {
        "human_reports": human and bool(policy.human_report_owner_object_ids),
        "human_attention": policy.human_contact_policy is not None,
        "understanding": bool(
            policy.product_goal_owner_object_ids | policy.human_report_owner_object_ids
        ),
        "company_write": bool(policy.product_goal_owner_object_ids),
        "ask": True,
        "work": getattr(runtime, "work", None) is not None,
        "assessment_refresh": configured("goal_gaps") and bool(policy.refresh_owner_object_ids),
        "next_resolve": configured("goal_next") and bool(policy.next_owner_object_ids),
        "next_accept": configured("goal_next") and bool(policy.next_owner_object_ids),
        "inquiry": configured("goal_next", "_inquiry_authorizer")
        and bool(policy.next_inquiry_owner_object_ids),
        "goal_create": bool(owner_options),
        "goal_revise": bool(owner_options),
        "feedback": human
        and configured("goal_clarifications")
        and bool(policy.clarification_owner_object_ids),
        "clarification": human
        and configured("goal_clarifications")
        and bool(policy.clarification_owner_object_ids),
        "outcome_observation": human
        and configured("goal_outcomes", "_observation_authorizer")
        and bool(policy.outcome_observation_owner_object_ids),
        "outcome_evaluate": configured("goal_outcomes") and bool(policy.outcome_owner_object_ids),
        "decision_commit": human
        and configured("decision_service")
        and bool(policy.decision_owner_object_ids),
        "route_transition": human
        and configured("scenario_service")
        and bool(policy.scenario_owner_object_ids),
        "delegation_transition": human
        and configured("delegation_service")
        and bool(policy.delegation_owner_object_ids),
        "capability_requests": human
        and configured("capability_requests")
        and policy.capability_provider_object_id is not None,
    }
    return operations, tuple(owner_options)
