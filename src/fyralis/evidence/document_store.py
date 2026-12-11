from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Any, Protocol, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.evidence.document_payload import (
    document_entitlement_digest,
    document_entitlement_state_digest,
    document_manifest_digest,
    document_request_digest,
    document_route_event_id,
)
from fyralis.evidence.document_types import (
    DocumentChangeKind,
    DocumentCitationMetadata,
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    DocumentHeadLineage,
    DocumentIngestReceipt,
    DocumentManifest,
    DocumentManifestSection,
    DocumentRouteEvent,
    DocumentRouteMember,
    DocumentRouteStatus,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.evidence.errors import (
    DocumentCommandConflict,
    DocumentHeadConflict,
    DocumentOutboxClaimConflict,
    DocumentRevisionConflict,
    SourceDescriptorNotFound,
)
from fyralis.evidence.payload import evidence_id_for, route_event_id, stable_payload_digest
from fyralis.evidence.types import (
    Evidence,
    EvidenceCandidate,
    EvidenceKind,
    RevisionCapability,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    EvidenceId,
    PrincipalContext,
    SourceInstanceId,
    TenantId,
)

ConnectionFactory = Callable[[], AbstractContextManager[Connection[Any]]]


class FaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


def verify_current_document_revision(
    connect: ConnectionFactory,
    revision: NormalizedDocumentRevision,
) -> DocumentIngestReceipt | None:
    """Verify semantic identity for an independent current-policy reattestation.

    Does not change immutable content, its access history, the document head or entitlement.
    A caller must separately prove and commit its current mutable source authorization.
    """
    occurrence = revision.occurrence
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        _advisory_lock(
            cursor,
            f"document:{occurrence.tenant_id}:{occurrence.source_instance_id}:{occurrence.document_key}",
        )
        stored = _load_revision_row(cursor, revision)
        if stored is None:
            return None
        head = _load_document_head_for_update(cursor, revision)
        if head is None or head["current_revision_key"] != occurrence.revision_key:
            raise DocumentHeadConflict(
                "policy reattestation requires the exact current document revision"
            )
        expected = {
            "revision_order": occurrence.revision_order,
            "title": occurrence.title,
            "source_locator": occurrence.source_locator,
            "mime_type": occurrence.mime_type,
            "source_created_at": occurrence.source_created_at,
            "source_updated_at": occurrence.source_updated_at,
            "author_locator": occurrence.author_locator,
            "raw_content_digest": occurrence.raw_content_digest,
            "normalized_content_digest": revision.normalized_content_digest,
            "normalizer_policy_id": revision.normalizer_policy_id,
            "normalizer_policy_digest": revision.normalizer_policy_digest,
            "manifest_digest": document_manifest_digest(revision),
            "is_deleted": occurrence.is_deleted,
        }
        if any(stored[name] != value for name, value in expected.items()):
            raise DocumentRevisionConflict(
                "document policy reattestation changed immutable semantic content"
            )
        original = _load_original_revision_receipt(cursor, revision)
        if original is None:
            raise RuntimeError("verified document revision lacks its original receipt")
        return _ingest_receipt_from_row(cursor, original)


def append_document_revision(
    connect: ConnectionFactory,
    clock: Clock,
    fault_injector: FaultInjector | None,
    revision: NormalizedDocumentRevision,
    command_id: str,
) -> DocumentIngestReceipt:
    if not command_id.strip():
        raise ValueError("command_id cannot be blank")
    occurrence = revision.occurrence
    request_digest = document_request_digest(revision)
    preliminary_manifest_digest = document_manifest_digest(revision)
    now = clock.now()
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        _advisory_lock(
            cursor,
            f"document:{occurrence.tenant_id}:{occurrence.source_instance_id}:"
            f"{occurrence.document_key}",
        )
        receipt = _load_ingest_receipt(cursor, occurrence.tenant_id, command_id)
        if receipt is not None:
            if receipt["request_digest"] != request_digest:
                raise DocumentCommandConflict("document command replay changed its payload")
            return _ingest_receipt_from_row(cursor, receipt)
        existing_revision = _load_revision_row(cursor, revision)
        if existing_revision is not None:
            original = _load_original_revision_receipt(cursor, revision)
            if original is None:
                raise RuntimeError("document revision exists without an ingest receipt")
            if original["request_digest"] != request_digest:
                raise DocumentRevisionConflict("document revision replay changed immutable payload")
            duplicate = dict(original)
            duplicate["command_id"] = command_id
            duplicate["request_digest"] = request_digest
            duplicate["committed_at"] = now
            _insert_ingest_receipt_row(cursor, duplicate)
            _hit(fault_injector, "after_document_duplicate_receipt")
            return _ingest_receipt_from_row(cursor, duplicate)

        descriptor = _document_descriptor(cursor, revision)
        head = _load_document_head_for_update(cursor, revision)
        _validate_document_transition(cursor, revision, head)
        prior_rows = _load_prior_manifest_rows(cursor, revision, head)
        current_keys = {section.section_key for section in revision.sections}
        expected_removed = tuple(key for key in prior_rows if key not in current_keys)
        if set(revision.removed_prior_section_keys) != set(expected_removed):
            raise DocumentHeadConflict(
                "normalized removed-section set does not match the active prior manifest"
            )

        entitlement_version = _ensure_entitlement(
            cursor,
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.entitlement,
            active=occurrence.entitlement.capability.value != "unavailable",
            now=now,
            fault_injector=fault_injector,
        )
        generation = 1 if head is None else int(head["generation"]) + 1
        catalog_version = _next_catalog_version(cursor, occurrence.tenant_id)
        _hit(fault_injector, "after_document_catalog_increment")

        cursor.execute(
            """
            INSERT INTO evidence.document_revisions (
                tenant_id, source_instance_id, document_key, revision_key,
                predecessor_revision_key, revision_order, title, source_locator, mime_type,
                source_created_at, source_updated_at, author_locator, raw_content_digest,
                normalized_content_digest, normalizer_policy_id, normalizer_policy_digest,
                manifest_digest, section_count, normalized_character_count, is_deleted, recorded_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s
            )
            """,
            (
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                occurrence.document_key,
                occurrence.revision_key,
                occurrence.predecessor_revision_key,
                occurrence.revision_order,
                occurrence.title,
                occurrence.source_locator,
                occurrence.mime_type,
                occurrence.source_created_at,
                occurrence.source_updated_at,
                occurrence.author_locator,
                occurrence.raw_content_digest,
                revision.normalized_content_digest,
                revision.normalizer_policy_id,
                revision.normalizer_policy_digest,
                preliminary_manifest_digest,
                len(revision.sections),
                sum(len(section.content) for section in revision.sections),
                occurrence.is_deleted,
                now,
            ),
        )
        _hit(fault_injector, "after_document_revision_insert")
        if occurrence.attributes:
            cursor.executemany(
                """
                INSERT INTO evidence.document_revision_attributes (
                    tenant_id, source_instance_id, document_key, revision_key,
                    attribute_key, attribute_value
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    (
                        str(occurrence.tenant_id),
                        str(occurrence.source_instance_id),
                        occurrence.document_key,
                        occurrence.revision_key,
                        key,
                        value,
                    )
                    for key, value in occurrence.attributes
                ),
            )
        _hit(fault_injector, "after_document_revision_attributes")

        inserted: list[Evidence] = []
        active_rows: list[tuple[Any, ...]] = []
        route_members: list[DocumentRouteMember] = []
        unchanged = 0
        moved = 0
        added = 0
        changed = 0
        for section in revision.sections:
            prior = prior_rows.get(section.section_key)
            if prior is not None and prior["content_digest"] == section.content_digest:
                evidence_id = EvidenceId(prior["evidence_id"])
                change_kind = (
                    DocumentChangeKind.UNCHANGED
                    if int(prior["ordinal"]) == section.ordinal
                    else DocumentChangeKind.MOVED
                )
                if change_kind == DocumentChangeKind.UNCHANGED:
                    unchanged += 1
                else:
                    moved += 1
            else:
                predecessor_evidence_id = (
                    None if prior is None else EvidenceId(prior["evidence_id"])
                )
                evidence = _insert_section_evidence(
                    cursor,
                    revision,
                    section,
                    descriptor_version=int(descriptor["descriptor_version"]),
                    revision_capability=RevisionCapability(descriptor["revision_capability"]),
                    predecessor_evidence_id=predecessor_evidence_id,
                    now=now,
                    fault_injector=fault_injector,
                )
                inserted.append(evidence)
                evidence_id = evidence.evidence_id
                if prior is None:
                    change_kind = DocumentChangeKind.ADDED
                    added += 1
                    route_members.append(
                        DocumentRouteMember(
                            ordinal=len(route_members) + 1,
                            change_kind=change_kind,
                            section_key=section.section_key,
                            new_evidence_id=evidence_id,
                        )
                    )
                else:
                    change_kind = DocumentChangeKind.CHANGED
                    changed += 1
                    route_members.append(
                        DocumentRouteMember(
                            ordinal=len(route_members) + 1,
                            change_kind=change_kind,
                            section_key=section.section_key,
                            old_evidence_id=EvidenceId(prior["evidence_id"]),
                            new_evidence_id=evidence_id,
                        )
                    )
            active_rows.append(
                (
                    str(occurrence.tenant_id),
                    str(occurrence.source_instance_id),
                    occurrence.document_key,
                    occurrence.revision_key,
                    section.section_key,
                    section.ordinal,
                    section.parent_section_key,
                    list(section.heading_path),
                    " ".join(section.heading_path),
                    section.section_kind.value,
                    str(evidence_id),
                    section.content_digest,
                    list(section.native_block_ids),
                    section.source_locator,
                    section.alignment.value,
                    change_kind.value,
                )
            )
        for key in expected_removed:
            prior = prior_rows[key]
            route_members.append(
                DocumentRouteMember(
                    ordinal=len(route_members) + 1,
                    change_kind=DocumentChangeKind.REMOVED,
                    section_key=key,
                    old_evidence_id=EvidenceId(prior["evidence_id"]),
                )
            )

        if active_rows:
            cursor.executemany(
                """
                INSERT INTO evidence.document_revision_sections (
                    tenant_id, source_instance_id, document_key, revision_key, section_key,
                    ordinal, parent_section_key, heading_path, heading_text, section_kind,
                    evidence_id, content_digest, native_block_ids, source_locator, alignment,
                    change_kind
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                active_rows,
            )
        _hit(fault_injector, "after_document_manifest_insert")

        is_active = not occurrence.is_deleted
        cursor.execute(
            """
            INSERT INTO evidence.document_head_transitions (
                tenant_id, source_instance_id, document_key, generation, catalog_version,
                revision_key, is_active, recorded_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                occurrence.document_key,
                generation,
                catalog_version,
                occurrence.revision_key,
                is_active,
                now,
            ),
        )
        _hit(fault_injector, "after_document_head_transition")
        cursor.execute(
            """
            INSERT INTO evidence.document_heads (
                tenant_id, source_instance_id, document_key, current_revision_key, generation,
                catalog_version, entitlement_version, is_active, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, source_instance_id, document_key) DO UPDATE
            SET current_revision_key = EXCLUDED.current_revision_key,
                generation = EXCLUDED.generation,
                catalog_version = EXCLUDED.catalog_version,
                entitlement_version = EXCLUDED.entitlement_version,
                is_active = EXCLUDED.is_active,
                updated_at = EXCLUDED.updated_at
            """,
            (
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                occurrence.document_key,
                occurrence.revision_key,
                generation,
                catalog_version,
                entitlement_version,
                is_active,
                now,
            ),
        )
        _hit(fault_injector, "after_document_head_update")

        route_event_id: str | None = None
        if route_members:
            route_event_id = document_route_event_id(
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                occurrence.document_key,
                occurrence.revision_key,
                preliminary_manifest_digest,
            )
            _insert_document_route(
                cursor,
                revision,
                generation,
                preliminary_manifest_digest,
                entitlement_version,
                route_event_id,
                tuple(route_members),
                now,
            )
            _hit(fault_injector, "after_document_route_insert")

        receipt_values: dict[str, Any] = {
            "tenant_id": str(occurrence.tenant_id),
            "command_id": command_id,
            "request_digest": request_digest,
            "source_instance_id": str(occurrence.source_instance_id),
            "document_key": occurrence.document_key,
            "revision_key": occurrence.revision_key,
            "manifest_digest": preliminary_manifest_digest,
            "generation": generation,
            "catalog_version": catalog_version,
            "entitlement_version": entitlement_version,
            "section_count": len(revision.sections),
            "inserted_evidence_ids": [str(item.evidence_id) for item in inserted],
            "unchanged_sections": unchanged,
            "moved_sections": moved,
            "added_sections": added,
            "changed_sections": changed,
            "removed_sections": len(expected_removed),
            "route_event_id": route_event_id,
            "committed_at": now,
        }
        _insert_ingest_receipt_row(cursor, receipt_values)
        _hit(fault_injector, "after_document_receipt_insert")
        return _ingest_receipt_from_values(receipt_values, tuple(inserted))


def append_document_entitlement(
    connect: ConnectionFactory,
    clock: Clock,
    fault_injector: FaultInjector | None,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    entitlement: DocumentEntitlement,
    command_id: str,
    *,
    legacy_command_id: str | None = None,
) -> DocumentEntitlementReceipt:
    receipt = _append_document_entitlement(
        connect,
        clock,
        fault_injector,
        tenant_id,
        source_instance_id,
        document_key,
        entitlement,
        command_id,
        required_current_attribute=None,
        legacy_command_id=legacy_command_id,
    )
    if receipt is None:
        raise RuntimeError("unconditional document entitlement was not applied")
    return receipt


def append_document_entitlement_if_current_attribute(
    connect: ConnectionFactory,
    clock: Clock,
    fault_injector: FaultInjector | None,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    entitlement: DocumentEntitlement,
    command_id: str,
    *,
    attribute_key: str,
    attribute_value: str,
) -> DocumentEntitlementReceipt | None:
    if not attribute_key.strip() or not attribute_value.strip():
        raise ValueError("required current document attribute cannot be blank")
    return _append_document_entitlement(
        connect,
        clock,
        fault_injector,
        tenant_id,
        source_instance_id,
        document_key,
        entitlement,
        command_id,
        required_current_attribute=(attribute_key, attribute_value),
    )


def _append_document_entitlement(
    connect: ConnectionFactory,
    clock: Clock,
    fault_injector: FaultInjector | None,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    entitlement: DocumentEntitlement,
    command_id: str,
    *,
    required_current_attribute: tuple[str, str] | None,
    legacy_command_id: str | None = None,
) -> DocumentEntitlementReceipt | None:
    if not command_id.strip() or not document_key.strip():
        raise ValueError("document entitlement command and key cannot be blank")
    active = entitlement.capability.value != "unavailable"
    request_digest = document_entitlement_digest(
        str(tenant_id),
        str(source_instance_id),
        document_key,
        entitlement,
        active=active,
    )
    now = clock.now()
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        _advisory_lock(
            cursor,
            f"document:{tenant_id}:{source_instance_id}:{document_key}",
        )
        cursor.execute(
            """
            SELECT * FROM evidence.document_entitlement_receipts
            WHERE tenant_id = %s AND command_id = %s
            """,
            (str(tenant_id), command_id),
        )
        existing = cursor.fetchone()
        if existing is None and legacy_command_id is not None:
            # The old connector command omitted the source namespace. Its immutable
            # receipt is a replay basis only when it names this exact source/document.
            cursor.execute(
                "SELECT * FROM evidence.document_entitlement_receipts "
                "WHERE tenant_id=%s AND command_id=%s AND source_instance_id=%s "
                "AND document_key=%s",
                (str(tenant_id), legacy_command_id, str(source_instance_id), document_key),
            )
            existing = cursor.fetchone()
        if existing is not None:
            same_target = (
                existing["source_instance_id"] == str(source_instance_id)
                and existing["document_key"] == document_key
            )
            legacy_digest = document_entitlement_state_digest(entitlement, active=active)
            if not same_target or existing["request_digest"] not in {
                request_digest,
                legacy_digest,
            }:
                raise DocumentCommandConflict("entitlement command replay changed its payload")
            if existing["command_id"] != command_id:
                # Alias the original effect, not the current entitlement state. An old
                # observation replay must not undo a later revocation or grant.
                existing = dict(existing) | {
                    "command_id": command_id,
                    "request_digest": request_digest,
                    "committed_at": now,
                }
                cursor.execute(
                    "INSERT INTO evidence.document_entitlement_receipts "
                    "(tenant_id,command_id,request_digest,source_instance_id,document_key,"
                    "entitlement_version,changed,committed_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    tuple(
                        existing[key]
                        for key in (
                            "tenant_id",
                            "command_id",
                            "request_digest",
                            "source_instance_id",
                            "document_key",
                            "entitlement_version",
                            "changed",
                            "committed_at",
                        )
                    ),
                )
                _hit(fault_injector, "after_document_entitlement_receipt")
            return _entitlement_receipt_from_row(existing)
        cursor.execute(
            """
            SELECT current_revision_key FROM evidence.document_heads
            WHERE tenant_id = %s AND source_instance_id = %s AND document_key = %s
            FOR UPDATE
            """,
            (str(tenant_id), str(source_instance_id), document_key),
        )
        head = cursor.fetchone()
        if head is None:
            raise DocumentHeadConflict("cannot update entitlement for an unknown document")
        if required_current_attribute is not None:
            cursor.execute(
                """
                SELECT 1
                FROM evidence.document_revision_attributes
                WHERE tenant_id = %s
                  AND source_instance_id = %s
                  AND document_key = %s
                  AND revision_key = %s
                  AND attribute_key = %s
                  AND attribute_value = %s
                """,
                (
                    str(tenant_id),
                    str(source_instance_id),
                    document_key,
                    head["current_revision_key"],
                    required_current_attribute[0],
                    required_current_attribute[1],
                ),
            )
            if cursor.fetchone() is None:
                return None
        version, changed = _advance_entitlement_observation(
            cursor,
            tenant_id,
            source_instance_id,
            document_key,
            entitlement,
            active=active,
            now=now,
            fault_injector=fault_injector,
        )
        if changed:
            cursor.execute(
                """
                UPDATE evidence.document_heads
                SET entitlement_version = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND document_key = %s
                """,
                (version, now, str(tenant_id), str(source_instance_id), document_key),
            )
            _hit(fault_injector, "after_document_entitlement_head_update")
        cursor.execute(
            """
            INSERT INTO evidence.document_entitlement_receipts (
                tenant_id, command_id, request_digest, source_instance_id, document_key,
                entitlement_version, changed, committed_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                str(tenant_id),
                command_id,
                request_digest,
                str(source_instance_id),
                document_key,
                version,
                changed,
                now,
            ),
        )
        _hit(fault_injector, "after_document_entitlement_receipt")
        return DocumentEntitlementReceipt(
            command_id=command_id,
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            document_key=document_key,
            request_digest=request_digest,
            entitlement_version=version,
            changed=changed,
            committed_at=now,
        )


def get_document_manifest(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    principal: PrincipalContext,
    *,
    revision_key: str | None = None,
) -> DocumentManifest | None:
    if principal.tenant_id != tenant_id:
        return None
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        if revision_key is None:
            cursor.execute(
                """
                SELECT head.*, revision.title, revision.source_locator
                FROM evidence.document_heads AS head
                JOIN evidence.document_revisions AS revision
                  ON revision.tenant_id = head.tenant_id
                 AND revision.source_instance_id = head.source_instance_id
                 AND revision.document_key = head.document_key
                 AND revision.revision_key = head.current_revision_key
                WHERE head.tenant_id = %s
                  AND head.source_instance_id = %s
                  AND head.document_key = %s
                """,
                (str(tenant_id), str(source_instance_id), document_key),
            )
        else:
            cursor.execute(
                """
                SELECT revision.tenant_id, revision.source_instance_id, revision.document_key,
                       revision.revision_key AS current_revision_key, revision.title,
                       revision.source_locator, transition.generation, transition.catalog_version,
                       entitlement.entitlement_version, transition.is_active
                FROM evidence.document_revisions AS revision
                JOIN evidence.document_head_transitions AS transition
                  ON transition.tenant_id = revision.tenant_id
                 AND transition.source_instance_id = revision.source_instance_id
                 AND transition.document_key = revision.document_key
                 AND transition.revision_key = revision.revision_key
                JOIN evidence.document_entitlement_heads AS entitlement
                  ON entitlement.tenant_id = revision.tenant_id
                 AND entitlement.source_instance_id = revision.source_instance_id
                 AND entitlement.document_key = revision.document_key
                WHERE revision.tenant_id = %s
                  AND revision.source_instance_id = %s
                  AND revision.document_key = %s
                  AND revision.revision_key = %s
                """,
                (str(tenant_id), str(source_instance_id), document_key, revision_key),
            )
        head = cursor.fetchone()
        if head is None:
            return None
        cursor.execute(
            """
            SELECT section.*
            FROM evidence.document_revision_sections AS section
            WHERE section.tenant_id = %s
              AND section.source_instance_id = %s
              AND section.document_key = %s
              AND section.revision_key = %s
            ORDER BY section.ordinal
            """,
            (
                str(tenant_id),
                str(source_instance_id),
                document_key,
                head["current_revision_key"],
            ),
        )
        section_rows = cursor.fetchall()
        if section_rows and revision_key is None:
            cursor.execute(
                """
                SELECT bool_and(
                    item.access_compartments <@ %s::text[]
                    AND evidence.current_document_evidence_visible(
                        %s, section.evidence_id, %s, %s::text[]
                    )
                ) AS visible
                FROM evidence.document_revision_sections AS section
                JOIN evidence.items AS item
                  ON item.tenant_id = section.tenant_id
                 AND item.evidence_id = section.evidence_id
                WHERE section.tenant_id = %s
                  AND section.source_instance_id = %s
                  AND section.document_key = %s
                  AND section.revision_key = %s
                """,
                (
                    sorted(principal.compartments),
                    str(tenant_id),
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    str(tenant_id),
                    str(source_instance_id),
                    document_key,
                    head["current_revision_key"],
                ),
            )
            visibility = cursor.fetchone()
            if visibility is None or not visibility["visible"]:
                return None
        elif section_rows:
            cursor.execute(
                """
                SELECT entitlement.is_active
                   AND (
                       entitlement.tenant_visible
                       OR EXISTS (
                           SELECT 1
                           FROM evidence.document_entitlement_acl_entries AS acl
                           WHERE acl.tenant_id = entitlement.tenant_id
                             AND acl.source_instance_id = entitlement.source_instance_id
                             AND acl.document_key = entitlement.document_key
                             AND acl.entitlement_version = entitlement.entitlement_version
                             AND (
                                 (acl.entry_kind = 'principal' AND acl.entry_value = %s)
                                 OR (acl.entry_kind = 'group' AND acl.entry_value = ANY(%s::text[]))
                             )
                       )
                   )
                   AND NOT EXISTS (
                       SELECT 1
                       FROM evidence.document_revision_sections AS section
                       JOIN evidence.items AS item
                         ON item.tenant_id = section.tenant_id
                        AND item.evidence_id = section.evidence_id
                       WHERE section.tenant_id = entitlement.tenant_id
                         AND section.source_instance_id = entitlement.source_instance_id
                         AND section.document_key = entitlement.document_key
                         AND section.revision_key = %s
                         AND NOT (item.access_compartments <@ %s::text[])
                   ) AS visible
                FROM evidence.document_entitlement_heads AS entitlement
                WHERE entitlement.tenant_id = %s
                  AND entitlement.source_instance_id = %s
                  AND entitlement.document_key = %s
                """,
                (
                    str(principal.principal_id),
                    sorted(principal.compartments),
                    head["current_revision_key"],
                    sorted(principal.compartments),
                    str(tenant_id),
                    str(source_instance_id),
                    document_key,
                ),
            )
            visibility = cursor.fetchone()
            if visibility is None or not visibility["visible"]:
                return None
        elif not head["is_active"]:
            return None
        return DocumentManifest(
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            document_key=document_key,
            revision_key=head["current_revision_key"],
            title=head["title"],
            source_locator=head["source_locator"],
            generation=int(head["generation"]),
            catalog_version=int(head["catalog_version"]),
            entitlement_version=int(head["entitlement_version"]),
            is_active=bool(head["is_active"]),
            sections=tuple(_manifest_section_from_row(row) for row in section_rows),
        )


def prior_document_sections(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    revision_key: str | None,
) -> tuple[PriorDocumentSection, ...]:
    """Read only predecessor alignment metadata needed by a trusted connector runner."""

    if revision_key is None:
        return ()
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT section.*
            FROM evidence.document_revision_sections AS section
            WHERE section.tenant_id = %s
              AND section.source_instance_id = %s
              AND section.document_key = %s
              AND section.revision_key = %s
            ORDER BY section.ordinal
            """,
            (str(tenant_id), str(source_instance_id), document_key, revision_key),
        )
        return tuple(
            PriorDocumentSection(
                section_key=row["section_key"],
                ordinal=int(row["ordinal"]),
                heading_path=tuple(row["heading_path"]),
                content_digest=row["content_digest"],
                native_block_ids=tuple(row["native_block_ids"]),
                evidence_id=EvidenceId(row["evidence_id"]),
            )
            for row in cursor.fetchall()
        )


def current_document_lineage(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
) -> DocumentHeadLineage | None:
    """Read only the current revision linkage needed by a trusted document writer."""

    if not document_key.strip():
        raise ValueError("document key cannot be blank")
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT head.current_revision_key, revision.predecessor_revision_key
            FROM evidence.document_heads AS head
            JOIN evidence.document_revisions AS revision
              ON revision.tenant_id = head.tenant_id
             AND revision.source_instance_id = head.source_instance_id
             AND revision.document_key = head.document_key
             AND revision.revision_key = head.current_revision_key
            WHERE head.tenant_id = %s AND head.source_instance_id = %s
              AND head.document_key = %s
            """,
            (str(tenant_id), str(source_instance_id), document_key),
        )
        row = cursor.fetchone()
    if row is None:
        return None
    return DocumentHeadLineage(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        document_key=document_key,
        current_revision_key=str(row["current_revision_key"]),
        predecessor_revision_key=(
            str(row["predecessor_revision_key"])
            if row["predecessor_revision_key"] is not None
            else None
        ),
    )


def current_document_keys_by_attribute(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    attribute_key: str,
    attribute_value: str,
) -> tuple[str, ...]:
    """Return documents whose current immutable revision carries an exact attribute."""

    if not attribute_key.strip():
        raise ValueError("attribute_key cannot be blank")
    if not attribute_value.strip():
        raise ValueError("attribute_value cannot be blank")
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT head.document_key
            FROM evidence.document_heads AS head
            JOIN evidence.document_revision_attributes AS attribute
              ON attribute.tenant_id = head.tenant_id
             AND attribute.source_instance_id = head.source_instance_id
             AND attribute.document_key = head.document_key
             AND attribute.revision_key = head.current_revision_key
            WHERE head.tenant_id = %s
              AND head.source_instance_id = %s
              AND attribute.attribute_key = %s
              AND attribute.attribute_value = %s
            ORDER BY head.document_key
            """,
            (
                str(tenant_id),
                str(source_instance_id),
                attribute_key,
                attribute_value,
            ),
        )
        return tuple(str(row[0]) for row in cursor.fetchall())


def claim_document_outbox(
    connect: ConnectionFactory,
    clock: Clock,
    tenant_id: TenantId,
    worker_id: str,
    limit: int,
    lease_until: datetime,
    *,
    event_ids: tuple[str, ...] | None = None,
    source_instance_id: SourceInstanceId | None = None,
) -> tuple[DocumentRouteEvent, ...]:
    selected_event_ids = None if event_ids is None else list(event_ids)
    now = clock.now()
    if not worker_id.strip():
        raise ValueError("worker_id cannot be blank")
    if not 1 <= limit <= 100:
        raise ValueError("document outbox limit must be between 1 and 100")
    if lease_until.tzinfo is None or lease_until <= now:
        raise ValueError("document outbox lease must be a future aware instant")
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute(
            """
            WITH selected AS (
                SELECT tenant_id, event_id
                FROM evidence.document_route_outbox
                WHERE tenant_id = %s
                  AND (%s::text[] IS NULL OR event_id = ANY(%s::text[]))
                  AND (%s::text IS NULL OR source_instance_id=%s)
                  AND (status = 'pending' OR (status = 'processing' AND lease_until <= %s))
                  AND NOT EXISTS (
                      SELECT 1 FROM evidence.document_route_ordering_neighbors(
                          tenant_id, source_instance_id, document_key, generation
                      ) AS earlier
                      WHERE earlier.is_predecessor AND earlier.unsettled
                  )
                  AND NOT EXISTS (
                      SELECT 1 FROM evidence.document_route_members member
                      WHERE member.tenant_id=document_route_outbox.tenant_id
                        AND member.event_id=document_route_outbox.event_id
                        AND member.new_evidence_id IS NOT NULL
                        AND NOT evidence.current_native_source_authority_valid(
                            member.tenant_id,member.new_evidence_id)
                        AND NOT EXISTS (
                            SELECT 1 FROM evidence.document_heads head
                            WHERE head.tenant_id=document_route_outbox.tenant_id
                              AND head.source_instance_id=document_route_outbox.source_instance_id
                              AND head.document_key=document_route_outbox.document_key
                              AND head.current_revision_key<>document_route_outbox.revision_key
                              AND NOT EXISTS (
                                  SELECT 1 FROM evidence.document_revision_sections section
                                  WHERE section.tenant_id=head.tenant_id
                                    AND section.source_instance_id=head.source_instance_id
                                    AND section.document_key=head.document_key
                                    AND section.revision_key=head.current_revision_key
                                    AND section.evidence_id=member.new_evidence_id
                              )
                        )
                  )
                ORDER BY created_at, event_id
                FOR UPDATE SKIP LOCKED
                LIMIT %s
            )
            UPDATE evidence.document_route_outbox AS outbox
            SET status = 'processing', attempts = outbox.attempts + 1,
                lease_until = %s, claimed_by = %s
            FROM selected
            WHERE outbox.tenant_id = selected.tenant_id
              AND outbox.event_id = selected.event_id
            RETURNING outbox.*
            """,
            (
                str(tenant_id),
                selected_event_ids,
                selected_event_ids,
                source_instance_id,
                source_instance_id,
                now,
                limit,
                lease_until,
                worker_id,
            ),
        )
        rows = sorted(cursor.fetchall(), key=lambda item: (item["created_at"], item["event_id"]))
        return tuple(_document_route_from_row(cursor, row) for row in rows)


def acknowledge_document_outbox(
    connect: ConnectionFactory,
    clock: Clock,
    tenant_id: TenantId,
    event_id: str,
    worker_id: str,
) -> None:
    with (
        connect() as connection,
        connection.transaction(),
        connection.cursor(row_factory=dict_row) as cursor,
    ):
        cursor.execute(
            """
            SELECT * FROM evidence.document_route_outbox
            WHERE tenant_id = %s AND event_id = %s
            FOR UPDATE
            """,
            (str(tenant_id), event_id),
        )
        event = cursor.fetchone()
        now = clock.now()
        if (
            event is None
            or event["status"] != DocumentRouteStatus.PROCESSING.value
            or event["claimed_by"] != worker_id
            or event["lease_until"] is None
            or event["lease_until"] <= now
        ):
            raise DocumentOutboxClaimConflict(
                "document outbox event is not held by the acknowledging worker"
            )
        cursor.execute(
            """
            SELECT new_evidence_id
            FROM evidence.document_route_members
            WHERE tenant_id = %s AND event_id = %s AND new_evidence_id IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM evidence.document_route_ordering_neighbors(%s,%s,%s,%s)
                  WHERE NOT is_predecessor
              )
            ORDER BY ordinal
            """,
            (
                str(tenant_id),
                event_id,
                str(tenant_id),
                event["source_instance_id"],
                event["document_key"],
                event["generation"],
            ),
        )
        members = cursor.fetchall()
        # A queued delta may mix an unchanged current section with a replaced sibling.
        # Retire only positively superseded members; authority loss on a current member
        # still rejects the entire acknowledgement, including after a successful lease.
        authorized_members = []
        for member in members:
            cursor.execute(
                """
                SELECT evidence.current_native_source_authority_valid(%s,%s) AS authorized,
                       EXISTS (
                           SELECT 1 FROM evidence.document_heads head
                           WHERE head.tenant_id=%s AND head.source_instance_id=%s
                             AND head.document_key=%s AND head.current_revision_key<>%s
                             AND NOT EXISTS (
                                 SELECT 1 FROM evidence.document_revision_sections section
                                 WHERE section.tenant_id=head.tenant_id
                                   AND section.source_instance_id=head.source_instance_id
                                   AND section.document_key=head.document_key
                                   AND section.revision_key=head.current_revision_key
                                   AND section.evidence_id=%s
                             )
                       ) AS superseded
                """,
                (
                    str(tenant_id),
                    member["new_evidence_id"],
                    str(tenant_id),
                    event["source_instance_id"],
                    event["document_key"],
                    event["revision_key"],
                    member["new_evidence_id"],
                ),
            )
            current = cursor.fetchone()
            if current is None or (not current["authorized"] and not current["superseded"]):
                raise DocumentOutboxClaimConflict(
                    "document source authority changed before release"
                )
            if current["authorized"]:
                authorized_members.append(member)
        for member in authorized_members:
            evidence_id = member["new_evidence_id"]
            semantic_route = "assimilate"
            generic_event_id = route_event_id(
                str(tenant_id),
                evidence_id,
                semantic_route,
            )
            cursor.execute(
                """
                INSERT INTO evidence.route_outbox (
                    tenant_id, event_id, evidence_id, semantic_route,
                    old_head_evidence_id, new_head_evidence_id, status, created_at
                ) VALUES (%s, %s, %s, %s, NULL, %s, 'pending', %s)
                ON CONFLICT (tenant_id, evidence_id)
                    WHERE reassessment_of_event_id IS NULL DO NOTHING
                """,
                (
                    str(tenant_id),
                    generic_event_id,
                    evidence_id,
                    semantic_route,
                    evidence_id,
                    event["created_at"],
                ),
            )
        cursor.execute(
            """
            UPDATE evidence.document_route_outbox
            SET status = 'published', published_at = %s, lease_until = NULL, claimed_by = NULL
            WHERE tenant_id = %s AND event_id = %s
              AND status = 'processing' AND claimed_by = %s
            """,
            (now, str(tenant_id), event_id, worker_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("claimed document outbox event disappeared during acknowledgement")


def current_document_versions(
    connect: ConnectionFactory,
    tenant_id: TenantId,
) -> tuple[int, int]:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT
                COALESCE((SELECT last_catalog_version
                          FROM evidence.document_catalog_versions WHERE tenant_id = %s), 0)
                    AS catalog_version,
                COALESCE((SELECT last_entitlement_version
                          FROM evidence.document_entitlement_versions WHERE tenant_id = %s), 0)
                    AS entitlement_version
            """,
            (str(tenant_id), str(tenant_id)),
        )
        row = cursor.fetchone()
        if row is None:
            return (0, 0)
        return (int(row["catalog_version"]), int(row["entitlement_version"]))


