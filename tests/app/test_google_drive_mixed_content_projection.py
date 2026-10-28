from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import cast

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.google_drive_current_authorization import (
    GoogleDriveCurrentDocumentAuthorizationService,
)
from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.app.google_drive_grounding import GoogleDriveDocumentGroundingBridge
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors import (
    PostgresGoogleDriveDocumentState,
    adapt_google_drive_mixed_content_v1,
)
from fyralis.evidence import (
    DocumentIngestReceipt,
    EvidenceLedger,
    NormalizedDocumentRevision,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from tests.connectors.test_google_drive_mixed_content_adapter import _inputs
from tests.connectors.test_google_drive_mixed_state_postgres import _registered_inputs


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


def test_only_grounded_current_mixed_selection_releases_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    now = datetime(2030, 1, 1, tzinfo=UTC)
    _, permission, file, root, authority, policy, objects = _registered_inputs(
        connection_factory
    )
    state = PostgresGoogleDriveDocumentState(connection_factory)
    selected = state.select_current_file(
        authority,
        file,
        permission,
        root,
        policy,
        observed_at=now,
        expected_previous_digest=None,
        objects=objects,
        now=now,
    )
    adaptation = state.current_file_adaptation(authority, file.file_id, objects=objects)
    assert adaptation is not None
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(now))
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
    projection = GoogleDriveDocumentProjectionService(
        evidence, current_documents=state
    ).project_current(
        authority,
        file.file_id,
        objects=objects,
        principal=principal,
        command_id="google-drive-sheet-child-current-r1",
    )
    bridge = GoogleDriveDocumentGroundingBridge(
        connection_factory, evidence, clock=FrozenClock(now)
    ).bridge(adaptation, projection, authority=authority, source_authority_version=1)
    service = GoogleDriveCurrentDocumentAuthorizationService(
        connection_factory,
        current_documents=state,
        clock=FrozenClock(now),
    )

    with pytest.raises(ValueError, match="not the current document selection"):
        service.authorize(
            selected.model_copy(update={"observed_at": now + timedelta(seconds=1)}),
            projection,
            bridge,
            authority=authority,
            objects=objects,
            principal=principal,
            authority_version=1,
        )

    with pytest.raises(ValueError, match="grounding is not complete"):
        service.authorize(
            selected,
            projection,
            bridge,
            authority=authority,
            objects=objects,
            principal=principal,
            authority_version=1,
        )

    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(now)).run_batch(
        worker_id="mixed-drive-grounder",
        limit=100,
        lease_until=now + timedelta(minutes=1),
    )
    authorized = service.authorize(
        selected,
        projection,
        bridge,
        authority=authority,
        objects=objects,
        principal=principal,
        authority_version=1,
    )

    assert authorized.ready_route_event_ids == tuple(sorted(bridge.route_event_ids))
    assert len(authorized.ready_evidence_ids) == projection.document.section_count
