"""Durable Scenario drafts and atomic publication of accepted Route changes."""

import hashlib
from collections.abc import Callable
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import PrincipalContext, TenantId
from fyralis.objects import ObjectKind, ObjectPublicationFence, ObjectRegistry
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.goal_graph import GoalRoute, GoalRouteVersion, validate_goal_graph
from fyralis.semantic_loop.goal_graph_store import PostgresGoalGraphStore
from fyralis.semantic_loop.goal_store import PostgresGoalStore
from fyralis.semantic_loop.scenarios import (
    Scenario,
    ScenarioComparison,
    ScenarioRouteComparison,
    ScenarioVersion,
)


class ScenarioConflict(ValueError):
    pass


class PostgresScenarioStore:
    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self._connect = connect
        self._goals = PostgresGoalStore(connect)
        self._objects = ObjectRegistry(connect, EvidenceLedger(connect))

    def write(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        scenario: Scenario,
        expected_version: int,
    ) -> ScenarioVersion:
        if scenario.status != "draft":
            raise ScenarioConflict("Only draft Scenarios may be written")
        self._validate_references(tenant_id, principal, snapshot, scenario)
        digest = hashlib.sha256(scenario.model_dump_json().encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            replay = self._command(cursor, tenant_id, principal, command_id)
            if replay is not None:
                if (replay["scenario_id"], replay["request_digest"]) != (
                    scenario.scenario_id,
                    digest,
                ):
                    raise ScenarioConflict("Scenario command changed")
                return self._version(
                    cursor, tenant_id, scenario.scenario_id, int(replay["version"])
                )
            current = self._current_version(cursor, tenant_id, scenario.scenario_id)
            if current != expected_version:
                raise ScenarioConflict("Scenario version changed")
            if current:
                prior = self._version(cursor, tenant_id, scenario.scenario_id, current)
                if prior.status != "draft" or prior.creator_object_id != scenario.creator_object_id:
                    raise ScenarioConflict("Scenario is no longer editable")
            version = current + 1
            self._insert(cursor, tenant_id, scenario, version)
            self._insert_command(
                cursor, tenant_id, principal, command_id, scenario.scenario_id, version, digest
            )
            return self._version(cursor, tenant_id, scenario.scenario_id, version)

    def current(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        scenario_id: str,
    ) -> ScenarioVersion | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            version = self._current_version(cursor, tenant_id, scenario_id)
            if version == 0:
                return None
            scenario = self._version(cursor, tenant_id, scenario_id, version)
        return (
            scenario if self._references_visible(tenant_id, principal, snapshot, scenario) else None
        )

    def list(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        limit: int = 100,
    ) -> tuple[ScenarioVersion, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("Scenario limit must be between 1 and 100")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT record,version,created_at FROM ("
                "SELECT DISTINCT ON (scenario_id) scenario_id,record,version,created_at "
                "FROM semantic_runs.scenario_versions WHERE tenant_id=%s "
                "ORDER BY scenario_id,version DESC) current "
                "ORDER BY created_at DESC,scenario_id LIMIT %s",
                (str(tenant_id), limit),
            )
            scenarios = tuple(self._record_version(row) for row in cursor.fetchall())
        return tuple(
            item
            for item in scenarios
            if self._references_visible(tenant_id, principal, snapshot, item)
        )

    def compare(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        scenario_id: str,
    ) -> ScenarioComparison:
        scenario = self.current(tenant_id, principal, snapshot, scenario_id=scenario_id)
        if scenario is None:
            raise ScenarioConflict("Scenario is absent or inaccessible")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            comparisons = tuple(
                ScenarioRouteComparison(
                    expected_version=change.expected_version,
                    current=self._current_route(cursor, tenant_id, change.route.route_id),
                    proposed=change.route,
                )
                for change in scenario.route_changes
            )
        return ScenarioComparison(
            scenario=scenario,
            routes=comparisons,
            affected_goal_ids=self._target_goal_ids(scenario),
        )

    def accept(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        scenario_id: str,
        expected_version: int,
        at: datetime,
    ) -> ScenarioVersion:
        digest = hashlib.sha256(f"accept\0{scenario_id}".encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            replay = self._command(cursor, tenant_id, principal, command_id)
            if replay is not None:
                if (replay["scenario_id"], replay["request_digest"]) != (scenario_id, digest):
                    raise ScenarioConflict("Scenario command changed")
                saved = self._version(cursor, tenant_id, scenario_id, int(replay["version"]))
                self._validate_references(tenant_id, principal, snapshot, saved)
                return saved
            current_version = self._current_version(cursor, tenant_id, scenario_id)
            if current_version != expected_version:
                raise ScenarioConflict("Scenario version changed")
            scenario = self._version(cursor, tenant_id, scenario_id, current_version)
            if scenario.status != "draft":
                raise ScenarioConflict("Scenario is not a draft")
            self._validate_references(tenant_id, principal, snapshot, scenario)
            current_routes = PostgresGoalGraphStore._routes(cursor, tenant_id)
            current_versions = {route.route_id: route.version for route in current_routes}
            by_id: dict[str, GoalRoute] = {route.route_id: route for route in current_routes}
            for change in scenario.route_changes:
                version = current_versions.get(change.route.route_id, 0)
                if version != change.expected_version:
                    raise ScenarioConflict("Scenario base Route changed")
                by_id[change.route.route_id] = change.route
            relations, routes = PostgresGoalGraphStore._canonical_graph(
                cursor,
                tenant_id,
                PostgresGoalGraphStore._relations(cursor, tenant_id),
                tuple(by_id.values()),
            )
            validate_goal_graph(relations, routes)
            for change in scenario.route_changes:
                version = change.expected_version + 1
                route = change.route
                cursor.execute(
                    "INSERT INTO semantic_runs.goal_route_versions "
                    "(tenant_id,route_id,version,parent_goal_id,status,requirement_goal_ids,"
                    "record,accepted_scenario_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        str(tenant_id),
                        route.route_id,
                        version,
                        route.parent_goal_id,
                        route.status,
                        list(route.requirement_goal_ids),
                        Jsonb(route.model_dump(mode="json")),
                        scenario_id,
                    ),
                )
            accepted = Scenario.model_validate(
                scenario.model_dump(exclude={"version", "created_at"})
                | {"status": "accepted", "accepted_at": at}
            )
            version = current_version + 1
            self._insert(cursor, tenant_id, accepted, version)
            self._insert_command(
                cursor, tenant_id, principal, command_id, scenario_id, version, digest
            )
            return self._version(cursor, tenant_id, scenario_id, version)

    def reject(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        command_id: str,
        scenario_id: str,
        expected_version: int,
        at: datetime,
    ) -> ScenarioVersion:
        digest = hashlib.sha256(f"reject\0{scenario_id}".encode()).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock(cursor, tenant_id)
            replay = self._command(cursor, tenant_id, principal, command_id)
            if replay is not None:
                if (replay["scenario_id"], replay["request_digest"]) != (scenario_id, digest):
                    raise ScenarioConflict("Scenario command changed")
                saved = self._version(cursor, tenant_id, scenario_id, int(replay["version"]))
                self._validate_references(tenant_id, principal, snapshot, saved)
                return saved
            current_version = self._current_version(cursor, tenant_id, scenario_id)
            if current_version != expected_version:
                raise ScenarioConflict("Scenario version changed")
            scenario = self._version(cursor, tenant_id, scenario_id, current_version)
            if scenario.status != "draft":
                raise ScenarioConflict("Scenario is not a draft")
            self._validate_references(tenant_id, principal, snapshot, scenario)
            rejected = Scenario.model_validate(
                scenario.model_dump(exclude={"version", "created_at"})
                | {"status": "rejected", "rejected_at": at}
            )
            version = current_version + 1
            self._insert(cursor, tenant_id, rejected, version)
            self._insert_command(
                cursor, tenant_id, principal, command_id, scenario_id, version, digest
            )
            return self._version(cursor, tenant_id, scenario_id, version)

    def _validate_references(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        scenario: Scenario,
    ) -> None:
        target_ids = self._target_goal_ids(scenario)
        visible: set[str] = set()
        for start in range(0, len(target_ids), 32):
            page = target_ids[start : start + 32]
            goals = self._goals.load(tenant_id, principal, snapshot, goal_ids=page, limit=len(page))
            visible.update(goal.goal_id for goal in goals.goals)
        if visible != set(target_ids):
            raise ScenarioConflict("Scenario Goals are absent or inaccessible")
        creator = self._objects.get(tenant_id, scenario.creator_object_id, principal)
        if creator is None or creator.kind != ObjectKind.PERSON:
            raise ScenarioConflict("Scenario creator must be a Person Object")

    def _references_visible(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        scenario: Scenario,
    ) -> bool:
        try:
            self._validate_references(tenant_id, principal, snapshot, scenario)
        except ScenarioConflict:
            return False
        return True

    @staticmethod
    def _target_goal_ids(scenario: Scenario) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                goal_id
                for change in scenario.route_changes
                for goal_id in (change.route.parent_goal_id, *change.route.requirement_goal_ids)
            )
        )

    @staticmethod
    def _lock(cursor: Any, tenant_id: TenantId) -> None:
        ObjectPublicationFence.acquire(cursor, tenant_id, shared=True)
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("fyralis-goal-graph:" + str(tenant_id),),
        )

    @staticmethod
    def _current_version(cursor: Any, tenant_id: TenantId, scenario_id: str) -> int:
        cursor.execute(
            "SELECT COALESCE(max(version),0) AS version FROM semantic_runs.scenario_versions "
            "WHERE tenant_id=%s AND scenario_id=%s",
            (str(tenant_id), scenario_id),
        )
        return int(cursor.fetchone()["version"])

    @staticmethod
    def _current_route(cursor: Any, tenant_id: TenantId, route_id: str) -> GoalRouteVersion | None:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.goal_route_versions "
            "WHERE tenant_id=%s AND route_id=%s ORDER BY version DESC LIMIT 1",
            (str(tenant_id), route_id),
        )
        row = cursor.fetchone()
        return None if row is None else PostgresGoalGraphStore._route_version(row)

    @staticmethod
    def _insert(cursor: Any, tenant_id: TenantId, scenario: Scenario, version: int) -> None:
        ObjectPublicationFence.check(
            cursor, tenant_id, scenario.model_dump(mode="json"), ScenarioConflict
        )
        cursor.execute(
            "INSERT INTO semantic_runs.scenario_versions "
            "(tenant_id,scenario_id,version,creator_object_id,scenario_status,"
            "target_goal_ids,record) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                str(tenant_id),
                scenario.scenario_id,
                version,
                str(scenario.creator_object_id),
                scenario.status,
                list(PostgresScenarioStore._target_goal_ids(scenario)),
                Jsonb(scenario.model_dump(mode="json")),
            ),
        )

    @staticmethod
    def _insert_command(
        cursor: Any,
        tenant_id: TenantId,
        principal: PrincipalContext,
        command_id: str,
        scenario_id: str,
        version: int,
        digest: str,
    ) -> None:
        cursor.execute(
            "INSERT INTO semantic_runs.scenario_commands "
            "(tenant_id,principal_id,command_id,scenario_id,version,request_digest) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (
                str(tenant_id),
                str(principal.principal_id),
                command_id,
                scenario_id,
                version,
                digest,
            ),
        )

    @staticmethod
    def _command(
        cursor: Any, tenant_id: TenantId, principal: PrincipalContext, command_id: str
    ) -> dict[str, Any] | None:
        cursor.execute(
            "SELECT scenario_id,version,request_digest FROM semantic_runs.scenario_commands "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
            (str(tenant_id), str(principal.principal_id), command_id),
        )
        row = cursor.fetchone()
        return None if row is None else dict(row)

    @staticmethod
    def _version(
        cursor: Any, tenant_id: TenantId, scenario_id: str, version: int
    ) -> ScenarioVersion:
        cursor.execute(
            "SELECT record,version,created_at FROM semantic_runs.scenario_versions "
            "WHERE tenant_id=%s AND scenario_id=%s AND version=%s",
            (str(tenant_id), scenario_id, version),
        )
        row = cursor.fetchone()
        if row is None:
            raise ScenarioConflict("Scenario command receipt is absent")
        return PostgresScenarioStore._record_version(row)

    @staticmethod
    def _record_version(row: dict[str, Any]) -> ScenarioVersion:
        record = dict(row["record"])
        for field in ("accepted_at", "rejected_at"):
            if isinstance(record.get(field), str):
                record[field] = datetime.fromisoformat(record[field].replace("Z", "+00:00"))
        record["route_changes"] = tuple(
            {
                **change,
                "route": {
                    **change["route"],
                    "requirement_goal_ids": tuple(change["route"]["requirement_goal_ids"]),
                },
            }
            for change in record["route_changes"]
        )
        return ScenarioVersion.model_validate(
            {**record, "version": row["version"], "created_at": row["created_at"]}
        )


__all__ = ["PostgresScenarioStore", "ScenarioConflict"]
