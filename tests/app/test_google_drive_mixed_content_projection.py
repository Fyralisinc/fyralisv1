from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast

import psycopg
from psycopg import Connection

from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.app.google_drive_grounding import GoogleDriveDocumentGroundingBridge
from fyralis.connectors import adapt_google_drive_mixed_content_v1
from fyralis.evidence import (
    DocumentIngestReceipt,
    EvidenceLedger,
    NormalizedDocumentRevision,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from tests.connectors.test_google_drive_mixed_content_adapter import _inputs


def test_mixed_drive_projection_accepts_shared_occurrence_provider_free() -> None:
    normalized, permission, file, root, authority, policy, objects = _inputs()
    adaptation = adapt_google_drive_mixed_content_v1(
        normalized,
        permission,
        file,
        root,
        authority,
        policy,
        observed_at=datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )

    class Ledger:
        normalized: NormalizedDocumentRevision | None = None

        def prior_document_sections(self, *args: object) -> tuple[()]:
            return ()

        def append_document_revision(
            self, value: NormalizedDocumentRevision, command_id: str
        ) -> DocumentIngestReceipt:
            self.normalized = value
            return DocumentIngestReceipt(
                command_id=command_id,
                tenant_id=value.occurrence.tenant_id,
                source_instance_id=value.occurrence.source_instance_id,
                document_key=value.occurrence.document_key,
                revision_key=value.occurrence.revision_key,
                request_digest="a" * 64,
                manifest_digest="b" * 64,
                generation=1,
                catalog_version=1,
                entitlement_version=1,
                section_count=len(value.sections),
                inserted_evidence=(),
                unchanged_sections=0,
                moved_sections=0,
                added_sections=len(value.sections),
                changed_sections=0,
                removed_sections=0,
                committed_at=datetime(2030, 1, 1, tzinfo=UTC),
            )

    ledger = Ledger()
    receipt = GoogleDriveDocumentProjectionService(cast(EvidenceLedger, ledger)).project(
        adaptation,
        principal=PrincipalContext(
            tenant_id=adaptation.occurrence.tenant_id,
            principal_id=PrincipalId("principal-alice"),
            compartments=frozenset({"drive-folder-root"}),
            policy_version=1,
        ),
        command_id="google-drive-sheet-child-r1",
    )

    assert receipt.primary_object_claim == adaptation.primary_object_claim
    assert ledger.normalized is not None
    assert ledger.normalized.occurrence == adaptation.occurrence


def test_mixed_drive_projection_uses_existing_canonical_document_writer(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    normalized, permission, file, root, authority, policy, objects = _inputs()
    adaptation = adapt_google_drive_mixed_content_v1(
        normalized,
        permission,
        file,
        root,
        authority,
        policy,
        observed_at=datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=adaptation.occurrence.tenant_id,
            source_instance_id=adaptation.occurrence.source_instance_id,
            descriptor_version=1,
            source_type="google_drive",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Google Drive capture",
            freshness_notes="complete mixed content and permission-fenced revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    principal = PrincipalContext(
        tenant_id=adaptation.occurrence.tenant_id,
        principal_id=PrincipalId("principal-alice"),
        compartments=frozenset({"drive-folder-root"}),
        policy_version=1,
    )

    receipt = GoogleDriveDocumentProjectionService(evidence).project(
        adaptation,
        principal=principal,
        command_id="google-drive-sheet-child-r1",
    )

    assert receipt.document.section_count > 0
    assert receipt.primary_object_claim == adaptation.primary_object_claim
    with psycopg.connect(postgres_database_url) as connection:
        route = connection.execute(
            "SELECT status FROM evidence.document_route_outbox WHERE tenant_id = %s",
            (str(adaptation.occurrence.tenant_id),),
        ).fetchall()
        readiness = connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id = %s",
            (str(adaptation.occurrence.tenant_id),),
        ).fetchone()
    assert route == [("pending",)] * receipt.document.section_count
    assert readiness == (0,)


def test_mixed_drive_projection_enters_shared_grounding_fail_closed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    normalized, permission, file, root, authority, policy, objects = _inputs()
    adaptation = adapt_google_drive_mixed_content_v1(
        normalized,
        permission,
        file,
        root,
        authority,
        policy,
        observed_at=datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=adaptation.occurrence.tenant_id,
            source_instance_id=adaptation.occurrence.source_instance_id,
            descriptor_version=1,
            source_type="google_drive",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Google Drive capture",
            freshness_notes="complete mixed content and permission-fenced revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    projection = GoogleDriveDocumentProjectionService(evidence).project(
        adaptation,
        principal=PrincipalContext(
            tenant_id=adaptation.occurrence.tenant_id,
            principal_id=PrincipalId("principal-alice"),
            compartments=frozenset({"drive-folder-root"}),
            policy_version=1,
        ),
        command_id="google-drive-sheet-child-r1",
    )

    bridged = GoogleDriveDocumentGroundingBridge(
        connection_factory, evidence, clock=FrozenClock(instant)
    ).bridge(adaptation, projection, authority=authority)

    assert len(bridged.grounding_work_ids) == projection.document.section_count
    with psycopg.connect(postgres_database_url) as connection:
        states = connection.execute(
            """
            SELECT current_state
            FROM ingestion.grounding_readiness_work
            WHERE tenant_id = %s
            """,
            (str(adaptation.occurrence.tenant_id),),
        ).fetchall()
        ready = connection.execute(
            """
            SELECT count(*) FROM evidence.route_readiness
            WHERE tenant_id = %s AND current_decision IS NOT NULL
            """,
            (str(adaptation.occurrence.tenant_id),),
        ).fetchone()
    assert states == [("PENDING_GROUNDING",)] * len(bridged.grounding_work_ids)
    assert ready == (0,)
