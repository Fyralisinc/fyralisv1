"""Provider-disabled window and native Scenario continuation gates."""

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop.authority import authority_is_active
from fyralis.semantic_loop.delegations import Delegation, delegation_is_active
from fyralis.semantic_loop.goal_graph import GoalGraphError, GoalRelation, GoalRoute
from fyralis.semantic_loop.goal_graph_store import PostgresGoalGraphStore
from fyralis.semantic_loop.scenario_store import PostgresScenarioStore, ScenarioConflict
from fyralis.semantic_loop.scenarios import Scenario, ScenarioRouteChange
from tests.goals.test_authority import authority
from tests.goals.test_goal_store import scenario as scenario
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import register_object

NOW = datetime(2026, 10, 25, tzinfo=UTC)


def delegation(**changes):
    return Delegation(
        **(
            {
                "delegation_id": "delegate",
                "parent_binding_id": "binding",
                "delegator_object_id": "alice",
                "delegate_object_id": "bob",
                "scope": "approval",
                "target_goal_ids": ("goal",),
                "rationale": "Explicit transfer",
                "status": "accepted",
                "accepted_at": NOW,
            }
            | changes
        )
    )


@pytest.mark.parametrize(
    "factory,field",
    [
        (authority, "valid_from"),
        (authority, "valid_to"),
        (delegation, "valid_from"),
        (delegation, "valid_to"),
        (delegation, "accepted_at"),
        (delegation, "revoked_at"),
    ],
)
def test_naive_window_receives_actionable_rejection_and_corrected_roundtrip(factory, field):
    with pytest.raises(ValueError, match="timezone"):
        factory(**{field: NOW.replace(tzinfo=None)})
    changes = {field: NOW}
    if field == "revoked_at":
        changes["status"] = "revoked"
    corrected = factory(**changes)
    assert type(corrected).model_validate_json(corrected.model_dump_json()) == corrected


@pytest.mark.parametrize(
    "factory,active",
    [
        (authority, authority_is_active),
        (delegation, delegation_is_active),
    ],
)
def test_aware_window_boundaries_and_optional_endpoints(factory, active):
    record = factory(valid_from=NOW, valid_to=NOW + timedelta(hours=1))
    assert not active(record, at=NOW - timedelta(seconds=1))
    assert active(record, at=NOW)
    assert not active(record, at=NOW + timedelta(hours=1))
    assert active(factory(valid_from=NOW), at=NOW)
    assert active(factory(valid_to=NOW + timedelta(seconds=1)), at=NOW)
    with pytest.raises(ValueError, match="validity must end"):
        factory(valid_from=NOW, valid_to=NOW)


def test_scenario_validates_canonical_graph_then_corrects_publishes_and_replays(
    scenario, connection_factory, instant
):
    tenant, viewer, sources, context, goals, run, op, _, registry, _ = scenario
    creator = register_object(registry, tenant, "Maya", "scenario-maker", kind=ObjectKind.PERSON)
    run("scenario-goals")
    first = goals.apply(
        tenant,
        RunId("scenario-goals"),
        viewer,
        tuple(op(goal_id=key, ordinal=i) for i, key in enumerate(("A", "oldS", "T", "B"), 1)),
        expected_publication_sequence=0,
    )
    graph = PostgresGoalGraphStore(connection_factory)
    graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="old-link",
        expected_version=0,
        relation=GoalRelation(
            relation_id="A-oldS",
            parent_goal_id="A",
            child_goal_id="oldS",
            relation_type="required_for",
            rationale="Required predecessor",
        ),
    )
    run("consolidate")
    goals.apply(
        tenant,
        RunId("consolidate"),
        viewer,
        (
            op(
                goal_id="oldS",
                operation="close",
                status="closed",
                expected_version=1,
                close_reason="superseded",
                superseded_by_goal_id="T",
            ),
        ),
        expected_publication_sequence=max(
            version.publication_sequence for version in first.versions
        ),
    )
    assert (
        graph.load(tenant, viewer, context.snapshot, goal_id="A").relations[0].child_goal_id == "T"
    )
    store = PostgresScenarioStore(connection_factory)
    route = GoalRoute(
        route_id="candidate",
        parent_goal_id="T",
        requirement_goal_ids=("A",),
        status="active",
        description="Proposed route",
        rationale="Investigate alternative",
    )
    draft = Scenario(
        scenario_id="scenario",
        creator_object_id=creator.object_id,
        title="Candidate",
        description="Compare routes",
        route_changes=(ScenarioRouteChange(expected_version=0, route=route),),
    )
    store.write(
        tenant, viewer, context.snapshot, command_id="draft", scenario=draft, expected_version=0
    )
    with pytest.raises(GoalGraphError, match="cycle"):
        store.accept(
            tenant,
            viewer,
            context.snapshot,
            command_id="accept-invalid",
            scenario_id="scenario",
            expected_version=1,
            at=instant,
        )
    assert store.current(tenant, viewer, context.snapshot, scenario_id="scenario").status == "draft"
    assert not graph.load(tenant, viewer, context.snapshot, goal_id="T").routes
    corrected = draft.model_copy(
        update={
            "route_changes": (
                ScenarioRouteChange(
                    expected_version=0,
                    route=route.model_copy(update={"requirement_goal_ids": ("B",)}),
                ),
            )
        }
    )
    store.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="correct",
        scenario=corrected,
        expected_version=1,
    )
    accepted = store.accept(
        tenant,
        viewer,
        context.snapshot,
        command_id="accept-valid",
        scenario_id="scenario",
        expected_version=2,
        at=instant,
    )
    assert accepted.status == "accepted" and accepted.version == 3
    cold = PostgresScenarioStore(connection_factory)
    assert (
        cold.accept(
            tenant,
            viewer,
            context.snapshot,
            command_id="accept-valid",
            scenario_id="scenario",
            expected_version=99,
            at=instant,
        )
        == accepted
    )
    assert graph.load(tenant, viewer, context.snapshot, goal_id="T").routes[
        0
    ].requirement_goal_ids == ("B",)
    with pytest.raises(ScenarioConflict, match="not a draft"):
        cold.reject(
            tenant,
            viewer,
            context.snapshot,
            command_id="reject-accepted",
            scenario_id="scenario",
            expected_version=3,
            at=instant,
        )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['revoked'] WHERE evidence_id=%s",
            (str(sources[0].evidence_id),),
        )
    assert cold.current(tenant, viewer, context.snapshot, scenario_id="scenario") is None
    with pytest.raises(ScenarioConflict, match="absent or inaccessible"):
        cold.accept(
            tenant,
            viewer,
            context.snapshot,
            command_id="accept-valid",
            scenario_id="scenario",
            expected_version=99,
            at=instant,
        )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (str(sources[0].evidence_id),),
        )
    assert (
        cold.accept(
            tenant,
            viewer,
            context.snapshot,
            command_id="accept-valid",
            scenario_id="scenario",
            expected_version=99,
            at=instant,
        )
        == accepted
    )


