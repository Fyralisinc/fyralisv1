"""Authorized current identity families; immutable records keep their original IDs.

A merge changes identity lookup, not the owner or access scope of a persisted record.
Readers may discover each family's original records, but must authorize every identity
on the path separately. This never transfers operational grants or rewrites history.
"""

from typing import Any

from fyralis.foundation import ObjectId, PrincipalContext, TenantId


def visible_identity_representatives(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    object_ids: tuple[ObjectId, ...],
    cutoff: int | None = None,
    evidence_cutoff: int | None = None,
) -> dict[ObjectId, ObjectId]:
    """Map exact IDs only when the complete snapshot lineage is currently readable."""
    if principal.tenant_id != tenant_id or not object_ids:
        return {}
    cursor.execute(
        """WITH RECURSIVE paths(original_id,object_id,path,corrections_visible) AS (
          SELECT object_id,object_id,ARRAY[object_id],true
          FROM objects.objects WHERE tenant_id=%s AND object_id=ANY(%s::text[])
            AND (%s::bigint IS NULL OR created_registry_version<=%s)
          UNION ALL
          SELECT p.original_id,m.target_object_id,p.path || m.target_object_id,
            p.corrections_visible AND (
              m.correction_support IS NULL OR objects.identity_support_visible(
                o.tenant_id,ARRAY[m.correction_support->>'evidence_id'],%s,%s::text[]))
          FROM paths p JOIN objects.object_merges m ON m.tenant_id=%s
            AND m.source_object_id=p.object_id
            AND (%s::bigint IS NULL OR m.object_registry_version<=%s)
            AND (m.correction_support IS NULL OR %s::bigint IS NULL OR EXISTS (
              SELECT 1 FROM evidence.items e WHERE e.tenant_id=m.tenant_id
                AND e.evidence_id=m.correction_support->>'evidence_id'
                AND e.evidence_sequence<=%s))
          JOIN objects.objects o ON o.tenant_id=m.tenant_id AND o.object_id=m.target_object_id
            AND (%s::bigint IS NULL OR o.created_registry_version<=%s)
          WHERE NOT m.target_object_id=ANY(p.path)
        ), hidden AS MATERIALIZED (
          SELECT DISTINCT object_id FROM paths
          EXCEPT SELECT objects.visible_identity_ids(
            %s,ARRAY(SELECT DISTINCT object_id FROM paths),%s,%s::text[])
        )
        SELECT original_id,object_id FROM paths p WHERE corrections_visible AND NOT EXISTS (
          SELECT 1 FROM unnest(p.path) AS ancestor(id) JOIN hidden ON hidden.object_id=ancestor.id
        ) AND NOT EXISTS (
          SELECT 1 FROM objects.object_merges m WHERE m.tenant_id=%s
            AND m.source_object_id=p.object_id
            AND (%s::bigint IS NULL OR m.object_registry_version<=%s)
            AND (m.correction_support IS NULL OR %s::bigint IS NULL OR EXISTS (
              SELECT 1 FROM evidence.items e WHERE e.tenant_id=m.tenant_id
                AND e.evidence_id=m.correction_support->>'evidence_id'
                AND e.evidence_sequence<=%s)))""",
        (
            str(tenant_id),
            list(object_ids),
            cutoff,
            cutoff,
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant_id),
            cutoff,
            cutoff,
            evidence_cutoff,
            evidence_cutoff,
            cutoff,
            cutoff,
            str(tenant_id),
            str(principal.principal_id),
            sorted(principal.compartments),
            str(tenant_id),
            cutoff,
            cutoff,
            evidence_cutoff,
            evidence_cutoff,
        ),
    )
    return {ObjectId(row["original_id"]): ObjectId(row["object_id"]) for row in cursor.fetchall()}


def visible_identity_family_members(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    object_ids: tuple[ObjectId, ...],
    cutoff: int | None = None,
    evidence_cutoff: int | None = None,
) -> tuple[ObjectId, ...]:
    """Expand readable requested identities to readable origins, without unioning access."""
    return _visible_identity_families(
        cursor, tenant_id, principal, object_ids, cutoff, evidence_cutoff
    )[0]


def _visible_identity_families(
    cursor: Any,
    tenant_id: TenantId,
    principal: PrincipalContext,
    object_ids: tuple[ObjectId, ...],
    cutoff: int | None = None,
    evidence_cutoff: int | None = None,
) -> tuple[tuple[ObjectId, ...], dict[ObjectId, ObjectId]]:
    """Recall raw connected IDs once, then authorize their exact union once.

    Raw merge edges nominate only IDs. The existing representative reader still
    validates every origin, intermediate identity and correction support against
    current access and both cutoffs. Only families of readable requested IDs return;
    an inaccessible requested origin never inherits its representative's access.
    The returned map is owned by this read, not an authorization cache.
    """
    if principal.tenant_id != tenant_id or not object_ids:
        return (), {}
    cursor.execute(
        """WITH RECURSIVE family(object_id) AS (
          SELECT unnest(%s::text[]) UNION
          SELECT CASE WHEN m.source_object_id=f.object_id THEN m.target_object_id
                      ELSE m.source_object_id END
          FROM objects.object_merges m JOIN family f
            ON m.target_object_id=f.object_id OR m.source_object_id=f.object_id
          WHERE m.tenant_id=%s
              AND (%s::bigint IS NULL OR m.object_registry_version<=%s)
        ) SELECT object_id FROM family ORDER BY object_id""",
        (list(object_ids), str(tenant_id), cutoff, cutoff),
    )
    members = tuple(ObjectId(row["object_id"]) for row in cursor.fetchall())
    visible = visible_identity_representatives(
        cursor, tenant_id, principal, members, cutoff, evidence_cutoff
    )
    requested_representatives = {visible[item] for item in object_ids if item in visible}
    selected = tuple(item for item in members if visible.get(item) in requested_representatives)
    return selected, {item: visible[item] for item in selected}
