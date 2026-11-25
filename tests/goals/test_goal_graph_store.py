import pytest

from fyralis.foundation import RunId
from fyralis.semantic_loop import GoalGraphConflict, GoalRelation, GoalRoute, PostgresGoalGraphStore
from fyralis.semantic_loop.goal_graph import GoalGraphError
from tests.goals.test_goal_store import scenario as scenario
from tests.retrieval.conftest import bind_objects, commit_evidence, principal


def _publish_goals(store, tenant, viewer, run, op):
    run("graph-goals")
    return store.apply(
        tenant,
        RunId("graph-goals"),
        viewer,
        (
            op(goal_id="goal-atlas", ordinal=1),
            op(goal_id="goal-security", ordinal=2),
            op(goal_id="goal-launch", ordinal=3),
        ),
        expected_publication_sequence=0,
    )


def test_graph_write_is_versioned_idempotent_and_scoped(scenario, connection_factory):
    tenant, viewer, _, context, store, run, op, *_ = scenario
    _publish_goals(store, tenant, viewer, run, op)
    graph = PostgresGoalGraphStore(connection_factory)
    relation = GoalRelation(
        relation_id="atlas-needs-security",
        parent_goal_id="goal-atlas",
        child_goal_id="goal-security",
        relation_type="required_for",
        rationale="Security review must complete before launch work starts.",
    )
    first = graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="add-relation",
        relation=relation,
        expected_version=0,
    )
    assert first.version == 1
    assert (
        graph.write_relation(
            tenant,
            viewer,
            context.snapshot,
            command_id="add-relation",
            relation=relation,
            expected_version=99,
        )
        == first
    )
    route = GoalRoute(
        route_id="atlas-launch-route",
        parent_goal_id="goal-atlas",
        description="Complete the launch plan after the security review.",
        rationale="The delivery team selected this current approach.",
        status="active",
        requirement_goal_ids=("goal-launch",),
    )
    written_route = graph.write_route(
        tenant,
        viewer,
        context.snapshot,
        command_id="add-route",
        route=route,
        expected_version=0,
    )
    snapshot = graph.load(tenant, viewer, context.snapshot, goal_id="goal-atlas")
    assert snapshot.relations == (first,)
    assert snapshot.routes == (written_route,)
    with pytest.raises(GoalGraphConflict, match="version changed"):
        graph.write_relation(
            tenant,
            viewer,
            context.snapshot,
            command_id="stale-relation",
            relation=relation,
            expected_version=0,
        )


def test_empty_graph_authorizes_goal_without_reloading_absent_endpoints(
    scenario, connection_factory, monkeypatch
):
    tenant, viewer, _, context, store, run, op, *_ = scenario
    _publish_goals(store, tenant, viewer, run, op)
    graph = PostgresGoalGraphStore(connection_factory)
    original = graph._visible_goals
    reads = []

    def record_read(*args, **kwargs):
        reads.append(args[3])
        return original(*args, **kwargs)

    monkeypatch.setattr(graph, "_visible_goals", record_read)
    goals = ("goal-atlas", "goal-security", "goal-launch")
    empty = graph.load_many(tenant, viewer, context.snapshot, goals)
    assert tuple(empty) == goals
    assert all(not item.relations and not item.routes for item in empty.values())
    assert reads == [goals]
    with pytest.raises(GoalGraphConflict):
        graph.load(tenant, viewer, context.snapshot, goal_id="absent-goal")


def test_active_graph_cycles_are_rejected_at_persistence_boundary(scenario, connection_factory):
    tenant, viewer, _, context, store, run, op, *_ = scenario
    _publish_goals(store, tenant, viewer, run, op)
    graph = PostgresGoalGraphStore(connection_factory)
    graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="forward",
        relation=GoalRelation(
            relation_id="atlas-needs-security",
            parent_goal_id="goal-atlas",
            child_goal_id="goal-security",
            relation_type="required_for",
            rationale="Security is required.",
        ),
        expected_version=0,
    )
    with pytest.raises(GoalGraphError, match="cycle"):
        graph.write_relation(
            tenant,
            viewer,
            context.snapshot,
            command_id="reverse",
            relation=GoalRelation(
                relation_id="security-needs-atlas",
                parent_goal_id="goal-security",
                child_goal_id="goal-atlas",
                relation_type="required_for",
                rationale="This deliberately creates a cycle.",
            ),
            expected_version=0,
        )


def test_hidden_graph_neighbor_is_filtered_without_hiding_the_visible_goal(
    scenario, connection_factory
):
    tenant, viewer, sources, context, store, run, op, _, registry, ledger = scenario
    _publish_goals(store, tenant, viewer, run, op)
    graph = PostgresGoalGraphStore(connection_factory)
    graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="add-relation",
        relation=GoalRelation(
            relation_id="atlas-needs-security",
            parent_goal_id="goal-atlas",
            child_goal_id="goal-security",
            relation_type="required_for",
            rationale="Security review is required.",
        ),
        expected_version=0,
    )
    private = commit_evidence(
        ledger,
        tenant,
        source="goal-source",
        item="private-security",
        content="Rook's Atlas security review has a private blocker.",
        compartments=frozenset({"private"}),
    )
    objects = tuple(
        registry.get(tenant, object_id, viewer) for object_id in op().grounded_object_ids
    )
    bind_objects(registry, private, objects, viewer)
    run("private-security", reader=viewer)
    store.apply(
        tenant,
        RunId("private-security"),
        viewer,
        (
            op(
                goal_id="goal-security",
                operation="revise",
                expected_version=1,
                desired_state="Resolve the private security blocker.",
                operation_evidence_ids=(private.evidence_id,),
                supporting_evidence_ids=(sources[0].evidence_id, private.evidence_id),
                inherit_prior_support=True,
            ),
        ),
        expected_publication_sequence=0,
    )
    public_context = run("public-reader", reader=principal(tenant))
    visible = graph.load(tenant, principal(tenant), public_context.snapshot, goal_id="goal-atlas")
    assert visible.relations == ()
