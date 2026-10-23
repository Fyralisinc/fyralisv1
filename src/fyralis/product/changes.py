"""Read-only product invalidation tokens from the durable projection dependencies.

Counts on append-only histories include late commits below a previously observed maximum.
Mutable operational rows use their complete visible MVCC revision set, including acceptance
and status updates that intentionally leave Goal versions unchanged. All domains share one
statement snapshot; tokens are invalidation hints, never publication or authorization fences.
"""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection

from fyralis.foundation import Clock, PrincipalContext, SystemClock


class ProductChangeReader:
    def __init__(
        self, connect: Callable[[], Connection[Any]], *, clock: Clock | None = None
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def sequence(self, principal: PrincipalContext) -> str:
        # Histories are immutable through their native writers. Their counts change for every
        # visible append even when another transaction reserved/committed a higher ID first.
        append_only = {
            "goals": "goal_versions",
            "company_state": "goal_gap_changes",
            "decisions": "decision_versions",
            "authority": "authority_binding_versions",
            "routes": "goal_route_versions",
            "relations": "goal_relation_versions",
            "scenarios": "scenario_versions",
            "delegations": "delegation_versions",
            "origins": "goal_child_origins",
            "assessments": "goal_gap_assessments",
        }
        mutable = {
            "gap_views": ("goal_gap_views", "view_id", "principal_digest"),
            "gap_refreshes": ("goal_gap_refreshes", "refresh_id", "principal_id"),
            "next": ("goal_next_runs", "run_id", "principal_id"),
            "expectations": ("goal_expectations", "expectation_id", "principal_id"),
            "outcomes": ("goal_outcome_assessments", "assessment_id", "principal_id"),
            "personal": ("person_goal_views", "view_id", None),
            "connections": ("goal_connections", "connection_id", "principal_digest"),
            "pins": ("product_goal_pins", "goal_id", "principal_id"),
            "notifications": ("product_notification_reads", "notification_id", "principal_id"),
        }
        from fyralis.answering import gap_principal_digest

        expressions: list[str] = []
        parameters: list[Any] = []
        for domain, table in append_only.items():
            expressions.append(
                f"'{domain}',(SELECT count(*) FROM semantic_runs.{table} WHERE tenant_id=%s)"
            )
            parameters.append(str(principal.tenant_id))
        for domain, (table, key, scope) in mutable.items():
            expressions.append(
                f"'{domain}',(SELECT md5(COALESCE(string_agg("
                f"jsonb_build_array({key},xmin::text)::text,',' ORDER BY {key}),'')) "
                f"FROM semantic_runs.{table} WHERE tenant_id=%s"
                + (f" AND {scope}=%s)" if scope else ")")
            )
            parameters.append(str(principal.tenant_id))
            if scope:
                parameters.append(
                    gap_principal_digest(principal)
                    if scope == "principal_digest"
                    else str(principal.principal_id)
                )
        # Effective views also change when an explicitly recorded boundary is reached. Encode
        # only those predicate transitions, so idle clocks do not cause repeated invalidations.
        now = self._clock.now()
        for domain, table, key, status in (
            (
                "authority_time",
                "authority_binding_versions",
                "binding_id",
                "status='active'",
            ),
            (
                "delegation_time",
                "delegation_versions",
                "delegation_id",
                "delegation_status<>'revoked'",
            ),
        ):
            expressions.append(
                f"'{domain}',(SELECT md5(COALESCE(string_agg(jsonb_build_array("
                f"{key},version,COALESCE((record->>'valid_from')::timestamptz<=%s,true),"
                "COALESCE((record->>'valid_to')::timestamptz<=%s,false))::text,"
                f"',' ORDER BY {key}),'')) FROM (SELECT DISTINCT ON ({key}) * "
                f"FROM semantic_runs.{table} WHERE tenant_id=%s ORDER BY {key},version DESC) "
                f"current WHERE {status})"
            )
            parameters.extend((now, now, str(principal.tenant_id)))
        expressions.append(
            "'gap_due',(SELECT md5(COALESCE(string_agg("
            "jsonb_build_array(view_id,next_due_at<=%s)::text,',' ORDER BY view_id),'')) "
            "FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND principal_digest=%s "
            "AND next_due_at IS NOT NULL)"
        )
        parameters.extend((now, str(principal.tenant_id), gap_principal_digest(principal)))
        with self._connect() as connection:
            row = connection.execute(
                "SELECT jsonb_build_object(" + ",".join(expressions) + ")", parameters
            ).fetchone()
        assert row is not None
        return hashlib.sha256(json.dumps(row[0], sort_keys=True).encode()).hexdigest()


__all__ = ["ProductChangeReader"]
