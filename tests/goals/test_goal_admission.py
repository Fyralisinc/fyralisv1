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
        **operation.model_copy(update={"contextual_object_ids": ("person-founder",)}).model_dump(),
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
    assert result.operations[0].contextual_object_ids == ("person-founder",)
    replacement = admit_goal_group(
        (revise.model_copy(update={"inherit_prior_support": False}),),
        revised_context,
        catalog,
        (visible,),
    )
    assert replacement.operations[0].supporting_evidence_ids == ("e2",)
    assert replacement.operations[0].contextual_object_ids == ()
    hidden = admit_goal_group((revise,), revised_context, catalog, ())
    assert hidden.rejection.error_code == "goal_handle_not_issued"
    invented = admit_goal_group(
        (revise.model_copy(update={"goal": GoalHandle(token="unknown")}),),
        revised_context,
        catalog,
        (visible,),
    )
    assert invented.rejection.error_code == "goal_handle_not_issued"


@pytest.mark.parametrize("closure", ["achieved", "superseded"])
@pytest.mark.parametrize("source_owner_bound", [False, True])
def test_closed_goal_participation_revision_preserves_lifecycle_and_support(
    issued, closure, source_owner_bound
):
    from fyralis.semantic_loop.goal_store import _validate_transition
    from fyralis.semantic_loop.goals import GoalStoreConflict

    context, snapshot, call = issued
    operation = admit_goal_group((call,), context, snapshot, ()).operations[0]
    fields = operation.model_dump() | {
        "operation": "close",
        "expected_version": 1,
        "status": "closed",
        "close_reason": closure,
        "inherit_prior_support": True,
        "contextual_object_ids": ("prior-participant",),
        "superseded_by_goal_id": "survivor" if closure == "superseded" else None,
    }
    previous = GoalVersion(
        **fields,
        tenant_id="tenant",
        semantic_run_id="prior",
        version=2,
        version_id="v2",
        publication_sequence=2,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
        effect_digest="b" * 64,
    )
    visible = GoalContext(
        handle=goal_handle(previous),
        owner=call.owner,
        desired_state=previous.desired_state,
        status="closed",
        close_reason=closure,
        version=2,
    )
    catalog = snapshot.model_copy(update={"goals": (previous,), "publication_sequence": 2})
    context = context.model_copy(
        update={
            "evidence": (
                context.evidence[0].model_copy(
                    update={
                        "evidence_id": "e2",
                        "bound_object_ids": ("org", "atlas") if source_owner_bound else ("atlas",),
                    }
                ),
            )
        }
    )
    revision = GoalUpdateCall(
        operation="revise",
        goal=visible.handle,
        desired_state=previous.desired_state,
        contextual_objects=call.grounded_objects,
        basis_evidence=call.basis_evidence,
        inherit_prior_support=True,
        reason="New source establishes a material participant in the completed scope.",
    )
    result = admit_goal_group((revision,), context, catalog, (visible,))
    assert result.rejection is None
    op = result.operations[0]
    assert (op.status, op.close_reason, op.desired_state, op.superseded_by_goal_id) == (
        previous.status,
        previous.close_reason,
        previous.desired_state,
        previous.superseded_by_goal_id,
    )
    assert op.owner_object_id == previous.owner_object_id and op.standing == previous.standing
    assert op.supporting_evidence_ids == ("e1", "e2")
    assert set(op.contextual_object_ids) == {"prior-participant", "atlas"}
    _validate_transition(op, previous)
    for changes in [
        {"status": "active", "close_reason": None},
        {"close_reason": "invalidated"},
        {"desired_state": "A new outcome"},
        {"inherit_prior_support": False},
        {"contextual_object_ids": ("atlas",)},
        {"superseded_by_goal_id": "another"},
    ]:
        with pytest.raises(GoalStoreConflict, match="closed Goal"):
            _validate_transition(op.model_copy(update=changes), previous)
    changed = admit_goal_group(
        (revision.model_copy(update={"desired_state": "A new outcome"}),),
        context,
        catalog,
        (visible,),
    )
    assert changed.rejection.error_code == "goal_closed_revision_preserves_pursuit"
    dropped = admit_goal_group(
        (revision.model_copy(update={"inherit_prior_support": False}),),
        context,
        catalog,
        (visible,),
    )
    assert dropped.rejection.error_code == "goal_closed_revision_requires_prior_support"
    # Explicitly retaining the complete original basis permits correcting an old
    # participant classification without reopening the completed pursuit.
    old_basis = context.evidence[0].model_copy(
        update={
            "handle": _handle(HandleKind.EVIDENCE, "old-support"),
            "evidence_id": "e1",
        }
    )
    complete_context = context.model_copy(update={"evidence": (*context.evidence, old_basis)})
    corrected = admit_goal_group(
        (
            revision.model_copy(
                update={
                    "inherit_prior_support": False,
                    "basis_evidence": (*revision.basis_evidence, old_basis.handle),
                }
            ),
        ),
        complete_context,
        catalog,
        (visible,),
    )
    assert corrected.rejection is None
    replacement = corrected.operations[0]
    assert replacement.supporting_evidence_ids == ("e1", "e2")
    assert replacement.grounded_object_ids == (previous.owner_object_id,)
    assert replacement.contextual_object_ids == ("atlas",)
    assert (replacement.status, replacement.close_reason, replacement.superseded_by_goal_id) == (
        previous.status,
        previous.close_reason,
        previous.superseded_by_goal_id,
    )
    _validate_transition(replacement, previous)