def visible_evidence_ids(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    evidence_ids: frozenset[EvidenceId],
    principal: PrincipalContext,
    *,
    catalog_version: int | None = None,
    entitlement_version: int | None = None,
) -> frozenset[EvidenceId]:
    if principal.tenant_id != tenant_id or not evidence_ids:
        return frozenset()
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        current_catalog, current_entitlement = current_document_versions(connect, tenant_id)
        selected_catalog = current_catalog if catalog_version is None else catalog_version
        selected_entitlement = (
            current_entitlement if entitlement_version is None else entitlement_version
        )
        cursor.execute(
            """
            SELECT item.evidence_id
            FROM evidence.items AS item
            WHERE item.tenant_id = %s
              AND item.evidence_id = ANY(%s::text[])
              AND item.access_compartments <@ %s::text[]
              AND evidence.document_evidence_visible_at(
                  item.tenant_id,
                  item.evidence_id,
                  %s,
                  %s::text[],
                  %s,
                  %s
              )
            """,
            (
                str(tenant_id),
                [str(item) for item in sorted(evidence_ids, key=str)],
                sorted(principal.compartments),
                str(principal.principal_id),
                sorted(principal.compartments),
                selected_catalog,
                selected_entitlement,
            ),
        )
        return frozenset(EvidenceId(row["evidence_id"]) for row in cursor.fetchall())


