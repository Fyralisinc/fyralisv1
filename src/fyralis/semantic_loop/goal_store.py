"""Versioned, evidence-authorized pursuits in the existing semantic transaction boundary."""

import hashlib
import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.foundation import Clock, ObjectId, PrincipalContext, RunId, SystemClock, TenantId
from fyralis.objects import visible_identity_family_members, visible_identity_representatives
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop.goals import (
    GoalOperation,
    GoalReceipt,
    GoalSnapshot,
    GoalStoreConflict,
    GoalVersion,
    goal_digest,
)
from fyralis.semantic_loop.object_states import (
    _access_scope_digest,
    _registered_evidence_authors_by_evidence,
    _visible_evidence_ids,
    _visible_evidence_ids_now_and_at,
)


@dataclass(frozen=True)
class GoalPage:
    snapshot: GoalSnapshot
    next_goal_id: str | None
    access_complete: bool


class PostgresGoalStore:
    def __init__(
        self,
        connect: Callable[[], AbstractContextManager[Connection[Any]]],
        *,
        clock: Clock | None = None,
        read_connect: Callable[[], AbstractContextManager[Connection[Any]]] | None = None,
        manages_snapshot: Callable[[], bool] | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._read_connect = read_connect or connect
        self._manages_snapshot = manages_snapshot or (lambda: False)

    def read_current(
        self, tenant_id: TenantId, principal: PrincipalContext, goal_id: str
    ) -> GoalVersion | None:
        """Read the current head and its visible support in the same snapshot."""
        if tenant_id != principal.tenant_id:
            raise GoalStoreConflict("Goal reader scope changed")
        with (
            self._read_connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            if not self._manages_snapshot():
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            cursor.execute(
                """SELECT version.record FROM semantic_runs.goal_entries AS entry
                JOIN semantic_runs.goal_versions AS version ON version.tenant_id=entry.tenant_id
                  AND version.goal_id=entry.goal_id AND version.version=entry.current_version
                WHERE entry.tenant_id=%s AND entry.goal_id=%s""",
                (str(tenant_id), goal_id),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            head = GoalVersion.model_validate_json(json.dumps(row["record"]))
            visible = _visible_versions(cursor, tenant_id, principal, (head,))
            return visible[0] if visible else None

    def load(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        object_ids: tuple[ObjectId, ...] = (),
        owner_object_ids: tuple[ObjectId, ...] = (),
        goal_ids: tuple[str, ...] = (),
        limit: int = 32,
        publication_sequence: int | None = None,
        status: str | None = None,
    ) -> GoalSnapshot:
        return self._load_page(
            tenant_id,
            principal,
            snapshot,
            object_ids=object_ids,
            owner_object_ids=owner_object_ids,
            goal_ids=goal_ids,
            limit=limit,
            publication_sequence=publication_sequence,
            status=status,
        ).snapshot

    def load_page(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        object_ids: tuple[ObjectId, ...] = (),
        owner_object_ids: tuple[ObjectId, ...] = (),
        goal_ids: tuple[str, ...] = (),
        limit: int = 32,
        publication_sequence: int | None = None,
        after_goal_id: str | None = None,
        query: str = "",
        status: str | None = None,
        standing: str | None = None,
        pinned: bool | None = None,
    ) -> GoalPage:
        """Read one bounded page; the continuation belongs to trusted host code only.

        Completeness describes this page, not preceding pages. A caller traversing a
        catalog must retain missing-access information from every preceding page.
        """
        if not 1 <= limit <= 32:
            raise GoalStoreConflict("Goal page limit must be between 1 and 32")
        if after_goal_id is not None and publication_sequence is None:
            raise GoalStoreConflict("Goal continuation requires a publication snapshot")
        return self._load_page(
            tenant_id,
            principal,
            snapshot,
            object_ids=object_ids,
            owner_object_ids=owner_object_ids,
            goal_ids=goal_ids,
            limit=limit,
            publication_sequence=publication_sequence,
            after_goal_id=after_goal_id,
            query=query,
            status=status,
            standing=standing,
            pinned=pinned,
        )

    def _load_page(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        object_ids: tuple[ObjectId, ...],
        owner_object_ids: tuple[ObjectId, ...],
        goal_ids: tuple[str, ...],
        limit: int,
        publication_sequence: int | None,
        after_goal_id: str | None = None,
        query: str = "",
        status: str | None = None,
        standing: str | None = None,
        pinned: bool | None = None,
    ) -> GoalPage:
        _check_reader(tenant_id, principal, snapshot, limit)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            # Freeze committed immutable versions without waiting on an in-flight writer.
            watermark = _watermark(cursor, tenant_id)
            if publication_sequence is not None:
                if publication_sequence < 0 or publication_sequence > watermark:
                    raise GoalStoreConflict("Goal publication snapshot is invalid")
                watermark = publication_sequence
            rows: list[Any] = []
            if object_ids or owner_object_ids or goal_ids:
                object_ids = visible_identity_family_members(
                    cursor, tenant_id, principal, object_ids, snapshot.object_cutoff_version
                )
                owner_object_ids = visible_identity_family_members(
                    cursor, tenant_id, principal, owner_object_ids, snapshot.object_cutoff_version
                )
                # Choose the head first. A hidden head must never reveal an older readable target.
                cursor.execute(
                    """WITH candidates AS (
                        SELECT goal_id FROM semantic_runs.goal_entries
                        WHERE tenant_id=%s AND goal_id=ANY(%s::text[])
                        UNION
                        SELECT goal_id FROM semantic_runs.goal_entries
                        WHERE tenant_id=%s AND owner_object_id=ANY(%s::text[])
                        UNION
                        SELECT goal_id FROM semantic_runs.goal_versions
                        WHERE tenant_id=%s AND grounded_object_ids && %s::text[]
                          AND publication_sequence<=%s
                        UNION
                        SELECT goal_id FROM semantic_runs.goal_versions
                        WHERE tenant_id=%s AND contextual_object_ids && %s::text[]
                          AND publication_sequence<=%s
                    )
                    SELECT head.record FROM candidates
                    JOIN semantic_runs.goal_entries AS entry
                      ON entry.tenant_id=%s AND entry.goal_id=candidates.goal_id
                    JOIN LATERAL (
                        SELECT version.* FROM semantic_runs.goal_versions AS version
                        WHERE version.tenant_id=entry.tenant_id AND version.goal_id=entry.goal_id
                          AND version.publication_sequence<=%s
                        ORDER BY version.version DESC LIMIT 1
                    ) AS head ON true
                    WHERE (
                        entry.goal_id=ANY(%s::text[]) OR entry.owner_object_id=ANY(%s::text[])
                        OR head.grounded_object_ids && %s::text[]
                        OR head.contextual_object_ids && %s::text[])
                      AND (%s::text IS NULL OR entry.goal_id > %s::text)
                      AND (%s::text = '' OR strpos(lower(head.record->>'desired_state'),
                          lower(%s::text)) > 0)
                      AND (%s::text IS NULL OR head.record->>'status'=%s::text)
                      AND (%s::text IS NULL OR head.record->>'standing'=%s::text)
                      AND (%s::boolean IS NULL OR EXISTS (
                          SELECT 1 FROM semantic_runs.product_goal_pins pin
                          WHERE pin.tenant_id=entry.tenant_id AND pin.goal_id=entry.goal_id
                            AND pin.principal_id=%s)=%s::boolean)
                    ORDER BY entry.goal_id LIMIT %s""",
                    (
                        str(tenant_id),
                        list(goal_ids),
                        str(tenant_id),
                        list(owner_object_ids),
                        str(tenant_id),
                        list(object_ids),
                        watermark,
                        str(tenant_id),
                        list(object_ids),
                        watermark,
                        str(tenant_id),
                        watermark,
                        list(goal_ids),
                        list(owner_object_ids),
                        list(object_ids),
                        list(object_ids),
                        after_goal_id,
                        after_goal_id,
                        query,
                        query,
                        status,
                        status,
                        standing,
                        standing,
                        pinned,
                        str(principal.principal_id),
                        pinned,
                        limit + 1,
                    ),
                )
                rows = cursor.fetchall()
            candidates = tuple(
                GoalVersion.model_validate_json(json.dumps(row["record"])) for row in rows[:limit]
            )
            visible = _visible_versions(cursor, tenant_id, principal, candidates, snapshot)
            result = GoalSnapshot(
                goals=visible,
                publication_sequence=watermark,
                access_scope_digest=snapshot.access_scope_digest,
                complete=bool(object_ids or owner_object_ids or goal_ids)
                and len(rows) <= limit
                and len(visible) == len(candidates),
                object_ids=object_ids,
                owner_object_ids=owner_object_ids,
                goal_ids=goal_ids,
            )
            return GoalPage(
                snapshot=result,
                access_complete=bool(object_ids or owner_object_ids or goal_ids)
                and len(visible) == len(candidates),
                next_goal_id=candidates[-1].goal_id if len(rows) > limit else None,
            )

    def active_catalog(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        owner_object_ids: tuple[ObjectId, ...],
    ) -> tuple[GoalVersion, ...]:
        """Read authorized active heads once for saved-record coverage, without Gap work.

        Coverage counts must obey the same current head/support visibility as the catalog.
        This is metadata for the server; it is never a bulk product response.
        """
        _check_reader(tenant_id, principal, snapshot, 1)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            owner_object_ids = visible_identity_family_members(
                cursor, tenant_id, principal, owner_object_ids, snapshot.object_cutoff_version
            )
            cursor.execute(
                """SELECT v.record FROM semantic_runs.goal_entries e
                JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id
                  AND v.goal_id=e.goal_id AND v.version=e.current_version
                WHERE e.tenant_id=%s AND e.owner_object_id=ANY(%s::text[])
                  AND v.record->>'status'='active' ORDER BY e.goal_id""",
                (str(tenant_id), [str(value) for value in owner_object_ids]),
            )
            candidates = tuple(
                GoalVersion.model_validate_json(json.dumps(row["record"]))
                for row in cursor.fetchall()
            )
            return _visible_versions(cursor, tenant_id, principal, candidates, snapshot)

    def load_versions(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        version_ids: tuple[str, ...],
    ) -> tuple[GoalVersion, ...]:
        """Read exact historical versions with today's Evidence and Object permissions."""
        _check_reader(tenant_id, principal, snapshot, len(version_ids) or 1)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT record FROM semantic_runs.goal_versions "
                "WHERE tenant_id=%s AND version_id=ANY(%s::text[]) ORDER BY version_id",
                (str(tenant_id), list(version_ids)),
            )
            versions = tuple(
                GoalVersion.model_validate_json(json.dumps(row["record"]))
                for row in cursor.fetchall()
            )
            return _visible_versions(cursor, tenant_id, principal, versions, snapshot)

    def receipt_for_run(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        semantic_run_id: RunId,
    ) -> GoalReceipt | None:
        """Return the immutable command receipt only while its full support remains readable."""
        if principal.tenant_id != tenant_id:
            raise GoalStoreConflict("Goal Principal and tenant must match")
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            _publication_lock(cursor, tenant_id)
            cursor.execute(
                """SELECT record FROM semantic_runs.goal_versions
                WHERE tenant_id=%s AND semantic_run_id=%s ORDER BY ordinal""",
                (str(tenant_id), str(semantic_run_id)),
            )
            versions = tuple(
                GoalVersion.model_validate_json(json.dumps(row["record"]))
                for row in cursor.fetchall()
            )
            if not versions:
                return None
            if _visible_versions(cursor, tenant_id, principal, versions) != versions:
                raise GoalStoreConflict("Goal command receipt is no longer accessible")
            return GoalReceipt(
                tenant_id=tenant_id, semantic_run_id=semantic_run_id, versions=versions
            )

    def processing_warnings(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal: GoalVersion,
    ) -> tuple[str, ...]:
        """Report authorized rejection in the pursuit scope, not a fabricated exact Goal link."""
        _check_reader(tenant_id, principal, snapshot, 1)
        if goal.tenant_id != tenant_id:
            raise GoalStoreConflict("Goal warning tenant changed")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            if not _visible_versions(cursor, tenant_id, principal, (goal,), snapshot):
                return ()
            # Stream only indexed scope matches and stop once an authorized rejection is found.
            # A hidden rejection cannot leak even the existence of private processing activity.
            with connection.cursor(name="goal_processing_warnings", row_factory=dict_row) as rows:
                rows.itersize = 32
                rows.execute(
                    """SELECT goal_disposition -> 'trigger_evidence_ids' AS trigger_ids,
                              goal_disposition -> 'visibility_evidence_ids' AS visibility_ids
                    FROM semantic_runs.runs
                    WHERE tenant_id=%s
                      AND goal_disposition -> 'rejection' IS NOT NULL
                      AND goal_disposition -> 'rejection' <> 'null'::jsonb
                      AND (goal_disposition -> 'scope_object_ids') ?| %s::text[]
                    ORDER BY updated_at DESC""",
                    (str(tenant_id), list(goal.grounded_object_ids)),
                )
                for row in rows:
                    trigger_ids = tuple(row["trigger_ids"] or ())
                    evidence_ids = tuple(row["visibility_ids"] or ())
                    if (
                        not trigger_ids
                        or not evidence_ids
                        or not set(trigger_ids) <= set(evidence_ids)
                    ):
                        continue
                    visible = _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids)
                    visible &= _visible_evidence_ids(
                        cursor, tenant_id, principal, evidence_ids, snapshot
                    )
                    if set(evidence_ids) <= visible:
                        return (
                            "A Goal update in this pursuit scope was rejected; "
                            "the stored target may be incomplete or stale.",
                        )
            return ()

    def history(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        *,
        goal_id: str,
        publication_sequence: int,
        limit: int = 32,
    ) -> tuple[GoalVersion, ...]:
        _check_reader(tenant_id, principal, snapshot, limit)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            if not 0 <= publication_sequence <= _watermark(cursor, tenant_id):
                raise GoalStoreConflict("Goal publication snapshot is invalid")
            cursor.execute(
                """SELECT record FROM semantic_runs.goal_versions
                WHERE tenant_id=%s AND goal_id=%s AND publication_sequence<=%s
                ORDER BY version DESC LIMIT %s""",
                (str(tenant_id), goal_id, publication_sequence, limit),
            )
            versions = tuple(
                GoalVersion.model_validate_json(json.dumps(row["record"]))
                for row in cursor.fetchall()
            )
            if not versions or not _visible_versions(
                cursor, tenant_id, principal, versions[:1], snapshot
            ):
                return ()
            return _visible_versions(cursor, tenant_id, principal, versions, snapshot)

    def resolve_consolidation(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_id: str,
    ) -> str | None:
        """Resolve current, readable pursuit continuity without changing historical version pins."""
        seen: set[str] = set()
        while goal_id not in seen:
            seen.add(goal_id)
            page = self.load(tenant_id, principal, snapshot, goal_ids=(goal_id,))
            if len(page.goals) != 1:
                return None
            target = page.goals[0].superseded_by_goal_id
            if target is None:
                return goal_id
            goal_id = target
        raise GoalStoreConflict("Goal consolidation contains a cycle")

    def consolidation_family(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        snapshot: RetrievalSnapshot,
        goal_id: str,
    ) -> tuple[str, ...]:
        """Readable source identities retained behind one canonical pursuit."""
        canonical = self.resolve_consolidation(tenant_id, principal, snapshot, goal_id)
        if canonical is None:
            return ()
        with self._connect() as c:
            rows = c.execute(
                "WITH RECURSIVE family(id) AS (SELECT %s::text UNION "
                "SELECT e.goal_id FROM semantic_runs.goal_entries e "
                "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                "JOIN family f ON v.record->>'superseded_by_goal_id'=f.id "
                "WHERE e.tenant_id=%s) SELECT id FROM family ORDER BY id",
                (canonical, str(tenant_id)),
            ).fetchall()
        return tuple(
            str(row[0])
            for row in rows
            if self.resolve_consolidation(tenant_id, principal, snapshot, str(row[0])) == canonical
        )

    def apply(
        self,
        tenant_id: TenantId,
        semantic_run_id: RunId,
        principal: PrincipalContext,
        operations: tuple[GoalOperation, ...],
        *,
        expected_publication_sequence: int,
        catalog_versions: tuple[GoalVersion, ...] = (),
        explicit_criteria: bool = False,
        verified_criteria: bool = False,
    ) -> GoalReceipt:
        if tenant_id != principal.tenant_id:
            raise GoalStoreConflict("Goal Principal and tenant must match")
        if not operations or tuple(op.ordinal for op in operations) != tuple(
            range(1, len(operations) + 1)
        ):
            raise GoalStoreConflict("Goal operation ordinals must be nonempty and contiguous")
        if len({op.goal_id for op in operations}) != len(operations):
            raise GoalStoreConflict("One run may update a Goal only once")
        if any(op.access_scope_digest != _access_scope_digest(principal) for op in operations):
            raise GoalStoreConflict("Goal access scope changed")
        digests = tuple(goal_digest(op) for op in operations)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _publication_lock(cursor, tenant_id)
            cursor.execute(
                """SELECT record FROM semantic_runs.goal_versions
                WHERE tenant_id=%s AND semantic_run_id=%s ORDER BY ordinal""",
                (str(tenant_id), str(semantic_run_id)),
            )
            replay = tuple(
                GoalVersion.model_validate_json(json.dumps(row["record"]))
                for row in cursor.fetchall()
            )
            if replay:
                if tuple(item.effect_digest for item in replay) != digests:
                    raise GoalStoreConflict("Semantic run replay changed its Goal operations")
                return GoalReceipt(
                    tenant_id=tenant_id, semantic_run_id=semantic_run_id, versions=replay
                )
            # Match Objects' registry lock so chained merges cannot change identity
            # between authorization and publication. Model work holds no such lock.
            cursor.execute(
                "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))",
                (f"registry:{tenant_id}",),
            )
            if any(op.operation == "add" for op in operations) and (
                _watermark(cursor, tenant_id) != expected_publication_sequence
            ):
                raise GoalStoreConflict("Goal catalog changed before ADD")
            if any(op.operation == "add" for op in operations) and (
                any(version.tenant_id != tenant_id for version in catalog_versions)
                or _visible_versions(cursor, tenant_id, principal, catalog_versions)
                != catalog_versions
            ):
                raise GoalStoreConflict("Goal catalog access changed before ADD")
            predecessors: dict[str, GoalVersion | None] = {}
            # Validate every member before publishing any member of the atomic Goal group.
            for op in operations:
                cursor.execute(
                    "SELECT 1 FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s) "
                    "AND source_instance_id IN ('fyralis:human-goal-clarifications:v1',"
                    "'fyralis:human-feedback:v1') LIMIT 1",
                    (str(tenant_id), list(op.operation_evidence_ids)),
                )
                if cursor.fetchone() is not None:
                    raise GoalStoreConflict(
                        "Factual clarification cannot declare or revise Goal intent"
                    )
                cursor.execute(
                    """SELECT version.record FROM semantic_runs.goal_entries AS entry
                    JOIN semantic_runs.goal_versions AS version
                      ON version.tenant_id=entry.tenant_id AND version.goal_id=entry.goal_id
                     AND version.version=entry.current_version
                    WHERE entry.tenant_id=%s AND entry.goal_id=%s""",
                    (str(tenant_id), op.goal_id),
                )
                row = cursor.fetchone()
                previous = (
                    None
                    if row is None
                    else GoalVersion.model_validate_json(json.dumps(row["record"]))
                )
                _validate_transition(op, previous)
                owners = visible_identity_representatives(
                    cursor, tenant_id, principal, (op.owner_object_id,)
                )
                if op.operation == "add" and owners.get(op.owner_object_id) != op.owner_object_id:
                    raise GoalStoreConflict(
                        "New Goal owner must be a visible current representative"
                    )
                if previous is not None and previous.success_criteria:
                    if (
                        op.close_reason == "achieved"
                        and op.operation == "close"
                        and not verified_criteria
                    ):
                        raise GoalStoreConflict(
                            "Achievement requires verification of every declared Goal criterion"
                        )
                    if op.desired_state != previous.desired_state and not explicit_criteria:
                        raise GoalStoreConflict(
                            "Changing a Goal with declared criteria requires an explicit revision"
                        )
                if (
                    op.success_criteria
                    and (previous is None or op.success_criteria != previous.success_criteria)
                    and not explicit_criteria
                ):
                    raise GoalStoreConflict("Goal criteria require an authenticated declaration")
                if previous and not _visible_versions(cursor, tenant_id, principal, (previous,)):
                    raise GoalStoreConflict("Goal predecessor is no longer accessible or grounded")
                checked = _visible_versions(cursor, tenant_id, principal, (op,))
                if not checked or set(checked[0].contextual_object_ids) != set(
                    op.contextual_object_ids
                ):
                    raise GoalStoreConflict(
                        "Goal support or grounded identity or contextual participant "
                        "is no longer visible"
                    )
                predecessors[op.goal_id] = previous
            proposed = {op.goal_id: op for op in operations}
            for op in operations:
                previous = predecessors[op.goal_id]
                if op.superseded_by_goal_id is None or (
                    op.operation == "revise"
                    and previous is not None
                    and previous.status == "closed"
                ):
                    # This revision retains the already-validated historical link;
                    # it does not issue a new consolidation of the survivor.
                    continue
                target = proposed.get(op.superseded_by_goal_id)
                if target is None:
                    cursor.execute(
                        "SELECT v.record FROM semantic_runs.goal_entries e "
                        "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
                        "AND v.goal_id=e.goal_id AND v.version=e.current_version "
                        "WHERE e.tenant_id=%s AND e.goal_id=%s",
                        (str(tenant_id), op.superseded_by_goal_id),
                    )
                    row = cursor.fetchone()
                    target = (
                        None
                        if row is None
                        else GoalVersion.model_validate_json(json.dumps(row["record"]))
                    )
                if (
                    target is None
                    or target.status != "active"
                    or (target.owner_object_id, target.standing)
                    != (op.owner_object_id, op.standing)
                    or not _visible_versions(cursor, tenant_id, principal, (target,))
                ):
                    raise GoalStoreConflict(
                        "Consolidation requires a readable active survivor with the "
                        "same owner and standing"
                    )
            versions: list[GoalVersion] = []
            for op, digest in zip(operations, digests, strict=True):
                previous = predecessors[op.goal_id]
                cursor.execute("SELECT nextval('semantic_runs.goal_publication_sequence') AS value")
                sequence_row = cursor.fetchone()
                assert sequence_row is not None
                sequence = int(sequence_row["value"])
                version_id = (
                    "goalv_"
                    + hashlib.sha256(
                        f"{tenant_id}:{semantic_run_id}:{op.ordinal}".encode()
                    ).hexdigest()[:32]
                )
                version = GoalVersion(
                    **op.model_dump(exclude={"success_criteria"}),
                    success_criteria=op.success_criteria
                    or (previous.success_criteria if previous is not None else ()),
                    tenant_id=tenant_id,
                    semantic_run_id=semantic_run_id,
                    version=op.expected_version + 1,
                    version_id=version_id,
                    predecessor_version_id=None if previous is None else previous.version_id,
                    publication_sequence=sequence,
                    created_at=self._clock.now(),
                    effect_digest=digest,
                )
                if previous is None:
                    cursor.execute(
                        """INSERT INTO semantic_runs.goal_entries
                        (tenant_id,goal_id,owner_object_id,current_version) VALUES (%s,%s,%s,1)""",
                        (str(tenant_id), op.goal_id, str(op.owner_object_id)),
                    )
                cursor.execute(
                    """INSERT INTO semantic_runs.goal_versions
                    (tenant_id,goal_id,version,version_id,semantic_run_id,ordinal,
                     publication_sequence,grounded_object_ids,contextual_object_ids,effect_digest,record)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        str(tenant_id),
                        op.goal_id,
                        version.version,
                        version_id,
                        str(semantic_run_id),
                        op.ordinal,
                        sequence,
                        list(op.grounded_object_ids),
                        list(op.contextual_object_ids),
                        digest,
                        Jsonb(version.model_dump(mode="json")),
                    ),
                )
                cursor.execute(
                    """UPDATE semantic_runs.goal_entries SET current_version=%s
                    WHERE tenant_id=%s AND goal_id=%s""",
                    (version.version, str(tenant_id), op.goal_id),
                )
                versions.append(version)
            return GoalReceipt(
                tenant_id=tenant_id, semantic_run_id=semantic_run_id, versions=tuple(versions)
            )


def _publication_lock(cursor: Any, tenant_id: TenantId) -> None:
    cursor.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"goal-publication:{tenant_id}",)
    )


def _watermark(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        "SELECT COALESCE(max(publication_sequence),0) AS value "
        "FROM semantic_runs.goal_versions WHERE tenant_id=%s",
        (str(tenant_id),),
    )
    return int(cursor.fetchone()["value"])


def _check_reader(
    tenant_id: TenantId, principal: PrincipalContext, snapshot: RetrievalSnapshot, limit: int
) -> None:
    if tenant_id != principal.tenant_id or snapshot.access_scope_digest != _access_scope_digest(
        principal
    ):
        raise GoalStoreConflict("Goal reader scope changed")
    if not 1 <= limit <= 100:
        raise ValueError("Goal read limit must be between 1 and 100")


def _validate_transition(op: GoalOperation, previous: GoalVersion | None) -> None:
    if (0 if previous is None else previous.version) != op.expected_version:
        raise GoalStoreConflict("Goal predecessor version changed")
    if op.operation == "add":
        if previous is not None:
            raise GoalStoreConflict("Goal already exists")
    elif previous is None:
        raise GoalStoreConflict("Goal predecessor is absent")
    if previous:
        if op.standing != previous.standing:
            raise GoalStoreConflict("Goal standing requires explicit adoption")
        if op.owner_object_id != previous.owner_object_id:
            raise GoalStoreConflict("Goal ownership is immutable")
        if op.operation == "reopen" and previous.status != "closed":
            raise GoalStoreConflict("REOPEN requires a closed Goal")
        if op.operation == "close" and previous.status != "active":
            raise GoalStoreConflict("Goal operation requires an active pursuit")
        if op.operation == "revise":
            if previous.status == "closed":
                if (
                    op.status != "closed"
                    or op.close_reason != previous.close_reason
                    or op.desired_state != previous.desired_state
                    or op.superseded_by_goal_id != previous.superseded_by_goal_id
                    or not set(previous.supporting_evidence_ids) <= set(op.supporting_evidence_ids)
                    or (
                        not op.inherit_prior_support
                        and not set(previous.supporting_evidence_ids)
                        <= set(op.operation_evidence_ids)
                    )
                    or (
                        op.inherit_prior_support
                        and not set(previous.contextual_object_ids) <= set(op.contextual_object_ids)
                    )
                ):
                    raise GoalStoreConflict(
                        "A closed Goal revision preserves its pursuit, closure and support"
                    )
            elif op.status != "active":
                raise GoalStoreConflict("An active Goal revision cannot close its pursuit")
    expected_support = set(op.operation_evidence_ids)
    if op.inherit_prior_support:
        if previous is None:
            raise GoalStoreConflict("Initial Goal cannot inherit support")
        expected_support.update(previous.supporting_evidence_ids)
        if not set(previous.grounded_object_ids) <= set(op.grounded_object_ids):
            raise GoalStoreConflict("Inherited Goal grounding cannot silently disappear")
    if set(op.supporting_evidence_ids) != expected_support:
        raise GoalStoreConflict("Goal complete support does not match its support mode")


def _visible_versions(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    versions: tuple[Any, ...],
    snapshot: RetrievalSnapshot | None = None,
) -> tuple[Any, ...]:
    if not versions:
        return ()
    evidence_ids = tuple({item for v in versions for item in v.supporting_evidence_ids})
    visible = (
        _visible_evidence_ids(cursor, tenant_id, principal, evidence_ids)
        if snapshot is None
        else _visible_evidence_ids_now_and_at(cursor, tenant_id, principal, evidence_ids, snapshot)
    )
    object_ids = {item for v in versions for item in v.grounded_object_ids}
    cutoff = None if snapshot is None else snapshot.object_cutoff_version
    contextual_ids = {item for v in versions for item in v.contextual_object_ids}
    cursor.execute(
        """SELECT binding.evidence_id, target.object_id
        FROM objects.current_evidence_bindings AS binding
        JOIN objects.evidence_binding_decisions AS decision
          ON decision.tenant_id=binding.tenant_id AND decision.binding_id=binding.binding_id
        JOIN objects.evidence_binding_objects AS target
          ON target.tenant_id=binding.tenant_id AND target.binding_id=binding.binding_id
        WHERE binding.tenant_id=%s AND binding.evidence_id=ANY(%s::text[])
          AND decision.resolution_kind='resolved'
          AND (%s::bigint IS NULL OR decision.binding_sequence<=%s)""",
        (
            str(tenant_id),
            list(visible),
            None if snapshot is None else snapshot.binding_cutoff_sequence,
            None if snapshot is None else snapshot.binding_cutoff_sequence,
        ),
    )
    bindings = tuple((row["evidence_id"], row["object_id"]) for row in cursor.fetchall())
    authors_by_evidence = _registered_evidence_authors_by_evidence(
        cursor, tenant_id, list(evidence_ids)
    )
    snapshot_authors: dict[str, set[ObjectId]] = {}
    if snapshot is not None:
        cursor.execute(
            """SELECT item.evidence_id,ref.object_id FROM evidence.items AS item
            JOIN objects.object_source_refs AS ref
              ON ref.tenant_id=item.tenant_id
             AND ref.source_instance_id=item.source_instance_id
             AND ref.reference_namespace='author'
             AND ref.reference_value=item.author_locator
            WHERE item.tenant_id=%s AND item.evidence_id=ANY(%s::text[])
              AND ref.created_registry_version<=%s""",
            (str(tenant_id), list(evidence_ids), snapshot.object_cutoff_version),
        )
        for row in cursor.fetchall():
            snapshot_authors.setdefault(row["evidence_id"], set()).add(ObjectId(row["object_id"]))
    # Resolve the union in this read once. Scope membership below still comes from
    # each Goal's own support/bindings; shared computation grants no shared authority.
    identifiers = (
        object_ids
        | contextual_ids
        | {obj for _, obj in bindings}
        | {author for authors in authors_by_evidence.values() for author in authors}
    )
    representatives = visible_identity_representatives(
        cursor, tenant_id, principal, tuple(identifiers), cutoff
    )
    cursor.execute(
        "SELECT object_id,object_kind FROM objects.objects "
        "WHERE tenant_id=%s AND object_id=ANY(%s::text[])",
        (str(tenant_id), list(object_ids & representatives.keys())),
    )
    objects = {row["object_id"]: row["object_kind"] for row in cursor.fetchall()}
    eligible = []
    for version in versions:
        support = set(version.supporting_evidence_ids)
        grounded = set(version.grounded_object_ids)
        if not support <= visible or not grounded <= objects.keys():
            continue
        authorized = {obj for evidence, obj in bindings if evidence in support}
        # Canonical admission owns organizational intent. A trusted organization
        # owner can pursue an outcome without an exact name binding or assignee;
        # visibility still requires its existing identity and accessible support.
        if objects.get(version.owner_object_id) == "organization":
            authorized.add(version.owner_object_id)
        # An exact registered personal author may declare their own pursuit. Authorship
        # never confers authority to declare on behalf of another owner.
        authors = set().union(*(authors_by_evidence.get(item, set()) for item in support))
        if snapshot is not None:
            authors &= set().union(*(snapshot_authors.get(item, set()) for item in support))
        authorized.update(author for author in authors if objects.get(author) == "person")
        # Only the Goal owner needs direct source authority. Other grounded
        # Objects are material outcome participants and must be visible, but a
        # separate occurrence binding is not required for each one.
        eligible.append((version, grounded, authorized))
    result = []
    for version, grounded, authorized in eligible:
        authorized_owners = {
            representatives[identifier]
            for identifier in authorized
            if identifier in representatives
        }
        if (
            representatives.get(version.owner_object_id) in authorized_owners
            and version.owner_object_id in grounded
        ):
            context = tuple(
                identifier
                for identifier in version.contextual_object_ids
                if identifier in representatives
            )
            result.append(version.model_copy(update={"contextual_object_ids": context}))
    return tuple(result)
