from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import (
    AccessLabel,
    Clock,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunId,
    SystemClock,
    TenantId,
    can_read,
)
from fyralis.memory.api import MAX_MEMORY_READ_PAGE_SIZE
from fyralis.memory.edits import MemoryEdit, MemoryEditBatch, Remember, Replace, Retire, Support
from fyralis.memory.errors import (
    MemoryAccessDenied,
    MemoryBindingDrift,
    MemoryConflict,
    MemoryDuplicateConflict,
    MemoryObjectDrift,
    MemoryOutboxClaimConflict,
    MemoryRunConflict,
    MemoryTargetConflict,
)
from fyralis.memory.payload import (
    exact_semantic_key,
    memory_commit_id,
    memory_event_id,
    memory_request_digest,
    normalize_meaning,
    proposition_id_for,
)
from fyralis.memory.types import (
    EvidenceRole,
    MemoryCommit,
    MemoryOutboxEvent,
    MemoryRunContext,
    Proposition,
    PropositionHistory,
)

ConnectionFactory = Callable[[], Connection[Any]]


class MemoryFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class MemoryLedger:
    """The sole PostgreSQL writer and canonical reader for Semantic Memory."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        clock: Clock | None = None,
        fault_injector: MemoryFaultInjector | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._fault_injector = fault_injector

    def apply(self, batch: MemoryEditBatch, context: MemoryRunContext) -> MemoryCommit:
        now = self._clock.now()
        request_digest = memory_request_digest(batch, context)
        batch_digest = batch.digest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _advisory_lock(
                cursor,
                f"memory-run:{context.tenant_id}:{context.semantic_run_id}",
            )
            replay = _load_commit_by_run(cursor, context.tenant_id, context.semantic_run_id)
            if replay is not None:
                if replay["request_digest"] != request_digest:
                    raise MemoryRunConflict("semantic run replay changed its bound Memory request")
                return _row_to_commit(replay)

            _lock_and_check_object_registry(cursor, context)
            _lock_and_check_bindings(cursor, context)
            canonical_edits = batch.canonical_edits()
            _lock_new_semantic_keys(cursor, context.tenant_id, canonical_edits)
            targets = _lock_and_validate_targets(cursor, context, canonical_edits)
            evidence_access = _validate_evidence(cursor, context, canonical_edits)
            _validate_objects(cursor, context.tenant_id, canonical_edits)

            semantic_version = _next_semantic_version(cursor, context.tenant_id)
            self._hit("after_semantic_version")
            commit_id = memory_commit_id(str(context.tenant_id), str(context.semantic_run_id))
            event_id = memory_event_id(str(context.tenant_id), commit_id)
            created: list[PropositionId] = []
            affected: list[PropositionId] = []
            action_rows: list[tuple[str, PropositionId | None, PropositionId | None]] = []

            for edit in canonical_edits:
                if isinstance(edit, Remember):
                    proposition_id = self._create_proposition(
                        cursor, context, edit, evidence_access, semantic_version, now
                    )
                    created.append(proposition_id)
                    affected.append(proposition_id)
                    action_rows.append((edit.edit, None, proposition_id))
                    continue

                target = targets[edit.target]
                if isinstance(edit, Support):
                    self._support(cursor, context, edit, target, semantic_version, now)
                    affected.append(edit.target)
                    action_rows.append((edit.edit, edit.target, None))
                    continue

                if isinstance(edit, Replace):
                    proposition_id = self._create_proposition(
                        cursor, context, edit, evidence_access, semantic_version, now
                    )
                    self._replace(
                        cursor,
                        context,
                        edit,
                        proposition_id,
                        semantic_version,
                        now,
                    )
                    created.append(proposition_id)
                    affected.extend((edit.target, proposition_id))
                    action_rows.append((edit.edit, edit.target, proposition_id))
                    continue

                if isinstance(edit, Retire):
                    self._retire(cursor, context, edit, semantic_version, now)
                    affected.append(edit.target)
                    action_rows.append((edit.edit, edit.target, None))
                    continue

                raise TypeError(f"unsupported Memory edit {type(edit)!r}")

            created_ids = tuple(sorted(created, key=str))
            affected_ids = tuple(sorted(set(affected), key=str))
            cursor.execute(
                """
                INSERT INTO memory.memory_commits (
                    tenant_id,
                    commit_id,
                    semantic_run_id,
                    request_digest,
                    batch_digest,
                    semantic_version,
                    created_proposition_ids,
                    affected_proposition_ids,
                    committed_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    str(context.tenant_id),
                    commit_id,
                    str(context.semantic_run_id),
                    request_digest,
                    batch_digest,
                    semantic_version,
                    [str(item) for item in created_ids],
                    [str(item) for item in affected_ids],
                    now,
                ),
            )
            self._hit("after_memory_commit_insert")
            for ordinal, (kind, target_id, created_id) in enumerate(action_rows):
                cursor.execute(
                    """
                    INSERT INTO memory.memory_commit_actions (
                        tenant_id,
                        commit_id,
                        ordinal,
                        edit_kind,
                        target_proposition_id,
                        created_proposition_id
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        str(context.tenant_id),
                        commit_id,
                        ordinal,
                        kind,
                        None if target_id is None else str(target_id),
                        None if created_id is None else str(created_id),
                    ),
                )
                self._hit("after_memory_commit_action_insert")
            cursor.execute(
                """
                INSERT INTO memory.memory_outbox (
                    tenant_id,
                    event_id,
                    commit_id,
                    semantic_version,
                    status,
                    created_at
                ) VALUES (%s, %s, %s, %s, 'pending', %s)
                """,
                (
                    str(context.tenant_id),
                    event_id,
                    commit_id,
                    semantic_version,
                    now,
                ),
            )
            self._hit("after_memory_outbox_insert")
            return MemoryCommit(
                commit_id=commit_id,
                tenant_id=context.tenant_id,
                semantic_run_id=context.semantic_run_id,
                batch_digest=batch_digest,
                semantic_version=semantic_version,
                created_proposition_ids=created_ids,
                affected_proposition_ids=affected_ids,
                outbox_event_id=event_id,
                committed_at=now,
            )

    def get(
        self,
        tenant_id: TenantId,
        proposition_id: PropositionId,
        principal: PrincipalContext,
        as_of: datetime | None = None,
    ) -> Proposition | None:
        if principal.tenant_id != tenant_id:
            return None
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            proposition = _load_proposition(cursor, tenant_id, proposition_id, as_of)
            return _filter_visible_proposition(cursor, proposition, principal)

    def get_many(
        self,
        tenant_id: TenantId,
        proposition_ids: frozenset[PropositionId],
        principal: PrincipalContext,
        as_of: datetime | None = None,
    ) -> tuple[Proposition, ...]:
        if principal.tenant_id != tenant_id or not proposition_ids:
            return ()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _read_visible_propositions(
                cursor,
                tenant_id,
                principal,
                as_of,
                proposition_ids=tuple(sorted(proposition_ids, key=str)),
            )

    def current(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        as_of: datetime | None = None,
        *,
        limit: int | None = None,
        after: PropositionId | None = None,
    ) -> tuple[Proposition, ...]:
        if principal.tenant_id != tenant_id:
            return ()
        _validate_read_page(limit, after)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _read_visible_propositions(
                cursor,
                tenant_id,
                principal,
                as_of,
                current_only=True,
                limit=limit,
                after=after,
            )

    def current_for_objects(
        self,
        tenant_id: TenantId,
        object_ids: frozenset[ObjectId],
        principal: PrincipalContext,
        as_of: datetime | None = None,
        *,
        limit: int | None = None,
        after: PropositionId | None = None,
    ) -> tuple[Proposition, ...]:
        if principal.tenant_id != tenant_id or not object_ids:
            return ()
        _validate_read_page(limit, after)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _read_visible_propositions(
                cursor,
                tenant_id,
                principal,
                as_of,
                current_only=True,
                object_ids=object_ids,
                limit=limit,
                after=after,
            )

    def by_evidence(
        self,
        tenant_id: TenantId,
        evidence_ids: frozenset[EvidenceId],
        principal: PrincipalContext,
        as_of: datetime | None = None,
        *,
        limit: int | None = None,
        after: PropositionId | None = None,
    ) -> tuple[Proposition, ...]:
        if principal.tenant_id != tenant_id or not evidence_ids:
            return ()
        _validate_read_page(limit, after)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _read_visible_propositions(
                cursor,
                tenant_id,
                principal,
                as_of,
                evidence_ids=evidence_ids,
                limit=limit,
                after=after,
            )

    def history(
        self, tenant_id: TenantId, proposition_id: PropositionId, principal: PrincipalContext
    ) -> PropositionHistory:
        if principal.tenant_id != tenant_id:
            return PropositionHistory(
                requested_proposition_id=proposition_id,
                propositions=(),
            )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                WITH RECURSIVE chain(proposition_id) AS (
                    SELECT %s::text
                    UNION
                    SELECT CASE
                        WHEN links.predecessor_id = chain.proposition_id
                            THEN links.successor_id
                        ELSE links.predecessor_id
                    END
                    FROM chain
                    JOIN memory.proposition_links AS links
                      ON links.tenant_id = %s
                     AND (
                         links.predecessor_id = chain.proposition_id
                         OR links.successor_id = chain.proposition_id
                     )
                )
                SELECT proposition_id FROM chain ORDER BY proposition_id
                """,
                (str(proposition_id), str(tenant_id)),
            )
            ids = tuple(PropositionId(row["proposition_id"]) for row in cursor.fetchall())
            propositions = _read_visible_propositions(
                cursor,
                tenant_id,
                principal,
                None,
                proposition_ids=ids,
            )
            if not any(item.proposition_id == proposition_id for item in propositions):
                propositions = ()
            else:
                cursor.execute(
                    """
                    SELECT predecessor_id, successor_id
                    FROM memory.proposition_links
                    WHERE tenant_id = %s AND predecessor_id = ANY(%s)
                    """,
                    (str(tenant_id), [str(item) for item in ids]),
                )
                links = cursor.fetchall()
                predecessor = {
                    PropositionId(row["successor_id"]): PropositionId(row["predecessor_id"])
                    for row in links
                }
                successor = {
                    PropositionId(row["predecessor_id"]): PropositionId(row["successor_id"])
                    for row in links
                }
                visible = {item.proposition_id: item for item in propositions}
                root = proposition_id
                while root in predecessor and predecessor[root] in visible:
                    root = predecessor[root]
                ordered: list[Proposition] = []
                current: PropositionId | None = root
                while current is not None and current in visible:
                    ordered.append(visible[current])
                    current = successor.get(current)
                propositions = tuple(ordered)
            return PropositionHistory(
                requested_proposition_id=proposition_id,
                propositions=propositions,
            )

    def claim_outbox(
        self, tenant_id: TenantId, worker_id: str, limit: int, lease_until: datetime
    ) -> tuple[MemoryOutboxEvent, ...]:
        now = self._clock.now()
        if not worker_id.strip():
            raise ValueError("worker_id cannot be blank")
        if not 1 <= limit <= 100:
            raise ValueError("outbox claim limit must be between 1 and 100")
        if lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("lease_until must be a future timezone-aware instant")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                WITH claimable AS (
                    SELECT tenant_id, event_id
                    FROM memory.memory_outbox
                    WHERE tenant_id = %s
                      AND (
                          status = 'pending'
                          OR (status = 'processing' AND lease_until <= %s)
                      )
                    ORDER BY created_at, event_id
                    FOR UPDATE SKIP LOCKED
                    LIMIT %s
                )
                UPDATE memory.memory_outbox AS outbox
                SET status = 'processing',
                    attempts = outbox.attempts + 1,
                    lease_until = %s,
                    claimed_by = %s
                FROM claimable
                WHERE outbox.tenant_id = claimable.tenant_id
                  AND outbox.event_id = claimable.event_id
                RETURNING outbox.*
                """,
                (str(tenant_id), now, limit, lease_until, worker_id),
            )
            return tuple(_row_to_outbox_event(row) for row in cursor.fetchall())

    def acknowledge_outbox(self, tenant_id: TenantId, event_id: str, worker_id: str) -> None:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor() as cursor,
        ):
            now = self._clock.now()
            cursor.execute(
                """
                UPDATE memory.memory_outbox
                SET status = 'published',
                    published_at = %s,
                    lease_until = NULL,
                    claimed_by = NULL
                WHERE tenant_id = %s
                  AND event_id = %s
                  AND status = 'processing'
                  AND claimed_by = %s
                  AND lease_until > %s
                """,
                (now, str(tenant_id), event_id, worker_id, now),
            )
            if cursor.rowcount != 1:
                raise MemoryOutboxClaimConflict(
                    "Memory outbox event is not held by the acknowledging worker"
                )

    def _create_proposition(
        self,
        cursor: Any,
        context: MemoryRunContext,
        edit: Remember | Replace,
        evidence_access: dict[EvidenceId, frozenset[str]],
        semantic_version: int,
        now: datetime,
    ) -> PropositionId:
        access = frozenset().union(
            *(evidence_access[evidence_id] for evidence_id in edit.basis_evidence_ids)
        )
        _reject_exact_duplicate(
            cursor,
            context.tenant_id,
            edit.meaning,
            edit.object_ids,
            access,
            exclude=None if isinstance(edit, Remember) else edit.target,
        )
        proposition_id = PropositionId(
            proposition_id_for(
                str(context.tenant_id),
                str(context.semantic_run_id),
                edit,
            )
        )
        cursor.execute(
            """
            INSERT INTO memory.propositions (
                tenant_id,
                proposition_id,
                meaning,
                normalized_meaning,
                access_compartments,
                proposition_version,
                created_by_run,
                created_semantic_version,
                created_at
            ) VALUES (%s, %s, %s, %s, %s, 1, %s, %s, %s)
            """,
            (
                str(context.tenant_id),
                str(proposition_id),
                edit.meaning,
                normalize_meaning(edit.meaning),
                sorted(access),
                str(context.semantic_run_id),
                semantic_version,
                now,
            ),
        )
        self._hit("after_proposition_insert")
        for object_id in sorted(edit.object_ids, key=str):
            cursor.execute(
                """
                INSERT INTO memory.proposition_objects (tenant_id, proposition_id, object_id)
                VALUES (%s, %s, %s)
                """,
                (str(context.tenant_id), str(proposition_id), str(object_id)),
            )
        self._hit("after_proposition_objects_insert")
        for evidence_id in sorted(edit.basis_evidence_ids, key=str):
            cursor.execute(
                """
                INSERT INTO memory.proposition_evidence (
                    tenant_id, proposition_id, evidence_id, role,
                    linked_semantic_version, linked_at
                ) VALUES (%s, %s, %s, 'basis', %s, %s)
                """,
                (
                    str(context.tenant_id),
                    str(proposition_id),
                    str(evidence_id),
                    semantic_version,
                    now,
                ),
            )
        self._hit("after_proposition_evidence_insert")
        return proposition_id

    def _support(
        self,
        cursor: Any,
        context: MemoryRunContext,
        edit: Support,
        target: dict[str, Any],
        semantic_version: int,
        now: datetime,
    ) -> None:
        del target
        cursor.execute(
            """
            SELECT evidence_id
            FROM memory.proposition_evidence
            WHERE tenant_id = %s
              AND proposition_id = %s
              AND evidence_id = ANY(%s)
            """,
            (
                str(context.tenant_id),
                str(edit.target),
                [str(item) for item in edit.corroborating_evidence_ids],
            ),
        )
        if cursor.fetchone() is not None:
            raise MemoryConflict("support Evidence is already linked to the target Proposition")
        for evidence_id in sorted(edit.corroborating_evidence_ids, key=str):
            cursor.execute(
                """
                INSERT INTO memory.proposition_evidence (
                    tenant_id, proposition_id, evidence_id, role,
                    linked_semantic_version, linked_at
                ) VALUES (%s, %s, %s, 'corroborates', %s, %s)
                """,
                (
                    str(context.tenant_id),
                    str(edit.target),
                    str(evidence_id),
                    semantic_version,
                    now,
                ),
            )
        self._hit("after_support_evidence_insert")
        _increment_target_version(cursor, context.tenant_id, edit.target)
        self._hit("after_target_version_update")

    def _replace(
        self,
        cursor: Any,
        context: MemoryRunContext,
        edit: Replace,
        proposition_id: PropositionId,
        semantic_version: int,
        now: datetime,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO memory.proposition_links (
                tenant_id,
                predecessor_id,
                successor_id,
                link_kind,
                created_by_run,
                created_semantic_version,
                created_at
            ) VALUES (%s, %s, %s, 'supersedes', %s, %s, %s)
            """,
            (
                str(context.tenant_id),
                str(edit.target),
                str(proposition_id),
                str(context.semantic_run_id),
                semantic_version,
                now,
            ),
        )
        self._hit("after_proposition_link_insert")
        _increment_target_version(cursor, context.tenant_id, edit.target)
        self._hit("after_target_version_update")

    def _retire(
        self,
        cursor: Any,
        context: MemoryRunContext,
        edit: Retire,
        semantic_version: int,
        now: datetime,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO memory.proposition_retirements (
                tenant_id,
                proposition_id,
                reason,
                retired_by_run,
                retired_semantic_version,
                retired_at
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                str(context.tenant_id),
                str(edit.target),
                edit.reason,
                str(context.semantic_run_id),
                semantic_version,
                now,
            ),
        )
        self._hit("after_proposition_retirement_insert")
        for evidence_id in sorted(edit.reason_evidence_ids, key=str):
            cursor.execute(
                """
                INSERT INTO memory.proposition_retirement_evidence (
                    tenant_id, proposition_id, evidence_id
                ) VALUES (%s, %s, %s)
                """,
                (str(context.tenant_id), str(edit.target), str(evidence_id)),
            )
        self._hit("after_retirement_evidence_insert")
        _increment_target_version(cursor, context.tenant_id, edit.target)
        self._hit("after_target_version_update")

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _lock_and_check_object_registry(cursor: Any, context: MemoryRunContext) -> None:
    cursor.execute(
        "SELECT pg_advisory_xact_lock_shared(hashtextextended(%s, 0))",
        (f"registry:{context.tenant_id}",),
    )
    cursor.execute(
        "SELECT last_object_version FROM objects.registry_versions WHERE tenant_id = %s",
        (str(context.tenant_id),),
    )
    row = cursor.fetchone()
    current = 0 if row is None else int(row["last_object_version"])
    if current != context.expected_object_registry_version:
        raise MemoryObjectDrift("Object Registry changed after generated meaning was grounded")


def _lock_and_check_bindings(cursor: Any, context: MemoryRunContext) -> None:
    if not context.expected_current_binding_ids:
        return
    cursor.execute(
        """
        SELECT binding_id
        FROM objects.current_evidence_bindings
        WHERE tenant_id = %s AND binding_id = ANY(%s)
        ORDER BY binding_id
        FOR SHARE
        """,
        (str(context.tenant_id), sorted(context.expected_current_binding_ids)),
    )
    found = {row["binding_id"] for row in cursor.fetchall()}
    if found != set(context.expected_current_binding_ids):
        raise MemoryBindingDrift("an Evidence/Object binding changed after context issuance")


def _lock_new_semantic_keys(
    cursor: Any, tenant_id: TenantId, edits: tuple[MemoryEdit, ...]
) -> None:
    keys = sorted(
        {
            exact_semantic_key(
                str(tenant_id),
                edit.meaning,
                tuple(str(item) for item in edit.object_ids),
            )
            for edit in edits
            if isinstance(edit, (Remember, Replace))
        }
    )
    for key in keys:
        _advisory_lock(cursor, f"memory-semantic:{tenant_id}:{key}")


def _lock_and_validate_targets(
    cursor: Any, context: MemoryRunContext, edits: tuple[MemoryEdit, ...]
) -> dict[PropositionId, dict[str, Any]]:
    targeted = {
        edit.target: edit.expected_target_version
        for edit in edits
        if isinstance(edit, (Support, Replace, Retire))
    }
    if not targeted:
        return {}
    ids = [str(item) for item in sorted(targeted, key=str)]
    cursor.execute(
        """
        SELECT * FROM memory.propositions
        WHERE tenant_id = %s AND proposition_id = ANY(%s)
        ORDER BY proposition_id
        FOR UPDATE
        """,
        (str(context.tenant_id), ids),
    )
    rows = {PropositionId(row["proposition_id"]): row for row in cursor.fetchall()}
    if set(rows) != set(targeted):
        raise MemoryTargetConflict("a target Proposition is absent or belongs to another tenant")
    cursor.execute(
        """
        SELECT proposition_id FROM memory.proposition_retirements
        WHERE tenant_id = %s AND proposition_id = ANY(%s)
        """,
        (str(context.tenant_id), ids),
    )
    retired = {PropositionId(row["proposition_id"]) for row in cursor.fetchall()}
    cursor.execute(
        """
        SELECT predecessor_id FROM memory.proposition_links
        WHERE tenant_id = %s AND predecessor_id = ANY(%s)
        """,
        (str(context.tenant_id), ids),
    )
    superseded = {PropositionId(row["predecessor_id"]) for row in cursor.fetchall()}
    for target_id, expected_version in targeted.items():
        row = rows[target_id]
        if target_id in retired or target_id in superseded:
            raise MemoryTargetConflict("target Proposition is not current")
        if int(row["proposition_version"]) != expected_version:
            raise MemoryTargetConflict("target Proposition version is stale")
        label = AccessLabel(
            tenant_id=context.tenant_id,
            required_compartments=frozenset(row["access_compartments"]),
        )
        if not can_read(label, context.principal):
            raise MemoryAccessDenied("target Proposition is not visible to the run Principal")
        cursor.execute(
            """
            SELECT bool_and(evidence.current_document_evidence_visible(
                link.tenant_id, link.evidence_id, %s, %s::text[]
            )) AS visible
            FROM memory.proposition_evidence AS link
            WHERE link.tenant_id = %s
              AND link.proposition_id = %s
              AND link.role = 'basis'
            """,
            (
                str(context.principal.principal_id),
                sorted(context.principal.compartments),
                str(context.tenant_id),
                str(target_id),
            ),
        )
        basis_visibility = cursor.fetchone()
        if basis_visibility is None or not basis_visibility["visible"]:
            raise MemoryAccessDenied("target Proposition is not visible to the run Principal")
    return rows


