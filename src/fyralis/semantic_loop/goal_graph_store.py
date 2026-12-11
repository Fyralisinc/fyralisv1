"""Authorized persistence for declared Goal structure and Route hypotheses."""

import hashlib
from collections import defaultdict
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
from fyralis.semantic_loop.goals import GoalStoreConflict, GoalVersion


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
        graphs = self.load_many(tenant_id, principal, snapshot, (goal_id,))
        if goal_id not in graphs:
            raise GoalGraphConflict("Goal graph endpoints are absent or inaccessible")
        return graphs[goal_id]

    def load_many(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_ids: tuple[str, ...],
        *,
        authorize: Callable[[GoalVersion], bool] | None = None,
    ) -> dict[str, GoalGraphSnapshot]:
        """Use a single publication and one native visibility read per exact Goal."""
        requested = tuple(dict.fromkeys(goal_ids))
        if not requested:
            return {}
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COALESCE(max(publication_sequence),0) FROM semantic_runs.goal_versions "
                "WHERE tenant_id=%s",
                (str(tenant_id),),
            ).fetchone()
        assert row is not None
        publication = row[0]
        heads: dict[str, GoalVersion | None] = {}

        def read_heads(ids: tuple[str, ...]) -> None:
            missing = tuple(goal_id for goal_id in dict.fromkeys(ids) if goal_id not in heads)
            if not missing:
                return
            visible = self._visible_goals(
                tenant_id,
                principal,
                snapshot,
                missing,
                require_all=False,
                publication_sequence=publication,
            )
            heads.update((goal_id, visible.get(goal_id)) for goal_id in missing)

        def resolve(ids: tuple[str, ...]) -> dict[str, str | None]:
            frontier = ids
            while frontier:
                read_heads(frontier)
                frontier = tuple(
                    dict.fromkeys(
                        head.superseded_by_goal_id
                        for goal_id in frontier
                        if (head := heads[goal_id]) is not None
                        and head.superseded_by_goal_id is not None
                        and head.superseded_by_goal_id not in heads
                    )
                )
            aliases: dict[str, str | None] = {}
            for goal_id in ids:
                source = goal_id
                seen: set[str] = set()
                while (head := heads[goal_id]) is not None and head.superseded_by_goal_id:
                    if goal_id in seen:
                        raise GoalStoreConflict("Goal consolidation contains a cycle")
                    seen.add(goal_id)
                    goal_id = head.superseded_by_goal_id
                aliases[source] = goal_id if heads[goal_id] is not None else None
            return aliases

        read_heads(requested)
        roots = resolve(
            tuple(
                goal_id
                for goal_id in requested
                if (head := heads[goal_id]) is not None and (authorize is None or authorize(head))
            )
        )
        empty = {goal_id: GoalGraphSnapshot() for goal_id in roots}
        canonical = sorted({root for root in roots.values() if root is not None})
        if not canonical:
            return empty
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """WITH RECURSIVE redirects AS MATERIALIZED (
                       SELECT e.goal_id, head.record->>'superseded_by_goal_id' AS target
                       FROM semantic_runs.goal_entries e
                       JOIN LATERAL (
                           SELECT v.record FROM semantic_runs.goal_versions v
                           WHERE v.tenant_id=e.tenant_id AND v.goal_id=e.goal_id
                             AND v.publication_sequence<=%s
                           ORDER BY v.version DESC LIMIT 1
                       ) head ON true
                       WHERE e.tenant_id=%s AND head.record->>'superseded_by_goal_id' IS NOT NULL
                ), family(root,id) AS (
                       SELECT id,id FROM unnest(%s::text[]) AS roots(id)
                       UNION
                       SELECT family.root, redirects.goal_id FROM family
                       JOIN redirects ON redirects.target=family.id
                ) SELECT root,id FROM family ORDER BY root,id""",
                (publication, str(tenant_id), canonical),
            )
            families: dict[str, list[str]] = defaultdict(list)
            for row in cursor.fetchall():
                families[row["root"]].append(row["id"])
            members = tuple(
                dict.fromkeys(member for family in families.values() for member in family)
            )
            relations = self._relations_for_goals(cursor, tenant_id, members)
            routes = self._routes_for_goals(cursor, tenant_id, members)
        if not relations and not routes:
            return empty

        by_relation: dict[str, list[GoalRelationVersion]] = defaultdict(list)
        by_route: dict[str, list[GoalRouteVersion]] = defaultdict(list)
        for relation in relations:
            for endpoint in (relation.parent_goal_id, relation.child_goal_id):
                by_relation[endpoint].append(relation)
        for route in routes:
            for endpoint in (route.parent_goal_id, *route.requirement_goal_ids):
                by_route[endpoint].append(route)
        aliases = resolve(tuple(dict.fromkeys((*by_relation, *by_route))))
        for goal_id, root in roots.items():
            if root is None:
                continue
            visible_members = [member for member in families[root] if aliases.get(member) == root]
            local_relations = {
                row.relation_id: row for member in visible_members for row in by_relation[member]
            }
            local_routes = {
                row.route_id: row for member in visible_members for row in by_route[member]
            }
            empty[goal_id] = self._project(
                aliases,
                tuple(local_relations.values()),
                tuple(local_routes.values()),
            )
        return empty

    @staticmethod
    def _project(
        aliases: dict[str, str | None],
        relations: tuple[GoalRelationVersion, ...],
        routes: tuple[GoalRouteVersion, ...],
    ) -> GoalGraphSnapshot:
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
        publication_sequence: int | None = None,
    ) -> dict[str, GoalVersion]:
        requested = tuple(dict.fromkeys(goal_ids))
        visible: dict[str, GoalVersion] = {}
        for start in range(0, len(requested), 32):
            goal_page = requested[start : start + 32]
            selected = self._goals.load(
                tenant_id,
                principal,
                snapshot,
                goal_ids=goal_page,
                limit=len(goal_page),
                publication_sequence=publication_sequence,
            )
            visible.update((item.goal_id, item) for item in selected.goals)
        if require_all and visible.keys() != set(requested):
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
    def _relations_for_goals(
        cursor: Any, tenant_id: TenantId, goal_ids: tuple[str, ...]
    ) -> tuple[GoalRelationVersion, ...]:
        cursor.execute(
            "SELECT record,version,created_at FROM ("
            "SELECT DISTINCT ON (relation_id) record,version,created_at,"
            "parent_goal_id,child_goal_id "
            "FROM semantic_runs.goal_relation_versions WHERE tenant_id=%s "
            "ORDER BY relation_id,version DESC"
            ") AS current WHERE parent_goal_id=ANY(%s::text[]) OR child_goal_id=ANY(%s::text[])",
            (str(tenant_id), list(goal_ids), list(goal_ids)),
        )
        return tuple(
            GoalRelationVersion.model_validate(
                {**row["record"], "version": row["version"], "created_at": row["created_at"]}
            )
            for row in cursor.fetchall()
        )

    @staticmethod
    def _routes_for_goals(
        cursor: Any, tenant_id: TenantId, goal_ids: tuple[str, ...]
    ) -> tuple[GoalRouteVersion, ...]:
        cursor.execute(
            "SELECT record,version,created_at FROM ("
            "SELECT DISTINCT ON (route_id) record,version,created_at,parent_goal_id,"
            "requirement_goal_ids "
            "FROM semantic_runs.goal_route_versions WHERE tenant_id=%s "
            "ORDER BY route_id,version DESC"
            ") AS current WHERE parent_goal_id=ANY(%s::text[]) "
            "OR requirement_goal_ids && %s::text[]",
            (str(tenant_id), list(goal_ids), list(goal_ids)),
        )
        return tuple(PostgresGoalGraphStore._route_version(row) for row in cursor.fetchall())

    @staticmethod
    def _route_version(row: dict[str, Any]) -> GoalRouteVersion:
        record = dict(row["record"])
        record["requirement_goal_ids"] = tuple(record["requirement_goal_ids"])
        return GoalRouteVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )
