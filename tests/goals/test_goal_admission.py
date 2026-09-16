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


def test_declared_goal_binds_only_issued_support_and_owner(issued):
    context, snapshot, call = issued
    disposition = admit_goal_group((call,), context, snapshot, (), True)
    assert disposition.rejection is None
    op = disposition.operations[0]
    assert op.owner_object_id == "org"
    assert op.supporting_evidence_ids == ("e1",)
    assert set(op.grounded_object_ids) == {"org", "atlas"}
    assert op.expected_version == 0
    assert admit_goal_group((call,), context, snapshot, (), True) == disposition


@pytest.mark.parametrize(
    "change,code",
    (
        ({"owner": _handle(HandleKind.OBJECT, "unknown")}, "goal_handle_not_issued"),
        ({"basis_evidence": (_handle(HandleKind.EVIDENCE, "unknown"),)}, "goal_handle_not_issued"),
        ({"standing": "inferred"}, "inferred_goal_not_qualified"),
    ),
)
def test_invalid_goal_member_rejects_whole_group(issued, change, code):
    context, snapshot, call = issued
    bad = call.model_copy(update=change)
    disposition = admit_goal_group((call, bad), context, snapshot, (), True)
    assert not disposition.operations
    assert disposition.rejection.error_code == code


def test_incomplete_catalog_or_unscoped_owner_cannot_establish_absence(issued):
    context, snapshot, call = issued
    for catalog, complete in (
        (snapshot, False),
        (snapshot.model_copy(update={"object_ids": ()}), True),
    ):
        disposition = admit_goal_group((call,), context, catalog, (), complete)
        assert disposition.rejection.error_code == "goal_catalog_incomplete"


def test_revise_retains_original_support_only_when_requested_and_rejects_unissued_goal(issued):
    context, snapshot, call = issued
    operation = admit_goal_group((call,), context, snapshot, (), True).operations[0]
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
    result = admit_goal_group((revise,), revised_context, catalog, (visible,), True)
    assert result.operations[0].supporting_evidence_ids == ("e1", "e2")
    assert result.operations[0].operation_evidence_ids == ("e2",)
    replacement = admit_goal_group(
        (revise.model_copy(update={"inherit_prior_support": False}),),
        revised_context,
        catalog,
        (visible,),
        True,
    )
    assert replacement.operations[0].supporting_evidence_ids == ("e2",)
    hidden = admit_goal_group((revise,), revised_context, catalog, (), True)
    assert hidden.rejection.error_code == "goal_handle_not_issued"
    invented = admit_goal_group(
        (revise.model_copy(update={"goal": GoalHandle(token="unknown")}),),
        revised_context,
        catalog,
        (visible,),
        True,
    )
    assert invented.rejection.error_code == "goal_handle_not_issued"


def test_ungrounded_issued_owner_does_not_get_authority_from_availability(issued):
    context, snapshot, call = issued
    context = context.model_copy(
        update={
            "evidence": (context.evidence[0].model_copy(update={"bound_object_ids": ("atlas",)}),)
        }
    )
    result = admit_goal_group((call,), context, snapshot, (), True)
    assert result.rejection.error_code == "goal_object_not_grounded"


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
    result = admit_goal_group((call,), context, snapshot, (), True, **budget)
    assert not result.operations
    assert result.rejection.error_code == code
