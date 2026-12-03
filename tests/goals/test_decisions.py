from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import AuthorityBinding
from fyralis.semantic_loop.authority_store import PostgresAuthorityBindingStore
from fyralis.semantic_loop.decision_store import DecisionConflict, PostgresDecisionStore
from fyralis.semantic_loop.decisions import (
    Decision,
    DecisionOption,
    decision_scope,
    waiting_on_user,
)
from tests.retrieval.conftest import register_object

pytest_plugins = ("tests.goals.test_goal_store",)


def binding(**changes):
    fields = dict(
        binding_id="maya-approval",
        subject_object_id="maya",
        scope="approval",
        target_goal_ids=("atlas",),
        rationale="Maya owns release approval.",
        basis_evidence_ids=("approval-evidence",),
    )
    return AuthorityBinding(**(fields | changes))


def decision(**changes):
    fields = dict(
        decision_id="atlas-approval",
        question="Should Atlas ship under the approved exception?",
        blocking_reason="The release cannot proceed until an approver chooses.",
        authority_binding_id="maya-approval",
        required_scope="approval",
        related_goal_ids=("atlas",),
        options=(
            DecisionOption(option_id="approve", description="Approve the release exception."),
            DecisionOption(option_id="decline", description="Decline the release exception."),
        ),
        basis_evidence_ids=("release-evidence",),
    )
    return Decision(**(fields | changes))


def test_waiting_on_user_requires_open_matching_current_authority():
    now = datetime(2026, 9, 17, tzinfo=UTC)
    item = waiting_on_user(decision(), binding(), created_at=now)
    assert item is not None
    assert item.user_object_id == "maya"
    assert item.type == "approval"
    assert item.blocking_goal_ids == ("atlas",)
    assert waiting_on_user(decision(status="obsolete"), binding(), created_at=now) is None
    assert waiting_on_user(decision(), binding(scope="decision"), created_at=now) is None
    assert (
        waiting_on_user(
            decision(),
            binding(valid_to=now + timedelta(seconds=1)),
            created_at=now + timedelta(seconds=1),
        )
        is None
    )


def test_decision_contract_rejects_unbounded_or_ambiguous_choice_receipts():
    with pytest.raises(ValidationError, match="options must be unique"):
        decision(
            options=(
                DecisionOption(option_id="same", description="One."),
                DecisionOption(option_id="same", description="Two."),
            )
        )
    with pytest.raises(ValidationError, match="requires choice"):
        decision(status="committed")
    with pytest.raises(ValidationError, match="must be a declared option"):
        decision(
            status="committed",
            chosen_option_id="missing",
            committed_by="maya",
            committed_at=datetime(2026, 9, 17, tzinfo=UTC),
        )


def test_only_choice_authority_scopes_can_back_decision_requests():
    assert decision_scope("approval") == "approval"
    assert decision_scope("goal_route_edit") is None


def test_action_decision_pins_authority_version_without_changing_legacy_role_choices():
    from fyralis.semantic_loop.authority import AuthorityBindingVersion

    at = datetime(2026, 9, 17, tzinfo=UTC)
    current = AuthorityBindingVersion(**binding().model_dump(), version=1, created_at=at)
    pinned = decision(authority_binding_version=1)
    assert waiting_on_user(pinned, current, created_at=at) is not None
    renewed = current.model_copy(update={"version": 2})
    assert waiting_on_user(pinned, renewed, created_at=at) is None
    assert waiting_on_user(decision(), renewed, created_at=at) is not None


@pytest.mark.parametrize("authority_window", ["unbounded", "from", "to", "both"])
def test_decision_store_is_versioned_idempotent_and_requires_visible_references(
    scenario, connection_factory, authority_window
):
    tenant, viewer, sources, context, goals, run, op, _, registry, _ = scenario
    person = register_object(registry, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    run("decision-goal")
    goals.apply(
        tenant,
        RunId("decision-goal"),
        viewer,
        (op(goal_id="atlas"),),
        expected_publication_sequence=0,
    )
    store = PostgresDecisionStore(connection_factory)
    authorities = PostgresAuthorityBindingStore(connection_factory)
    bounds = {}
    if authority_window in {"from", "both"}:
        bounds["valid_from"] = datetime(2026, 9, 16, tzinfo=UTC)
    if authority_window in {"to", "both"}:
        bounds["valid_to"] = datetime(2026, 9, 18, tzinfo=UTC)
    current_authority = authorities.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="authorize-maya",
        binding=binding(
            subject_object_id=person.object_id,
            basis_evidence_ids=(sources[0].evidence_id,),
            **bounds,
        ),
        expected_version=0,
    )
    value = decision(related_goal_ids=("atlas",), basis_evidence_ids=(sources[0].evidence_id,))
    first = store.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="ask-maya",
        decision=value,
        authority=current_authority,
        at=datetime(2026, 9, 17, tzinfo=UTC),
        expected_version=0,
    )
    assert first.version == 1
    assert (
        store.write(
            tenant,
            viewer,
            context.snapshot,
            command_id="ask-maya",
            decision=value,
            authority=current_authority,
            at=datetime(2026, 9, 17, tzinfo=UTC),
            expected_version=99,
        )
        == first
    )
    with pytest.raises(DecisionConflict, match="version changed"):
        store.write(
            tenant,
            viewer,
            context.snapshot,
            command_id="changed",
            decision=value,
            authority=current_authority,
            at=datetime(2026, 9, 17, tzinfo=UTC),
            expected_version=0,
        )
    assert store.open(tenant, viewer, context.snapshot) == (first,)
    committed = store.commit(
        tenant,
        viewer,
        context.snapshot,
        command_id="approve-atlas",
        decision_id=value.decision_id,
        chosen_option_id="approve",
        actor_object_id=person.object_id,
        authority=current_authority,
        at=datetime(2026, 9, 17, 1, tzinfo=UTC),
        expected_version=1,
    )
    assert committed.version == 2
    assert committed.status == "committed"
    assert committed.chosen_option_id == "approve"
    assert store.open(tenant, viewer, context.snapshot) == ()
    assert (
        store.current(tenant, viewer, context.snapshot, decision_id=value.decision_id) == committed
    )
    if "valid_to" in bounds:
        with pytest.raises(DecisionConflict, match="no longer current"):
            store.commit(
                tenant,
                viewer,
                context.snapshot,
                command_id="expired-choice",
                decision_id=value.decision_id,
                chosen_option_id="approve",
                actor_object_id=person.object_id,
                authority=current_authority,
                at=bounds["valid_to"],
                expected_version=2,
            )
    authorities.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="revoke-maya",
        binding=AuthorityBinding.model_validate(
            current_authority.model_dump(exclude={"version", "created_at"}) | {"status": "revoked"}
        ),
        expected_version=1,
    )
    with pytest.raises(DecisionConflict, match="no longer current"):
        store.commit(
            tenant,
            viewer,
            context.snapshot,
            command_id="revoked-choice",
            decision_id=value.decision_id,
            chosen_option_id="approve",
            actor_object_id=person.object_id,
            authority=current_authority,
            at=datetime(2026, 9, 17, 1, tzinfo=UTC),
            expected_version=2,
        )