@pytest.mark.parametrize(
    "status,closure", [("active", None), ("closed", "achieved"), ("closed", "superseded")]
)
@pytest.mark.parametrize("source_owner_bound", [False, True])
@pytest.mark.parametrize("configured_company", [False, True])
def test_complete_basis_participant_replacement_preserves_authorized_owner_across_lifecycle(
    issued, status, closure, source_owner_bound, configured_company
):
    from fyralis.semantic_loop.goal_store import _validate_transition
    from fyralis.semantic_loop.goals import GoalStoreConflict

    context, snapshot, call = issued
    original = admit_goal_group((call,), context, snapshot, ()).operations[0]
    previous = GoalVersion(
        **(
            original.model_dump()
            | {
                "operation": "close" if status == "closed" else "add",
                "expected_version": 1 if status == "closed" else 0,
                "inherit_prior_support": status == "closed",
                "status": status,
                "close_reason": closure,
                "superseded_by_goal_id": "survivor" if closure == "superseded" else None,
                "grounded_object_ids": ("org", "old-mistaken-participant"),
                "contextual_object_ids": ("old-context",),
            }
        ),
        tenant_id="tenant",
        semantic_run_id="prior",
        version=1,
        version_id="v1",
        publication_sequence=1,
        created_at=datetime(2026, 9, 1, tzinfo=UTC),
        effect_digest="a" * 64,
    )
    visible = GoalContext(
        handle=goal_handle(previous),
        owner=call.owner,
        desired_state=previous.desired_state,
        status=status,
        close_reason=closure,
        version=1,
    )
    catalog = snapshot.model_copy(update={"goals": (previous,), "publication_sequence": 1})
    old_basis = context.evidence[0].model_copy(
        update={
            "bound_object_ids": ("org", "atlas") if source_owner_bound else ("atlas",),
        }
    )
    new_basis = old_basis.model_copy(
        update={
            "handle": _handle(HandleKind.EVIDENCE, "new-source"),
            "evidence_id": "e2",
        }
    )
    context = context.model_copy(
        update={
            "company_state_owner_object_id": "org" if configured_company else None,
            "evidence": (old_basis, new_basis),
        }
    )
    revision = GoalUpdateCall(
        operation="revise",
        goal=visible.handle,
        desired_state=previous.desired_state,
        contextual_objects=call.grounded_objects,
        basis_evidence=(old_basis.handle, new_basis.handle),
        inherit_prior_support=False,
        reason="Correct participant attribution using all originals.",
    )
    corrected = admit_goal_group((revision,), context, catalog, (visible,))
    assert corrected.rejection is None
    op = corrected.operations[0]
    assert op.owner_object_id == previous.owner_object_id
    assert op.grounded_object_ids == ("org",)
    assert op.contextual_object_ids == ("atlas",)
    assert op.supporting_evidence_ids == ("e1", "e2")
    assert (op.status, op.close_reason, op.superseded_by_goal_id) == (
        previous.status,
        previous.close_reason,
        previous.superseded_by_goal_id,
    )
    _validate_transition(op, previous)
    with pytest.raises(GoalStoreConflict, match="ownership is immutable"):
        _validate_transition(op.model_copy(update={"owner_object_id": "atlas"}), previous)
    assert admit_goal_group((revision,), context, catalog, ()).rejection.error_code == (
        "goal_handle_not_issued"
    )
    hidden_basis = revision.model_copy(
        update={
            "basis_evidence": (_handle(HandleKind.EVIDENCE, "hidden-original"), new_basis.handle),
        }
    )
    assert admit_goal_group((hidden_basis,), context, catalog, (visible,)).rejection.error_code == (
        "goal_handle_not_issued"
    )
    incomplete = admit_goal_group(
        (
            revision.model_copy(
                update={
                    "basis_evidence": (new_basis.handle,),
                }
            ),
        ),
        context,
        catalog,
        (visible,),
    )
    if status == "closed":
        assert incomplete.rejection.error_code == "goal_closed_revision_requires_prior_support"
    elif not source_owner_bound and not configured_company:
        assert incomplete.rejection.error_code == "goal_object_not_grounded"
    else:
        assert incomplete.rejection is None  # Existing source-grounded active replacement.
    if not source_owner_bound and not configured_company:
        assert admit_goal_group((call,), context, snapshot, ()).rejection.error_code == (
            "goal_object_not_grounded"
        )


def test_ungrounded_issued_owner_does_not_get_authority_from_availability(issued):
    context, snapshot, call = issued
    context = context.model_copy(
        update={
            "evidence": (context.evidence[0].model_copy(update={"bound_object_ids": ("atlas",)}),)
        }
    )
    result = admit_goal_group((call,), context, snapshot, ())
    assert result.rejection.error_code == "goal_object_not_grounded"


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
    # The company fallback cannot authorize another owner, but an issued Object
    # can still be a material participant in the supported outcome.
    unsupported_owner = call.model_copy(update={"owner": context.objects[1].handle})
    rejected = admit_goal_group((unsupported_owner,), context, snapshot, ())
    assert rejected.rejection.error_code == "goal_object_not_grounded"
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
