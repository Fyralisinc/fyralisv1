"""Snapshot-correct logical Object identity for Retrieval constraints."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from fyralis.foundation import ObjectId, PrincipalContext, TenantId
from fyralis.objects import visible_identity_representatives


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
    *,
    principal: PrincipalContext,
    evidence_cutoff_sequence: int,
) -> ObjectConstraintScope:
    """Resolve only currently authorized identity paths at both frozen cutoffs."""
    requested = tuple(sorted({ObjectId(str(item)) for item in requested_ids}, key=str))
    if not requested:
        return ObjectConstraintScope()
    representatives = visible_identity_representatives(
        cursor, tenant_id, principal, requested, object_cutoff_version, evidence_cutoff_sequence
    )
    if set(representatives) != set(requested):
        raise ValueError(
            "Object constraint is absent, inaccessible, or outside the snapshot cutoff"
        )
    terminal_ids = tuple(sorted(set(representatives.values()), key=str))
    cursor.execute(
        """WITH RECURSIVE members(representative_id, object_id) AS (
            SELECT representative_id, representative_id
            FROM unnest(%s::text[]) AS representative(representative_id)
            UNION
            SELECT members.representative_id, merge.source_object_id
            FROM members JOIN objects.object_merges AS merge
              ON merge.tenant_id=%s AND merge.target_object_id=members.object_id
             AND merge.object_registry_version<=%s
        ) SELECT DISTINCT object_id FROM members ORDER BY object_id""",
        ([str(item) for item in terminal_ids], str(tenant_id), object_cutoff_version),
    )
    members = tuple(ObjectId(row["object_id"]) for row in cursor.fetchall())
    member_representatives = visible_identity_representatives(
        cursor, tenant_id, principal, members, object_cutoff_version, evidence_cutoff_sequence
    )
    return ObjectConstraintScope(
        requested_to_representative=tuple((item, representatives[item]) for item in requested),
        groups=tuple(
            ObjectConstraintGroup(
                representative,
                tuple(
                    member
                    for member in members
                    if member_representatives.get(member) == representative
                ),
            )
            for representative in terminal_ids
        ),
    )