def document_citations(
    connect: ConnectionFactory,
    tenant_id: TenantId,
    evidence_ids: tuple[EvidenceId, ...],
    *,
    catalog_version: int,
) -> tuple[DocumentCitationMetadata, ...]:
    with connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT DISTINCT ON (section.evidence_id)
                   section.evidence_id, section.document_key, revision.title,
                   section.revision_key, section.section_key, section.ordinal,
                   section.section_kind, section.heading_path, section.source_locator,
                   head.catalog_version
            FROM evidence.document_head_transitions AS head
            JOIN evidence.document_revisions AS revision
              ON revision.tenant_id = head.tenant_id
             AND revision.source_instance_id = head.source_instance_id
             AND revision.document_key = head.document_key
             AND revision.revision_key = head.revision_key
            JOIN evidence.document_revision_sections AS section
              ON section.tenant_id = head.tenant_id
             AND section.source_instance_id = head.source_instance_id
             AND section.document_key = head.document_key
             AND section.revision_key = head.revision_key
            WHERE head.tenant_id = %s
              AND section.evidence_id = ANY(%s)
              AND head.is_active
              AND head.catalog_version = (
                  SELECT max(candidate.catalog_version)
                  FROM evidence.document_head_transitions AS candidate
                  WHERE candidate.tenant_id = head.tenant_id
                    AND candidate.source_instance_id = head.source_instance_id
                    AND candidate.document_key = head.document_key
                    AND candidate.catalog_version <= %s
              )
            ORDER BY section.evidence_id, head.catalog_version DESC
            """,
            (str(tenant_id), list(map(str, evidence_ids)), catalog_version),
        )
        from fyralis.evidence.document_types import DocumentSectionKind

        return tuple(
            DocumentCitationMetadata(
                evidence_id=EvidenceId(row["evidence_id"]),
                document_key=row["document_key"],
                document_title=row["title"],
                document_revision_key=row["revision_key"],
                section_key=row["section_key"],
                section_ordinal=row["ordinal"],
                section_kind=DocumentSectionKind(row["section_kind"]),
                heading_path=tuple(row["heading_path"]),
                source_locator=row["source_locator"],
                catalog_version=row["catalog_version"],
            )
            for row in cursor.fetchall()
        )


def _insert_section_evidence(
    cursor: Any,
    revision: NormalizedDocumentRevision,
    section: Any,
    *,
    descriptor_version: int,
    revision_capability: RevisionCapability,
    predecessor_evidence_id: EvidenceId | None,
    now: datetime,
    fault_injector: FaultInjector | None,
) -> Evidence:
    occurrence = revision.occurrence
    source_item_key = f"{occurrence.document_key}/section/{section.section_key}"
    predecessor_revision_key: str | None = None
    if predecessor_evidence_id is not None:
        cursor.execute(
            """
            SELECT revision_key FROM evidence.items
            WHERE tenant_id = %s AND evidence_id = %s
            """,
            (str(occurrence.tenant_id), str(predecessor_evidence_id)),
        )
        predecessor = cursor.fetchone()
        if predecessor is None:
            raise DocumentHeadConflict("prior section Evidence disappeared")
        predecessor_revision_key = predecessor["revision_key"]
    candidate = EvidenceCandidate(
        tenant_id=occurrence.tenant_id,
        source_instance_id=occurrence.source_instance_id,
        source_item_key=source_item_key,
        revision_key=f"{occurrence.revision_key}/{section.content_digest[:16]}",
        predecessor_revision_key=predecessor_revision_key,
        revision_order=occurrence.revision_order,
        kind=EvidenceKind.DOCUMENT,
        content=section.content,
        source_created_at=occurrence.source_created_at,
        source_updated_at=occurrence.source_updated_at,
        author_locator=occurrence.author_locator,
        source_locator=section.source_locator,
        access=occurrence.access,
        attributes=(
            ("content_digest", section.content_digest),
            ("document_key", occurrence.document_key),
            *((key, value) for key, value in occurrence.attributes if key == "native_signal_type"),
            ("normalizer_policy_id", revision.normalizer_policy_id),
            ("section_key", section.section_key),
        ),
    )
    digest = stable_payload_digest(candidate)
    evidence_id = EvidenceId(evidence_id_for(candidate))
    cursor.execute(
        """
        INSERT INTO evidence.source_items (
            tenant_id, source_instance_id, source_item_key, revision_capability, updated_at
        ) VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (tenant_id, source_instance_id, source_item_key) DO NOTHING
        """,
        (
            str(occurrence.tenant_id),
            str(occurrence.source_instance_id),
            source_item_key,
            revision_capability.value,
            now,
        ),
    )
    cursor.execute(
        """
        SELECT * FROM evidence.source_items
        WHERE tenant_id = %s AND source_instance_id = %s AND source_item_key = %s
        FOR UPDATE
        """,
        (str(occurrence.tenant_id), str(occurrence.source_instance_id), source_item_key),
    )
    source_item = cursor.fetchone()
    if source_item is None:
        raise RuntimeError("document section source item disappeared")
    current_head = source_item["current_head_evidence_id"]
    if predecessor_evidence_id is None:
        if current_head is not None:
            raise DocumentHeadConflict("new document section unexpectedly has prior Evidence")
    elif current_head != str(predecessor_evidence_id):
        raise DocumentHeadConflict("document section head differs from the active prior manifest")
    sequence = _next_evidence_sequence(cursor, occurrence.tenant_id)
    _hit(fault_injector, "after_document_evidence_sequence")
    cursor.execute(
        """
        INSERT INTO evidence.items (
            tenant_id, evidence_id, evidence_sequence, source_instance_id,
            source_descriptor_version, source_item_key, revision_key,
            predecessor_revision_key, revision_order, evidence_kind, content,
            source_created_at, source_updated_at, author_locator, source_locator,
            access_compartments, attributes, stable_payload_digest, recorded_at,
            historical_no_semantic_route
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, false
        )
        """,
        (
            str(occurrence.tenant_id),
            str(evidence_id),
            sequence,
            str(occurrence.source_instance_id),
            descriptor_version,
            source_item_key,
            candidate.revision_key,
            candidate.predecessor_revision_key,
            candidate.revision_order,
            candidate.kind.value,
            candidate.content,
            candidate.source_created_at,
            candidate.source_updated_at,
            candidate.author_locator,
            candidate.source_locator,
            sorted(candidate.access.required_compartments),
            Jsonb([list(item) for item in candidate.attributes]),
            digest,
            now,
        ),
    )
    _hit(fault_injector, "after_document_evidence_insert")
    cursor.execute(
        """
        UPDATE evidence.source_items
        SET current_head_evidence_id = %s, current_head_revision_key = %s,
            current_head_revision_order = %s, updated_at = %s
        WHERE tenant_id = %s AND source_instance_id = %s AND source_item_key = %s
        """,
        (
            str(evidence_id),
            candidate.revision_key,
            candidate.revision_order,
            now,
            str(occurrence.tenant_id),
            str(occurrence.source_instance_id),
            source_item_key,
        ),
    )
    _hit(fault_injector, "after_document_section_head_update")
    return Evidence(
        evidence_id=evidence_id,
        evidence_sequence=sequence,
        source_descriptor_version=descriptor_version,
        candidate=candidate,
        stable_payload_digest=digest,
        recorded_at=now,
        historical_no_semantic_route=False,
    )


def _ensure_entitlement(
    cursor: Any,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    entitlement: DocumentEntitlement,
    *,
    active: bool,
    now: datetime,
    fault_injector: FaultInjector | None,
) -> int:
    version, _ = _advance_entitlement_observation(
        cursor,
        tenant_id,
        source_instance_id,
        document_key,
        entitlement,
        active=active,
        now=now,
        fault_injector=fault_injector,
    )
    return version


def _advance_entitlement_observation(
    cursor: Any,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    entitlement: DocumentEntitlement,
    *,
    active: bool,
    now: datetime,
    fault_injector: FaultInjector | None,
) -> tuple[int, bool]:
    digest = document_entitlement_state_digest(entitlement, active=active)
    prior = _load_entitlement_head(cursor, tenant_id, source_instance_id, document_key)
    if prior is not None:
        prior_observed_at = cast(datetime, prior["last_observed_at"])
        if entitlement.observed_at < prior_observed_at:
            return (int(prior["entitlement_version"]), False)
        if entitlement.observed_at == prior_observed_at:
            if prior["acl_digest"] != digest:
                raise DocumentHeadConflict(
                    "entitlement payload conflicts at the current observation time"
                )
            return (int(prior["entitlement_version"]), False)
        if prior["acl_digest"] == digest:
            cursor.execute(
                """
                UPDATE evidence.document_entitlement_heads
                SET last_observed_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s AND document_key = %s
                """,
                (
                    entitlement.observed_at,
                    now,
                    str(tenant_id),
                    str(source_instance_id),
                    document_key,
                ),
            )
            _hit(fault_injector, "after_document_entitlement_watermark_update")
            return (int(prior["entitlement_version"]), False)
    version = _insert_entitlement_transition(
        cursor,
        tenant_id,
        source_instance_id,
        document_key,
        entitlement,
        active=active,
        digest=digest,
        now=now,
    )
    _hit(fault_injector, "after_document_entitlement_transition")
    return (version, True)


def _insert_entitlement_transition(
    cursor: Any,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
    entitlement: DocumentEntitlement,
    *,
    active: bool,
    digest: str,
    now: datetime,
) -> int:
    version = _next_entitlement_version(cursor, tenant_id)
    cursor.execute(
        """
        INSERT INTO evidence.document_entitlement_transitions (
            tenant_id, source_instance_id, document_key, entitlement_version, capability,
            tenant_visible, is_active, source_acl_version, acl_digest, observed_at, recorded_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            str(tenant_id),
            str(source_instance_id),
            document_key,
            version,
            entitlement.capability.value,
            entitlement.tenant_visible,
            active,
            entitlement.source_acl_version,
            digest,
            entitlement.observed_at,
            now,
        ),
    )
    entries = [
        (str(tenant_id), str(source_instance_id), document_key, version, "principal", value)
        for value in sorted(entitlement.allowed_principal_ids)
    ] + [
        (str(tenant_id), str(source_instance_id), document_key, version, "group", value)
        for value in sorted(entitlement.allowed_group_ids)
    ]
    if entries:
        cursor.executemany(
            """
            INSERT INTO evidence.document_entitlement_acl_entries (
                tenant_id, source_instance_id, document_key, entitlement_version,
                entry_kind, entry_value
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            entries,
        )
    cursor.execute(
        """
        INSERT INTO evidence.document_entitlement_heads (
            tenant_id, source_instance_id, document_key, entitlement_version, capability,
            tenant_visible, is_active, acl_digest, last_observed_at, updated_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (tenant_id, source_instance_id, document_key) DO UPDATE
        SET entitlement_version = EXCLUDED.entitlement_version,
            capability = EXCLUDED.capability,
            tenant_visible = EXCLUDED.tenant_visible,
            is_active = EXCLUDED.is_active,
            acl_digest = EXCLUDED.acl_digest,
            last_observed_at = EXCLUDED.last_observed_at,
            updated_at = EXCLUDED.updated_at
        """,
        (
            str(tenant_id),
            str(source_instance_id),
            document_key,
            version,
            entitlement.capability.value,
            entitlement.tenant_visible,
            active,
            digest,
            entitlement.observed_at,
            now,
        ),
    )
    return version


def _insert_document_route(
    cursor: Any,
    revision: NormalizedDocumentRevision,
    generation: int,
    manifest_digest: str,
    entitlement_version: int,
    event_id: str,
    members: tuple[DocumentRouteMember, ...],
    now: datetime,
) -> None:
    occurrence = revision.occurrence
    cursor.execute(
        """
        INSERT INTO evidence.document_route_outbox (
            tenant_id, event_id, source_instance_id, document_key, revision_key,
            generation, manifest_digest, entitlement_version, status, created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
        """,
        (
            str(occurrence.tenant_id),
            event_id,
            str(occurrence.source_instance_id),
            occurrence.document_key,
            occurrence.revision_key,
            generation,
            manifest_digest,
            entitlement_version,
            now,
        ),
    )
    cursor.executemany(
        """
        INSERT INTO evidence.document_route_members (
            tenant_id, event_id, ordinal, change_kind, section_key,
            old_evidence_id, new_evidence_id
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        [
            (
                str(occurrence.tenant_id),
                event_id,
                member.ordinal,
                member.change_kind.value,
                member.section_key,
                None if member.old_evidence_id is None else str(member.old_evidence_id),
                None if member.new_evidence_id is None else str(member.new_evidence_id),
            )
            for member in members
        ],
    )


def _document_route_from_row(cursor: Any, row: dict[str, Any]) -> DocumentRouteEvent:
    cursor.execute(
        """
        SELECT * FROM evidence.document_route_members
        WHERE tenant_id = %s AND event_id = %s ORDER BY ordinal
        """,
        (row["tenant_id"], row["event_id"]),
    )
    members = tuple(
        DocumentRouteMember(
            ordinal=item["ordinal"],
            change_kind=DocumentChangeKind(item["change_kind"]),
            section_key=item["section_key"],
            old_evidence_id=(
                None if item["old_evidence_id"] is None else EvidenceId(item["old_evidence_id"])
            ),
            new_evidence_id=(
                None if item["new_evidence_id"] is None else EvidenceId(item["new_evidence_id"])
            ),
        )
        for item in cursor.fetchall()
    )
    return DocumentRouteEvent(
        event_id=row["event_id"],
        tenant_id=TenantId(row["tenant_id"]),
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        document_key=row["document_key"],
        revision_key=row["revision_key"],
        generation=row["generation"],
        manifest_digest=row["manifest_digest"],
        entitlement_version=row["entitlement_version"],
        members=members,
        status=DocumentRouteStatus(row["status"]),
        attempts=row["attempts"],
        created_at=row["created_at"],
        lease_until=row["lease_until"],
        claimed_by=row["claimed_by"],
    )


def _manifest_section_from_row(row: dict[str, Any]) -> DocumentManifestSection:
    from fyralis.evidence.document_types import DocumentAlignment, DocumentSectionKind

    return DocumentManifestSection(
        section_key=row["section_key"],
        ordinal=row["ordinal"],
        parent_section_key=row["parent_section_key"],
        heading_path=tuple(row["heading_path"]),
        section_kind=DocumentSectionKind(row["section_kind"]),
        evidence_id=EvidenceId(row["evidence_id"]),
        content_digest=row["content_digest"],
        native_block_ids=tuple(row["native_block_ids"]),
        source_locator=row["source_locator"],
        alignment=DocumentAlignment(row["alignment"]),
        change_kind=DocumentChangeKind(row["change_kind"]),
    )


def _document_descriptor(cursor: Any, revision: NormalizedDocumentRevision) -> dict[str, Any]:
    occurrence = revision.occurrence
    cursor.execute(
        """
        SELECT descriptor_version, revision_capability
        FROM evidence.source_descriptors
        WHERE tenant_id = %s AND source_instance_id = %s
        ORDER BY descriptor_version DESC LIMIT 1
        """,
        (str(occurrence.tenant_id), str(occurrence.source_instance_id)),
    )
    row = cursor.fetchone()
    if row is None:
        raise SourceDescriptorNotFound(
            f"no registered SourceDescriptor for {occurrence.source_instance_id}"
        )
    if row["revision_capability"] != RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER.value:
        raise DocumentRevisionConflict("document sources require full snapshot total order")
    return cast(dict[str, Any], row)


def _load_document_head_for_update(
    cursor: Any,
    revision: NormalizedDocumentRevision,
) -> dict[str, Any] | None:
    occurrence = revision.occurrence
    cursor.execute(
        """
        SELECT * FROM evidence.document_heads
        WHERE tenant_id = %s AND source_instance_id = %s AND document_key = %s
        FOR UPDATE
        """,
        (str(occurrence.tenant_id), str(occurrence.source_instance_id), occurrence.document_key),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _validate_document_transition(
    cursor: Any,
    revision: NormalizedDocumentRevision,
    head: dict[str, Any] | None,
) -> None:
    occurrence = revision.occurrence
    if occurrence.revision_order is None:
        raise DocumentHeadConflict("document revisions require a total revision order")
    if head is None:
        if occurrence.predecessor_revision_key is not None:
            raise DocumentHeadConflict("initial document revision cannot name a predecessor")
        return
    current_revision = head["current_revision_key"]
    if occurrence.predecessor_revision_key != current_revision:
        raise DocumentHeadConflict("document predecessor does not match the active revision")
    cursor.execute(
        """
        SELECT revision_order FROM evidence.document_revisions
        WHERE tenant_id = %s AND source_instance_id = %s
          AND document_key = %s AND revision_key = %s
        """,
        (
            str(occurrence.tenant_id),
            str(occurrence.source_instance_id),
            occurrence.document_key,
            current_revision,
        ),
    )
    prior = cursor.fetchone()
    if prior is None:
        raise RuntimeError("document head references a missing revision")
    if prior["revision_order"] is None:
        raise RuntimeError("active document revision is missing its total revision order")
    if occurrence.revision_order <= int(prior["revision_order"]):
        raise DocumentHeadConflict("document revision order did not advance")


def _load_prior_manifest_rows(
    cursor: Any,
    revision: NormalizedDocumentRevision,
    head: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    if head is None:
        return {}
    occurrence = revision.occurrence
    cursor.execute(
        """
        SELECT * FROM evidence.document_revision_sections
        WHERE tenant_id = %s AND source_instance_id = %s
          AND document_key = %s AND revision_key = %s
        ORDER BY ordinal
        """,
        (
            str(occurrence.tenant_id),
            str(occurrence.source_instance_id),
            occurrence.document_key,
            head["current_revision_key"],
        ),
    )
    return {row["section_key"]: row for row in cursor.fetchall()}


def _load_revision_row(
    cursor: Any,
    revision: NormalizedDocumentRevision,
) -> dict[str, Any] | None:
    occurrence = revision.occurrence
    cursor.execute(
        """
        SELECT * FROM evidence.document_revisions
        WHERE tenant_id = %s AND source_instance_id = %s
          AND document_key = %s AND revision_key = %s
        """,
        (
            str(occurrence.tenant_id),
            str(occurrence.source_instance_id),
            occurrence.document_key,
            occurrence.revision_key,
        ),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_ingest_receipt(
    cursor: Any,
    tenant_id: TenantId,
    command_id: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM evidence.document_ingest_receipts
        WHERE tenant_id = %s AND command_id = %s
        """,
        (str(tenant_id), command_id),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _load_original_revision_receipt(
    cursor: Any,
    revision: NormalizedDocumentRevision,
) -> dict[str, Any] | None:
    occurrence = revision.occurrence
    cursor.execute(
        """
        SELECT * FROM evidence.document_ingest_receipts
        WHERE tenant_id = %s AND source_instance_id = %s
          AND document_key = %s AND revision_key = %s
        ORDER BY committed_at, command_id LIMIT 1
        """,
        (
            str(occurrence.tenant_id),
            str(occurrence.source_instance_id),
            occurrence.document_key,
            occurrence.revision_key,
        ),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _insert_ingest_receipt_row(cursor: Any, values: dict[str, Any]) -> None:
    cursor.execute(
        """
        INSERT INTO evidence.document_ingest_receipts (
            tenant_id, command_id, request_digest, source_instance_id, document_key,
            revision_key, manifest_digest, generation, catalog_version, entitlement_version,
            section_count, inserted_evidence_ids, unchanged_sections, moved_sections,
            added_sections, changed_sections, removed_sections, route_event_id, committed_at
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        """,
        (
            values["tenant_id"],
            values["command_id"],
            values["request_digest"],
            values["source_instance_id"],
            values["document_key"],
            values["revision_key"],
            values["manifest_digest"],
            values["generation"],
            values["catalog_version"],
            values["entitlement_version"],
            values["section_count"],
            values["inserted_evidence_ids"],
            values["unchanged_sections"],
            values["moved_sections"],
            values["added_sections"],
            values["changed_sections"],
            values["removed_sections"],
            values["route_event_id"],
            values["committed_at"],
        ),
    )


def _ingest_receipt_from_row(cursor: Any, row: dict[str, Any]) -> DocumentIngestReceipt:
    evidence_ids = tuple(row["inserted_evidence_ids"])
    if evidence_ids:
        cursor.execute(
            """
            SELECT * FROM evidence.items
            WHERE tenant_id = %s AND evidence_id = ANY(%s::text[])
            ORDER BY evidence_sequence
            """,
            (row["tenant_id"], list(evidence_ids)),
        )
        evidence = tuple(_evidence_from_row(item) for item in cursor.fetchall())
    else:
        evidence = ()
    return _ingest_receipt_from_values(row, evidence)


def _ingest_receipt_from_values(
    values: dict[str, Any],
    evidence: tuple[Evidence, ...],
) -> DocumentIngestReceipt:
    return DocumentIngestReceipt(
        command_id=values["command_id"],
        tenant_id=TenantId(values["tenant_id"]),
        source_instance_id=SourceInstanceId(values["source_instance_id"]),
        document_key=values["document_key"],
        revision_key=values["revision_key"],
        request_digest=values["request_digest"],
        manifest_digest=values["manifest_digest"],
        generation=values["generation"],
        catalog_version=values["catalog_version"],
        entitlement_version=values["entitlement_version"],
        section_count=values["section_count"],
        inserted_evidence=evidence,
        unchanged_sections=values["unchanged_sections"],
        moved_sections=values["moved_sections"],
        added_sections=values["added_sections"],
        changed_sections=values["changed_sections"],
        removed_sections=values["removed_sections"],
        route_event_id=values["route_event_id"],
        committed_at=values["committed_at"],
    )


def _entitlement_receipt_from_row(row: dict[str, Any]) -> DocumentEntitlementReceipt:
    return DocumentEntitlementReceipt(
        command_id=row["command_id"],
        tenant_id=TenantId(row["tenant_id"]),
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        document_key=row["document_key"],
        request_digest=row["request_digest"],
        entitlement_version=row["entitlement_version"],
        changed=row["changed"],
        committed_at=row["committed_at"],
    )


def _evidence_from_row(row: dict[str, Any]) -> Evidence:
    tenant_id = TenantId(row["tenant_id"])
    candidate = EvidenceCandidate(
        tenant_id=tenant_id,
        source_instance_id=SourceInstanceId(row["source_instance_id"]),
        source_item_key=row["source_item_key"],
        revision_key=row["revision_key"],
        predecessor_revision_key=row["predecessor_revision_key"],
        revision_order=row["revision_order"],
        kind=EvidenceKind(row["evidence_kind"]),
        content=row["content"],
        source_created_at=row["source_created_at"],
        source_updated_at=row["source_updated_at"],
        author_locator=row["author_locator"],
        source_locator=row["source_locator"],
        access=AccessLabel(
            tenant_id=tenant_id,
            required_compartments=frozenset(row["access_compartments"]),
        ),
        attributes=tuple((str(item[0]), str(item[1])) for item in row["attributes"]),
    )
    return Evidence(
        evidence_id=EvidenceId(row["evidence_id"]),
        evidence_sequence=row["evidence_sequence"],
        source_descriptor_version=row["source_descriptor_version"],
        candidate=candidate,
        stable_payload_digest=row["stable_payload_digest"],
        recorded_at=row["recorded_at"],
        historical_no_semantic_route=row["historical_no_semantic_route"],
    )


def _load_entitlement_head(
    cursor: Any,
    tenant_id: TenantId,
    source_instance_id: SourceInstanceId,
    document_key: str,
) -> dict[str, Any] | None:
    cursor.execute(
        """
        SELECT * FROM evidence.document_entitlement_heads
        WHERE tenant_id = %s AND source_instance_id = %s AND document_key = %s
        """,
        (str(tenant_id), str(source_instance_id), document_key),
    )
    return cast(dict[str, Any] | None, cursor.fetchone())


def _next_catalog_version(cursor: Any, tenant_id: TenantId) -> int:
    return _next_tenant_version(
        cursor,
        "document_catalog_versions",
        "last_catalog_version",
        tenant_id,
    )


def _next_entitlement_version(cursor: Any, tenant_id: TenantId) -> int:
    return _next_tenant_version(
        cursor,
        "document_entitlement_versions",
        "last_entitlement_version",
        tenant_id,
    )


def _next_tenant_version(
    cursor: Any,
    table: str,
    column: str,
    tenant_id: TenantId,
) -> int:
    if (table, column) not in {
        ("document_catalog_versions", "last_catalog_version"),
        ("document_entitlement_versions", "last_entitlement_version"),
    }:
        raise ValueError("unsupported document version counter")
    cursor.execute(
        f"""
        INSERT INTO evidence.{table} (tenant_id, {column})
        VALUES (%s, 0) ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        f"""
        UPDATE evidence.{table} SET {column} = {column} + 1
        WHERE tenant_id = %s RETURNING {column}
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("document tenant version counter disappeared")
    return int(row[column])


def _next_evidence_sequence(cursor: Any, tenant_id: TenantId) -> int:
    cursor.execute(
        """
        INSERT INTO evidence.tenant_sequences (tenant_id, last_evidence_sequence)
        VALUES (%s, 0) ON CONFLICT (tenant_id) DO NOTHING
        """,
        (str(tenant_id),),
    )
    cursor.execute(
        """
        UPDATE evidence.tenant_sequences
        SET last_evidence_sequence = last_evidence_sequence + 1
        WHERE tenant_id = %s RETURNING last_evidence_sequence
        """,
        (str(tenant_id),),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("tenant Evidence sequence disappeared")
    return int(row["last_evidence_sequence"])


def _advisory_lock(cursor: Any, key: str) -> None:
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _hit(fault_injector: FaultInjector | None, point: str) -> None:
    if fault_injector is not None:
        fault_injector.hit(point)
