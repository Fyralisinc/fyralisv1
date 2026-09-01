"""Snapshot-correct logical Object identity for Retrieval constraints."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from fyralis.foundation import ObjectId, TenantId


@dataclass(frozen=True)
class ObjectConstraintGroup:
    """One representative and every historical member visible at a cutoff."""

    representative_id: ObjectId
    member_ids: tuple[ObjectId, ...]


@dataclass(frozen=True)
class ObjectConstraintScope:
    """Immutable mapping from requested Object IDs to logical identity groups."""

    requested_to_representative: tuple[tuple[ObjectId, ObjectId], ...] = ()
    groups: tuple[ObjectConstraintGroup, ...] = ()

    def representative_for(self, object_id: ObjectId) -> ObjectId:
        for requested, representative in self.requested_to_representative:
            if requested == object_id:
                return representative
        raise ValueError("Object constraint is outside the resolved snapshot scope")

    def groups_for(self, object_ids: Iterable[ObjectId | str]) -> tuple[ObjectConstraintGroup, ...]:
        representatives = {
            self.representative_for(ObjectId(str(object_id))) for object_id in object_ids
        }
        return tuple(group for group in self.groups if group.representative_id in representatives)


def resolve_object_scope(
    cursor: Any,
    tenant_id: TenantId,
    object_cutoff_version: int,
    requested_ids: Iterable[ObjectId | str],
) -> ObjectConstraintScope:
    """Resolve forward representatives and reverse members at one registry cutoff."""

    requested = tuple(sorted({ObjectId(str(item)) for item in requested_ids}, key=str))
    if not requested:
        return ObjectConstraintScope()
    raw_requested = [str(item) for item in requested]
    cursor.execute(
        """
        SELECT object_id
        FROM objects.objects
        WHERE tenant_id = %s
          AND object_id = ANY(%s::text[])
          AND created_registry_version <= %s
        ORDER BY object_id
        """,
        (str(tenant_id), raw_requested, object_cutoff_version),
    )
    visible = {ObjectId(row["object_id"]) for row in cursor.fetchall()}
    if visible != set(requested):
        raise ValueError("Object constraint is absent or outside the snapshot cutoff")

    cursor.execute(
        """
        WITH RECURSIVE lineage(requested_id, object_id) AS (
            SELECT requested_id, requested_id
            FROM unnest(%s::text[]) AS requested(requested_id)
            UNION
            SELECT lineage.requested_id, merge.target_object_id
            FROM lineage
            JOIN objects.object_merges AS merge
              ON merge.tenant_id = %s
             AND merge.source_object_id = lineage.object_id
             AND merge.object_registry_version <= %s
        )
        SELECT lineage.requested_id, lineage.object_id AS representative_id
        FROM lineage
        WHERE NOT EXISTS (
            SELECT 1
            FROM objects.object_merges AS merge
            WHERE merge.tenant_id = %s
              AND merge.source_object_id = lineage.object_id
              AND merge.object_registry_version <= %s
        )
        ORDER BY lineage.requested_id, lineage.object_id
        """,
        (
            raw_requested,
            str(tenant_id),
            object_cutoff_version,
            str(tenant_id),
            object_cutoff_version,
        ),
    )
    terminal_rows = cursor.fetchall()
    terminals: dict[ObjectId, list[ObjectId]] = {}
    for row in terminal_rows:
        terminals.setdefault(ObjectId(row["requested_id"]), []).append(
            ObjectId(row["representative_id"])
        )
    if set(terminals) != set(requested) or any(len(values) != 1 for values in terminals.values()):
        raise RuntimeError("Object merge lineage has no unique terminal representative")
    requested_to_representative = tuple((item, terminals[item][0]) for item in requested)
    representatives = tuple(
        sorted({representative for _, representative in requested_to_representative}, key=str)
    )

    cursor.execute(
        """
        WITH RECURSIVE members(representative_id, object_id) AS (
            SELECT representative_id, representative_id
            FROM unnest(%s::text[]) AS representative(representative_id)
            UNION
            SELECT members.representative_id, merge.source_object_id
            FROM members
            JOIN objects.object_merges AS merge
              ON merge.tenant_id = %s
             AND merge.target_object_id = members.object_id
             AND merge.object_registry_version <= %s
        )
        SELECT representative_id, object_id
        FROM members
        ORDER BY representative_id, object_id
        """,
        ([str(item) for item in representatives], str(tenant_id), object_cutoff_version),
    )
    member_map: dict[ObjectId, list[ObjectId]] = {item: [] for item in representatives}
    for row in cursor.fetchall():
        member_map[ObjectId(row["representative_id"])].append(ObjectId(row["object_id"]))
    groups = tuple(
        ObjectConstraintGroup(representative, tuple(member_map[representative]))
        for representative in representatives
    )
    return ObjectConstraintScope(requested_to_representative, groups)
