from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import cast

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.app.google_drive_grounding import (
    GoogleDriveDocumentAuthorizationProjector,
    GoogleDriveDocumentGroundingBridge,
)
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors import (
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootInventoryV1,
    GoogleDriveStableRootInventoryV1,
    plan_google_drive_change_page_v1,
)
from fyralis.connectors.google_drive.client import _authority_digest
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import (
    SOURCE,
    TENANT,
    _principal,
    _register_source,
)
from tests.connectors.test_google_drive_document_adapter import _adapt, _inputs


def _stable(authority: GoogleDriveInstallationAuthorityV1) -> GoogleDriveStableRootInventoryV1:
    selected = authority.selected_roots[0]
    files = (
        GoogleDriveDiscoveredFileV1(
            file_id="doc-child",
            parent_file_id=selected.root_file_id,
            shared_drive_id=selected.shared_drive_id,
            name="Child document",
            mime_type="application/vnd.google-apps.document",
            created_time="2026-09-01T01:02:03.456Z",
            modified_time="2026-10-06T04:05:06.123Z",
            depth=1,
        ),
        GoogleDriveDiscoveredFileV1(
            file_id=selected.root_file_id,
            parent_file_id=None,
            shared_drive_id=selected.shared_drive_id,
            name="Selected folder",
            mime_type="application/vnd.google-apps.folder",
            created_time="2026-09-01T01:02:03.456Z",
            modified_time="2026-10-06T04:05:06.123Z",
            depth=0,
        ),
    )
    inventory = GoogleDriveRootInventoryV1(
        authority_digest=_authority_digest(authority),
        root_file_id=selected.root_file_id,
        files=files,
        page_count=1,
        file_count=2,
        folder_count=1,
    )
    return GoogleDriveStableRootInventoryV1(
        authority_digest=_authority_digest(authority),
        inventory=inventory,
        start_page_token="token-10",
        new_start_page_token="token-11",
        change_page_count=1,
    )


def _plan(
    authority: GoogleDriveInstallationAuthorityV1,
    stable: GoogleDriveStableRootInventoryV1,
    *changes: GoogleDriveChangeV1,
):
    raw = b'{"kind":"drive#changeList","newStartPageToken":"token-12"}'
    page = GoogleDriveChangePageV1(
        installation_generation=authority.installation_generation,
        root_file_id=stable.inventory.root_file_id,
        request_cursor="token-11",
        next_cursor="token-12",
        complete=True,
        changes=changes,
        raw_response=raw,
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    return plan_google_drive_change_page_v1(page, stable, authority)


def _ready_document(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
):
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
    bridge = GoogleDriveDocumentGroundingBridge(
        connection_factory, evidence, clock=FrozenClock(instant)
    ).bridge(adaptation, projection, authority=authority)
    ExactGroundingWorker(connection_factory, evidence, clock=FrozenClock(instant)).run_batch(
        worker_id="drive-grounder",
        limit=100,
        lease_until=instant + timedelta(minutes=1),
    )
    GoogleDriveDocumentAuthorizationProjector(
        connection_factory, clock=FrozenClock(instant)
    ).project(adaptation, bridge, authority=authority, authority_version=1)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(instant))
    ready = tuple(
        coordinator.evaluate(
            tenant_id=TENANT,
            grounding_work_id=work_id,
            principal=_principal(),
        )
        for work_id in bridge.grounding_work_ids
    )
    assert {item.decision for item in ready} == {"READY_FOR_THINK"}
    return evidence, authority, bridge, ready


def test_tracked_file_restriction_is_idempotent_and_hides_existing_evidence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    evidence, authority, bridge, ready = _ready_document(connection_factory, instant)
    stable = _stable(authority)
    plan = _plan(
        authority,
        stable,
        GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=False),
        GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=True),
    )
    service = GoogleDriveLifecycleRestrictionService(
        connection_factory, clock=FrozenClock(instant)
    )

    first = service.execute(plan, stable=stable, authority=authority, authority_version=2)
    replay = service.execute(plan, stable=stable, authority=authority, authority_version=2)

    assert replay == first
    assert first.restricted_file_ids == ("doc-child",)
    assert first.deferred_action_sequences == (0,)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(instant))
    assert all(
        not coordinator.route_is_currently_authorized(
            tenant_id=TENANT,
            route_event_id=item.route_event_id,
            principal=_principal(),
        )
        for item in ready
    )
    assert all(evidence.get(TENANT, item.evidence_id, _principal()) is None for item in ready)
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT current_state, count(*) FROM ingestion.grounding_readiness_work "
            "GROUP BY current_state"
        ).fetchall() == [("ACCESS_PARKED", len(bridge.grounding_work_ids))]
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (
            len(ready),
        )


def test_selected_root_restriction_is_atomic_and_never_executes_refresh_work(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    _, authority, _, ready = _ready_document(connection_factory, instant)
    stable = _stable(authority)
    coordinator = AuthorizationCoordinator(connection_factory, clock=FrozenClock(instant))
    coordinator.record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=TENANT,
            source_instance_id=SOURCE,
            scope_kind="primary",
            reference_namespace="google_drive.file.id",
            reference_value=stable.inventory.root_file_id,
            authority_version=3,
            access_state="allowed",
            required_compartments=frozenset(),
        )
    )
    plan = _plan(
        authority,
        stable,
        GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=False),
        GoogleDriveChangeV1(
            change_type="file", file_id=stable.inventory.root_file_id, removed=True
        ),
    )
    service = GoogleDriveLifecycleRestrictionService(
        connection_factory, clock=FrozenClock(instant)
    )

    with pytest.raises(ValueError, match="authority version is stale"):
        service.execute(plan, stable=stable, authority=authority, authority_version=2)

    with psycopg.connect(postgres_database_url) as connection:
        heads = connection.execute(
            "SELECT reference_value, authority_version, access_state "
            "FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND scope_kind='primary' AND reference_namespace='google_drive.file.id' "
            "ORDER BY reference_value",
            (str(TENANT), str(SOURCE)),
        ).fetchall()
    assert heads == [("doc-child", 1, "allowed"), ("folder-root", 3, "allowed")]
    assert all(
        coordinator.route_is_currently_authorized(
            tenant_id=TENANT,
            route_event_id=item.route_event_id,
            principal=_principal(),
        )
        for item in ready
    )

    receipt = service.execute(plan, stable=stable, authority=authority, authority_version=4)
    assert receipt.restricted_file_ids == ("doc-child", "folder-root")
    assert receipt.deferred_action_sequences == (0,)


def test_restriction_rejects_fabricated_or_cross_authority_plan_before_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    _, authority, _, _ = _ready_document(connection_factory, instant)
    stable = _stable(authority)
    valid = _plan(
        authority,
        stable,
        GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=True),
    )
    fabricated = valid.model_copy(
        update={
            "actions": (
                valid.actions[0].model_copy(update={"file_id": "doc-outside-inventory"}),
            )
        }
    )
    service = GoogleDriveLifecycleRestrictionService(
        connection_factory, clock=FrozenClock(instant)
    )

    with pytest.raises(ValueError, match="outside the exact inventory"):
        service.execute(fabricated, stable=stable, authority=authority, authority_version=2)
    changed = authority.model_copy(update={"installation_generation": 99})
    with pytest.raises(ValueError, match="authority does not match"):
        service.execute(valid, stable=stable, authority=changed, authority_version=2)

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' "
            "AND reference_namespace='google_drive.file.id' AND reference_value='doc-child'",
            (str(TENANT), str(SOURCE)),
        ).fetchone() == (1, "allowed")