def _validate_evidence(
    cursor: Any, context: MemoryRunContext, edits: tuple[MemoryEdit, ...]
) -> dict[EvidenceId, frozenset[str]]:
    evidence_ids: set[EvidenceId] = set()
    for edit in edits:
        if isinstance(edit, (Remember, Replace)):
            evidence_ids.update(edit.basis_evidence_ids)
        elif isinstance(edit, Support):
            evidence_ids.update(edit.corroborating_evidence_ids)
        else:
            evidence_ids.update(edit.reason_evidence_ids)
    ids = [str(item) for item in sorted(evidence_ids, key=str)]
    cursor.execute(
        """
        SELECT item.evidence_id, item.access_compartments
        FROM evidence.items AS item
        WHERE item.tenant_id = %s AND item.evidence_id = ANY(%s)
          AND evidence.current_document_evidence_visible(
              item.tenant_id, item.evidence_id, %s, %s::text[]
          )
        """,
        (
            str(context.tenant_id),
            ids,
            str(context.principal.principal_id),
            sorted(context.principal.compartments),
        ),
    )
    access = {
        EvidenceId(row["evidence_id"]): frozenset(row["access_compartments"])
        for row in cursor.fetchall()
    }
    if set(access) != evidence_ids:
        raise MemoryAccessDenied("Evidence is absent, inaccessible, or belongs to another tenant")
    for compartments in access.values():
        label = AccessLabel(
            tenant_id=context.tenant_id,
            required_compartments=compartments,
        )
        if not can_read(label, context.principal):
            raise MemoryAccessDenied(
                "Evidence is absent, inaccessible, or belongs to another tenant"
            )
    return access


def _validate_objects(cursor: Any, tenant_id: TenantId, edits: tuple[MemoryEdit, ...]) -> None:
    object_ids = {
        object_id
        for edit in edits
        if isinstance(edit, (Remember, Replace))
        for object_id in edit.object_ids
    }
    if not object_ids:
        return
    cursor.execute(
        """
        SELECT object_id FROM objects.objects
        WHERE tenant_id = %s AND object_id = ANY(%s)
        """,
        (str(tenant_id), [str(item) for item in sorted(object_ids, key=str)]),
    )
    found = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    if found != object_ids:
        raise MemoryObjectDrift("a grounded Object is absent or belongs to another tenant")


def _reject_exact_duplicate(
    cursor: Any,
    tenant_id: TenantId,
    meaning: str,
    object_ids: tuple[ObjectId, ...],
    access: frozenset[str],
    *,
    exclude: PropositionId | None,
) -> None:
    cursor.execute(
        """
        SELECT proposition_id
        FROM memory.propositions AS proposition
        WHERE proposition.tenant_id = %s
          AND proposition.normalized_meaning = %s
          AND proposition.access_compartments = %s
          AND (%s::text IS NULL OR proposition.proposition_id <> %s::text)
          AND NOT EXISTS (
              SELECT 1 FROM memory.proposition_retirements AS retirement
              WHERE retirement.tenant_id = proposition.tenant_id
                AND retirement.proposition_id = proposition.proposition_id
          )
          AND NOT EXISTS (
              SELECT 1 FROM memory.proposition_links AS link
              WHERE link.tenant_id = proposition.tenant_id
                AND link.predecessor_id = proposition.proposition_id
          )
        ORDER BY proposition_id
        """,
        (
            str(tenant_id),
            normalize_meaning(meaning),
            sorted(access),
            None if exclude is None else str(exclude),
            None if exclude is None else str(exclude),
        ),
    )
    expected = frozenset(object_ids)
    for row in cursor.fetchall():
        proposition_id = PropositionId(row["proposition_id"])
        if _object_ids(cursor, tenant_id, proposition_id) == expected:
            raise MemoryDuplicateConflict("exact current Proposition already exists")


def _increment_target_version(cursor: Any, tenant_id: TenantId, target: PropositionId) -> None:
    cursor.execute(
        """
        UPDATE memory.propositions
        SET proposition_version = proposition_version + 1
        WHERE tenant_id = %s AND proposition_id = %s
        """,
        (str(tenant_id), str(target)),
    )
    if cursor.rowcount != 1:
        raise MemoryTargetConflict("target Proposition disappeared during commit")


def _next_semantic_version(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        """
        INSERT INTO memory.tenant_versions (tenant_id, last_semantic_version)
        VALUES (%s, 0)
        ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        """
        UPDATE memory.tenant_versions
        SET last_semantic_version = last_semantic_version + 1
        WHERE tenant_id = %s
        RETURNING last_semantic_version
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Memory semantic version row disappeared")
    return int(row["last_semantic_version"])


def _validate_read_page(limit: int | None, after: PropositionId | None) -> None:
    if limit is None:
        if after is not None:
            raise ValueError("after requires an explicit Memory read limit")
        return
    if not 1 <= limit <= MAX_MEMORY_READ_PAGE_SIZE:
        raise ValueError(f"Memory read limit must be between 1 and {MAX_MEMORY_READ_PAGE_SIZE}")


def _read_visible_propositions(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    as_of: datetime | None,
    *,
    current_only: bool = False,
    object_ids: frozenset[ObjectId] | None = None,
    evidence_ids: frozenset[EvidenceId] | None = None,
    proposition_ids: tuple[PropositionId, ...] | None = None,
    limit: int | None = None,
    after: PropositionId | None = None,
) -> tuple[Proposition, ...]:
    selectors = sum(item is not None for item in (object_ids, evidence_ids, proposition_ids))
    if selectors > 1 or (object_ids is not None and not current_only):
        raise ValueError("invalid internal Memory read selector")

    selection_predicate = ""
    selection_parameters: list[object] = []
    if current_only:
        selection_predicate += """
          AND NOT EXISTS (
              SELECT 1
              FROM memory.proposition_retirements AS current_retirement
              WHERE current_retirement.tenant_id = proposition.tenant_id
                AND current_retirement.proposition_id = proposition.proposition_id
                AND (
                    request.cutoff IS NULL
                    OR current_retirement.retired_at <= request.cutoff
                )
          )
          AND NOT EXISTS (
              SELECT 1
              FROM memory.proposition_links AS current_link
              WHERE current_link.tenant_id = proposition.tenant_id
                AND current_link.predecessor_id = proposition.proposition_id
                AND (request.cutoff IS NULL OR current_link.created_at <= request.cutoff)
          )
        """
    if object_ids is not None:
        selection_predicate += """
          AND EXISTS (
              SELECT 1
              FROM memory.proposition_objects AS selected_object
              WHERE selected_object.tenant_id = proposition.tenant_id
                AND selected_object.proposition_id = proposition.proposition_id
                AND selected_object.object_id = ANY(%s::text[])
          )
        """
        selection_parameters.append([str(item) for item in sorted(object_ids, key=str)])
    elif evidence_ids is not None:
        selection_predicate += """
          AND EXISTS (
              SELECT 1
              FROM memory.proposition_evidence AS selected_evidence
              WHERE selected_evidence.tenant_id = proposition.tenant_id
                AND selected_evidence.proposition_id = proposition.proposition_id
                AND selected_evidence.evidence_id = ANY(%s::text[])
                AND (
                    request.cutoff IS NULL
                    OR selected_evidence.linked_at <= request.cutoff
                )
          )
        """
        selection_parameters.append([str(item) for item in sorted(evidence_ids, key=str)])
    elif proposition_ids is not None:
        selection_predicate += "AND proposition.proposition_id = ANY(%s::text[])"
        selection_parameters.append([str(item) for item in proposition_ids])

    cursor.execute(
        f"""
        WITH request AS (
            SELECT
                %s::text AS tenant_id,
                %s::timestamptz AS cutoff,
                %s::text[] AS compartments,
                %s::text AS principal_id,
                %s::text AS after_id,
                %s::integer AS row_limit
        ),
        selected AS (
            SELECT proposition.*
            FROM memory.propositions AS proposition
            CROSS JOIN request
            WHERE proposition.tenant_id = request.tenant_id
              AND (request.cutoff IS NULL OR proposition.created_at <= request.cutoff)
              AND (request.after_id IS NULL OR proposition.proposition_id > request.after_id)
              AND proposition.access_compartments <@ request.compartments
              {selection_predicate}
              AND NOT EXISTS (
                  SELECT 1
                  FROM memory.proposition_evidence AS basis_link
                  JOIN evidence.items AS basis_item
                    ON basis_item.tenant_id = basis_link.tenant_id
                   AND basis_item.evidence_id = basis_link.evidence_id
                  WHERE basis_link.tenant_id = proposition.tenant_id
                    AND basis_link.proposition_id = proposition.proposition_id
                    AND basis_link.role = 'basis'
                    AND (
                        request.cutoff IS NULL
                        OR basis_link.linked_at <= request.cutoff
                    )
                    AND (
                        NOT basis_item.access_compartments <@ request.compartments
                        OR evidence.current_document_evidence_visible(
                            basis_item.tenant_id,
                            basis_item.evidence_id,
                            request.principal_id,
                            request.compartments
                        ) IS NOT TRUE
                    )
              )
            ORDER BY proposition.proposition_id
            LIMIT (SELECT row_limit FROM request)
        )
        SELECT
            selected.*,
            ARRAY(
                SELECT object_link.object_id
                FROM memory.proposition_objects AS object_link
                WHERE object_link.tenant_id = selected.tenant_id
                  AND object_link.proposition_id = selected.proposition_id
                ORDER BY object_link.object_id
            ) AS object_ids,
            ARRAY(
                SELECT basis_link.evidence_id
                FROM memory.proposition_evidence AS basis_link
                WHERE basis_link.tenant_id = selected.tenant_id
                  AND basis_link.proposition_id = selected.proposition_id
                  AND basis_link.role = 'basis'
                  AND (
                      request.cutoff IS NULL
                      OR basis_link.linked_at <= request.cutoff
                  )
                ORDER BY basis_link.evidence_id
            ) AS basis_evidence_ids,
            ARRAY(
                SELECT corroborating_link.evidence_id
                FROM memory.proposition_evidence AS corroborating_link
                JOIN evidence.items AS corroborating_item
                  ON corroborating_item.tenant_id = corroborating_link.tenant_id
                 AND corroborating_item.evidence_id = corroborating_link.evidence_id
                WHERE corroborating_link.tenant_id = selected.tenant_id
                  AND corroborating_link.proposition_id = selected.proposition_id
                  AND corroborating_link.role = 'corroborates'
                  AND (
                      request.cutoff IS NULL
                      OR corroborating_link.linked_at <= request.cutoff
                  )
                  AND corroborating_item.access_compartments <@ request.compartments
                  AND evidence.current_document_evidence_visible(
                      corroborating_item.tenant_id,
                      corroborating_item.evidence_id,
                      request.principal_id,
                      request.compartments
                  )
                ORDER BY corroborating_link.evidence_id
            ) AS corroborating_evidence_ids,
            (
                SELECT retirement.retired_at
                FROM memory.proposition_retirements AS retirement
                WHERE retirement.tenant_id = selected.tenant_id
                  AND retirement.proposition_id = selected.proposition_id
                  AND (
                      request.cutoff IS NULL
                      OR retirement.retired_at <= request.cutoff
                  )
            ) AS visible_retired_at,
            (
                SELECT successor.successor_id
                FROM memory.proposition_links AS successor
                WHERE successor.tenant_id = selected.tenant_id
                  AND successor.predecessor_id = selected.proposition_id
                  AND (
                      request.cutoff IS NULL
                      OR successor.created_at <= request.cutoff
                  )
            ) AS visible_successor_id,
            CASE
                WHEN request.cutoff IS NULL THEN selected.proposition_version
                ELSE 1 + (
                    SELECT count(*)
                    FROM memory.memory_commit_actions AS action
                    JOIN memory.memory_commits AS commit
                      ON commit.tenant_id = action.tenant_id
                     AND commit.commit_id = action.commit_id
                    WHERE action.tenant_id = selected.tenant_id
                      AND action.target_proposition_id = selected.proposition_id
                      AND commit.committed_at <= request.cutoff
                )
            END AS visible_proposition_version
        FROM selected
        CROSS JOIN request
        ORDER BY selected.proposition_id
        """,
        (
            str(tenant_id),
            as_of,
            sorted(principal.compartments),
            str(principal.principal_id),
            None if after is None else str(after),
            limit,
            *selection_parameters,
        ),
    )
    return tuple(_row_to_visible_proposition(row, tenant_id) for row in cursor.fetchall())


def _row_to_visible_proposition(row: dict[str, Any], tenant_id: TenantId) -> Proposition:
    successor = row["visible_successor_id"]
    return Proposition(
        proposition_id=PropositionId(row["proposition_id"]),
        tenant_id=tenant_id,
        meaning=row["meaning"],
        object_ids=frozenset(ObjectId(item) for item in row["object_ids"]),
        access=AccessLabel(
            tenant_id=tenant_id,
            required_compartments=frozenset(row["access_compartments"]),
        ),
        basis_evidence_ids=frozenset(EvidenceId(item) for item in row["basis_evidence_ids"]),
        corroborating_evidence_ids=frozenset(
            EvidenceId(item) for item in row["corroborating_evidence_ids"]
        ),
        proposition_version=int(row["visible_proposition_version"]),
        created_by_run=RunId(row["created_by_run"]),
        created_at=row["created_at"],
        retired_at=row["visible_retired_at"],
        superseded_by=None if successor is None else PropositionId(successor),
    )


def _filter_visible_proposition(
    cursor: Any,
    proposition: Proposition | None,
    principal: PrincipalContext,
) -> Proposition | None:
    if proposition is None or not can_read(proposition.access, principal):
        return None
    requested_ids = proposition.basis_evidence_ids | proposition.corroborating_evidence_ids
    cursor.execute(
        """
        SELECT item.evidence_id, item.access_compartments
        FROM evidence.items AS item
        WHERE item.tenant_id = %s AND item.evidence_id = ANY(%s)
          AND evidence.current_document_evidence_visible(
              item.tenant_id, item.evidence_id, %s, %s::text[]
          )
        """,
        (
            str(proposition.tenant_id),
            [str(item) for item in requested_ids],
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    visible = frozenset(
        EvidenceId(row["evidence_id"])
        for row in cursor.fetchall()
        if can_read(
            AccessLabel(
                tenant_id=proposition.tenant_id,
                required_compartments=frozenset(row["access_compartments"]),
            ),
            principal,
        )
    )
    if not proposition.basis_evidence_ids <= visible:
        return None
    return proposition.model_copy(
        update={"corroborating_evidence_ids": proposition.corroborating_evidence_ids & visible}
    )


def _load_proposition(
    cursor: Any,
    tenant_id: TenantId,
    proposition_id: PropositionId,
    as_of: datetime | None,
) -> Proposition | None:
    cursor.execute(
        """
        SELECT * FROM memory.propositions
        WHERE tenant_id = %s
          AND proposition_id = %s
          AND (%s::timestamptz IS NULL OR created_at <= %s)
        """,
        (str(tenant_id), str(proposition_id), as_of, as_of),
    )
    row = cursor.fetchone()
    if row is None:
        return None
    cursor.execute(
        """
        SELECT evidence_id, role
        FROM memory.proposition_evidence
        WHERE tenant_id = %s
          AND proposition_id = %s
          AND (%s::timestamptz IS NULL OR linked_at <= %s)
        ORDER BY evidence_id
        """,
        (str(tenant_id), str(proposition_id), as_of, as_of),
    )
    evidence_rows = cursor.fetchall()
    basis = frozenset(
        EvidenceId(item["evidence_id"])
        for item in evidence_rows
        if item["role"] == EvidenceRole.BASIS.value
    )
    corroborating = frozenset(
        EvidenceId(item["evidence_id"])
        for item in evidence_rows
        if item["role"] == EvidenceRole.CORROBORATES.value
    )
    cursor.execute(
        """
        SELECT retired_at FROM memory.proposition_retirements
        WHERE tenant_id = %s
          AND proposition_id = %s
          AND (%s::timestamptz IS NULL OR retired_at <= %s)
        """,
        (str(tenant_id), str(proposition_id), as_of, as_of),
    )
    retirement = cursor.fetchone()
    cursor.execute(
        """
        SELECT successor_id FROM memory.proposition_links
        WHERE tenant_id = %s
          AND predecessor_id = %s
          AND (%s::timestamptz IS NULL OR created_at <= %s)
        """,
        (str(tenant_id), str(proposition_id), as_of, as_of),
    )
    successor = cursor.fetchone()
    version = int(row["proposition_version"])
    if as_of is not None:
        cursor.execute(
            """
            SELECT count(*) AS mutations
            FROM memory.memory_commit_actions AS action
            JOIN memory.memory_commits AS commit
              ON commit.tenant_id = action.tenant_id
             AND commit.commit_id = action.commit_id
            WHERE action.tenant_id = %s
              AND action.target_proposition_id = %s
              AND commit.committed_at <= %s
            """,
            (str(tenant_id), str(proposition_id), as_of),
        )
        mutation_row = cursor.fetchone()
        version = 1 + int(mutation_row["mutations"])
    return Proposition(
        proposition_id=proposition_id,
        tenant_id=tenant_id,
        meaning=row["meaning"],
        object_ids=_object_ids(cursor, tenant_id, proposition_id),
        access=AccessLabel(
            tenant_id=tenant_id,
            required_compartments=frozenset(row["access_compartments"]),
        ),
        basis_evidence_ids=basis,
        corroborating_evidence_ids=corroborating,
        proposition_version=version,
        created_by_run=RunId(row["created_by_run"]),
        created_at=row["created_at"],
        retired_at=None if retirement is None else retirement["retired_at"],
        superseded_by=(None if successor is None else PropositionId(successor["successor_id"])),
    )


def _object_ids(
    cursor: Any, tenant_id: TenantId, proposition_id: PropositionId
) -> frozenset[ObjectId]:
    cursor.execute(
        """
        SELECT object_id FROM memory.proposition_objects
        WHERE tenant_id = %s AND proposition_id = %s
        ORDER BY object_id
        """,
        (str(tenant_id), str(proposition_id)),
    )
    return frozenset(ObjectId(row["object_id"]) for row in cursor.fetchall())


def _load_commit_by_run(
    cursor: Any, tenant_id: TenantId, semantic_run_id: RunId
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM memory.memory_commits
        WHERE tenant_id = %s AND semantic_run_id = %s
        """,
        (str(tenant_id), str(semantic_run_id)),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _row_to_commit(row: dict[str, Any]) -> MemoryCommit:
    return MemoryCommit(
        commit_id=row["commit_id"],
        tenant_id=TenantId(row["tenant_id"]),
        semantic_run_id=RunId(row["semantic_run_id"]),
        batch_digest=row["batch_digest"],
        semantic_version=int(row["semantic_version"]),
        created_proposition_ids=tuple(
            PropositionId(item) for item in row["created_proposition_ids"]
        ),
        affected_proposition_ids=tuple(
            PropositionId(item) for item in row["affected_proposition_ids"]
        ),
        outbox_event_id=memory_event_id(row["tenant_id"], row["commit_id"]),
        committed_at=row["committed_at"],
    )


def _row_to_outbox_event(row: dict[str, Any]) -> MemoryOutboxEvent:
    return MemoryOutboxEvent(
        event_id=row["event_id"],
        tenant_id=TenantId(row["tenant_id"]),
        commit_id=row["commit_id"],
        semantic_version=int(row["semantic_version"]),
        status=row["status"],
        attempts=int(row["attempts"]),
        created_at=row["created_at"],
        lease_until=row["lease_until"],
        claimed_by=row["claimed_by"],
    )


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))
