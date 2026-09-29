from datetime import UTC, datetime

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.objects import ObjectKind
from fyralis.semantic_loop.admission import AdmissionContext, IssuedEvidence, IssuedObject
from fyralis.semantic_loop.goal_admission import admit_goal_group, goal_handle
from fyralis.semantic_loop.goals import (
    GoalContext,
    GoalHandle,
    GoalSnapshot,
    GoalUpdateCall,
    GoalVersion,
)
from fyralis.semantic_loop.object_states import _access_scope_digest
from tests.retrieval.conftest import principal


def _handle(kind, token):
    return RunHandle(kind=kind, token=token)


@pytest.fixture
def issued():
    owner = _handle(HandleKind.OBJECT, "owner")
    project = _handle(HandleKind.OBJECT, "project")
    evidence = _handle(HandleKind.EVIDENCE, "source")
    viewer = principal("tenant")
    context = AdmissionContext(
        tenant_id="tenant",
        semantic_run_id="run",
        principal=viewer,
        object_registry_version=2,
        objects=(
            IssuedObject(handle=owner, object_id="org", kind=ObjectKind.ORGANIZATION),
            IssuedObject(handle=project, object_id="atlas", kind=ObjectKind.PROJECT),
        ),
        evidence=(
            IssuedEvidence(handle=evidence, evidence_id="e1", bound_object_ids=("org", "atlas")),
        ),
    )
    snapshot = GoalSnapshot(
        access_scope_digest=_access_scope_digest(viewer), complete=True, object_ids=("org", "atlas")
    )
    call = GoalUpdateCall(
        operation="add",
        owner=owner,
        desired_state="Launch Atlas September 30",
        grounded_objects=(project,),
        basis_evidence=(evidence,),
        reason="Declared",
    )
    return context, snapshot, call


@pytest.mark.parametrize("standing", ("declared", "inferred"))
def test_goal_binds_only_issued_support_and_owner(issued, standing):
    context, snapshot, call = issued
    call = call.model_copy(update={"standing": standing})
    disposition = admit_goal_group((call,), context, snapshot, ())
    assert disposition.rejection is None
    assert disposition.operations[0].standing == standing
    op = disposition.operations[0]
    assert op.owner_object_id == "org"
    assert op.supporting_evidence_ids == ("e1",)
    assert set(op.grounded_object_ids) == {"org", "atlas"}
    assert op.expected_version == 0
    assert admit_goal_group((call,), context, snapshot, ()) == disposition


def test_goal_may_use_visible_search_evidence_without_an_unrelated_trigger(issued):
    context, snapshot, call = issued
    trigger = _handle(HandleKind.EVIDENCE, "trigger")
    context = context.model_copy(
        update={
            "evidence": (
                *context.evidence,
                IssuedEvidence(handle=trigger, evidence_id="e_trigger"),
            ),
            "trigger_evidence_handles": (trigger,),
        }
    )
    disposition = admit_goal_group((call,), context, snapshot, ())
    assert disposition.rejection is None
    assert disposition.operations[0].operation_evidence_ids == ("e1",)


@pytest.mark.parametrize(
    "change,code",
    (
        ({"owner": _handle(HandleKind.OBJECT, "unknown")}, "goal_handle_not_issued"),
        ({"basis_evidence": (_handle(HandleKind.EVIDENCE, "unknown"),)}, "goal_handle_not_issued"),
    ),
)
def test_invalid_goal_member_rejects_whole_group(issued, change, code):
    context, snapshot, call = issued
    bad = call.model_copy(update=change)
    disposition = admit_goal_group((call, bad), context, snapshot, ())
    assert not disposition.operations
    assert disposition.rejection.error_code == code


def test_incomplete_catalog_does_not_block_source_grounded_add_but_unscoped_owner_does(issued):
    context, snapshot, call = issued
    partial = snapshot.model_copy(update={"complete": False})
    assert admit_goal_group((call,), context, partial, ()).operations
    outside = snapshot.model_copy(update={"object_ids": ()})
    disposition = admit_goal_group((call,), context, outside, ())
    assert disposition.rejection.error_code == "goal_owner_outside_snapshot"


