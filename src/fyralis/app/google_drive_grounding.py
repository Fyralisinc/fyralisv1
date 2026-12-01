from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.authorization import (
    AuthorizationCoordinator,
    InstallationAuthorizationV1,
    ItemLifecycleAuthorizationV1,
    PrimaryLifecycleAuthorizationV1,
    ScopeAuthorizationV1,
)
from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionReceiptV1
from fyralis.connectors import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMixedContentAdaptationV1,
)
from fyralis.evidence import EvidenceLedger, route_event_id
from fyralis.foundation import Clock, Contract, ObjectId, SystemClock
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest, SourceReferenceInput

ConnectionFactory = Callable[[], Connection[Any]]


class GoogleDriveDocumentGroundingBridgeReceiptV1(Contract):
    document_route_event_id: str
    document_object_id: ObjectId
    route_event_ids: tuple[str, ...]
    grounding_work_ids: tuple[str, ...]
    retracted_source_item_keys: tuple[str, ...] = ()


class GoogleDriveDocumentAuthorizationProjectionReceiptV1(Contract):
    authority_version: int
    source_item_keys: tuple[str, ...]


class GoogleDriveDocumentGroundingBridge:
    """Move a pending Drive document route into guarded shared grounding work."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceLedger,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._objects = ObjectRegistry(connect, evidence, clock=self._clock)
        self._authorization = AuthorizationCoordinator(connect, clock=self._clock)

    def bridge(
        self,
        adaptation: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1,
        projection: GoogleDriveDocumentProjectionReceiptV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        source_authority_version: int = 1,
    ) -> GoogleDriveDocumentGroundingBridgeReceiptV1:
        if type(adaptation) is GoogleDriveDocumentAdaptationV1:
            value: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1 = (
                GoogleDriveDocumentAdaptationV1.model_validate(
                    adaptation.model_dump(mode="python"), strict=True
                )
            )
        elif type(adaptation) is GoogleDriveMixedContentAdaptationV1:
            value = GoogleDriveMixedContentAdaptationV1.model_validate(
                adaptation.model_dump(mode="python"), strict=True
            )
        else:
            raise TypeError("Google Drive grounding requires an exact adaptation contract")
        projected = GoogleDriveDocumentProjectionReceiptV1.model_validate(
            projection.model_dump(mode="python"), strict=True
        )
        trusted_authority = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        if source_authority_version < 1:
            raise ValueError("Google Drive source authority version must be positive")
        if (
            projected.primary_object_claim != value.primary_object_claim
            or projected.normalization_digest != value.normalization_digest
            or projected.permission_custody_digest != value.permission_custody_digest
            or projected.document.tenant_id != occurrence.tenant_id
            or projected.document.source_instance_id != occurrence.source_instance_id
            or projected.document.document_key != occurrence.document_key
            or projected.document.revision_key != occurrence.revision_key
            or projected.document.route_event_id is None
        ):
            raise ValueError("Google Drive projection receipt does not match its adaptation")
        attributes = dict(occurrence.attributes)
        if (
            not trusted_authority.enabled
            or trusted_authority.tenant_id != occurrence.tenant_id
            or trusted_authority.source_instance_id != occurrence.source_instance_id
            or attributes.get("google_drive_connector_installation_id")
            != trusted_authority.connector_installation_id
            or attributes.get("google_drive_installation_generation")
            != str(trusted_authority.installation_generation)
            or attributes.get("google_drive_authority_digest")
            != _authority_digest(trusted_authority)
        ):
            raise ValueError("Google Drive grounding authority differs from durable lineage")

        document_route_id = projected.document.route_event_id
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM evidence.document_route_outbox WHERE tenant_id=%s AND event_id=%s",
                (str(occurrence.tenant_id), document_route_id),
            )
            document_route = cursor.fetchone()
            if (
                document_route is None
                or document_route["source_instance_id"] != str(occurrence.source_instance_id)
                or document_route["document_key"] != occurrence.document_key
                or document_route["revision_key"] != occurrence.revision_key
                or document_route["status"] not in {"pending", "published"}
            ):
                raise ValueError("Google Drive pending document route does not match projection")
            cursor.execute(
                """
                SELECT member.*, old_item.source_item_key AS old_source_item_key
                FROM evidence.document_route_members AS member
                LEFT JOIN evidence.items AS old_item
                  ON old_item.tenant_id=member.tenant_id
                 AND old_item.evidence_id=member.old_evidence_id
                WHERE member.tenant_id=%s AND member.event_id=%s ORDER BY member.ordinal
                """,
                (str(occurrence.tenant_id), document_route_id),
            )
            lifecycle_members = cursor.fetchall()
        if not lifecycle_members:
            raise ValueError("Google Drive document route has no grounding members")
        retracted_source_item_keys = tuple(
            sorted(
                str(member["old_source_item_key"])
                for member in lifecycle_members
                if member["change_kind"] == "removed"
                and member["old_evidence_id"] is not None
                and member["new_evidence_id"] is None
                and member["old_source_item_key"] is not None
            )
        )
        removed_members = [
            member for member in lifecycle_members if member["change_kind"] == "removed"
        ]
        if len(retracted_source_item_keys) != len(removed_members):
            raise ValueError("Google Drive removed section lifecycle identity is incomplete")
        self._authorization.record_item_lifecycle_batch(
            tuple(
                ItemLifecycleAuthorizationV1(
                    tenant_id=occurrence.tenant_id,
                    source_instance_id=occurrence.source_instance_id,
                    source_item_key=source_item_key,
                    authority_version=source_authority_version,
                    lifecycle_state="retracted",
                )
                for source_item_key in retracted_source_item_keys
            )
        )

        claim = value.primary_object_claim
        registered = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.DOCUMENT,
                canonical_name=occurrence.title,
                source_reference=SourceReferenceInput(
                    source_instance_id=occurrence.source_instance_id,
                    namespace=claim.reference_namespace,
                    value=claim.reference_value,
                ),
            ),
            _stable_id(
                "google-drive-register-document",
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                claim.reference_value,
            ),
        )
        now = self._clock.now()
        route_ids: list[str] = []
        work_ids: list[str] = []
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT * FROM evidence.document_route_outbox "
                "WHERE tenant_id=%s AND event_id=%s FOR UPDATE",
                (str(occurrence.tenant_id), document_route_id),
            )
            document_route = cursor.fetchone()
            if (
                document_route is None
                or document_route["source_instance_id"] != str(occurrence.source_instance_id)
                or document_route["document_key"] != occurrence.document_key
                or document_route["revision_key"] != occurrence.revision_key
                or document_route["status"] not in {"pending", "published"}
            ):
                raise ValueError("Google Drive pending document route does not match projection")
            cursor.execute(
                """
                SELECT member.*, item.stable_payload_digest, item.source_descriptor_version,
                       item.access_compartments
                FROM evidence.document_route_members AS member
                LEFT JOIN evidence.items AS item
                  ON item.tenant_id=member.tenant_id AND item.evidence_id=member.new_evidence_id
                WHERE member.tenant_id=%s AND member.event_id=%s ORDER BY member.ordinal
                """,
                (str(occurrence.tenant_id), document_route_id),
            )
            members = cursor.fetchall()
            if not members:
                raise ValueError("Google Drive document route has no grounding members")
            grounding_principal = (
                occurrence.entitlement.allowed_principal_ids[0]
                if occurrence.entitlement.allowed_principal_ids
                else "exact-grounding-worker"
            )
            for member in members:
                if member["change_kind"] == "removed":
                    continue
                if member["change_kind"] not in {"added", "changed"}:
                    raise ValueError("Google Drive lifecycle route is not yet grounding eligible")
                evidence_id = member["new_evidence_id"]
                if evidence_id is None or member["stable_payload_digest"] is None:
                    raise ValueError("Google Drive route member lost its new Evidence")
                semantic_route = "assimilate" if member["change_kind"] == "added" else "reconcile"
                generic_route_id = route_event_id(
                    str(occurrence.tenant_id), evidence_id, semantic_route
                )
                work_id = _stable_id("google-drive-grounding-work", generic_route_id)
                arrival_assertion = {
                    "tenant_id": str(occurrence.tenant_id),
                    "required_compartments": list(member["access_compartments"]),
                    "grounding_principal_id": grounding_principal,
                    "grounding_entitlement_groups": list(occurrence.entitlement.allowed_group_ids),
                }
                cursor.execute(
                    """
                    INSERT INTO evidence.route_outbox (
                        tenant_id,event_id,evidence_id,semantic_route,old_head_evidence_id,
                        new_head_evidence_id,status,route_readiness_policy,created_at
                    ) VALUES (%s,%s,%s,%s,%s,%s,'pending','source_ingestion_v1',%s)
                    ON CONFLICT (tenant_id,event_id) DO NOTHING
                    """,
                    (
                        str(occurrence.tenant_id),
                        generic_route_id,
                        evidence_id,
                        semantic_route,
                        member["old_evidence_id"],
                        evidence_id,
                        now,
                    ),
                )
                cursor.execute(
                    """
                    INSERT INTO evidence.evidence_authorization_heads (
                        tenant_id,evidence_id,authorized,required_compartments,
                        authority_snapshot,updated_at
                    ) VALUES (%s,%s,false,ARRAY[]::text[],%s,%s)
                    ON CONFLICT (tenant_id,evidence_id) DO NOTHING
                    """,
                    (
                        str(occurrence.tenant_id),
                        evidence_id,
                        Jsonb({"reason": "pending_current_authorization"}),
                        now,
                    ),
                )
                cursor.execute(
                    """
                    INSERT INTO evidence.route_readiness (
                        tenant_id,route_event_id,readiness_policy,current_decision,
                        created_at,updated_at
                    ) VALUES (%s,%s,'source_ingestion_v1',NULL,%s,%s)
                    ON CONFLICT (tenant_id,route_event_id) DO NOTHING
                    """,
                    (str(occurrence.tenant_id), generic_route_id, now, now),
                )
                cursor.execute(
                    """
                    INSERT INTO ingestion.grounding_readiness_work (
                        tenant_id,grounding_work_id,evidence_id,candidate_digest,route_event_id,
                        primary_object_claim,captured_primary_reference,arrival_access_assertion,
                        source_grounding_policy_version,source_instance_id,
                        connector_installation_id,source_descriptor_version,
                        installation_generation,source_authority_version,current_state,
                        recovery_pointer,created_at,updated_at
                    ) VALUES (
                        %s,%s,%s,%s,%s,%s,%s,%s,'google-drive-file-v1',%s,%s,%s,%s,%s,
                        'PENDING_GROUNDING',%s,%s,%s
                    ) ON CONFLICT (tenant_id,grounding_work_id) DO NOTHING
                    """,
                    (
                        str(occurrence.tenant_id),
                        work_id,
                        evidence_id,
                        member["stable_payload_digest"],
                        generic_route_id,
                        Jsonb(claim.model_dump(mode="json")),
                        claim.reference_value,
                        Jsonb(arrival_assertion),
                        str(occurrence.source_instance_id),
                        trusted_authority.connector_installation_id,
                        member["source_descriptor_version"],
                        trusted_authority.installation_generation,
                        source_authority_version,
                        f"document-route:{document_route_id}",
                        now,
                        now,
                    ),
                )
                cursor.execute(
                    "SELECT * FROM evidence.route_outbox WHERE tenant_id=%s AND event_id=%s",
                    (str(occurrence.tenant_id), generic_route_id),
                )
                stored_route = cursor.fetchone()
                if stored_route is None or (
                    stored_route["evidence_id"],
                    stored_route["semantic_route"],
                    stored_route["old_head_evidence_id"],
                    stored_route["new_head_evidence_id"],
                    stored_route["route_readiness_policy"],
                ) != (
                    evidence_id,
                    semantic_route,
                    member["old_evidence_id"],
                    evidence_id,
                    "source_ingestion_v1",
                ):
                    raise ValueError("Google Drive guarded route identity collided")
                cursor.execute(
                    "SELECT * FROM ingestion.grounding_readiness_work "
                    "WHERE tenant_id=%s AND grounding_work_id=%s",
                    (str(occurrence.tenant_id), work_id),
                )
                stored_work = cursor.fetchone()
                if stored_work is None or (
                    stored_work["evidence_id"] != evidence_id
                    or stored_work["candidate_digest"] != member["stable_payload_digest"]
                    or stored_work["route_event_id"] != generic_route_id
                    or stored_work["primary_object_claim"] != claim.model_dump(mode="json")
                    or stored_work["captured_primary_reference"] != claim.reference_value
                    or stored_work["arrival_access_assertion"] != arrival_assertion
                    or stored_work["source_grounding_policy_version"] != "google-drive-file-v1"
                    or stored_work["source_instance_id"] != str(occurrence.source_instance_id)
                    or stored_work["connector_installation_id"]
                    != trusted_authority.connector_installation_id
                    or stored_work["source_descriptor_version"]
                    != member["source_descriptor_version"]
                    or stored_work["installation_generation"]
                    != trusted_authority.installation_generation
                    or stored_work["source_authority_version"] != source_authority_version
                    or stored_work["recovery_pointer"] != f"document-route:{document_route_id}"
                ):
                    raise ValueError("Google Drive grounding work identity collided")
                route_ids.append(generic_route_id)
                work_ids.append(work_id)
            cursor.execute(
                """
                UPDATE evidence.document_route_outbox
                SET status='published',published_at=COALESCE(published_at,%s),
                    lease_until=NULL,claimed_by=NULL
                WHERE tenant_id=%s AND event_id=%s
                """,
                (now, str(occurrence.tenant_id), document_route_id),
            )
        return GoogleDriveDocumentGroundingBridgeReceiptV1(
            document_route_event_id=document_route_id,
            document_object_id=registered.object.object_id,
            route_event_ids=tuple(route_ids),
            grounding_work_ids=tuple(work_ids),
            retracted_source_item_keys=retracted_source_item_keys,
        )


class GoogleDriveDocumentAuthorizationProjector:
    """Project trusted current Drive lineage into the sole shared authorization heads."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._authorization = AuthorizationCoordinator(connect, clock=clock)

    def project(
        self,
        adaptation: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1,
        bridge: GoogleDriveDocumentGroundingBridgeReceiptV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        authority_version: int,
    ) -> GoogleDriveDocumentAuthorizationProjectionReceiptV1:
        if type(adaptation) is GoogleDriveDocumentAdaptationV1:
            value: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1 = (
                GoogleDriveDocumentAdaptationV1.model_validate(
                    adaptation.model_dump(mode="python"), strict=True
                )
            )
        elif type(adaptation) is GoogleDriveMixedContentAdaptationV1:
            value = GoogleDriveMixedContentAdaptationV1.model_validate(
                adaptation.model_dump(mode="python"), strict=True
            )
        else:
            raise TypeError("Google Drive authorization requires an exact adaptation contract")
        bridged = GoogleDriveDocumentGroundingBridgeReceiptV1.model_validate(
            bridge.model_dump(mode="python"), strict=True
        )
        trusted_authority = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        if authority_version < 1 or not trusted_authority.enabled:
            raise ValueError("Google Drive current authority must be active and versioned")
        attributes = dict(occurrence.attributes)
        if (
            trusted_authority.tenant_id != occurrence.tenant_id
            or trusted_authority.source_instance_id != occurrence.source_instance_id
            or attributes.get("google_drive_authority_digest")
            != _authority_digest(trusted_authority)
            or attributes.get("google_drive_connector_installation_id")
            != trusted_authority.connector_installation_id
            or attributes.get("google_drive_installation_generation")
            != str(trusted_authority.installation_generation)
        ):
            raise ValueError("Google Drive current authority differs from document lineage")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT work.grounding_work_id, work.route_event_id, work.source_instance_id,
                       work.connector_installation_id, work.installation_generation,
                       work.source_authority_version, item.source_item_key
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS item
                  ON item.tenant_id=work.tenant_id AND item.evidence_id=work.evidence_id
                WHERE work.tenant_id=%s AND work.grounding_work_id=ANY(%s::text[])
                ORDER BY work.grounding_work_id
                """,
                (str(occurrence.tenant_id), list(bridged.grounding_work_ids)),
            ).fetchall()
        if (
            len(rows) != len(bridged.grounding_work_ids)
            or any(
                row[2] != str(occurrence.source_instance_id)
                or row[3] != trusted_authority.connector_installation_id
                or row[4] != trusted_authority.installation_generation
                or row[5] != authority_version
                for row in rows
            )
            or {str(row[1]) for row in rows} != set(bridged.route_event_ids)
        ):
            raise ValueError("Google Drive grounding work differs from current authority")
        source_item_keys = tuple(sorted(str(row[6]) for row in rows))
        self._authorization.record_installation(
            InstallationAuthorizationV1(
                tenant_id=occurrence.tenant_id,
                source_instance_id=occurrence.source_instance_id,
                connector_installation_id=trusted_authority.connector_installation_id,
                installation_generation=trusted_authority.installation_generation,
                authority_version=authority_version,
                active=True,
            )
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=occurrence.tenant_id,
                source_instance_id=occurrence.source_instance_id,
                scope_kind="installation",
                reference_namespace="connector.installation.id",
                reference_value=trusted_authority.connector_installation_id,
                authority_version=authority_version,
                access_state="allowed",
                required_compartments=frozenset(),
            )
        )
        claim = value.primary_object_claim
        self._authorization.record_primary_lifecycle(
            PrimaryLifecycleAuthorizationV1(
                tenant_id=occurrence.tenant_id,
                source_instance_id=occurrence.source_instance_id,
                reference_namespace=claim.reference_namespace,
                reference_value=claim.reference_value,
                authority_version=authority_version,
                lifecycle_state="active",
            )
        )
        self._authorization.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=occurrence.tenant_id,
                source_instance_id=occurrence.source_instance_id,
                scope_kind="primary",
                reference_namespace=claim.reference_namespace,
                reference_value=claim.reference_value,
                authority_version=authority_version,
                access_state="allowed",
                required_compartments=occurrence.access.required_compartments,
            )
        )
        for source_item_key in source_item_keys:
            self._authorization.record_item_snapshot(
                ScopeAuthorizationV1(
                    tenant_id=occurrence.tenant_id,
                    source_instance_id=occurrence.source_instance_id,
                    scope_kind="item",
                    reference_namespace="source.item.key",
                    reference_value=source_item_key,
                    authority_version=authority_version,
                    access_state="allowed",
                    required_compartments=frozenset(),
                ),
                ItemLifecycleAuthorizationV1(
                    tenant_id=occurrence.tenant_id,
                    source_instance_id=occurrence.source_instance_id,
                    source_item_key=source_item_key,
                    authority_version=authority_version,
                    lifecycle_state="active",
                ),
            )
        return GoogleDriveDocumentAuthorizationProjectionReceiptV1(
            authority_version=authority_version,
            source_item_keys=source_item_keys,
        )


def _stable_id(domain: str, *parts: str) -> str:
    body = json.dumps([domain, *parts], ensure_ascii=False, separators=(",", ":")).encode()
    return f"{domain}:{hashlib.sha256(body).hexdigest()}"


def _authority_digest(authority: GoogleDriveInstallationAuthorityV1) -> str:
    body = json.dumps(
        authority.model_dump(mode="json"),
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(body).hexdigest()
