from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import cast

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.app.google_drive_grounding import (
    GoogleDriveDocumentAuthorizationProjector,
    GoogleDriveDocumentGroundingBridge,
)
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from tests.connectors.test_google_drive_document_adapter import _adapt, _inputs

TENANT = TenantId("tenant-synthetic")
SOURCE = SourceInstanceId("google-drive:synthetic")


def _register_source(evidence: EvidenceLedger) -> None:
    evidence.register_source(
        SourceDescriptor(
            tenant_id=TENANT,
            source_instance_id=SOURCE,
            descriptor_version=1,
            source_type="google_drive",
            semantic_role="company knowledge document",
            authority_notes="provider-free governed Google Drive capture",
            freshness_notes="complete content and permission-fenced document revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )


def _principal(*, allowed: bool = True) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TENANT,
        principal_id=PrincipalId("principal-alice" if allowed else "principal-mallory"),
        compartments=frozenset({"drive-folder-root"}),
        policy_version=1,
    )


def test_drive_projection_stores_sections_and_leaves_route_fail_closed(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    _register_source(evidence)
    adaptation = cast(GoogleDriveDocumentAdaptationV1, _adapt(_inputs()))
    service = GoogleDriveDocumentProjectionService(evidence)

    first = service.project(
        adaptation,
        principal=_principal(),
        command_id="google-drive-document-doc-child-r1",
    )
    replay = service.project(
        adaptation,
        principal=_principal(),
        command_id="google-drive-document-doc-child-r1",
    )

    assert replay == first
    assert first.document.section_count > 0
    assert first.primary_object_claim == adaptation.primary_object_claim
    assert first.normalization_digest == adaptation.normalization_digest
    assert first.permission_custody_digest == adaptation.permission_custody_digest
    with psycopg.connect(postgres_database_url) as connection:
        document_route = connection.execute(
            "SELECT status FROM evidence.document_route_outbox WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchall()
        generic_routes = connection.execute(
            "SELECT count(*) FROM evidence.route_outbox WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
        readiness = connection.execute(
            "SELECT count(*) FROM evidence.route_readiness WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
        grounding = connection.execute(
            "SELECT count(*) FROM ingestion.grounding_readiness_work WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
        objects = connection.execute(
            "SELECT count(*) FROM objects.objects WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
        primary_attributes: dict[str, str] = dict(
            connection.execute(
                """
                SELECT attribute_key, attribute_value
                FROM evidence.document_revision_attributes
                WHERE tenant_id = %s
                  AND source_instance_id = %s
                  AND document_key = %s
                """,
                (
                    "tenant-synthetic",
                    "google-drive:synthetic",
                    "google-drive:file:doc-child",
                ),
            ).fetchall()
        )

    assert document_route == [("pending",)]
    assert generic_routes == (0,)
    assert readiness == (0,)
    assert grounding == (0,)
    assert objects == (0,)
    assert primary_attributes["source_primary_reference_namespace"] == "google_drive.file.id"
    assert primary_attributes["source_primary_reference_value"] == "doc-child"


def test_drive_projection_rejects_unauthorized_principal_before_any_write(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    _register_source(evidence)
    service = GoogleDriveDocumentProjectionService(evidence)

    with pytest.raises(ValueError, match="lacks current document authorization"):
        service.project(
            cast(GoogleDriveDocumentAdaptationV1, _adapt(_inputs())),
            principal=_principal(allowed=False),
            command_id="google-drive-document-doc-child-r1",
        )

    with psycopg.connect(postgres_database_url) as connection:
        revisions = connection.execute(
            "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
        evidence_items = connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
        routes = connection.execute(
            "SELECT count(*) FROM evidence.document_route_outbox WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()

    assert revisions == (0,)
    assert evidence_items == (0,)
    assert routes == (0,)


def test_drive_projection_revalidates_durable_claim_attributes_before_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    _register_source(evidence)
    adaptation = cast(GoogleDriveDocumentAdaptationV1, _adapt(_inputs()))
    attributes = dict(adaptation.occurrence.attributes)
    attributes["source_primary_reference_value"] = "other-file"
    tampered = adaptation.model_copy(
        update={
            "occurrence": adaptation.occurrence.model_copy(
                update={"attributes": tuple(sorted(attributes.items()))}
            )
        }
    )

    with pytest.raises(ValueError, match="occurrence and primary claim do not match"):
        GoogleDriveDocumentProjectionService(evidence).project(
            tampered,
            principal=_principal(),
            command_id="google-drive-document-doc-child-r1",
        )

    with psycopg.connect(postgres_database_url) as connection:
        revisions = connection.execute(
            "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
    assert revisions == (0,)


def test_drive_pending_route_enters_shared_grounding_without_becoming_claimable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    _register_source(evidence)
    inputs = _inputs()
    adaptation = cast(GoogleDriveDocumentAdaptationV1, _adapt(inputs))
    projection = GoogleDriveDocumentProjectionService(evidence).project(
        adaptation,
        principal=_principal(),
        command_id="google-drive-document-doc-child-r1",
    )

    authority = cast(GoogleDriveInstallationAuthorityV1, inputs[4])
    bridged = GoogleDriveDocumentGroundingBridge(
        connection_factory,
        evidence,
        clock=FrozenClock(instant),
    ).bridge(adaptation, projection, authority=authority)
    replay = GoogleDriveDocumentGroundingBridge(
        connection_factory,
        evidence,
        clock=FrozenClock(instant),
    ).bridge(adaptation, projection, authority=authority)
    with pytest.raises(ValueError, match="grounding work identity collided"):
        GoogleDriveDocumentGroundingBridge(
            connection_factory,
            evidence,
            clock=FrozenClock(instant),
        ).bridge(
            adaptation,
            projection,
            authority=authority,
            source_authority_version=2,
        )

    assert replay == bridged
    assert len(bridged.route_event_ids) == projection.document.section_count
    assert len(bridged.grounding_work_ids) == projection.document.section_count
    assert (
        evidence.claim_outbox(
            TENANT,
            "think-worker",
            100,
            instant + timedelta(minutes=1),
        )
        == ()
    )

    grounded = ExactGroundingWorker(
        connection_factory,
        evidence,
        clock=FrozenClock(instant),
    ).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=instant + timedelta(minutes=1),
    )

    assert grounded.claimed == projection.document.section_count
    assert grounded.completed_pending_authorization == projection.document.section_count
    with psycopg.connect(postgres_database_url) as connection:
        work_states = connection.execute(
            """
            SELECT current_state, count(*)
            FROM ingestion.grounding_readiness_work
            WHERE tenant_id = %s
            GROUP BY current_state
            """,
            ("tenant-synthetic",),
        ).fetchall()
        readiness = connection.execute(
            "SELECT current_decision FROM evidence.route_readiness WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchall()
        document_status = connection.execute(
            "SELECT status FROM evidence.document_route_outbox WHERE tenant_id = %s",
            ("tenant-synthetic",),
        ).fetchone()
    assert work_states == [
        ("GROUNDING_COMPLETE_PENDING_AUTHORIZATION", projection.document.section_count)
    ]
    assert readiness == [(None,)] * projection.document.section_count
    assert document_status == ("published",)
    assert (
        evidence.claim_outbox(
            TENANT,
            "think-worker",
            100,
            instant + timedelta(minutes=1),
        )
        == ()
    )


def test_removed_document_section_is_retracted_without_claiming_provider_deletion(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    _register_source(evidence)
    inputs = _inputs()
    first_adaptation = cast(GoogleDriveDocumentAdaptationV1, _adapt(inputs))
    authority = cast(GoogleDriveInstallationAuthorityV1, inputs[4])
    projector = GoogleDriveDocumentProjectionService(evidence)
    bridge = GoogleDriveDocumentGroundingBridge(
        connection_factory, evidence, clock=FrozenClock(instant)
    )
    first_projection = projector.project(
        first_adaptation,
        principal=_principal(),
        command_id="google-drive-document-doc-child-removal-r1",
    )
    first_bridge = bridge.bridge(
        first_adaptation,
        first_projection,
        authority=authority,
        source_authority_version=1,
    )
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(instant)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=instant + timedelta(minutes=1),
    )
    GoogleDriveDocumentAuthorizationProjector(
        connection_factory, clock=FrozenClock(instant)
    ).project(
        first_adaptation,
        first_bridge,
        authority=authority,
        authority_version=1,
    )
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(instant))
    ready = tuple(
        coordinator.evaluate(
            tenant_id=TENANT,
            grounding_work_id=work_id,
            principal=_principal(),
        )
        for work_id in first_bridge.grounding_work_ids
    )
    assert {item.decision for item in ready} == {"READY_FOR_THINK"}

    first_occurrence = first_adaptation.occurrence
    second_occurrence = first_occurrence.model_copy(
        update={
            "revision_key": f"{first_occurrence.revision_key}-section-removed",
            "predecessor_revision_key": first_occurrence.revision_key,
            "revision_order": first_occurrence.revision_order + 1,
            "source_updated_at": first_occurrence.source_updated_at + timedelta(microseconds=1),
            "raw_content_digest": hashlib.sha256(b"one-section-removed").hexdigest(),
            "blocks": first_occurrence.blocks[:-1],
        }
    )
    second_adaptation = first_adaptation.model_copy(
        update={"occurrence": second_occurrence}
    )
    second_projection = projector.project(
        second_adaptation,
        principal=_principal(),
        command_id="google-drive-document-doc-child-removal-r2",
    )

    second_bridge = bridge.bridge(
        second_adaptation,
        second_projection,
        authority=authority,
        source_authority_version=2,
    )
    replay = bridge.bridge(
        second_adaptation,
        second_projection,
        authority=authority,
        source_authority_version=2,
    )

    assert replay == second_bridge
    assert second_projection.document.removed_sections == 1
    assert second_bridge.route_event_ids == ()
    assert second_bridge.grounding_work_ids == ()
    assert len(second_bridge.retracted_source_item_keys) == 1
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT source_item_key, lifecycle_state, authority_version "
            "FROM ingestion.item_lifecycle_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s AND lifecycle_state='retracted'",
            (str(TENANT), str(SOURCE)),
        ).fetchall() == [(second_bridge.retracted_source_item_keys[0], "retracted", 2)]
        states = dict(
            connection.execute(
                "SELECT item.source_item_key, work.current_state "
                "FROM ingestion.grounding_readiness_work AS work "
                "JOIN evidence.items AS item USING (tenant_id,evidence_id) "
                "WHERE work.tenant_id=%s",
                (str(TENANT),),
            ).fetchall()
        )
        decisions = dict(
            connection.execute(
                "SELECT item.source_item_key, readiness.current_decision "
                "FROM evidence.route_readiness AS readiness "
                "JOIN evidence.route_outbox AS route "
                "ON route.tenant_id=readiness.tenant_id "
                "AND route.event_id=readiness.route_event_id "
                "JOIN evidence.items AS item "
                "ON item.tenant_id=route.tenant_id AND item.evidence_id=route.evidence_id "
                "WHERE readiness.tenant_id=%s",
                (str(TENANT),),
            ).fetchall()
        )
    removed_key = second_bridge.retracted_source_item_keys[0]
    assert states[removed_key] == "ACCESS_PARKED"
    assert decisions[removed_key] is None
    assert all(
        state == "READY_FOR_THINK" for key, state in states.items() if key != removed_key
    )


def test_drive_current_authorization_is_entitlement_bound_and_revocable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    _register_source(evidence)
    inputs = _inputs()
    adaptation = cast(GoogleDriveDocumentAdaptationV1, _adapt(inputs))
    authority = cast(GoogleDriveInstallationAuthorityV1, inputs[4])
    projection = GoogleDriveDocumentProjectionService(evidence).project(
        adaptation,
        principal=_principal(),
        command_id="google-drive-document-doc-child-r1",
    )
    bridged = GoogleDriveDocumentGroundingBridge(
        connection_factory, evidence, clock=FrozenClock(instant)
    ).bridge(adaptation, projection, authority=authority)
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(instant)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=instant + timedelta(minutes=1),
    )
    projector = GoogleDriveDocumentAuthorizationProjector(
        connection_factory, clock=FrozenClock(instant)
    )
    projected = projector.project(
        adaptation,
        bridged,
        authority=authority,
        authority_version=1,
    )
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(instant))

    denied = coordinator.evaluate(
        tenant_id=TENANT,
        grounding_work_id=bridged.grounding_work_ids[0],
        principal=_principal(allowed=False),
    )
    assert denied.decision == "ACCESS_PARKED"
    ready = tuple(
        coordinator.evaluate(
            tenant_id=TENANT,
            grounding_work_id=work_id,
            principal=_principal(),
        )
        for work_id in bridged.grounding_work_ids
    )
    assert {item.decision for item in ready} == {"READY_FOR_THINK"}
    assert projected.source_item_keys
    assert all(
        coordinator.route_is_currently_authorized(
            tenant_id=TENANT,
            route_event_id=item.route_event_id,
            principal=_principal(),
        )
        for item in ready
    )

    coordinator.record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id=SOURCE,
            scope_kind="primary",
            reference_namespace="google_drive.file.id",
            reference_value="doc-child",
            authority_version=2,
            access_state="revoked",
            required_compartments=frozenset(),
        )
    )

    assert all(
        not coordinator.route_is_currently_authorized(
            tenant_id=TENANT,
            route_event_id=item.route_event_id,
            principal=_principal(),
        )
        for item in ready
    )
    assert all(evidence.get(TENANT, item.evidence_id, _principal()) is None for item in ready)
    assert (
        evidence.claim_outbox(
            TENANT,
            "think-worker",
            100,
            instant + timedelta(minutes=1),
        )
        == ()
    )
    with psycopg.connect(postgres_database_url) as connection:
        states = connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall()
    assert states == [("ACCESS_PARKED", projection.document.section_count)]