@pytest.mark.parametrize("other_owner", ("atlas", "org"))
def test_hidden_goal_context_does_not_block_a_supported_add(issued, other_owner):
    context, snapshot, call = issued
    operation = admit_goal_group((call,), context, snapshot, ()).operations[0]
    hidden = GoalVersion(
        **operation.model_copy(
            update={
                "owner_object_id": other_owner,
                "desired_state": "Launch Atlas with a different independently supported milestone",
            }
        ).model_dump(),
        tenant_id="tenant",
        semantic_run_id="prior",
        version=1,
        version_id="v1",
        publication_sequence=1,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
        effect_digest="a" * 64,
    )
    catalog = snapshot.model_copy(update={"goals": (hidden,), "publication_sequence": 1})
    result = admit_goal_group((call,), context, catalog, ())
    assert result.rejection is None
    assert result.operations[0].owner_object_id == "org"


def test_revise_retains_original_support_only_when_requested_and_rejects_unissued_goal(issued):
    context, snapshot, call = issued
    operation = admit_goal_group((call,), context, snapshot, ()).operations[0]
    version = GoalVersion(
        **operation.model_dump(),
        tenant_id="tenant",
        semantic_run_id="prior",
        version=1,
        version_id="v1",
        publication_sequence=1,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
        effect_digest="a" * 64,
    )
    visible = GoalContext(
        handle=goal_handle(version),
        owner=call.owner,
        desired_state=version.desired_state,
        version=1,
    )
    catalog = snapshot.model_copy(update={"goals": (version,), "publication_sequence": 1})
    revised_context = context.model_copy(
        update={"evidence": (context.evidence[0].model_copy(update={"evidence_id": "e2"}),)}
    )
    revise = GoalUpdateCall(
        operation="revise",
        goal=visible.handle,
        desired_state="Launch Atlas October 15",
        grounded_objects=call.grounded_objects,
        basis_evidence=call.basis_evidence,
        inherit_prior_support=True,
        reason="Deadline changed",
    )
    result = admit_goal_group((revise,), revised_context, catalog, (visible,))
    assert result.operations[0].supporting_evidence_ids == ("e1", "e2")
    assert result.operations[0].operation_evidence_ids == ("e2",)
    replacement = admit_goal_group(
        (revise.model_copy(update={"inherit_prior_support": False}),),
        revised_context,
        catalog,
        (visible,),
    )
    assert replacement.operations[0].supporting_evidence_ids == ("e2",)
    hidden = admit_goal_group((revise,), revised_context, catalog, ())
    assert hidden.rejection.error_code == "goal_handle_not_issued"
    invented = admit_goal_group(
        (revise.model_copy(update={"goal": GoalHandle(token="unknown")}),),
        revised_context,
        catalog,
        (visible,),
    )
    assert invented.rejection.error_code == "goal_handle_not_issued"


def test_issued_goal_owner_may_use_evidence_without_an_exact_owner_binding(issued):
    context, snapshot, call = issued
    context = context.model_copy(
        update={
            "evidence": (context.evidence[0].model_copy(update={"bound_object_ids": ("atlas",)}),)
        }
    )
    result = admit_goal_group((call,), context, snapshot, ())
    assert result.rejection is None
    assert result.operations[0].owner_object_id == "org"
    assert result.operations[0].supporting_evidence_ids == ("e1",)


