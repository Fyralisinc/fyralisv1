"""Durable interval bookkeeping; batches and seeds remain the execution receipts."""

from __future__ import annotations

from typing import Any

from .learning_work import LearningWork, select_learning_work


def enqueue_work(
    cursor: Any,
    scope: tuple[str, str, str],
    *,
    key: str,
    kind: str,
    sources: list[dict[str, Any]],
    target: str | None = None,
    subject: str | None = None,
) -> None:
    if not sources:
        return
    cursor.execute(
        """INSERT INTO semantic_runs.learning_pending_work
           (tenant_id,learning_scope,access_scope_digest,work_key,work_kind,
            source_entry_version_ids,first_sequence,through_sequence,target_entry_id,
            subject_object_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (tenant_id,learning_scope,access_scope_digest,work_key)
           DO UPDATE SET source_entry_version_ids=ARRAY(
               SELECT DISTINCT unnest(semantic_runs.learning_pending_work.source_entry_version_ids
                                      || EXCLUDED.source_entry_version_ids)),
               first_sequence=LEAST(semantic_runs.learning_pending_work.first_sequence,
                                    EXCLUDED.first_sequence),
               through_sequence=GREATEST(semantic_runs.learning_pending_work.through_sequence,
                                          EXCLUDED.through_sequence)""",
        (
            *scope,
            key,
            kind,
            [row["entry_version_id"] for row in sources],
            min(row["learning_sequence"] for row in sources),
            max(row["learning_sequence"] for row in sources),
            target,
            subject,
        ),
    )


def pending_rows(cursor: Any, scope: tuple[str, str, str]) -> list[dict[str, Any]]:
    return list(
        cursor.execute(
            """SELECT * FROM semantic_runs.learning_pending_work
           WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s
             AND claimed_by_run IS NULL ORDER BY first_sequence,work_key""",
            scope,
        ).fetchall()
    )


def claim_work(
    cursor: Any,
    scope: tuple[str, str, str],
    run_id: str,
    visible: dict[str, dict[str, Any]],
    *,
    capacity: int = 4,
) -> list[dict[str, Any]]:
    # Four candidates per kind suffice for the existing four-slot fair policy.
    # Read candidates without locking the backlog; UPDATE locks only selected rows.
    eligible = list(
        cursor.execute(
            """SELECT pending.* FROM (VALUES ('maintenance'), ('subject')) AS kind(work_kind)
           CROSS JOIN LATERAL (
               SELECT * FROM semantic_runs.learning_pending_work
               WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s
                 AND claimed_by_run IS NULL AND work_kind=kind.work_kind
                 AND source_entry_version_ids && %s::text[]
               ORDER BY first_sequence,work_key LIMIT 4
           ) AS pending""",
            (*scope, list(visible)),
        ).fetchall()
    )
    selected = select_learning_work(
        tuple(
            LearningWork(
                row["work_key"], row["work_kind"], row["first_sequence"], row["through_sequence"]
            )
            for row in eligible
        ),
        capacity=capacity,
    )
    by_key = {row["work_key"]: row for row in eligible}
    claims = []
    for item in selected:
        row = by_key[item.key]
        # Freeze at most twelve entry versions per obligation. Residual versions stay pending.
        source_ids = sorted(
            (key for key in row["source_entry_version_ids"] if key in visible),
            key=lambda key: visible[key]["learning_sequence"],
        )[:12]
        cursor.execute(
            """UPDATE semantic_runs.learning_pending_work
               SET claimed_by_run=%s,claimed_source_ids=%s
               WHERE tenant_id=%s AND learning_scope=%s AND access_scope_digest=%s
                 AND work_key=%s AND claimed_by_run IS NULL""",
            (run_id, source_ids, *scope, item.key),
        )
        if cursor.rowcount == 1:
            claims.append({**row, "claimed_source_ids": source_ids})
    return claims


def acknowledge_seed(connection: Any, tenant_id: str, seed_id: str) -> None:
    """Only the frozen claim is acknowledged; concurrent arrivals cannot be erased."""
    connection.execute(
        """UPDATE semantic_runs.learning_pending_work SET
           source_entry_version_ids=ARRAY(SELECT unnest(source_entry_version_ids)
                                         EXCEPT SELECT unnest(claimed_source_ids)),
           claimed_by_run=NULL,claimed_source_ids='{}',seed_id=NULL
           WHERE tenant_id=%s AND seed_id=%s""",
        (tenant_id, seed_id),
    )
    connection.execute(
        """DELETE FROM semantic_runs.learning_pending_work
           WHERE tenant_id=%s AND cardinality(source_entry_version_ids)=0
             AND claimed_by_run IS NULL""",
        (tenant_id,),
    )
    connection.execute(
        """UPDATE semantic_runs.learning_pending_work pending SET first_sequence=(
               SELECT min(entry.learning_sequence)
               FROM semantic_runs.object_local_state_entry_versions entry
               WHERE entry.tenant_id=pending.tenant_id
                 AND entry.entry_version_id=ANY(pending.source_entry_version_ids))
           WHERE tenant_id=%s AND claimed_by_run IS NULL""",
        (tenant_id,),
    )
