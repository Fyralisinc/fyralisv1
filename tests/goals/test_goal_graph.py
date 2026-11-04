"""Goal graph and Route semantics precede persistence and product commands."""

import pytest

from fyralis.semantic_loop import GoalGraphError, GoalRelation, GoalRoute, validate_goal_graph


def relation(identifier, parent, child, *, status="active"):
    return GoalRelation(
        relation_id=identifier,
        parent_goal_id=parent,
        child_goal_id=child,
        relation_type="required_for",
        status=status,
        rationale="The child is needed for the parent outcome.",
    )


def route(identifier, parent, requirements, *, status="active"):
    return GoalRoute(
        route_id=identifier,
        parent_goal_id=parent,
        description="A possible route to the parent outcome.",
        rationale="Current planning basis.",
        status=status,
        requirement_goal_ids=requirements,
    )


def test_shared_child_sparse_dag_and_active_route_are_valid():
    validate_goal_graph(
        (
            relation("enterprise", "enterprise-growth", "soc2"),
            relation("retention", "retention", "soc2"),
        ),
        (route("direct", "enterprise-growth", ("qualified-pipeline", "soc2")),),
    )


def test_active_relations_and_active_routes_cannot_form_cycles():
    with pytest.raises(GoalGraphError, match="cycle"):
        validate_goal_graph(
            (relation("one", "growth", "readiness"),),
            (route("loop", "readiness", ("growth",)),),
        )


def test_closed_relation_and_alternative_route_do_not_change_active_structure():
    validate_goal_graph(
        (relation("old", "growth", "readiness", status="closed"),),
        (route("alternative", "readiness", ("growth",), status="alternative"),),
    )


def test_routes_do_not_accept_duplicate_or_self_requirements():
    with pytest.raises(ValueError, match="unique"):
        route("bad", "growth", ("soc2", "soc2"))
    with pytest.raises(ValueError, match="parent"):
        route("bad", "growth", ("growth",))
