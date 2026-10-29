from __future__ import annotations

import hashlib
from datetime import timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.google_drive_custodied_membership import (
    GoogleDriveCustodiedMembershipService,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    GoogleDriveProviderFreeClientV1,
    PostgresGoogleDriveRootCustody,
    SourceRuntimeCredentialV1,
    custody_google_drive_root_capture_v1,
    plan_google_drive_change_page_v1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_tracked_refresh import NOW, _setup
from tests.connectors.test_google_drive_provider_free_inventory import _config, _file, _raw
from tests.connectors.test_source_http import mock_source


def _inspection_plan(authority, stable, *, file_id="doc-new"):
    raw = b'{"kind":"drive#changeList","newStartPageToken":"token-inspect"}'
    return plan_google_drive_change_page_v1(
        GoogleDriveChangePageV1(
            installation_generation=authority.installation_generation,
            root_file_id=stable.inventory.root_file_id,
            request_cursor=stable.new_start_page_token,
            next_cursor="token-inspect",
            complete=True,
            changes=(GoogleDriveChangeV1(change_type="file", file_id=file_id, removed=False),),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        stable,
        authority,
    )


def _successor_receipt(
    authority,
    objects,
    broker,
    *,
    name="New document",
    include_doc_child=True,
    include_doc_new=True,
    new_file_id="doc-new",
    new_mime_type="application/vnd.google-apps.document",
):
    folder = "application/vnd.google-apps.folder"
    document = "application/vnd.google-apps.document"
    children = []
    if include_doc_child:
        children.append(_file("doc-child", "Child", document, parent="folder-root"))
    if include_doc_new:
        children.append(_file(new_file_id, name, new_mime_type, parent="folder-root"))
    responses = [
        (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-11"})),
        (200, {}, _raw(_file("folder-root", "Root", folder, parent=None))),
        (
            200,
            {},
            _raw({"files": children}),
        ),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [],
                    "newStartPageToken": "token-12",
                }
            ),
        ),
    ]
    with mock_source(responses) as (drive_url, _):
        capture = GoogleDriveProviderFreeClientV1(
            _config(drive_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        ).capture_selected_root_consistently("folder-root")
    return custody_google_drive_root_capture_v1(capture, authority, objects=objects, broker=broker)


def _leased_service(
    connection_factory,
    *,
    new_file_id="doc-new",
    new_mime_type="application/vnd.google-apps.document",
    new_name="New document",
):
    authority, objects, broker, prior_receipt, *setup = _setup(connection_factory)
    stable = setup[-2]
    plan = _inspection_plan(authority, stable, file_id=new_file_id)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admission = journal.admit(plan, stable=stable, authority=authority)
    claim = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admission.plan_digest,
        worker_id="membership-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None and claim.action.action == "inspect_file_membership"
    successor_receipt = _successor_receipt(
        authority,
        objects,
        broker,
        name=new_name,
        new_file_id=new_file_id,
        new_mime_type=new_mime_type,
    )
    service = GoogleDriveCustodiedMembershipService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=objects,
    )
    return (
        authority,
        objects,
        broker,
        prior_receipt,
        successor_receipt,
        plan,
        journal,
        claim,
        service,
    )


def test_custodied_successor_membership_completes_exact_lease_and_replays(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        _,
        _,
        prior_receipt,
        successor_receipt,
        plan,
        _,
        claim,
        service,
    ) = _leased_service(connection_factory)

    completed = service.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior_receipt,
        successor_root_receipt=successor_receipt,
        authority=authority,
    )
    replay = service.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior_receipt,
        successor_root_receipt=successor_receipt,
        authority=authority,
    )

    assert replay == completed
    assert completed.result.resolution.disposition == "became_visible_in_selected_root"
    assert completed.result.resolution.discovered_file is not None
    assert completed.result.resolution.discovered_file.file_id == "doc-new"
    assert completed.completion.plan_complete
    assert completed.result.prior_root_receipt_digest != (
        completed.result.successor_root_receipt_digest
    )
    with psycopg.connect(postgres_database_url) as connection:
        payload = connection.execute(
            "SELECT result_payload FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), claim.plan_digest),
        ).fetchone()
    assert payload is not None and payload[0] == completed.result.model_dump(mode="json")


def test_membership_rejects_noncurrent_prior_and_tampered_successor_before_completion(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        objects,
        _,
        prior_receipt,
        successor_receipt,
        plan,
        _,
        claim,
        service,
    ) = _leased_service(connection_factory)

    with pytest.raises(ValueError, match="exact current root custody"):
        service.resolve_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=successor_receipt,
            successor_root_receipt=prior_receipt,
            authority=authority,
        )

    target = successor_receipt.pages[-1].custody_receipt.object_receipt.object_key

    class SubstitutedStore:
        def read(self, key: str) -> bytes:
            raw = objects.read(key)
            return raw + b" " if key == target else raw

    tampered = GoogleDriveCustodiedMembershipService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW)),
        objects=SubstitutedStore(),
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
        tampered.resolve_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=prior_receipt,
            successor_root_receipt=successor_receipt,
            authority=authority,
        )

    with psycopg.connect(postgres_database_url) as connection:
        state = connection.execute(
            "SELECT action_state, result_payload "
            "FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), claim.plan_digest),
        ).fetchone()
    assert state == ("LEASED", None)


def test_membership_exact_replay_rejects_a_different_custodied_successor(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        prior_receipt,
        successor_receipt,
        plan,
        _,
        claim,
        service,
    ) = _leased_service(connection_factory)
    service.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior_receipt,
        successor_root_receipt=successor_receipt,
        authority=authority,
    )
    different = _successor_receipt(authority, objects, broker, name="Renamed new document")

    with pytest.raises(ValueError, match="completion result collided"):
        service.resolve_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=prior_receipt,
            successor_root_receipt=different,
            authority=authority,
        )


def test_membership_completion_rechecks_authority_after_custody_replay(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        objects,
        _,
        prior_receipt,
        successor_receipt,
        plan,
        journal,
        claim,
        _,
    ) = _leased_service(connection_factory)

    class GenerationChangingStore:
        changed = False

        def read(self, key: str) -> bytes:
            if not self.changed:
                with psycopg.connect(postgres_database_url) as connection:
                    connection.execute(
                        "UPDATE connector_runtime.ingestion_installations "
                        "SET installation_generation=installation_generation + 1 "
                        "WHERE tenant_id=%s AND source_instance_id=%s "
                        "AND connector_installation_id=%s",
                        (
                            str(authority.tenant_id),
                            str(authority.source_instance_id),
                            authority.connector_installation_id,
                        ),
                    )
                    connection.commit()
                self.changed = True
            return objects.read(key)

    service = GoogleDriveCustodiedMembershipService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=GenerationChangingStore(),
    )
    with pytest.raises(ValueError, match="plan is no longer current"):
        service.resolve_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=prior_receipt,
            successor_root_receipt=successor_receipt,
            authority=authority,
        )

    with psycopg.connect(postgres_database_url) as connection:
        state = connection.execute(
            "SELECT action_state, result_payload "
            "FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), claim.plan_digest),
        ).fetchone()
    assert state == ("LEASED", None)
