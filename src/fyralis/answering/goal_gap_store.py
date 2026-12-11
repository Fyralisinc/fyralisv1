"""Short-transaction storage for authorized Goal assessment orchestration.

Getters are internal receipts, not authorization to release cached prose. The
application reauthorizes the complete ReleasedQuestionAnswer before every release.
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime, timedelta
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering.goal_gap_types import (
    GapAssessment,
    GapFrozenRequest,
    GapHistoryPage,
    GapLease,
    GapRefresh,
    GapView,
    GapWatch,
    GoalGapConflict,
    GoalGapLeaseLost,
)
from fyralis.answering.types import ReleasedQuestionAnswer
from fyralis.foundation import Clock, EvidenceId, ObjectId, PrincipalContext, SystemClock
from fyralis.semantic_loop import GoalVersion

PURSUIT_REFRESH_PREFIX = "pursuit:"
_ADVISORY_REFRESH = (
    f"NOT starts_with(r.command_id, '{PURSUIT_REFRESH_PREFIX}') "
    "AND r.frozen_request #>> '{question_request,goal_assessment_context,pursuit_id}' IS NULL"
)


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def gap_principal_digest(principal: PrincipalContext) -> str:
    return _digest(principal.model_dump(mode="json"))


def _identity(prefix: str, *parts: str) -> str:
    return prefix + _digest(parts)[:40]


def _json_model(model: Any, value: Any) -> Any:
    return model.model_validate_json(json.dumps(value))


class PostgresGoalGapStore:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        *,
        clock: Clock | None = None,
        lease_duration: timedelta = timedelta(minutes=15),
    ) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("gap lease duration must be positive")
        self._connect = connect
        self._clock = clock or SystemClock()
        self._lease_seconds = lease_duration.total_seconds()

    @contextmanager
    def _tx(self) -> Iterator[Any]:
        with self._connect() as conn, conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
            yield cur

    def capture_change_snapshot(self) -> str:
        """Capture an MVCC visibility set before Retrieval freezes."""
        with self._tx() as cur:
            cur.execute("SELECT txid_current_snapshot()::text AS snapshot")
            return str(cur.fetchone()["snapshot"])

    @staticmethod
    def _registration_lock(cur: Any, principal: PrincipalContext) -> None:
        # Match Goal publication lock ordering before the routing/registration fence.
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            (f"goal-publication:{principal.tenant_id}",),
        )
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            (f"goal-gap-routing:{principal.tenant_id}",),
        )

    @staticmethod
    def _visible_contextual_objects(
        cur: Any, principal: PrincipalContext, object_ids: Any
    ) -> tuple[str, ...]:
        if not object_ids:
            return ()
        cur.execute(
            """SELECT object_id FROM objects.objects
            WHERE tenant_id=%s AND object_id=ANY(%s::text[])
              AND objects.identity_visible(tenant_id,object_id,%s,%s::text[])
              AND NOT EXISTS (SELECT 1 FROM objects.object_merges AS merge
                WHERE merge.tenant_id=objects.objects.tenant_id
                  AND merge.source_object_id=objects.objects.object_id)""",
            (
                str(principal.tenant_id),
                list(object_ids),
                str(principal.principal_id),
                sorted(principal.compartments),
            ),
        )
        return tuple(row["object_id"] for row in cur.fetchall())

    def _view(
        self, cur: Any, principal: PrincipalContext, view_id: str, *, lock: bool = False
    ) -> Any:
        cur.execute(
            "SELECT *, clock_timestamp() AS database_now FROM semantic_runs.goal_gap_views "
            "WHERE tenant_id=%s AND view_id=%s AND principal_digest=%s"
            + (" FOR UPDATE" if lock else ""),
            (str(principal.tenant_id), view_id, gap_principal_digest(principal)),
        )
        row = cur.fetchone()
        if row is None:
            raise GoalGapConflict("Goal gap view is unavailable in this scope")
        return row

    @staticmethod
    def view_id(principal: PrincipalContext, goal_version_id: str) -> str:
        root_id = _identity("ggr_", str(principal.tenant_id), goal_version_id, "goal_gap")
        return _identity("ggv_", root_id, gap_principal_digest(principal))

    @staticmethod
    def _view_model(row: Any) -> GapView:
        return GapView(**{key: row[key] for key in GapView.model_fields})

    def _ensure(self, cur: Any, principal: PrincipalContext, goal: GoalVersion) -> GapView:
        if goal.tenant_id != principal.tenant_id or goal.status != "active":
            raise GoalGapConflict("Goal gap requires an active Goal in this tenant")
        self._registration_lock(cur, principal)
        root_id = _identity("ggr_", str(goal.tenant_id), goal.version_id, "goal_gap")
        view_id = self.view_id(principal, goal.version_id)
        now = self._clock.now()
        cur.execute(
            """INSERT INTO semantic_runs.goal_gap_views
               (tenant_id,view_id,root_id,goal_id,goal_version_id,principal_id,principal_digest,
                created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT DO NOTHING""",
            (
                str(goal.tenant_id),
                view_id,
                root_id,
                goal.goal_id,
                goal.version_id,
                str(principal.principal_id),
                gap_principal_digest(principal),
                now,
                now,
            ),
        )
        self._view(cur, principal, view_id, lock=True)
        self._add_watches(
            cur,
            principal,
            view_id,
            (
                GapWatch(kind="goal", key=goal.goal_id),
                *(GapWatch(kind="object", key=str(obj)) for obj in goal.grounded_object_ids),
                *(
                    GapWatch(kind="object", key=key)
                    for key in self._visible_contextual_objects(
                        cur, principal, goal.contextual_object_ids
                    )
                ),
                *(GapWatch(kind="evidence", key=str(eid)) for eid in goal.supporting_evidence_ids),
            ),
        )
        return self._view_model(self._view(cur, principal, view_id))

    def _add_watches(
        self,
        cur: Any,
        principal: PrincipalContext,
        view_id: str,
        watches: tuple[GapWatch, ...],
        change_snapshot: str | None = None,
    ) -> None:
        inserted: list[dict[str, str]] = []
        explicit = sorted({(watch.kind, watch.key) for watch in watches})
        if explicit:
            cur.execute(
                """INSERT INTO semantic_runs.goal_gap_watches (tenant_id,view_id,kind,key)
                   SELECT %s,%s,kind,key
                   FROM unnest(%s::text[],%s::text[]) AS watch(kind,key)
                   ON CONFLICT DO NOTHING RETURNING kind,key""",
                (
                    str(principal.tenant_id),
                    view_id,
                    [kind for kind, _ in explicit],
                    [key for _, key in explicit],
                ),
            )
            inserted.extend(cur.fetchall())
        evidence_ids = [watch.key for watch in watches if watch.kind == "evidence"]
        if evidence_ids:
            cur.execute(
                """INSERT INTO semantic_runs.goal_gap_watches (tenant_id,view_id,kind,key)
                   SELECT tenant_id,%s,'source',
                          'item:'||jsonb_build_array(source_instance_id,source_item_key)::text
                   FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s)
                   UNION SELECT tenant_id,%s,'source',
                          'document:'||jsonb_build_array(source_instance_id,document_key)::text
                   FROM evidence.document_revision_sections
                   WHERE tenant_id=%s AND evidence_id=ANY(%s)
                   ON CONFLICT DO NOTHING RETURNING kind,key""",
                (
                    view_id,
                    str(principal.tenant_id),
                    evidence_ids,
                    view_id,
                    str(principal.tenant_id),
                    evidence_ids,
                ),
            )

        if evidence_ids:
            inserted.extend(cur.fetchall())
        if change_snapshot is not None and inserted:
            cur.execute("SHOW transaction_isolation")
            if cur.fetchone()["transaction_isolation"] != "read committed":
                raise GoalGapConflict(
                    "Goal gap watch registration requires read committed isolation"
                )
            cur.execute(
                """SELECT c.change_id FROM semantic_runs.goal_gap_changes c
                   WHERE c.tenant_id=%s AND c.watch_keys @> ANY(%s::jsonb[])
                     AND c.producer_xid >= txid_snapshot_xmin(%s::txid_snapshot)
                     AND NOT txid_visible_in_snapshot(c.producer_xid,%s::txid_snapshot)
                   LIMIT 1025""",
                (
                    str(principal.tenant_id),
                    [Jsonb([key]) for key in inserted],
                    change_snapshot,
                    change_snapshot,
                ),
            )
            changes = cur.fetchall()
            if len(changes) > 1024:
                raise GoalGapConflict(
                    "Goal gap watch catch-up exceeded budget; use a fresh command"
                )
            for change in changes:
                cur.execute(
                    """INSERT INTO semantic_runs.goal_gap_deliveries
                       (tenant_id,view_id,change_id,principal_digest) VALUES (%s,%s,%s,%s)
                       ON CONFLICT DO NOTHING""",
                    (
                        str(principal.tenant_id),
                        view_id,
                        change["change_id"],
                        gap_principal_digest(principal),
                    ),
                )

    def add_watches(
        self,
        principal: PrincipalContext,
        view_id: str,
        watches: tuple[GapWatch, ...],
        *,
        change_snapshot: str | None = None,
    ) -> None:
        with self._tx() as cur:
            self._registration_lock(cur, principal)
            self._view(cur, principal, view_id, lock=True)
            self._add_watches(cur, principal, view_id, watches, change_snapshot)

    def ensure_view(self, principal: PrincipalContext, goal: GoalVersion) -> GapView:
        with self._tx() as cur:
            return self._ensure(cur, principal, goal)

    def _refresh(self, cur: Any, principal: PrincipalContext, refresh_id: str) -> GapRefresh | None:
        cur.execute(
            """SELECT r.*, c.status AS execution_status, c.frozen_request AS execution_request,
                      c.assessment_id AS execution_assessment, c.failure_code AS execution_failure,
                      c.updated_at AS execution_updated, v.root_id,v.goal_id,v.goal_version_id
               FROM semantic_runs.goal_gap_refreshes r
               JOIN semantic_runs.goal_gap_refreshes c ON c.tenant_id=r.tenant_id
                    AND c.refresh_id=r.canonical_refresh_id
               JOIN semantic_runs.goal_gap_views v ON v.tenant_id=r.tenant_id
                    AND v.view_id=r.view_id
               WHERE r.tenant_id=%s AND r.refresh_id=%s AND r.principal_digest=%s""",
            (str(principal.tenant_id), refresh_id, gap_principal_digest(principal)),
        )
        row = cur.fetchone()
        if row is None:
            return None
        return GapRefresh(
            **{
                k: row[k]
                for k in (
                    "tenant_id",
                    "refresh_id",
                    "canonical_refresh_id",
                    "command_id",
                    "view_id",
                    "root_id",
                    "goal_id",
                    "goal_version_id",
                    "created_at",
                )
            },
            status=row["execution_status"],
            frozen_request=_json_model(GapFrozenRequest, row["execution_request"])
            if row["execution_request"] is not None
            else None,
            assessment_id=row["execution_assessment"],
            failure_code=row["execution_failure"],
            updated_at=row["execution_updated"],
        )

    def get_refresh(self, principal: PrincipalContext, refresh_id: str) -> GapRefresh | None:
        with self._tx() as cur:
            return self._refresh(cur, principal, refresh_id)

    def _command(self, cur: Any, principal: PrincipalContext, command_id: str) -> GapRefresh | None:
        cur.execute(
            "SELECT refresh_id,principal_digest FROM semantic_runs.goal_gap_refreshes "
            "WHERE tenant_id=%s AND principal_id=%s AND command_id=%s",
            (str(principal.tenant_id), str(principal.principal_id), command_id),
        )
        row = cur.fetchone()
        if row is None:
            return None
        if row["principal_digest"] != gap_principal_digest(principal):
            raise GoalGapConflict("Goal gap command authorization scope changed")
        return self._refresh(cur, principal, row["refresh_id"])

    def get_by_command(self, principal: PrincipalContext, command_id: str) -> GapRefresh | None:
        with self._tx() as cur:
            return self._command(cur, principal, command_id)

    def enqueue(
        self, principal: PrincipalContext, goal: GoalVersion, command_id: str
    ) -> GapRefresh:
        if not command_id.strip() or len(command_id) > 200:
            raise GoalGapConflict("Goal gap command ID must contain 1 to 200 characters")
        with self._tx() as cur:
            # Serialize command creation across distinct views, including changed-target retries.
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"goal-gap-command:{principal.tenant_id}:{principal.principal_id}:{command_id}",),
            )
            existing = self._command(cur, principal, command_id)
            if existing is not None:
                if existing.goal_id != goal.goal_id:
                    raise GoalGapConflict("Goal gap command target changed")
                return existing
            view = self._ensure(cur, principal, goal)
            row = self._view(cur, principal, view.view_id, lock=True)
            pending = None
            if not command_id.startswith(PURSUIT_REFRESH_PREFIX):
                # A pursuit phase owns its exact assessment attempt and model allowance.
                cur.execute(
                    f"""SELECT r.refresh_id FROM semantic_runs.goal_gap_refreshes r
                       WHERE r.tenant_id=%s AND r.view_id=%s AND r.refresh_id=r.canonical_refresh_id
                         AND {_ADVISORY_REFRESH}
                         AND (r.status='pending' OR (r.status='running' AND
                              COALESCE((r.frozen_request->>'captured_generation')::bigint,%s)=%s))
                       ORDER BY r.refresh_order LIMIT 1""",
                    (
                        str(principal.tenant_id),
                        view.view_id,
                        row["active_generation"],
                        row["requested_generation"],
                    ),
                )
                pending = cur.fetchone()
            refresh_id = _identity(
                "ggrf_", str(principal.tenant_id), str(principal.principal_id), command_id
            )
            canonical = pending["refresh_id"] if pending else refresh_id
            now = self._clock.now()
            cur.execute(
                """INSERT INTO semantic_runs.goal_gap_refreshes
                   (tenant_id,refresh_id,canonical_refresh_id,command_id,principal_id,principal_digest,
                    view_id,status,created_at,updated_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,'pending',%s,%s)""",
                (
                    str(principal.tenant_id),
                    refresh_id,
                    canonical,
                    command_id,
                    str(principal.principal_id),
                    gap_principal_digest(principal),
                    view.view_id,
                    now,
                    now,
                ),
            )
            if pending is None:
                cur.execute(
                    """UPDATE semantic_runs.goal_gap_views SET requested_generation=
                       GREATEST(requested_generation,completed_generation+1),updated_at=%s
                       WHERE tenant_id=%s AND view_id=%s""",
                    (now, str(principal.tenant_id), view.view_id),
                )
            result = self._refresh(cur, principal, refresh_id)
            assert result is not None
            return result

    def get_view(self, principal: PrincipalContext, goal_version_id: str) -> GapView | None:
        with self._tx() as cur:
            cur.execute(
                "SELECT * FROM semantic_runs.goal_gap_views WHERE tenant_id=%s "
                "AND goal_version_id=%s AND principal_digest=%s",
                (str(principal.tenant_id), goal_version_id, gap_principal_digest(principal)),
            )
            row = cur.fetchone()
            return self._view_model(row) if row is not None else None

    def assessment_inputs_for_page(
        self,
        principal: PrincipalContext,
        goal_ids: tuple[str, ...],
        publication_sequence: int | None,
    ) -> tuple[tuple[EvidenceId, ...], tuple[ObjectId, ...]]:
        """Find stored input IDs for a permission read without decoding saved answers."""
        with self._tx() as cur:
            cur.execute(
                """
                SELECT assessment.record #> '{released,receipt,inputs,evidence_ids}' AS evidence,
                       assessment.record #> '{released,receipt,inputs,object_ids}' AS objects
                FROM unnest(%s::text[]) AS requested(goal_id)
                JOIN LATERAL (
                    SELECT version_id FROM semantic_runs.goal_versions
                    WHERE tenant_id=%s AND goal_id=requested.goal_id
                      AND (%s::bigint IS NULL OR publication_sequence<=%s)
                    ORDER BY version DESC LIMIT 1
                ) head ON true
                JOIN semantic_runs.goal_gap_views gap
                  ON gap.tenant_id=%s AND gap.goal_version_id=head.version_id
                 AND gap.principal_digest=%s
                JOIN semantic_runs.goal_gap_assessments assessment
                  ON assessment.tenant_id=gap.tenant_id
                 AND assessment.assessment_id=gap.latest_assessment_id
                """,
                (
                    list(goal_ids),
                    str(principal.tenant_id),
                    publication_sequence,
                    publication_sequence,
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                ),
            )
            rows = cur.fetchall()
        return (
            tuple(sorted({EvidenceId(e) for row in rows for e in row["evidence"] or ()})),
            tuple(sorted({ObjectId(o) for row in rows for o in row["objects"] or ()})),
        )

    def latest_refresh(self, principal: PrincipalContext, view_id: str) -> GapRefresh | None:
        with self._tx() as cur:
            self._view(cur, principal, view_id)
            cur.execute(
                "SELECT refresh_id FROM semantic_runs.goal_gap_refreshes "
                "WHERE tenant_id=%s AND view_id=%s AND refresh_id=canonical_refresh_id "
                "ORDER BY refresh_order DESC LIMIT 1",
                (str(principal.tenant_id), view_id),
            )
            row = cur.fetchone()
            return self._refresh(cur, principal, row["refresh_id"]) if row else None

    def pending(
        self, principal: PrincipalContext, limit: int = 16, *, goal_ids: tuple[str, ...] = ()
    ) -> tuple[GapRefresh, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("pending limit must be between 1 and 100")
        with self._tx() as cur:
            cur.execute(
                f"""SELECT r.refresh_id FROM semantic_runs.goal_gap_refreshes r
                   JOIN semantic_runs.goal_gap_views v USING (tenant_id,view_id)
                   WHERE r.tenant_id=%s AND r.principal_digest=%s
                     AND r.refresh_id=r.canonical_refresh_id AND r.status IN ('pending','running')
                     AND {_ADVISORY_REFRESH}
                     AND (v.lease_until IS NULL OR v.lease_until<=clock_timestamp())
                     AND (cardinality(%s::text[])=0 OR v.goal_id=ANY(%s))
                   ORDER BY r.refresh_order LIMIT %s""",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    list(goal_ids),
                    list(goal_ids),
                    limit,
                ),
            )
            ids = [row["refresh_id"] for row in cur.fetchall()]
            return tuple(
                value for key in ids if (value := self._refresh(cur, principal, key)) is not None
            )

    def claim(self, principal: PrincipalContext, refresh_id: str) -> GapLease | None:
        with self._tx() as cur:
            refresh = self._refresh(cur, principal, refresh_id)
            if refresh is None:
                raise GoalGapConflict("Goal gap refresh is unavailable")
            row = self._view(cur, principal, refresh.view_id, lock=True)
            # Re-read after acquiring the view fence, since another owner may have completed.
            refresh = self._refresh(cur, principal, refresh.canonical_refresh_id)
            assert refresh is not None
            if refresh.status not in {"pending", "running", "failed"}:
                return None
            if row["lease_until"] is not None and row["lease_until"] > row["database_now"]:
                return None
            owner = uuid.uuid4().hex
            cur.execute(
                """UPDATE semantic_runs.goal_gap_views SET lease_owner=%s,
                   lease_generation=lease_generation+1,
                   lease_until=clock_timestamp()+(%s*interval '1 second'),active_refresh_id=%s,
                   active_generation=%s
                   WHERE tenant_id=%s AND view_id=%s RETURNING lease_generation,lease_until""",
                (
                    owner,
                    self._lease_seconds,
                    refresh.refresh_id,
                    refresh.frozen_request.captured_generation
                    if refresh.frozen_request
                    else row["requested_generation"],
                    str(principal.tenant_id),
                    refresh.view_id,
                ),
            )
            fence = cur.fetchone()
            cur.execute(
                "UPDATE semantic_runs.goal_gap_refreshes SET status='running',updated_at=%s "
                "WHERE tenant_id=%s AND refresh_id=%s",
                (self._clock.now(), str(principal.tenant_id), refresh.refresh_id),
            )
            frozen = refresh.frozen_request
            return GapLease(
                view_id=refresh.view_id,
                refresh_id=refresh.refresh_id,
                owner=owner,
                lease_generation=fence["lease_generation"],
                lease_until=fence["lease_until"],
                requested_generation=frozen.captured_generation
                if frozen
                else row["requested_generation"],
                prior_assessment_id=frozen.prior_assessment_id
                if frozen
                else row["latest_assessment_id"],
            )

    def _fence(self, cur: Any, principal: PrincipalContext, lease: GapLease) -> Any:
        row = self._view(cur, principal, lease.view_id, lock=True)
        failures = [
            reason
            for reason, failed in (
                ("owner_changed", row["lease_owner"] != lease.owner),
                ("generation_changed", row["lease_generation"] != lease.lease_generation),
                ("refresh_changed", row["active_refresh_id"] != lease.refresh_id),
                ("expiry_missing", row["lease_until"] is None),
                (
                    "expired",
                    row["lease_until"] is not None and row["lease_until"] <= row["database_now"],
                ),
            )
            if failed
        ]
        if failures:
            # Preserve the first failed fence in the existing exception/worker receipt.
            # A later retry or expired-fixture retirement cannot reconstruct these values.
            diagnostics = {
                "failures": failures,
                "view_id": lease.view_id,
                "expected_owner": lease.owner,
                "actual_owner": row["lease_owner"],
                "expected_generation": lease.lease_generation,
                "actual_generation": row["lease_generation"],
                "expected_refresh_id": lease.refresh_id,
                "actual_refresh_id": row["active_refresh_id"],
                "expected_lease_until": lease.lease_until,
                "lease_until": row["lease_until"],
                "database_now": row["database_now"],
            }
            raise GoalGapLeaseLost(
                "Goal gap refresh lease lost; diagnostics="
                + json.dumps(diagnostics, sort_keys=True, default=str)
            )
        return row

    def renew(self, principal: PrincipalContext, lease: GapLease) -> GapLease:
        with self._tx() as cur:
            self._fence(cur, principal, lease)
            cur.execute(
                "UPDATE semantic_runs.goal_gap_views SET lease_until=clock_timestamp()+"
                "(%s*interval '1 second') WHERE tenant_id=%s AND view_id=%s RETURNING lease_until",
                (self._lease_seconds, str(principal.tenant_id), lease.view_id),
            )
            return lease.model_copy(update={"lease_until": cur.fetchone()["lease_until"]})

    def freeze(
        self, principal: PrincipalContext, lease: GapLease, request: GapFrozenRequest
    ) -> GapRefresh:
        with self._tx() as cur:
            row = self._fence(cur, principal, lease)
            question = request.question_request
            if (
                question.principal != principal
                or question.tenant_id != principal.tenant_id
                or question.goal_id != row["goal_id"]
                or question.snapshot is None
                or question.goal_publication_sequence is None
                or request.expected_goal_version_id != row["goal_version_id"]
                or request.captured_generation != lease.requested_generation
                or request.prior_assessment_id != lease.prior_assessment_id
            ):
                raise GoalGapConflict("Goal gap frozen request does not match the claimed view")
            refresh = self._refresh(cur, principal, lease.refresh_id)
            assert refresh is not None
            if refresh.frozen_request is not None:
                if refresh.frozen_request != request:
                    raise GoalGapConflict("Goal gap frozen request changed")
                return refresh
            payload = request.model_dump(mode="json")
            cur.execute(
                "UPDATE semantic_runs.goal_gap_refreshes SET frozen_request=%s,request_digest=%s,"
                "updated_at=%s WHERE tenant_id=%s AND refresh_id=%s",
                (
                    Jsonb(payload),
                    _digest(payload),
                    self._clock.now(),
                    str(principal.tenant_id),
                    lease.refresh_id,
                ),
            )
            result = self._refresh(cur, principal, lease.refresh_id)
            assert result is not None
            return result

    def _assessment(
        self, cur: Any, principal: PrincipalContext, assessment_id: str
    ) -> GapAssessment | None:
        cur.execute(
            """SELECT a.record FROM semantic_runs.goal_gap_assessments a
               JOIN semantic_runs.goal_gap_views v USING (tenant_id,view_id)
               WHERE a.tenant_id=%s AND a.assessment_id=%s AND v.principal_digest=%s""",
            (str(principal.tenant_id), assessment_id, gap_principal_digest(principal)),
        )
        row = cur.fetchone()
        return _json_model(GapAssessment, row["record"]) if row else None

    def get_assessment(
        self, principal: PrincipalContext, assessment_id: str
    ) -> GapAssessment | None:
        with self._tx() as cur:
            return self._assessment(cur, principal, assessment_id)

    def publish(
        self,
        principal: PrincipalContext,
        lease: GapLease,
        released: ReleasedQuestionAnswer,
        *,
        watches: tuple[GapWatch, ...],
        text_revision_id: str | None = None,
        next_due_at: datetime | None = None,
    ) -> GapAssessment:
        # Exact retry digest excludes transport replay annotation, which is not answer meaning.
        released_payload = released.model_dump(mode="json")
        released_payload["answer"]["replayed"] = False
        publication_digest = _digest(
            [
                released_payload,
                sorted((w.kind, w.key) for w in set(watches)),
                text_revision_id,
                next_due_at.isoformat() if next_due_at else None,
            ]
        )
        with self._tx() as cur:
            # Same lock protocol as GoalStore.apply; lock Goal publication before a scoped view.
            self._registration_lock(cur, principal)
            refresh = self._refresh(cur, principal, lease.refresh_id)
            if refresh is None:
                raise GoalGapConflict("Goal gap refresh is unavailable")
            cur.execute(
                "SELECT assessment_id,publication_digest FROM semantic_runs.goal_gap_assessments "
                "WHERE tenant_id=%s AND refresh_id=%s",
                (str(principal.tenant_id), lease.refresh_id),
            )
            previous = cur.fetchone()
            if previous is not None:
                if previous["publication_digest"] != publication_digest:
                    raise GoalGapConflict("Goal gap publication replay changed")
                result = self._assessment(cur, principal, previous["assessment_id"])
                assert result is not None
                return result
            row = self._fence(cur, principal, lease)
            frozen = refresh.frozen_request
            answer = released.answer
            if (
                frozen is None
                or answer.tenant_id != principal.tenant_id
                or answer.question_run_id != frozen.question_request.question_run_id
                or answer.goal_version_id != row["goal_version_id"]
                or answer.goal_id != row["goal_id"]
                or answer.snapshot != frozen.question_request.snapshot
                or released.receipt.request != frozen.question_request
            ):
                raise GoalGapConflict("Released Goal gap answer does not match the frozen request")
            if next_due_at is not None and next_due_at <= frozen.assessed_at:
                raise GoalGapConflict("Goal gap reassessment must be after assessment time")
            cur.execute(
                """SELECT v.version_id,v.record FROM semantic_runs.goal_entries e
                   JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id
                   AND v.goal_id=e.goal_id AND v.version=e.current_version
                   WHERE e.tenant_id=%s AND e.goal_id=%s""",
                (str(principal.tenant_id), row["goal_id"]),
            )
            head = cur.fetchone()
            current = (
                head is not None
                and head["version_id"] == row["goal_version_id"]
                and head["record"]["status"] == "active"
                and row["latest_assessment_id"] == lease.prior_assessment_id
                and row["requested_generation"] == lease.requested_generation
            )
            assessment_id = _identity("gga_", str(principal.tenant_id), lease.refresh_id)
            if text_revision_id is not None:
                prior = self._assessment(cur, principal, text_revision_id)
                if prior is None or prior.view_id != lease.view_id:
                    raise GoalGapConflict("Goal gap text revision is outside this view")
                if tuple(s.text for s in prior.released.answer.segments) != tuple(
                    s.text for s in answer.segments
                ):
                    raise GoalGapConflict("Unchanged Goal gap text revision has changed text")
            result = GapAssessment(
                tenant_id=principal.tenant_id,
                assessment_id=assessment_id,
                view_id=lease.view_id,
                root_id=row["root_id"],
                goal_id=row["goal_id"],
                goal_version_id=row["goal_version_id"],
                refresh_id=lease.refresh_id,
                question_run_id=answer.question_run_id,
                captured_generation=lease.requested_generation,
                prior_assessment_id=lease.prior_assessment_id,
                assessed_at=frozen.assessed_at,
                released=released,
                text_revision_id=text_revision_id or assessment_id,
                outcome="published" if current else "obsolete",
                next_due_at=next_due_at,
                created_at=self._clock.now(),
            )
            cur.execute(
                "INSERT INTO semantic_runs.goal_gap_assessments VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    str(principal.tenant_id),
                    assessment_id,
                    lease.view_id,
                    lease.refresh_id,
                    str(answer.question_run_id),
                    result.created_at,
                    publication_digest,
                    Jsonb(result.model_dump(mode="json")),
                ),
            )
            cur.execute(
                "UPDATE semantic_runs.goal_gap_refreshes SET status=%s,assessment_id=%s,"
                "updated_at=%s "
                "WHERE tenant_id=%s AND refresh_id=%s",
                (
                    "completed" if current else "obsolete",
                    assessment_id,
                    result.created_at,
                    str(principal.tenant_id),
                    lease.refresh_id,
                ),
            )
            if current:
                cur.execute(
                    """UPDATE semantic_runs.goal_gap_views SET latest_assessment_id=%s,
                       completed_generation=%s,next_due_at=%s,updated_at=%s
                       WHERE tenant_id=%s AND view_id=%s""",
                    (
                        assessment_id,
                        lease.requested_generation,
                        next_due_at,
                        result.created_at,
                        str(principal.tenant_id),
                        lease.view_id,
                    ),
                )
                base = (
                    GapWatch(kind="goal", key=row["goal_id"]),
                    *(
                        GapWatch(kind="object", key=key)
                        for key in head["record"]["grounded_object_ids"]
                    ),
                    *(
                        GapWatch(kind="object", key=key)
                        for key in self._visible_contextual_objects(
                            cur, principal, head["record"].get("contextual_object_ids", ())
                        )
                    ),
                    *(
                        GapWatch(kind="evidence", key=key)
                        for key in head["record"]["supporting_evidence_ids"]
                    ),
                )
                cur.execute(
                    "DELETE FROM semantic_runs.goal_gap_watches WHERE tenant_id=%s AND view_id=%s",
                    (str(principal.tenant_id), lease.view_id),
                )
                self._add_watches(
                    cur, principal, lease.view_id, (*base, *watches), frozen.change_snapshot
                )
            self._release(cur, principal, lease)
            return result

    @staticmethod
    def _release(cur: Any, principal: PrincipalContext, lease: GapLease) -> None:
        cur.execute(
            "UPDATE semantic_runs.goal_gap_views SET lease_owner=NULL,lease_until=NULL,"
            "active_refresh_id=NULL,active_generation=NULL "
            "WHERE tenant_id=%s AND view_id=%s",
            (str(principal.tenant_id), lease.view_id),
        )

    def fail(
        self,
        principal: PrincipalContext,
        lease: GapLease,
        *,
        code: str,
        indeterminate: bool = False,
    ) -> GapRefresh:
        if not code or len(code) > 100 or not all(c.isalnum() or c in "_-" for c in code):
            raise ValueError("failure code must be a short safe identifier")
        with self._tx() as cur:
            self._fence(cur, principal, lease)
            cur.execute(
                "UPDATE semantic_runs.goal_gap_refreshes SET status=%s,failure_code=%s,"
                "updated_at=%s "
                "WHERE tenant_id=%s AND refresh_id=%s",
                (
                    "indeterminate" if indeterminate else "failed",
                    code,
                    self._clock.now(),
                    str(principal.tenant_id),
                    lease.refresh_id,
                ),
            )
            self._release(cur, principal, lease)
            result = self._refresh(cur, principal, lease.refresh_id)
            assert result is not None
            return result

    def invalidate(self, principal: PrincipalContext, *, view_ids: tuple[str, ...]) -> int:
        if not view_ids:
            return 0
        with self._tx() as cur:
            cur.execute(
                "UPDATE semantic_runs.goal_gap_views SET "
                "requested_generation=requested_generation+1,"
                "updated_at=%s WHERE tenant_id=%s AND principal_digest=%s AND view_id=ANY(%s)",
                (
                    self._clock.now(),
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    list(view_ids),
                ),
            )
            return int(cur.rowcount)

    def history(
        self,
        principal: PrincipalContext,
        goal_id: str,
        *,
        before_assessment_id: str | None = None,
        limit: int = 32,
    ) -> GapHistoryPage:
        if not 1 <= limit <= 100:
            raise ValueError("history limit must be between 1 and 100")
        with self._tx() as cur:
            before = None
            if before_assessment_id is not None:
                before = self._assessment(cur, principal, before_assessment_id)
                if before is None or before.goal_id != goal_id:
                    raise GoalGapConflict("Goal gap history cursor is unavailable")
            cur.execute(
                """SELECT a.record FROM semantic_runs.goal_gap_assessments a
                   JOIN semantic_runs.goal_gap_views v USING (tenant_id,view_id)
                   WHERE a.tenant_id=%s AND v.goal_id=%s AND v.principal_digest=%s """
                + ("AND (a.created_at,a.assessment_id)<(%s,%s) " if before else "")
                + "ORDER BY a.created_at DESC,a.assessment_id DESC LIMIT %s",
                (
                    str(principal.tenant_id),
                    goal_id,
                    gap_principal_digest(principal),
                    *((before.created_at, before.assessment_id) if before else ()),
                    limit + 1,
                ),
            )
            values = tuple(_json_model(GapAssessment, row["record"]) for row in cur.fetchall())
            return GapHistoryPage(
                assessments=values[:limit],
                next_assessment_id=values[limit - 1].assessment_id if len(values) > limit else None,
            )
