from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
)
from fyralis.app.google_drive_initial_hydration import (
    GoogleDriveInitialHydrationWorker,
    PostgresGoogleDriveInitialHydrationWork,
)
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from tests.app.test_google_drive_current_file_acquisition import _Client
from tests.connectors.test_google_drive_file_permission_custody import _sheet_permission_fence
from tests.connectors.test_google_drive_permission_entitlement import _policy

NOW = datetime(2030, 1, 1, tzinfo=UTC)


def _worker(connection_factory):  # type: ignore[no-untyped-def]
    authority, objects, broker, root, fence = _sheet_permission_fence()
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=root.authority_digest,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    PostgresAcquisitionState(connection_factory).register_installation(installation, now=NOW)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    roots.select_current(
        authority,
        root,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    policy = _policy(
        authority,
        root.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    work = PostgresGoogleDriveInitialHydrationWork(connection_factory)
    documents = PostgresGoogleDriveDocumentState(connection_factory)
    client = _Client(fence)
    worker = GoogleDriveInitialHydrationWorker(
        authority=authority,
        permission_policy=policy,
        roots=roots,
        work=work,
        acquisition=GoogleDriveCurrentFileAcquisitionService(
            client=client,
            roots=roots,
            documents=documents,
            objects=objects,
            broker=broker,
        ),
        objects=objects,
        owner_id="drive-initial-worker",
    )
    return worker, work, authority, root, policy, documents, objects, broker, client


def test_initial_hydration_is_custody_first_checkpointed_and_restartable(
    connection_factory,
) -> None:
    worker, _, authority, root, policy, documents, objects, broker, client = _worker(
        connection_factory
    )

    assert worker.initial_sync_complete() is False
    completed = worker.process_one(now=NOW)
    assert completed is not None
    assert completed.outcome == "selected"
    assert completed.claim.file_id == "sheet-child"
    assert documents.current_selection(authority, "sheet-child", objects=objects) is not None
    assert worker.initial_sync_complete() is True

    restarted, _, _, _, _, _, _, restarted_client = _worker_from_existing(
        connection_factory, authority, root, policy, objects, broker, client.fence
    )
    assert restarted.process_one(now=NOW + timedelta(seconds=1)) is None
    assert restarted.initial_sync_complete() is True
    assert restarted_client.calls == 0


def test_initial_hydration_lease_recovers_only_after_expiry(connection_factory) -> None:
    _, work, authority, root, policy, _, _, _, _ = _worker(connection_factory)
    stable_ids = ("sheet-child",)
    work.prepare(
        authority=authority,
        root_receipt=root,
        permission_policy=policy,
        file_ids=stable_ids,
    )
    first = work.claim(
        authority=authority,
        root_receipt=root,
        permission_policy=policy,
        worker_id="other",
        now=NOW,
        lease_ttl=timedelta(minutes=1),
    )
    assert first is not None
    assert (
        work.claim(
            authority=authority,
            root_receipt=root,
            permission_policy=policy,
            worker_id="next",
            now=NOW + timedelta(seconds=30),
            lease_ttl=timedelta(minutes=1),
        )
        is None
    )
    recovered = work.claim(
        authority=authority,
        root_receipt=root,
        permission_policy=policy,
        worker_id="next",
        now=NOW + timedelta(minutes=2),
        lease_ttl=timedelta(minutes=1),
    )
    assert recovered is not None
    assert recovered.attempt_number == 2


def test_initial_hydration_checkpoint_table_has_fail_closed_tenant_rls(
    connection_factory,
) -> None:
    with connection_factory() as connection:
        row = connection.execute(
            """
            SELECT c.relrowsecurity, p.polname, pg_get_expr(p.polqual, p.polrelid),
                   pg_get_expr(p.polwithcheck, p.polrelid)
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            JOIN pg_policy AS p ON p.polrelid = c.oid
            WHERE n.nspname = 'connector_runtime'
              AND c.relname = 'google_drive_initial_hydration_work'
            """
        ).fetchone()

    assert row is not None
    enabled, name, using, check = row
    assert enabled is True
    assert name == "fyralis_tenant_isolation"
    expected = "(tenant_id = NULLIF(current_setting('fyralis.tenant_id'::text, true), ''::text))"
    assert using == expected
    assert check == expected


def _worker_from_existing(  # type: ignore[no-untyped-def]
    connection_factory, authority, root, policy, objects, broker, fence
):
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    assert roots.current(authority, root.root_file_id) == root
    client = _Client(fence)
    worker = GoogleDriveInitialHydrationWorker(
        authority=authority,
        permission_policy=policy,
        roots=roots,
        work=PostgresGoogleDriveInitialHydrationWork(connection_factory),
        acquisition=GoogleDriveCurrentFileAcquisitionService(
            client=client,
            roots=roots,
            documents=PostgresGoogleDriveDocumentState(connection_factory),
            objects=objects,
            broker=broker,
        ),
        objects=objects,
        owner_id="drive-initial-restarted",
    )
    return worker, None, None, None, None, None, None, client