def test_aware_authority_and_delegation_native_roundtrip_expiry_and_revoke(
    scenario, connection_factory, instant
):
    from fyralis.semantic_loop.authority_store import PostgresAuthorityBindingStore
    from fyralis.semantic_loop.delegation_store import PostgresDelegationStore

    tenant, viewer, sources, context, goals, run, op, _, registry, _ = scenario
    alice = register_object(registry, tenant, "Alice", "window-alice", kind=ObjectKind.PERSON)
    bob = register_object(registry, tenant, "Bob", "window-bob", kind=ObjectKind.PERSON)
    run("window-goal")
    goals.apply(
        tenant,
        RunId("window-goal"),
        viewer,
        (op(standing="declared"),),
        expected_publication_sequence=0,
    )
    store = PostgresAuthorityBindingStore(connection_factory)
    binding = authority(
        subject_object_id=alice.object_id,
        basis_evidence_ids=(sources[0].evidence_id,),
        delegable=True,
        valid_from=instant,
        valid_to=instant + timedelta(hours=2),
    )
    parent = store.write(
        tenant,
        viewer,
        context.snapshot,
        command_id="window-parent",
        binding=binding,
        expected_version=0,
    )
    assert store.active_for_goal(
        tenant, viewer, context.snapshot, goal_id="goal-atlas", at=instant
    ) == (parent,)
    assert not store.active_for_goal(
        tenant, viewer, context.snapshot, goal_id="goal-atlas", at=instant + timedelta(hours=2)
    )
    value = Delegation(
        delegation_id="window-delegation",
        parent_binding_id=parent.binding_id,
        delegator_object_id=alice.object_id,
        delegate_object_id=bob.object_id,
        scope=parent.scope,
        target_goal_ids=parent.target_goal_ids,
        rationale="Explicit bounded transfer",
        valid_from=instant,
        valid_to=instant + timedelta(hours=1),
    )
    delegations = PostgresDelegationStore(connection_factory)
    proposed = delegations.propose(
        tenant,
        viewer,
        context.snapshot,
        command_id="window-propose",
        delegation=value,
        parent=parent,
        at=instant,
        expected_version=0,
    )
    accepted = delegations.transition(
        tenant,
        viewer,
        context.snapshot,
        command_id="window-accept",
        delegation_id=value.delegation_id,
        action="accept",
        actor_object_id=bob.object_id,
        parent=parent,
        at=instant,
        expected_version=proposed.version,
    )
    assert delegation_is_active(accepted, at=instant)
    assert not delegation_is_active(accepted, at=instant + timedelta(hours=1))
    cold = PostgresDelegationStore(connection_factory)
    assert (
        cold.transition(
            tenant,
            viewer,
            context.snapshot,
            command_id="window-accept",
            delegation_id=value.delegation_id,
            action="accept",
            actor_object_id=bob.object_id,
            parent=parent,
            at=instant,
            expected_version=99,
        )
        == accepted
    )
    revoked = cold.transition(
        tenant,
        viewer,
        context.snapshot,
        command_id="window-revoke",
        delegation_id=value.delegation_id,
        action="revoke",
        actor_object_id=alice.object_id,
        parent=parent,
        at=instant + timedelta(minutes=30),
        expected_version=accepted.version,
    )
    assert not delegation_is_active(revoked, at=instant + timedelta(minutes=30))
    assert (
        cold.current(tenant, viewer, context.snapshot, delegation_id=value.delegation_id) == revoked
    )
