"""Authorized identity labels for current State and retrieval projections.

Raw registry names and saved receipts remain historical. Never expose those raw
names merely because a later native observation makes the identity readable.
"""

from typing import Any

from fyralis.foundation import ObjectId, PrincipalContext, TenantId


def visible_identity_ids(
    cursor: Any,
    tenant_id: TenantId,
    object_ids: tuple[ObjectId, ...],
    principal: PrincipalContext,
    *,
    cutoff: int | None = None,
) -> frozenset[ObjectId]:
    """Exact current identity access, without materializing names or Object bodies."""
    if principal.tenant_id != tenant_id or not object_ids:
        return frozenset()
    cursor.execute(
        "SELECT object_id FROM objects.visible_identity_ids(%s,%s,%s,%s::text[]) visible(object_id)"
        + (
            " JOIN objects.objects registered USING (object_id)"
            " WHERE registered.tenant_id=%s AND registered.created_registry_version<=%s"
            if cutoff is not None
            else ""
        ),
        (
            str(tenant_id),
            list(map(str, object_ids)),
            str(principal.principal_id),
            sorted(principal.compartments),
            *((str(tenant_id), cutoff) if cutoff is not None else ()),
        ),
    )
    return frozenset(ObjectId(row["object_id"]) for row in cursor.fetchall())


def visible_identity_rows(
    cursor: Any,
    rows: list[Any],
    tenant_id: TenantId,
    principal: PrincipalContext,
    evidence_cutoff: int | None = None,
    *,
    alias_field: str = "aliases",
) -> list[Any]:
    if not rows or principal.tenant_id != tenant_id:
        return []
    cursor.execute(
        "SELECT object_id,objects.native_identity_display_name(tenant_id,object_id,%s,%s,%s) "
        "AS name FROM objects.objects WHERE tenant_id=%s AND object_id=ANY(%s) "
        "AND objects.identity_visible(tenant_id,object_id,%s,%s)",
        (
            str(principal.principal_id),
            sorted(principal.compartments),
            evidence_cutoff,
            str(tenant_id),
            [row["object_id"] for row in rows],
            str(principal.principal_id),
            sorted(principal.compartments),
        ),
    )
    names = {row["object_id"]: row["name"] for row in cursor.fetchall() if row["name"]}
    cursor.execute(
        "SELECT object_id,alias FROM objects.object_aliases a WHERE tenant_id=%s "
        "AND object_id=ANY(%s) AND objects.identity_alias_visible(tenant_id,object_id,"
        "normalized_alias,%s,%s) AND (%s::bigint IS NULL OR NOT EXISTS ("
        "SELECT 1 FROM objects.native_identity_support n WHERE n.tenant_id=a.tenant_id "
        "AND n.object_id=a.object_id AND n.fact_kind='alias' AND n.fact_key=a.normalized_alias) "
        "OR objects.native_identity_fact_visible(tenant_id,object_id,'alias',normalized_alias,"
        "%s,%s,%s))",
        (
            str(tenant_id),
            list(names),
            str(principal.principal_id),
            sorted(principal.compartments),
            evidence_cutoff,
            str(principal.principal_id),
            sorted(principal.compartments),
            evidence_cutoff,
        ),
    )
    aliases = {(row["object_id"], row["alias"]) for row in cursor.fetchall()}
    return [
        {
            **row,
            "canonical_name": names[row["object_id"]],
            alias_field: tuple(
                alias
                for alias in (row.get(alias_field) or ())
                if (row["object_id"], alias) in aliases
            ),
        }
        for row in rows
        if row["object_id"] in names
    ]
