"""Independent bounded change delivery and refresh; ingestion never waits for QA."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import TYPE_CHECKING, Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.answering import PostgresGoalGapStore, gap_principal_digest
from fyralis.app.goal_gaps import GoalGapDenied, GoalGapService
from fyralis.foundation import (
    EvidenceId,
    Clock,
    Contract,
    FyralisError,
    PrincipalContext,
    SystemClock,
    TenantId,
)
from fyralis.foundation import GOAL_DISCOVERY_LEADS
from fyralis.semantic_loop import PostgresCapabilityStore, state_access_scope_digest

if TYPE_CHECKING:
    from fyralis.app.goal_next import GoalNextService
    from fyralis.app.goal_outcomes import GoalOutcomeService


class GoalGapWorkerDenied(PermissionError):
    pass


class GoalGapWorkerResult(Contract):
    goal_review: dict[str, Any] | None = None
    person_goal_review: dict[str, Any] | None = None
    dispatched: int = 0
    delivered: int = 0
    invalidated: int = 0
    enqueued: int = 0
    processed: int = 0
    failed: int = 0
    next_processed: int = 0
    next_failed: int = 0
    outcome_processed: int = 0
    outcome_failed: int = 0


GoalGapWorkerAuthorizer = Callable[[PrincipalContext], bool]


class GoalGapChangeRouter:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        *,
        capability_reader: PostgresCapabilityStore | None = None,
    ) -> None:
        self._connect = connect
        self._capability_reader = capability_reader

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
                """SELECT d.view_id,d.change_id,c.*,
                   coalesce(txid_visible_in_snapshot(c.producer_xid,
                     (r.frozen_request->>'change_snapshot')::txid_snapshot),false)
                     AS already_assessed
                   FROM semantic_runs.goal_gap_deliveries d
                   JOIN semantic_runs.goal_gap_changes c USING (tenant_id,change_id)
                   JOIN semantic_runs.goal_gap_views v ON v.tenant_id=d.tenant_id
                     AND v.view_id=d.view_id
                   LEFT JOIN semantic_runs.goal_gap_assessments a ON a.tenant_id=v.tenant_id
                     AND a.assessment_id=v.latest_assessment_id
                   LEFT JOIN semantic_runs.goal_gap_refreshes r ON r.tenant_id=a.tenant_id
                     AND r.refresh_id=a.refresh_id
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
                visible = not row["already_assessed"] and goal_change_visible(
                    cur, principal, row, capability_reader=self._capability_reader
                )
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

    def arrived_originals(
        self,
        principal: PrincipalContext,
        view_id: str,
        prior_assessment: str,
        object_ids: tuple[str, ...],
        change_snapshot: str,
        *,
        pursuit_id: str,
    ) -> tuple[EvidenceId, ...]:
        """Offer current newly arrived originals and their carryover from this pursuit."""
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """WITH prior AS MATERIALIZED (
                       SELECT r.frozen_request FROM semantic_runs.goal_gap_assessments a
                       JOIN semantic_runs.goal_gap_refreshes r USING (tenant_id,refresh_id)
                       WHERE a.tenant_id=%(tenant)s AND a.assessment_id=%(assessment)s
                   ), recent AS MATERIALIZED (
                       SELECT change_id
                       FROM semantic_runs.goal_gap_deliveries
                       WHERE tenant_id=%(tenant)s AND view_id=%(view)s
                         AND principal_digest=%(principal)s
                       ORDER BY change_id DESC LIMIT %(limit)s
                   ), retained AS (
                       SELECT c.change_id
                       FROM prior r
                       CROSS JOIN LATERAL jsonb_array_elements_text(
                         r.frozen_request #> '{question_request,required_evidence_ids}'
                       ) AS ids(evidence_id)
                       JOIN evidence.items original
                         ON original.tenant_id=%(tenant)s AND original.evidence_id=ids.evidence_id
                       JOIN evidence.source_items head
                         ON head.tenant_id=original.tenant_id
                         AND head.source_instance_id=original.source_instance_id
                         AND head.source_item_key=original.source_item_key
                       JOIN semantic_runs.goal_gap_changes c ON c.tenant_id=head.tenant_id
                         AND c.watch_keys @> jsonb_build_array(
                           jsonb_build_object('kind','evidence','key',head.current_head_evidence_id))
                         AND c.evidence_ids[1]=head.current_head_evidence_id
                       WHERE r.frozen_request #>> '{question_request,goal_assessment_context,pursuit_id}'
                         =%(pursuit)s
                   ), candidates AS (
                       SELECT change_id FROM retained
                       UNION
                       SELECT c.change_id FROM recent
                       JOIN semantic_runs.goal_gap_changes c ON c.tenant_id=%(tenant)s
                         AND c.change_id=recent.change_id
                       CROSS JOIN prior r
                       WHERE NOT txid_visible_in_snapshot(c.producer_xid,
                         (r.frozen_request->>'change_snapshot')::txid_snapshot)
                   )
                   SELECT d.view_id,c.*
                   FROM candidates
                   JOIN semantic_runs.goal_gap_deliveries d
                     ON d.tenant_id=%(tenant)s AND d.view_id=%(view)s
                     AND d.change_id=candidates.change_id AND d.principal_digest=%(principal)s
                   JOIN semantic_runs.goal_gap_changes c
                     ON c.tenant_id=d.tenant_id AND c.change_id=d.change_id
                   JOIN evidence.items e ON e.tenant_id=c.tenant_id AND e.evidence_id=c.evidence_ids[1]
                   JOIN evidence.source_items h ON h.tenant_id=e.tenant_id
                     AND h.source_instance_id=e.source_instance_id AND h.source_item_key=e.source_item_key
                     AND h.current_head_evidence_id=e.evidence_id
                   WHERE d.affected AND c.event_kind IN ('binding_decided','binding_corrected')
                     AND c.producer_key LIKE 'objects.object_outbox:%%'
                     AND txid_visible_in_snapshot(c.producer_xid,%(snapshot)s::txid_snapshot)
                     AND EXISTS (
                       SELECT 1 FROM objects.evidence_object_postings b WHERE b.tenant_id=e.tenant_id
                         AND b.evidence_id=e.evidence_id AND b.object_id=ANY(%(objects)s)
                         AND b.object_id=ANY(c.object_ids) AND b.valid_until_binding_sequence IS NULL
                     )
                   ORDER BY c.change_id DESC""",
                {
                    "tenant": str(principal.tenant_id),
                    "view": view_id,
                    "principal": gap_principal_digest(principal),
                    "limit": GOAL_DISCOVERY_LEADS,
                    "assessment": prior_assessment,
                    "snapshot": change_snapshot,
                    "pursuit": pursuit_id,
                    "objects": list(object_ids),
                },
            )
            # Binding events put their original first, followed by the evidence supporting
            # resolution. Recheck the entire event before offering that one original.
            return tuple(
                dict.fromkeys(
                    EvidenceId(row["evidence_ids"][0])
                    for row in cur.fetchall()
                    if goal_change_visible(
                        cur, principal, row, capability_reader=self._capability_reader
                    )
                )
            )

    def has_pending_deliveries(self, principal: PrincipalContext, view_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT EXISTS(SELECT 1 FROM semantic_runs.goal_gap_deliveries "
                "WHERE tenant_id=%s AND principal_digest=%s AND view_id=%s AND NOT acknowledged)",
                (str(principal.tenant_id), gap_principal_digest(principal), view_id),
            ).fetchone()
            return bool(row and row[0])


def goal_change_visible(
    cur: Any,
    principal: PrincipalContext,
    row: Any,
    *,
    capability_reader: PostgresCapabilityStore | None = None,
) -> bool:
    if not set(row["required_compartments"]) <= principal.compartments:
        return False
    if row["access_scope_digest"] is not None and row[
        "access_scope_digest"
    ] != state_access_scope_digest(principal):
        return False
    if row["event_kind"] == "learning_capability":
        if capability_reader is None:
            return False
        try:
            capability_reader.authorize_publication(
                principal, row["producer_key"].removeprefix("learning.capability:")
            )
        except (PermissionError, ValueError, FyralisError):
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
    tenant = str(principal.tenant_id)
    viewer = str(principal.principal_id)
    groups = sorted(principal.compartments)
    cur.execute(
        """
        SELECT objects.identity_support_visible(%s,%s::text[],%s,%s::text[]) AND NOT EXISTS (
            SELECT 1 FROM objects.objects registered
            WHERE registered.tenant_id=%s AND registered.object_id=ANY(%s::text[])
              AND registered.object_id NOT IN (
                  SELECT objects.visible_identity_ids(%s,%s::text[],%s,%s::text[])
              )
        ) AS visible
        """,
        (tenant, ids, viewer, groups, tenant, objects, tenant, objects, viewer, groups),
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
        review: Callable[[PrincipalContext], dict[str, Any]] | None = None,
        person_review: Callable[[PrincipalContext], dict[str, Any]] | None = None,
        next_service: GoalNextService | None = None,
        outcome_service: GoalOutcomeService | None = None,
        capability_reader: PostgresCapabilityStore | None = None,
    ) -> None:
        self._connect, self._service = connect, service
        self._authorize = authorizer
        self._clock = clock or SystemClock()
        self._store = PostgresGoalGapStore(connect, clock=self._clock)
        self._router = GoalGapChangeRouter(connect, capability_reader=capability_reader)
        self._review = review
        self._person_review = person_review
        self._next = next_service
        self._outcomes = outcome_service

    def run_once(
        self,
        principal: PrincipalContext,
        *,
        event_limit: int = 128,
        max_refreshes: int = 1,
        bootstrap_limit: int = 16,
        goal_ids: tuple[str, ...] = (),
        maintain_outcomes: bool = False,
        defer_reasoning: bool = False,
        stop_on_failure: bool = False,
    ) -> GoalGapWorkerResult:
        if self._authorize is None or not self._authorize(principal):
            raise GoalGapWorkerDenied("Automatic Goal assessment is not authorized")
        if not 0 <= max_refreshes <= 16 or not 1 <= bootstrap_limit <= 100:
            raise ValueError("worker refresh/bootstrap limits are outside supported bounds")
        personal = None
        if self._person_review is not None and max_refreshes:
            try:
                personal = self._person_review(principal)
            except Exception as error:
                personal = {"status": "failed", "error": type(error).__name__}
            if stop_on_failure and personal.get("status") in {"failed", "attention_required"}:
                return GoalGapWorkerResult(person_goal_review=personal)
        reviewed = None
        if self._review is not None and max_refreshes:
            try:
                reviewed = self._review(principal)
            except Exception as error:
                # Durable review failure remains inspectable; existing due assessments still run.
                reviewed = {"status": "failed", "error": type(error).__name__}
            if stop_on_failure and reviewed.get("status") in {"failed", "needs_attention"}:
                return GoalGapWorkerResult(person_goal_review=personal, goal_review=reviewed)
        dispatched = self._router.dispatch(principal.tenant_id, event_limit)
        delivered, invalidated = self._router.deliver(principal, event_limit)
        outcome_processed, outcome_failed = (
            (0, 0)
            if self._outcomes is None or not maintain_outcomes
            else self._outcomes.maintain(principal, limit=max_refreshes, goal_ids=goal_ids)
        )
        if outcome_failed:
            return GoalGapWorkerResult(
                goal_review=reviewed,
                person_goal_review=personal,
                dispatched=dispatched,
                delivered=delivered,
                invalidated=invalidated,
                outcome_processed=outcome_processed,
                outcome_failed=outcome_failed,
            )
        with self._connect() as conn, conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            # A timer is consumed once into the same durable pending generation as source changes.
            cur.execute(
                """WITH due AS (SELECT view_id FROM semantic_runs.goal_gap_views
                   WHERE tenant_id=%s AND principal_digest=%s AND next_due_at<=%s
                     AND (cardinality(%s::text[])=0 OR goal_id=ANY(%s))
                   ORDER BY next_due_at,view_id LIMIT %s FOR UPDATE SKIP LOCKED)
                   UPDATE semantic_runs.goal_gap_views v SET next_due_at=NULL,
                     requested_generation=requested_generation+1,updated_at=%s
                   FROM due WHERE v.tenant_id=%s AND v.view_id=due.view_id""",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    self._clock.now(),
                    list(goal_ids),
                    list(goal_ids),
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
            after = cursor_row["after_goal_id"] if not goal_ids else None
            cur.execute(
                """SELECT g.goal_id,g.version_id,v.view_id,v.requested_generation
                   FROM semantic_runs.goal_entries e JOIN semantic_runs.goal_versions g
                     ON g.tenant_id=e.tenant_id AND g.goal_id=e.goal_id
                     AND g.version=e.current_version
                   LEFT JOIN semantic_runs.goal_gap_views v ON v.tenant_id=g.tenant_id
                     AND v.goal_version_id=g.version_id AND v.principal_digest=%s
                   WHERE e.tenant_id=%s AND g.record->>'status'='active'
                     AND (cardinality(%s::text[])=0 OR g.goal_id=ANY(%s))
                     AND (v.view_id IS NULL OR v.requested_generation>v.completed_generation
                          OR v.latest_assessment_id IS NULL)
                   AND (%s::text IS NULL OR g.goal_id>%s)
                   ORDER BY g.goal_id LIMIT %s""",
                (
                    gap_principal_digest(principal),
                    str(principal.tenant_id),
                    list(goal_ids),
                    list(goal_ids),
                    after,
                    after,
                    bootstrap_limit,
                ),
            )
            candidates = cur.fetchall()
            if not goal_ids:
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
        for refresh in self._store.pending(
            principal, limit=max(1, max_refreshes), goal_ids=goal_ids
        ):
            if defer_reasoning or processed >= max_refreshes:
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
            if stop_on_failure and failed:
                break
        next_processed, next_failed = (
            (0, 0)
            if self._next is None or defer_reasoning or (stop_on_failure and failed)
            else self._next.maintain(principal, limit=max_refreshes, goal_ids=goal_ids)
        )
        return GoalGapWorkerResult(
            goal_review=reviewed,
            person_goal_review=personal,
            outcome_processed=outcome_processed,
            outcome_failed=outcome_failed,
            dispatched=dispatched,
            delivered=delivered,
            invalidated=invalidated,
            enqueued=enqueued,
            processed=processed,
            failed=failed,
            next_processed=next_processed,
            next_failed=next_failed,
        )
