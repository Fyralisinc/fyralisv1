"""The saved author view means exact relevant facts, not just exposed handles."""

from datetime import UTC, datetime

from fyralis.app.shared_identity_batch import (
    _authored_context_snapshot,
    _authored_context_values,
    _feedback_context_snapshot,
    _new_unreviewed_goals,
    _new_unreviewed_investigations,
    _new_unreviewed_state,
)
from fyralis.foundation import HandleKind, RunHandle
from fyralis.retrieval import ContextObject
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    GoalUpdateCall,
    ObjectLocalStateEntryHandle,
    reconciliation_request,
)
from fyralis.semantic_loop.belief_reconciliation import ReconciledObject
from fyralis.semantic_loop.goals import GoalContext, GoalHandle
from fyralis.semantic_loop.types import (
    ActivatedInvestigation,
    InvestigationActivationRoute,
    InvestigationHandle,
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
)
from tests.support.providers_native_belief_search import native_turn


def _case():
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="capacity"),
        dimension="Actual capacity?",
        statement="Actual capacity remains unmeasured.",
        entry_version_id="capacity-v1",
    )
    turn = turn.model_copy(
        update={
            "object_local_states": (ObjectLocalStateContext(object_handle=owner, entries=(entry,)),)
        }
    )
    output = BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=owner,
                keep=(entry.entry,),
            ),
        )
    )
    return turn, owner, entry, output


def test_exact_state_version_changes_require_review_but_basis_navigation_does_not():
    turn, owner, entry, output = _case()
    seen = _authored_context_snapshot(turn)["state"]
    original = reconciliation_request(turn)
    assert (
        _new_unreviewed_state(original, output, seen, state_versions={"capacity": "capacity-v1"})
        == []
    )
    navigation = original.model_copy(
        update={
            "objects": tuple(
                item.model_copy(
                    update={
                        "beliefs": tuple(
                            b.model_copy(
                                update={
                                    "basis_evidence_handles": (
                                        turn.context.visible_evidence[0].handle,
                                    ),
                                }
                            )
                            for b in item.beliefs
                        )
                    }
                )
                for item in original.objects
            )
        }
    )
    assert (
        _new_unreviewed_state(navigation, output, seen, state_versions={"capacity": "capacity-v1"})
        == []
    )
    # Neither a same-handle new version nor an in-place content change borrows
    # the original author's review. Explicit corrected review then completes.
    changed_entry = entry.model_copy(
        update={
            "entry_version_id": "capacity-v2",
            "statement": "Measured capacity is 50 t/h.",
        }
    )
    changed_turn = turn.model_copy(
        update={
            "object_local_states": (
                ObjectLocalStateContext(object_handle=owner, entries=(changed_entry,)),
            )
        }
    )
    changed = reconciliation_request(changed_turn)
    assert _new_unreviewed_state(changed, output, seen, state_versions={"capacity": "capacity-v2"})
    assert _new_unreviewed_state(original, output, seen, state_versions={"capacity": "capacity-v2"})
    assert _new_unreviewed_state(changed, output, seen, state_versions={"capacity": "capacity-v1"})
    corrected = _authored_context_snapshot(changed_turn)["state"]
    assert (
        _new_unreviewed_state(
            changed, output, corrected, state_versions={"capacity": "capacity-v2"}
        )
        == []
    )
    legacy = _authored_context_values(["capacity"])
    assert _new_unreviewed_state(
        original, output, legacy, state_versions={"capacity": "capacity-v1"}
    )


def test_feedback_carries_only_delivered_bodies_and_the_exact_state_version():
    turn, _, _, _ = _case()
    feedback = {
        "new_state": [{"belief": {"token": "capacity"}}],
        "new_goals": [],
        "new_investigations": [],
    }
    snapshot = _feedback_context_snapshot(turn, feedback)
    assert snapshot == {
        "state": _authored_context_snapshot(turn)["state"],
        "goals": {},
        "investigations": {},
    }
    assert snapshot["state"]["capacity"]["entry_version_id"] == "capacity-v1"
    assert _feedback_context_snapshot(turn, {**feedback, "new_state": []}) == {
        "state": {},
        "goals": {},
        "investigations": {},
    }


