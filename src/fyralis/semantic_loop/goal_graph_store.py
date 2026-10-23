"""Authorized persistence for declared Goal structure and Route hypotheses."""

import hashlib
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.foundation import PrincipalContext, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.goal_graph import (
    GoalGraphSnapshot,
    GoalRelation,
    GoalRelationVersion,
    GoalRoute,
    GoalRouteVersion,
    validate_goal_graph,
)
from fyralis.semantic_loop.goal_store import PostgresGoalStore


class GoalGraphConflict(ValueError):
    pass


class PostgresGoalGraphStore:
    def __init__(self, connect: Callable[[], AbstractContextManager[Connection[Any]]]) -> None:
        self._connect = connect
        self._goals = PostgresGoalStore(connect)

    def load(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        goal_id: str,
    ) -> GoalGraphSnapshot:
        self._visible_goals(tenant_id, principal, snapshot, (goal_id,))
        family = self._goals.consolidation_family(tenant_id, principal, snapshot, goal_id)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            relations = tuple(
                {
                    r.relation_id: r
                    for member in family
                    for r in self._relations_for_goal(cursor, tenant_id, member)
                }.values()
            )
            routes = tuple(
                {
                    r.route_id: r
                    for member in family
                    for r in self._routes_for_goal(cursor, tenant_id, member)
                }.values()
            )
        # The requested Goal and its readable consolidation family were authorized above.
        # An empty family graph has no endpoints left to authorize or canonicalize.
        if not relations and not routes:
            return GoalGraphSnapshot()
        needed = {goal_id}
        for relation in relations:
            needed.update((relation.parent_goal_id, relation.child_goal_id))
        for route in routes:
            needed.add(route.parent_goal_id)
            needed.update(route.requirement_goal_ids)
        visible = self._visible_goals(
            tenant_id, principal, snapshot, tuple(needed), require_all=False
        )
        aliases = {
            g: self._goals.resolve_consolidation(tenant_id, principal, snapshot, g) for g in visible
        }
        return GoalGraphSnapshot(
            relations=tuple(
                item
                if item.status != "active"
                else item.model_copy(
                    update={
                        "parent_goal_id": aliases[item.parent_goal_id],
                        "child_goal_id": aliases[item.child_goal_id],
                    }
                )
                for item in relations
                if all(
                    aliases.get(g) is not None for g in (item.parent_goal_id, item.child_goal_id)
                )
            ),
            routes=tuple(
                item
                if item.status != "active"
                else item.model_copy(
                    update={
                        "parent_goal_id": aliases[item.parent_goal_id],
                        "requirement_goal_ids": tuple(
                            dict.fromkeys(aliases[g] for g in item.requirement_goal_ids)
                        ),
                    }
                )
                for item in routes
                if all(
                    aliases.get(g) is not None
                    for g in (item.parent_goal_id, *item.requirement_goal_ids)
                )
            ),
        )

    def validate_consolidation(self, tenant_id: TenantId, source: str, target: str) -> None:
        """Do not collapse declared prerequisite structure into a cycle or self-dependency."""
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            self._lock(cur, tenant_id)
            relations, routes = self._canonical_graph(
                cur,
                tenant_id,
                self._relations(cur, tenant_id),
                self._routes(cur, tenant_id),
                extra={source: target},
            )
            validate_goal_graph(relations, routes)

    @staticmethod
    def _canonical_graph(
        cur: Any,
        tenant_id: TenantId,
        relations: tuple[GoalRelation, ...],
        routes: tuple[GoalRoute, ...],
        *,
        extra: dict[str, str] | None = None,
    ) -> tuple[tuple[GoalRelation, ...], tuple[GoalRoute, ...]]:
        cur.execute(
            "SELECT v.record FROM semantic_runs.goal_entries e "
            "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
            "AND v.goal_id=e.goal_id AND v.version=e.current_version "
            "WHERE e.tenant_id=%s AND v.record ? 'superseded_by_goal_id'",
            (str(tenant_id),),
        )
        redirects = {
            r["record"]["goal_id"]: r["record"]["superseded_by_goal_id"] for r in cur.fetchall()
        }
        redirects.update(extra or {})

        def canonical(g: str) -> str:
            seen: set[str] = set()
            while g in redirects:
                if g in seen:
                    raise GoalGraphConflict("Consolidation creates a cycle")
                seen.add(g)
                g = redirects[g]
            return g

        relations = tuple(
            r.model_copy(
                update={
                    "parent_goal_id": canonical(r.parent_goal_id),
                    "child_goal_id": canonical(r.child_goal_id),
                }
            )
            for r in relations
        )
        routes = tuple(
            r.model_copy(
                update={
                    "parent_goal_id": canonical(r.parent_goal_id),
                    "requirement_goal_ids": tuple(canonical(g) for g in r.requirement_goal_ids),
                }
            )
            for r in routes
        )
        return relations, routes

    def write_relation(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        relation: GoalRelation,
        expected_version: int,
    ) -> GoalRelationVersion:
        self._visible_goals(
            tenant_id, principal, snapshot, (relation.parent_goal_id, relation.child_goal_id)
        )
        written = self._write(
            tenant_id,
            principal,
            command_id,
            "relation",
            relation.relation_id,
            relation,
            expected_version,
        )
        if not isinstance(written, GoalRelationVersion):
            raise GoalGraphConflict("Goal graph command has the wrong kind")
        return written

    def write_route(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        route: GoalRoute,
        expected_version: int,
    ) -> GoalRouteVersion:
        self._visible_goals(
            tenant_id, principal, snapshot, (route.parent_goal_id, *route.requirement_goal_ids)
        )
        written = self._write(
            tenant_id, principal, command_id, "route", route.route_id, route, expected_version
        )
        if not isinstance(written, GoalRouteVersion):
            raise GoalGraphConflict("Goal graph command has the wrong kind")
        return written

    def _write(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        command_id: str,
        kind: Literal["relation", "route"],
        entity_id: str,
        value: GoalRelation | GoalRoute,
        expected_version: int,
    ) -> GoalRelationVersion | GoalRouteVersion:
        digest = hashlib.sha256(value.model_dump_json().encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            cursor.execute(
                "SELECT entity_kind,entity_id,version,request_digest "
                "FROM semantic_runs.goal_graph_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
                (str(tenant_id), str(principal.principal_id), command_id),
            )
            replay = cursor.fetchone()
            if replay is not None:
                if (replay["entity_kind"], replay["entity_id"], replay["request_digest"]) != (
                    kind,
                    entity_id,
                    digest,
                ):
                    raise GoalGraphConflict("Goal graph command changed")
                return self._version(cursor, tenant_id, kind, entity_id, int(replay["version"]))
            current = self._current_version(cursor, tenant_id, kind, entity_id)
            if current != expected_version:
                raise GoalGraphConflict("Goal graph version changed")
            relations: tuple[GoalRelation, ...] = self._relations(cursor, tenant_id)
            routes: tuple[GoalRoute, ...] = self._routes(cursor, tenant_id)
            if isinstance(value, GoalRelation):
                if kind != "relation":
                    raise GoalGraphConflict("Goal graph command has the wrong kind")
                relations = (
                    *(item for item in relations if item.relation_id != entity_id),
                    value,
                )
            else:
                if kind != "route":
                    raise GoalGraphConflict("Goal graph command has the wrong kind")
                routes = (*(item for item in routes if item.route_id != entity_id), value)
            canonical_relations, canonical_routes = self._canonical_graph(
                cursor, tenant_id, relations, routes
            )
            validate_goal_graph(canonical_relations, canonical_routes)
            version = current + 1
            if isinstance(value, GoalRelation):
                cursor.execute(
                    "INSERT INTO semantic_runs.goal_relation_versions "
                    "(tenant_id,relation_id,version,parent_goal_id,child_goal_id,"
                    "relation_type,status,record) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        str(tenant_id),
                        entity_id,
                        version,
                        value.parent_goal_id,
                        value.child_goal_id,
                        value.relation_type,
                        value.status,
                        Jsonb(value.model_dump(mode="json")),
                    ),
                )
            else:
                cursor.execute(
                    "INSERT INTO semantic_runs.goal_route_versions "
                    "(tenant_id,route_id,version,parent_goal_id,status,"
                    "requirement_goal_ids,record) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (
                        str(tenant_id),
                        entity_id,
                        version,
                        value.parent_goal_id,
                        value.status,
                        list(value.requirement_goal_ids),
                        Jsonb(value.model_dump(mode="json")),
                    ),
                )
            cursor.execute(
                "INSERT INTO semantic_runs.goal_graph_commands "
                "(tenant_id,principal_id,command_id,entity_kind,entity_id,version,request_digest) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    str(tenant_id),
                    str(principal.principal_id),
                    command_id,
                    kind,
                    entity_id,
                    version,
                    digest,
                ),
            )
            return self._version(cursor, tenant_id, kind, entity_id, version)

    @staticmethod
    def _lock(cursor: Any, tenant_id: TenantId) -> None:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("fyralis-goal-graph:" + str(tenant_id),),
        )

    def _visible_goals(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_ids: tuple[str, ...],
        *,
        require_all: bool = True,
    ) -> set[str]:
        requested = tuple(dict.fromkeys(goal_ids))
        visible: set[str] = set()
        for start in range(0, len(requested), 32):
            goal_page = requested[start : start + 32]
            selected = self._goals.load(
                tenant_id,
                principal,
                snapshot,
                goal_ids=goal_page,
                limit=len(goal_page),
            )
            visible.update(item.goal_id for item in selected.goals)
        if require_all and visible != set(requested):
            raise GoalGraphConflict("Goal graph endpoints are absent or inaccessible")
        return visible

    @staticmethod
    def _current_version(cursor: Any, tenant_id: TenantId, kind: str, entity_id: str) -> int:
        table, key = (
            ("goal_relation_versions", "relation_id")
            if kind == "relation"
            else ("goal_route_versions", "route_id")
        )
        cursor.execute(
            f"SELECT COALESCE(max(version),0) AS version FROM semantic_runs.{table} "
            f"WHERE tenant_id=%s AND {key}=%s",
            (str(tenant_id), entity_id),
        )
        return int(cursor.fetchone()["version"])

    @staticmethod
    def _version(
        cursor: Any,
        tenant_id: TenantId,
        kind: str,
        entity_id: str,
        version: int,
    ) -> GoalRelationVersion | GoalRouteVersion:
        table, key = (
            ("goal_relation_versions", "relation_id")
            if kind == "relation"
            else ("goal_route_versions", "route_id")
        )
        cursor.execute(
            f"SELECT record,version,created_at FROM semantic_runs.{table} "
            f"WHERE tenant_id=%s AND {key}=%s AND version=%s",
            (str(tenant_id), entity_id, version),
        )
        row = cursor.fetchone()
        if row is None:
            raise GoalGraphConflict("Goal graph command receipt is absent")
        if kind == "relation":
            return GoalRelationVersion.model_validate(
                {**row["record"], "version": row["version"], "created_at": row["created_at"]}
            )
        return PostgresGoalGraphStore._route_version(row)

    @staticmethod
    def _relations(cursor: Any, tenant_id: TenantId) -> tuple[GoalRelationVersion, ...]:
        cursor.execute(
            "SELECT DISTINCT ON (relation_id) record,version,created_at "
            "FROM semantic_runs.goal_relation_versions WHERE tenant_id=%s "
            "ORDER BY relation_id,version DESC",
            (str(tenant_id),),
        )
        return tuple(
            GoalRelationVersion.model_validate(
                {**row["record"], "version": row["version"], "created_at": row["created_at"]}
            )
            for row in cursor.fetchall()
        )

    @staticmethod
    def _routes(cursor: Any, tenant_id: TenantId) -> tuple[GoalRouteVersion, ...]:
        cursor.execute(
            "SELECT DISTINCT ON (route_id) record,version,created_at "
            "FROM semantic_runs.goal_route_versions WHERE tenant_id=%s "
            "ORDER BY route_id,version DESC",
            (str(tenant_id),),
        )
        return tuple(PostgresGoalGraphStore._route_version(row) for row in cursor.fetchall())

    @staticmethod
    def _relations_for_goal(
        cursor: Any, tenant_id: TenantId, goal_id: str
    ) -> tuple[GoalRelationVersion, ...]:
        cursor.execute(
            "SELECT record,version,created_at FROM ("
            "SELECT DISTINCT ON (relation_id) record,version,created_at,"
            "parent_goal_id,child_goal_id "
            "FROM semantic_runs.goal_relation_versions WHERE tenant_id=%s "
            "ORDER BY relation_id,version DESC"
            ") AS current WHERE parent_goal_id=%s OR child_goal_id=%s",
            (str(tenant_id), goal_id, goal_id),
        )
        return tuple(
            GoalRelationVersion.model_validate(
                {**row["record"], "version": row["version"], "created_at": row["created_at"]}
            )
            for row in cursor.fetchall()
        )

    @staticmethod
    def _routes_for_goal(
        cursor: Any, tenant_id: TenantId, goal_id: str
    ) -> tuple[GoalRouteVersion, ...]:
        cursor.execute(
            "SELECT record,version,created_at FROM ("
            "SELECT DISTINCT ON (route_id) record,version,created_at,parent_goal_id,"
            "requirement_goal_ids "
            "FROM semantic_runs.goal_route_versions WHERE tenant_id=%s "
            "ORDER BY route_id,version DESC"
            ") AS current WHERE parent_goal_id=%s OR %s = ANY(requirement_goal_ids)",
            (str(tenant_id), goal_id, goal_id),
        )
        return tuple(PostgresGoalGraphStore._route_version(row) for row in cursor.fetchall())

    @staticmethod
    def _route_version(row: dict[str, Any]) -> GoalRouteVersion:
        record = dict(row["record"])
        record["requirement_goal_ids"] = tuple(record["requirement_goal_ids"])
        return GoalRouteVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )
