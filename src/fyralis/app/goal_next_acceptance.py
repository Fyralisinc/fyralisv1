"""Short-transaction fences and privacy checks for accepting a saved Next proposal."""

from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering import GoalNextConflict, GoalNextDenied, ReleasedGoalNext
from fyralis.app.goal_gap_worker import goal_change_visible
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.semantic_loop import PostgresCapabilityStore


def next_inputs(result: ReleasedGoalNext) -> tuple[tuple[EvidenceId, ...], tuple[ObjectId, ...]]:
    receipts = (result.frozen.gap.released.receipt, result.released.receipt)
    goals = result.frozen.related_goals
    evidence = {eid for r in receipts for eid in r.evidence_ids}
    evidence.update(eid for goal in goals for eid in goal.supporting_evidence_ids)
    objects = {oid for r in receipts for oid in r.object_ids}
    objects.update(
        oid for goal in goals for oid in (goal.owner_object_id, *goal.grounded_object_ids)
    )
    return tuple(sorted(evidence, key=str)), tuple(sorted(objects, key=str))


def next_change_ids(
    connection: Connection[Any],
    principal: PrincipalContext,
    result: ReleasedGoalNext,
    *,
    first_only: bool = False,
    capability_reader: PostgresCapabilityStore | None = None,
) -> tuple[int, ...]:
    """Return the existing bounded, authorized input changes for the exact frozen request."""
    evidence, objects = next_inputs(result)
    receipts = (result.frozen.gap.released.receipt, result.released.receipt)
    keys = [
        *({"kind": "evidence", "key": str(eid)} for eid in evidence),
        *({"kind": "object", "key": str(oid)} for oid in objects),
        *({"kind": "goal", "key": g.goal_id} for g in result.frozen.related_goals),
        {"kind": "goal", "key": result.frozen.gap.goal_id},
        *(
            {"kind": "investigation", "key": investigation_id}
            for receipt in receipts
            for investigation_id in receipt.investigation_ids
        ),
    ]
    return input_change_ids(
        connection,
        principal,
        view_id=result.frozen.gap.view_id,
        change_snapshot=result.frozen.change_snapshot,
        evidence=evidence,
        keys=keys,
        first_only=first_only,
        capability_reader=capability_reader,
    )


def input_change_ids(
    connection: Connection[Any],
    principal: PrincipalContext,
    *,
    view_id: str,
    change_snapshot: str,
    evidence: tuple[EvidenceId, ...],
    keys: list[dict[str, str]],
    first_only: bool = False,
    capability_reader: PostgresCapabilityStore | None = None,
) -> tuple[int, ...]:
    """Shared bounded current-input check, independent of worker delivery."""
    keys = list(keys)
    sources = connection.execute(
        "SELECT 'item:'||jsonb_build_array(source_instance_id,source_item_key)::text "
        "FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s) "
        "UNION SELECT 'document:'||jsonb_build_array(source_instance_id,document_key)::text "
        "FROM evidence.document_revision_sections WHERE tenant_id=%s AND evidence_id=ANY(%s)",
        (str(principal.tenant_id), list(evidence), str(principal.tenant_id), list(evidence)),
    ).fetchall()
    keys.extend({"kind": "source", "key": row[0]} for row in sources)
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT *,%s::text AS view_id FROM semantic_runs.goal_gap_changes WHERE tenant_id=%s "
            "AND producer_xid >= txid_snapshot_xmin(%s::txid_snapshot) "
            "AND NOT txid_visible_in_snapshot(producer_xid,%s::txid_snapshot) "
            "AND watch_keys @> ANY(%s::jsonb[]) ORDER BY change_id LIMIT 1025",
            (
                view_id,
                str(principal.tenant_id),
                change_snapshot,
                change_snapshot,
                [Jsonb([key]) for key in keys],
            ),
        )
        changes = cursor.fetchall()
        if len(changes) > 1024:
            raise GoalNextConflict("Input change check exceeds its bound; reassess")
        visible = []
        for change in changes:
            if goal_change_visible(cursor, principal, change, capability_reader=capability_reader):
                visible.append(change["change_id"])
                if first_only:
                    break
        return tuple(visible)


def check_next_changes(
    connection: Connection[Any],
    principal: PrincipalContext,
    result: ReleasedGoalNext,
    *,
    capability_reader: PostgresCapabilityStore | None = None,
) -> None:
    if next_change_ids(
        connection, principal, result, first_only=True, capability_reader=capability_reader
    ):
        raise GoalNextConflict("Next input changed; resolve again")


def lock_next_inputs(
    connection: Connection[Any], principal: PrincipalContext, result: ReleasedGoalNext
) -> None:
    """Caller starts a serializable transaction. No inference or external calls inside it."""
    _, objects = next_inputs(result)
    lock_input_publishers(connection, principal, objects)


def lock_input_publishers(
    connection: Connection[Any], principal: PrincipalContext, objects: tuple[ObjectId, ...]
) -> None:
    """Same short publisher fence for adoption and canonical closure."""
    # Reuse existing publisher fences. Try-locks avoid introducing a competing lock order
    # with source/identity writers; a busy dependency returns a retryable conflict.
    for key in (
        f"goal-publication:{principal.tenant_id}",
        f"goal-gap-routing:{principal.tenant_id}",
        *(f"state-object:{principal.tenant_id}:{oid}" for oid in objects),
        str(principal.tenant_id),
    ):
        row = connection.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))", (key,)
        ).fetchone()
        if row is None or not row[0]:
            raise GoalNextConflict("Next dependency is being updated; retry acceptance")


def fence_next(
    connection: Connection[Any],
    principal: PrincipalContext,
    result: ReleasedGoalNext,
    *,
    capability_reader: PostgresCapabilityStore | None = None,
) -> None:
    """Fence the publishers, then require the exact current Goal and Gap."""
    lock_next_inputs(connection, principal, result)
    frozen = result.frozen
    row = connection.execute(
        "SELECT v.version_id,v.record->>'status' FROM semantic_runs.goal_entries e "
        "JOIN semantic_runs.goal_versions v ON v.tenant_id=e.tenant_id "
        "AND v.goal_id=e.goal_id AND v.version=e.current_version "
        "WHERE e.tenant_id=%s AND e.goal_id=%s",
        (str(principal.tenant_id), frozen.gap.goal_id),
    ).fetchone()
    if row != (frozen.command.expected_goal_version_id, "active"):
        raise GoalNextConflict("Parent Goal changed")
    row = connection.execute(
        "SELECT latest_assessment_id,requested_generation=completed_generation "
        "FROM semantic_runs.goal_gap_views WHERE tenant_id=%s AND view_id=%s FOR UPDATE",
        (str(principal.tenant_id), frozen.gap.view_id),
    ).fetchone()
    if row != (frozen.command.expected_gap_assessment_id, True):
        raise GoalNextConflict("Gap changed before acceptance")
    check_next_changes(connection, principal, result, capability_reader=capability_reader)


def preserve_next_scope(
    connection: Connection[Any], principal: PrincipalContext, result: ReleasedGoalNext
) -> None:
    """Normal destination labels cannot represent a named-document-only permission."""
    evidence, objects = next_inputs(result)
    if connection.execute(
        "SELECT 1 FROM unnest(%s::text[]) AS item(object_id) "
        "WHERE NOT objects.identity_visible(%s,item.object_id,'',%s) LIMIT 1",
        (list(objects), str(principal.tenant_id), sorted(principal.compartments)),
    ).fetchone():
        raise GoalNextDenied("Destination cannot preserve named-document identity access")
    snapshot = result.released.answer.snapshot
    if connection.execute(
        "SELECT 1 FROM unnest(%s::text[]) AS item(evidence_id) WHERE NOT ("
        "evidence.document_evidence_visible_at(%s,item.evidence_id,'',%s,%s,%s) AND "
        "evidence.current_document_evidence_visible(%s,item.evidence_id,'',%s)) LIMIT 1",
        (
            list(evidence),
            str(principal.tenant_id),
            sorted(principal.compartments),
            snapshot.document_catalog_version,
            snapshot.document_entitlement_version,
            str(principal.tenant_id),
            sorted(principal.compartments),
        ),
    ).fetchone():
        raise GoalNextDenied("Destination cannot preserve named-document source access")