def test_visible_contextual_participant_need_not_be_named_by_cited_source(issued):
    context, snapshot, call = issued
    source = context.evidence[0].model_copy(update={"bound_object_ids": ("org",)})
    context = context.model_copy(update={"evidence": (source,)})
    contextual = call.model_copy(
        update={
            "grounded_objects": (),
            "contextual_objects": (context.objects[1].handle,),
        }
    )
    result = admit_goal_group((contextual,), context, snapshot, ())
    assert result.rejection is None
    assert result.operations[0].grounded_object_ids == ("org",)
    assert result.operations[0].contextual_object_ids == ("atlas",)
    participant = admit_goal_group((call,), context, snapshot, ())
    assert participant.rejection is None
    assert set(participant.operations[0].grounded_object_ids) == {"org", "atlas"}
    invented = contextual.model_copy(
        update={"contextual_objects": (_handle(HandleKind.OBJECT, "unissued"),)}
    )
    assert admit_goal_group((invented,), context, snapshot, ()).rejection.error_code == (
        "goal_handle_not_issued"
    )


@pytest.mark.parametrize("standing", ("inferred", "declared"))
def test_configured_company_can_pursue_background_outcome_without_assignee(issued, standing):
    context, snapshot, call = issued
    context = context.model_copy(
        update={
            "company_state_owner_object_id": "org",
            "evidence": (context.evidence[0].model_copy(update={"bound_object_ids": ()}),),
        }
    )
    call = call.model_copy(
        update={
            "standing": standing,
            "desired_state": "Keep operator performance comparable across deployment environments.",
            "grounded_objects": (),
        }
    )
    result = admit_goal_group((call,), context, snapshot, ())
    assert result.rejection is None
    assert result.operations[0].owner_object_id == "org"
    assert result.operations[0].grounded_object_ids == ("org",)
    assert result.operations[0].standing == standing
    assert result.operations[0].operation_evidence_ids == ("e1",)
    # A different issued, scoped owner can use the same Evidence when the
    # proposed pursuit is about that Object.
    other_owner = call.model_copy(update={"owner": context.objects[1].handle})
    admitted = admit_goal_group((other_owner,), context, snapshot, ())
    assert admitted.rejection is None
    assert admitted.operations[0].owner_object_id == "atlas"
    participant = admit_goal_group(
        (call.model_copy(update={"grounded_objects": (context.objects[1].handle,)}),),
        context,
        snapshot,
        (),
    )
    assert participant.rejection is None
    assert set(participant.operations[0].grounded_object_ids) == {"org", "atlas"}


@pytest.mark.parametrize(
    "budget,code",
    (
        ({"max_actions": 0}, "goal_action_budget_exceeded"),
        ({"max_evidence_references": 0}, "goal_evidence_budget_exceeded"),
        ({"max_basis_per_action": 0}, "goal_basis_budget_exceeded"),
    ),
)
def test_direct_goal_admission_respects_selected_execution_budget(issued, budget, code):
    context, snapshot, call = issued
    result = admit_goal_group((call,), context, snapshot, (), **budget)
    assert not result.operations
    assert result.rejection.error_code == code


@pytest.mark.parametrize("catalog_complete", (True, False))
@pytest.mark.parametrize("lookup_owner", ("atlas", "outside"))
@pytest.mark.parametrize("lookup_complete", (True, False))
def test_scoped_lookup_preserves_only_already_covered_catalog_completeness(
    issued, catalog_complete, lookup_owner, lookup_complete
):
    from fyralis.semantic_loop.goal_lookup import GoalLookupReceipt, merge_goal_lookup
    from fyralis.semantic_loop.goals import GoalLookupCall

    context, snapshot, call = issued
    catalog = snapshot.model_copy(update={"complete": catalog_complete})
    receipt = GoalLookupReceipt(
        ordinal=1,
        attempt_number=1,
        call=GoalLookupCall(owner=context.objects[1].handle),
        snapshot=snapshot.model_copy(
            update={
                "object_ids": (),
                "owner_object_ids": (lookup_owner,),
                "complete": lookup_complete,
            }
        ),
        complete=lookup_complete,
    )
    merged = merge_goal_lookup(catalog, receipt)
    assert merged.complete == (catalog_complete and lookup_owner == "atlas")
    # Lookup completeness remains orientation; the supported ADD stays admissible.
    result = admit_goal_group((call,), context, merged, ())
    assert result.operations
