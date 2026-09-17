"""Small, pure semantics for Goal dependency and Route hypotheses.

These contracts deliberately contain no persistence or State mutation. A Goal relationship expresses
declared structure; a Route expresses a possible way to achieve a Goal. Neither establishes that a
condition is true in the company world.
"""

from collections import defaultdict
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

GoalRelationType = Literal["required_for", "contributes_to"]
GoalRelationStatus = Literal["active", "closed"]
GoalRouteStatus = Literal["active", "alternative", "rejected", "superseded"]


class GoalRelation(Contract):
    relation_id: Annotated[str, Field(min_length=1, max_length=200)]
    parent_goal_id: Annotated[str, Field(min_length=1, max_length=200)]
    child_goal_id: Annotated[str, Field(min_length=1, max_length=200)]
    relation_type: GoalRelationType
    status: GoalRelationStatus = "active"
    rationale: Annotated[str, Field(min_length=1, max_length=2000)]

    @model_validator(mode="after")
    def coherent(self) -> "GoalRelation":
        if self.parent_goal_id == self.child_goal_id:
            raise ValueError("Goal relation cannot relate a Goal to itself")
        return self


class GoalRoute(Contract):
    route_id: Annotated[str, Field(min_length=1, max_length=200)]
    parent_goal_id: Annotated[str, Field(min_length=1, max_length=200)]
    description: Annotated[str, Field(min_length=1, max_length=4000)]
    rationale: Annotated[str, Field(min_length=1, max_length=4000)]
    status: GoalRouteStatus
    requirement_goal_ids: Annotated[tuple[str, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def coherent(self) -> "GoalRoute":
        if len(self.requirement_goal_ids) != len(set(self.requirement_goal_ids)):
            raise ValueError("Route requirements must be unique")
        if any(not value.strip() for value in self.requirement_goal_ids):
            raise ValueError("Route requirements must be nonempty")
        if self.parent_goal_id in self.requirement_goal_ids:
            raise ValueError("A Route cannot require its parent Goal")
        return self


class GoalGraphError(ValueError):
    pass


class GoalRelationVersion(GoalRelation):
    version: Annotated[int, Field(ge=1)]
    created_at: datetime


class GoalRouteVersion(GoalRoute):
    version: Annotated[int, Field(ge=1)]
    created_at: datetime


class GoalGraphSnapshot(Contract):
    relations: tuple[GoalRelationVersion, ...] = ()
    routes: tuple[GoalRouteVersion, ...] = ()


def validate_goal_graph(
    relations: tuple[GoalRelation, ...], routes: tuple[GoalRoute, ...]
) -> None:
    """Reject cycles while keeping inactive/rejected planning out of the active graph.

    An active Route's requirements are graph edges for its parent Goal. An alternative Route is a
    hypothesis, not current structure, so its requirements do not constrain the active DAG.
    """
    relation_ids = [item.relation_id for item in relations]
    route_ids = [item.route_id for item in routes]
    if len(relation_ids) != len(set(relation_ids)) or len(route_ids) != len(set(route_ids)):
        raise GoalGraphError("Goal relationship and Route IDs must be unique")
    edges: dict[str, set[str]] = defaultdict(set)
    for relation in relations:
        if relation.status == "active":
            edges[relation.parent_goal_id].add(relation.child_goal_id)
    for route in routes:
        if route.status == "active":
            edges[route.parent_goal_id].update(route.requirement_goal_ids)
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(goal_id: str) -> None:
        if goal_id in visiting:
            raise GoalGraphError("Active Goal structure contains a cycle")
        if goal_id in visited:
            return
        visiting.add(goal_id)
        for child in edges[goal_id]:
            visit(child)
        visiting.remove(goal_id)
        visited.add(goal_id)

    for goal_id in tuple(edges):
        visit(goal_id)