def test_goal_versions_are_precise_and_company_catalog_overlap_is_not_review():
    turn, owner, entry, output = _case()
    source = turn.context.visible_evidence[0].handle
    goal = GoalContext(
        handle=GoalHandle(token="goal-1"),
        owner=owner,
        desired_state="Establish 60 t/h feasibility.",
        version=1,
        basis_evidence=(source,),
    )
    turn = turn.model_copy(update={"goals": (goal,)})
    seen = _authored_context_snapshot(turn)["goals"]
    assert _new_unreviewed_goals(reconciliation_request(turn), output, seen) == []
    changed = goal.model_copy(update={"version": 2, "desired_state": "Replan for measured50 t/h."})
    request = reconciliation_request(turn.model_copy(update={"goals": (changed,)}))
    assert _new_unreviewed_goals(request, output, seen) == [changed.model_dump(mode="json")]
    reviewed = _authored_context_snapshot(turn.model_copy(update={"goals": (changed,)}))["goals"]
    assert _new_unreviewed_goals(request, output, reviewed) == []
    company = RunHandle(kind=HandleKind.OBJECT, token="company")
    contextual = turn.object_local_states[0].model_copy(
        update={"entries": (entry.model_copy(update={"contextual_object_handles": (company,)}),)}
    )
    unrelated = goal.model_copy(
        update={
            "handle": GoalHandle(token="unrelated"),
            "owner": company,
            "grounded_objects": (company,),
        }
    )
    other_request = reconciliation_request(
        turn.model_copy(
            update={
                "company_state_fallback_handle": company,
                "context": turn.context.model_copy(
                    update={
                        "resolved_objects": (
                            *turn.context.resolved_objects,
                            ContextObject(
                                handle=company, kind="organization", canonical_name="North Mill"
                            ),
                        )
                    }
                ),
                "object_state_target_handles": (*turn.object_state_target_handles, company),
                "object_local_states": (
                    contextual,
                    ObjectLocalStateContext(object_handle=company, state_entry_count=0),
                ),
                "goals": (unrelated,),
            }
        )
    )
    assert _new_unreviewed_goals(other_request, output, seen) == []
    goal_add = BeliefReconciliationOutput(
        goal_updates=(
            GoalUpdateCall(
                operation="add",
                owner=company,
                desired_state="Establish company dispatch capacity.",
                basis_evidence=(source,),
                reason="Compare this pursuit with existing company Goals.",
            ),
        )
    )
    assert _new_unreviewed_goals(other_request, goal_add, seen)


def test_inquiry_working_state_changes_require_review_but_activation_navigation_does_not():
    turn, owner, _, output = _case()
    source = turn.context.visible_evidence[0].handle
    inquiry = ActivatedInvestigation(
        handle=InvestigationHandle(token="inquiry-1"),
        focus_object_handles=(owner,),
        question="What is the sustained capacity?",
        materiality="Dispatch needs60 t/h.",
        resolution_need="A witnessed measurement.",
        working_state="Unmeasured.",
        next_needed="Measure capacity.",
        created_at=datetime(2026, 10, 28, tzinfo=UTC),
        created_evidence_sequence=1,
        last_evaluated_evidence_sequence=1,
        matching_evidence_handles=(source,),
        activation_routes=(InvestigationActivationRoute.EXACT_FOCUS,),
    )
    turn = turn.model_copy(update={"activated_investigations": (inquiry,)})
    seen = _authored_context_snapshot(turn)["investigations"]
    assert _new_unreviewed_investigations(reconciliation_request(turn), output, seen) == []
    navigation = inquiry.model_copy(
        update={
            "activation_routes": (InvestigationActivationRoute.FOCUS_RESOLUTION,),
        }
    )
    assert (
        _new_unreviewed_investigations(
            reconciliation_request(
                turn.model_copy(
                    update={
                        "activated_investigations": (navigation,),
                    }
                )
            ),
            output,
            seen,
        )
        == []
    )
    changed = inquiry.model_copy(
        update={"working_state": "Measured50 t/h.", "last_evaluated_evidence_sequence": 2}
    )
    updated = turn.model_copy(update={"activated_investigations": (changed,)})
    assert _new_unreviewed_investigations(reconciliation_request(updated), output, seen)
    reviewed = _authored_context_snapshot(updated)["investigations"]
    assert _new_unreviewed_investigations(reconciliation_request(updated), output, reviewed) == []
