import pytest

from fyralis.foundation import RunId
from fyralis.semantic_loop import GoalGraphConflict, GoalRelation, GoalRoute, PostgresGoalGraphStore
from fyralis.semantic_loop.goal_graph import GoalGraphError

pytest_plugins = ("tests.goals.test_goal_store",)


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


def test_graph_write_is_versioned_idempotent_and_scoped(
    scenario, connection_factory
):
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
    assert graph.write_relation(
        tenant,
        viewer,
        context.snapshot,
        command_id="add-relation",
        relation=relation,
        expected_version=99,
    ) == first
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


def test_active_graph_cycles_are_rejected_at_persistence_boundary(
    scenario, connection_factory
):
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
