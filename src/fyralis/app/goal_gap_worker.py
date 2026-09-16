"""Independent bounded change delivery and refresh; ingestion never waits for QA."""

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.answering import PostgresGoalGapStore, gap_principal_digest
from fyralis.app.goal_gaps import GoalGapDenied, GoalGapService
from fyralis.foundation import Clock, Contract, PrincipalContext, SystemClock, TenantId
from fyralis.semantic_loop import state_access_scope_digest


class GoalGapWorkerDenied(PermissionError):
    pass


class GoalGapWorkerResult(Contract):
    dispatched: int = 0
    delivered: int = 0
    invalidated: int = 0
    enqueued: int = 0
    processed: int = 0
    failed: int = 0


GoalGapWorkerAuthorizer = Callable[[PrincipalContext], bool]


class GoalGapChangeRouter:
    def __init__(self, connect: Callable[[], AbstractContextManager[Connection[Any]]]) -> None:
        self._connect = connect

    def dispatch(self, tenant_id: TenantId, limit: int = 128, fanout_limit: int = 256) -> int:
        if not 1 <= limit <= 1024 or not 1 <= fanout_limit <= 1024:
            raise ValueError("change routing bounds must be between 1 and 1024")
        with self._connect() as conn, conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"goal-gap-routing:{tenant_id}",),
            )
            cur.execute(
                "SELECT * FROM semantic_runs.goal_gap_changes WHERE tenant_id=%s "
                "AND NOT dispatched ORDER BY change_id LIMIT %s FOR UPDATE SKIP LOCKED",
                (str(tenant_id), limit),
            )
            changes = cur.fetchall()
            for change in changes:
                # The reverse lookup starts at the event's exact canonical keys, not every Goal.
                cur.execute(
                    """SELECT DISTINCT w.view_id,v.principal_digest
                       FROM jsonb_to_recordset(%s::jsonb) AS k(kind text,key text)
                       JOIN semantic_runs.goal_gap_watches w
                         ON w.tenant_id=%s AND w.kind=k.kind AND w.key=k.key
                       JOIN semantic_runs.goal_gap_views v USING (tenant_id,view_id)
                       WHERE (%s::text IS NULL OR w.view_id>%s)
                       ORDER BY w.view_id LIMIT %s""",
                    (
                        json.dumps(change["watch_keys"]),
                        str(tenant_id),
                        change["after_view_id"],
                        change["after_view_id"],
                        fanout_limit + 1,
                    ),
                )
                targets = cur.fetchall()
                for target in targets[:fanout_limit]:
                    cur.execute(
                        """INSERT INTO semantic_runs.goal_gap_deliveries
                           (tenant_id,view_id,change_id,principal_digest) VALUES (%s,%s,%s,%s)
                           ON CONFLICT DO NOTHING""",
                        (
                            str(tenant_id),
                            target["view_id"],
                            change["change_id"],
                            target["principal_digest"],
                        ),
                    )
                more = len(targets) > fanout_limit
                cur.execute(
                    "UPDATE semantic_runs.goal_gap_changes SET dispatched=%s,after_view_id=%s "
                    "WHERE tenant_id=%s AND change_id=%s",
                    (
                        not more,
                        targets[fanout_limit - 1]["view_id"] if more else None,
                        str(tenant_id),
                        change["change_id"],
                    ),
                )
            return len(changes)

    def deliver(
        self, principal: PrincipalContext, limit: int = 128, *, view_id: str | None = None
    ) -> tuple[int, int]:
        if not 1 <= limit <= 1024:
            raise ValueError("delivery limit must be between 1 and 1024")
        with self._connect() as conn, conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"goal-gap-routing:{principal.tenant_id}",),
            )
            cur.execute(
                """SELECT d.view_id,d.change_id,c.* FROM semantic_runs.goal_gap_deliveries d
                   JOIN semantic_runs.goal_gap_changes c USING (tenant_id,change_id)
                   WHERE d.tenant_id=%s AND d.principal_digest=%s AND NOT d.acknowledged
                     AND (%s::text IS NULL OR d.view_id=%s)
                   ORDER BY d.change_id,d.view_id LIMIT %s FOR UPDATE OF d SKIP LOCKED""",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    view_id,
                    view_id,
                    limit,
                ),
            )
            rows = cur.fetchall()
            affected: set[str] = set()
            for row in rows:
                # An event's private existence must not change a reader's public freshness.
                visible = self._visible(cur, principal, row)
                if visible:
                    affected.add(row["view_id"])
                cur.execute(
                    "UPDATE semantic_runs.goal_gap_deliveries SET acknowledged=true,affected=%s "
                    "WHERE tenant_id=%s AND view_id=%s AND change_id=%s",
                    (visible, str(principal.tenant_id), row["view_id"], row["change_id"]),
                )

            @contextmanager
            def borrowed() -> Iterator[Connection[Any]]:
                yield conn

            count = PostgresGoalGapStore(borrowed).invalidate(
                principal, view_ids=tuple(sorted(affected))
            )
            return len(rows), count

    def has_pending_deliveries(self, principal: PrincipalContext, view_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT EXISTS(SELECT 1 FROM semantic_runs.goal_gap_deliveries "
                "WHERE tenant_id=%s AND principal_digest=%s AND view_id=%s AND NOT acknowledged)",
                (str(principal.tenant_id), gap_principal_digest(principal), view_id),
            ).fetchone()
            return bool(row and row[0])

    @staticmethod
    def _visible(cur: Any, principal: PrincipalContext, row: Any) -> bool:
        if not set(row["required_compartments"]) <= principal.compartments:
            return False
        if row["access_scope_digest"] is not None and row[
            "access_scope_digest"
        ] != state_access_scope_digest(principal):
            return False
        if row["origin_run_id"] is not None:
            cur.execute(
                "SELECT a.question_run_id FROM semantic_runs.goal_gap_views v "
                "JOIN semantic_runs.goal_gap_assessments a ON a.tenant_id=v.tenant_id "
                "AND a.assessment_id=v.latest_assessment_id "
                "WHERE v.tenant_id=%s AND v.view_id=%s",
                (str(principal.tenant_id), row["view_id"]),
            )
            latest = cur.fetchone()
            if latest and latest["question_run_id"] == row["origin_run_id"]:
                return False
        ids = list(row["evidence_ids"])
        objects = row["object_ids"]
        if row["producer_key"].startswith("objects."):
            # Some identity support is attached later within the producer transaction.
            # Resolve that complete support after commit, before exposing even staleness.
            cur.execute(
                """SELECT unnest(evidence_ids) AS id FROM objects.identity_alias_support
                   WHERE tenant_id=%s AND object_id=ANY(%s) AND normalized_alias=%s
                   UNION SELECT unnest(s.evidence_ids) FROM objects.identity_reference_support s
                   JOIN objects.object_source_refs r USING (tenant_id,source_reference_id)
                   WHERE r.tenant_id=%s AND r.object_id=ANY(%s) AND s.source_reference_id=%s
                   UNION SELECT unnest(s.evidence_ids) FROM objects.contextual_binding_support s
                   JOIN objects.evidence_binding_decisions b USING (tenant_id,binding_id)
                   WHERE b.tenant_id=%s AND b.evidence_id=ANY(%s)
                   UNION SELECT correction_support->>'evidence_id' FROM objects.object_merges
                   WHERE tenant_id=%s AND (source_object_id=ANY(%s) OR target_object_id=ANY(%s))
                     AND correction_support IS NOT NULL""",
                (
                    str(principal.tenant_id),
                    objects,
                    row["identity_alias_key"],
                    str(principal.tenant_id),
                    objects,
                    row["identity_reference_id"],
                    str(principal.tenant_id),
                    ids,
                    str(principal.tenant_id),
                    objects,
                    objects,
                ),
            )
            ids.extend(value["id"] for value in cur.fetchall() if value["id"] is not None)
        # Empty source scope cannot certify a semantic/private transition. Administrative Object
        # changes have explicit Object identity visibility and need not fabricate original Evidence.
        if not ids and not objects:
            return False
        cur.execute(
            "SELECT objects.identity_support_visible(%s,%s::text[],%s,%s::text[]) AND "
            "NOT EXISTS (SELECT 1 FROM unnest(%s::text[]) AS o(id) WHERE NOT "
            "objects.identity_visible(%s,o.id,%s,%s::text[])) AS visible",
            (
                str(principal.tenant_id),
                ids,
                str(principal.principal_id),
                sorted(principal.compartments),
                objects,
                str(principal.tenant_id),
                str(principal.principal_id),
                sorted(principal.compartments),
            ),
        )
        return bool(cur.fetchone()["visible"])


class GoalGapWorker:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        service: GoalGapService,
        *,
        authorizer: GoalGapWorkerAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._service = connect, service
        self._authorize = authorizer
        self._clock = clock or SystemClock()
        self._store = PostgresGoalGapStore(connect, clock=self._clock)
        self._router = GoalGapChangeRouter(connect)

    def run_once(
        self,
        principal: PrincipalContext,
        *,
        event_limit: int = 128,
        max_refreshes: int = 1,
        bootstrap_limit: int = 16,
    ) -> GoalGapWorkerResult:
        if self._authorize is None or not self._authorize(principal):
            raise GoalGapWorkerDenied("Automatic Goal assessment is not authorized")
        if not 0 <= max_refreshes <= 16 or not 1 <= bootstrap_limit <= 100:
            raise ValueError("worker refresh/bootstrap limits are outside supported bounds")
        dispatched = self._router.dispatch(principal.tenant_id, event_limit)
        delivered, invalidated = self._router.deliver(principal, event_limit)
        with self._connect() as conn, conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            # A timer is consumed once into the same durable pending generation as source changes.
            cur.execute(
                """WITH due AS (SELECT view_id FROM semantic_runs.goal_gap_views
                   WHERE tenant_id=%s AND principal_digest=%s AND next_due_at<=%s
                   ORDER BY next_due_at,view_id LIMIT %s FOR UPDATE SKIP LOCKED)
                   UPDATE semantic_runs.goal_gap_views v SET next_due_at=NULL,
                     requested_generation=requested_generation+1,updated_at=%s
                   FROM due WHERE v.tenant_id=%s AND v.view_id=due.view_id""",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    self._clock.now(),
                    bootstrap_limit,
                    self._clock.now(),
                    str(principal.tenant_id),
                ),
            )
            cur.execute(
                "INSERT INTO semantic_runs.goal_gap_worker_scopes (tenant_id,principal_digest) "
                "VALUES (%s,%s) ON CONFLICT DO NOTHING",
                (str(principal.tenant_id), gap_principal_digest(principal)),
            )
            cur.execute(
                "SELECT after_goal_id FROM semantic_runs.goal_gap_worker_scopes "
                "WHERE tenant_id=%s AND principal_digest=%s FOR UPDATE",
                (str(principal.tenant_id), gap_principal_digest(principal)),
            )
            cursor_row = cur.fetchone()
            assert cursor_row is not None
            after = cursor_row["after_goal_id"]
            cur.execute(
                """SELECT g.goal_id,g.version_id,v.view_id,v.requested_generation
                   FROM semantic_runs.goal_entries e JOIN semantic_runs.goal_versions g
                     ON g.tenant_id=e.tenant_id AND g.goal_id=e.goal_id
                     AND g.version=e.current_version
                   LEFT JOIN semantic_runs.goal_gap_views v ON v.tenant_id=g.tenant_id
                     AND v.goal_version_id=g.version_id AND v.principal_digest=%s
                   WHERE e.tenant_id=%s AND g.record->>'status'='active'
                     AND (v.view_id IS NULL OR v.requested_generation>v.completed_generation
                          OR v.latest_assessment_id IS NULL)
                   AND (%s::text IS NULL OR g.goal_id>%s)
                   ORDER BY g.goal_id LIMIT %s""",
                (
                    gap_principal_digest(principal),
                    str(principal.tenant_id),
                    after,
                    after,
                    bootstrap_limit,
                ),
            )
            candidates = cur.fetchall()
            cur.execute(
                "UPDATE semantic_runs.goal_gap_worker_scopes SET after_goal_id=%s "
                "WHERE tenant_id=%s AND principal_digest=%s",
                (
                    candidates[-1]["goal_id"] if len(candidates) == bootstrap_limit else None,
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                ),
            )
        enqueued = 0
        for candidate in candidates:
            command = candidate["version_id"] + ":" + str(candidate["requested_generation"] or 0)
            try:
                self._service.request_automatic_refresh(principal, candidate["goal_id"], command)
            except GoalGapDenied:
                continue
            enqueued += 1
        processed = 0
        failed = 0
        for refresh in self._store.pending(principal, limit=max(1, max_refreshes)):
            if processed >= max_refreshes:
                break
            try:
                self._service.run_refresh(principal, refresh.refresh_id)
            except Exception as error:
                failed += 1
                # Default-denied or revoked Goal permission must not monopolize due work.
                # Normal service failures already leave an exact resumable failure receipt.
                if isinstance(error, GoalGapDenied):
                    lease = self._store.claim(principal, refresh.refresh_id)
                    if lease is not None:
                        self._store.fail(principal, lease, code="authorization_denied")
            processed += 1
        return GoalGapWorkerResult(
            dispatched=dispatched,
            delivered=delivered,
            invalidated=invalidated,
            enqueued=enqueued,
            processed=processed,
            failed=failed,
        )
