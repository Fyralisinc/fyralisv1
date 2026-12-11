"""Authorized commands and reads for declared Goal structure."""

from collections.abc import Callable
from typing import Annotated
from uuid import uuid4

from pydantic import Field

from fyralis.foundation import Contract, PrincipalContext, RunId
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    GoalGraphSnapshot,
    GoalRelation,
    GoalRelationVersion,
    GoalRoute,
    GoalRouteVersion,
    GoalVersion,
    PostgresGoalGraphStore,
    PostgresGoalStore,
)


class GoalGraphDenied(PermissionError):
    pass


class GoalRelationWriteRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0)]
    relation: GoalRelation


class GoalRouteWriteRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_version: Annotated[int, Field(ge=0)]
    route: GoalRoute


GoalGraphAuthorizer = Callable[[PrincipalContext, GoalVersion], bool]


class GoalGraphService:
    """Graph writes are declared planning, never State or evidence publication."""

    def __init__(
        self,
        *,
        retrieval: PostgresRetrieval,
        goals: PostgresGoalStore,
        graph: PostgresGoalGraphStore,
        authorizer: GoalGraphAuthorizer | None = None,
        reader_authorizer: GoalGraphAuthorizer | None = None,
    ) -> None:
        self._retrieval = retrieval
        self._goals = goals
        self._graph = graph
        self._authorizer = authorizer
        self._reader_authorizer = reader_authorizer or authorizer

    def read(self, principal: PrincipalContext, goal_id: str) -> GoalGraphSnapshot:
        graphs = self.read_by_goal(principal, (goal_id,))
        if goal_id not in graphs:
            raise GoalGraphDenied("Goal graph endpoints are absent or inaccessible")
        return graphs[goal_id]

    def authorize_read(self, principal: PrincipalContext, goal: GoalVersion) -> None:
        """Apply graph read policy to a freshly selected, visible Goal."""
        if self._reader_authorizer is None or not self._reader_authorizer(principal, goal):
            raise GoalGraphDenied("Goal graph command is not authorized")

    def read_many(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...]
    ) -> GoalGraphSnapshot:
        graphs = self.read_by_goal(principal, goal_ids)
        if graphs.keys() != set(goal_ids):
            raise GoalGraphDenied("Goal graph endpoints are absent or inaccessible")
        relations = {
            item.relation_id: item for graph in graphs.values() for item in graph.relations
        }
        routes = {item.route_id: item for graph in graphs.values() for item in graph.routes}
        return GoalGraphSnapshot(
            relations=tuple(relations[key] for key in sorted(relations)),
            routes=tuple(routes[key] for key in sorted(routes)),
        )

    def read_by_goal(
        self, principal: PrincipalContext, goal_ids: tuple[str, ...]
    ) -> dict[str, GoalGraphSnapshot]:
        """Keep each authorized anchor separate, omitting inaccessible anchors."""
        policy = self._reader_authorizer
        if not goal_ids or policy is None:
            return {}
        return self._graph.load_many(
            principal.tenant_id,
            principal,
            self._snapshot(principal),
            goal_ids,
            authorize=lambda goal: policy(principal, goal),
        )

    def write_relation(
        self, principal: PrincipalContext, request: GoalRelationWriteRequest
    ) -> GoalRelationVersion:
        relation = request.relation
        snapshot = self._snapshot(principal)
        self._authorized_goals(
            principal, snapshot, (relation.parent_goal_id, relation.child_goal_id)
        )
        return self._graph.write_relation(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            relation=relation,
            expected_version=request.expected_version,
        )

    def write_route(
        self, principal: PrincipalContext, request: GoalRouteWriteRequest
    ) -> GoalRouteVersion:
        route = request.route
        snapshot = self._snapshot(principal)
        self._authorized_goals(
            principal, snapshot, (route.parent_goal_id, *route.requirement_goal_ids)
        )
        return self._graph.write_route(
            principal.tenant_id,
            principal,
            snapshot,
            command_id=request.command_id,
            route=route,
            expected_version=request.expected_version,
        )

    def _snapshot(self, principal: PrincipalContext) -> RetrievalSnapshot:
        return self._retrieval.freeze_snapshot(
            principal.tenant_id,
            principal,
            RunId("goal-graph:" + uuid4().hex),
        )

    def _authorized_goals(
        self,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_ids: tuple[str, ...],
    ) -> None:
        requested = tuple(dict.fromkeys(goal_ids))
        visible: list[GoalVersion] = []
        for start in range(0, len(requested), 32):
            page = requested[start : start + 32]
            selected = self._goals.load(
                principal.tenant_id,
                principal,
                snapshot,
                goal_ids=page,
                limit=len(page),
            )
            visible.extend(selected.goals)
        if {item.goal_id for item in visible} != set(requested):
            raise GoalGraphDenied("Goal graph endpoints are absent or inaccessible")
        if self._authorizer is None or any(
            not self._authorizer(principal, goal) for goal in visible
        ):
            raise GoalGraphDenied("Goal graph command is not authorized")


__all__ = [
    "GoalGraphAuthorizer",
    "GoalGraphDenied",
    "GoalGraphService",
    "GoalRelationWriteRequest",
    "GoalRouteWriteRequest",
]
