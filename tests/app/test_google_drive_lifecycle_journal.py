from __future__ import annotations

import hashlib
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionReceiptV1
from fyralis.app.google_drive_lifecycle_journal import (
    GoogleDriveCustodiedMembershipResultV1,
    GoogleDriveLifecycleJournal,
    GoogleDriveTrackedContinuationResultV1,
)
from fyralis.app.google_drive_tracked_refresh import GoogleDriveRefreshRestrictionReceiptV1
from fyralis.connectors import (
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveRootInventoryV1,
    GoogleDriveStableRootInventoryV1,
    resolve_google_drive_membership_v1,
)
from fyralis.connectors.google_drive.lifecycle import plan_google_drive_change_page_v1
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_tracked_refresh import NOW, _setup


def _mixed_plan(authority, stable):
    raw = b'{"kind":"drive#changeList","newStartPageToken":"token-lifecycle"}'
    return plan_google_drive_change_page_v1(
        GoogleDriveChangePageV1(
            installation_generation=authority.installation_generation,
            root_file_id=stable.inventory.root_file_id,
            request_cursor=stable.new_start_page_token,
            next_cursor="token-lifecycle",
            complete=True,
            changes=(
                GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=False),
                GoogleDriveChangeV1(change_type="file", file_id="doc-new", removed=False),
                GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=True),
            ),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        stable,
        authority,
    )


def _membership_result(plan, stable, authority):
    entered = GoogleDriveDiscoveredFileV1(
        file_id="doc-new",
        parent_file_id=stable.inventory.root_file_id,
        shared_drive_id=authority.selected_roots[0].shared_drive_id,
        name="New document",
        mime_type="application/vnd.google-apps.document",
        created_time="2026-09-01T01:02:03.456Z",
        modified_time="2026-10-07T04:05:06.123Z",
        depth=1,
    )
    files = tuple(sorted((*stable.inventory.files, entered), key=lambda item: item.file_id))
    successor = GoogleDriveStableRootInventoryV1(
        authority_digest=stable.authority_digest,
        inventory=GoogleDriveRootInventoryV1(
            authority_digest=stable.authority_digest,
            root_file_id=stable.inventory.root_file_id,
            files=files,
            page_count=stable.inventory.page_count,
            file_count=len(files),
            folder_count=stable.inventory.folder_count,
        ),
        start_page_token="token-lifecycle",
        new_start_page_token="token-after-lifecycle",
        change_page_count=1,
    )
    return resolve_google_drive_membership_v1(
        plan,
        action_sequence=1,
        prior=stable,
        successor=successor,
        authority=authority,
    )


def _custodied_membership_result(plan, stable, authority):
    return GoogleDriveCustodiedMembershipResultV1(
        resolution=_membership_result(plan, stable, authority),
        prior_root_receipt_digest="a" * 64,
        successor_root_receipt_digest="b" * 64,
    )


def _custodied_refresh_membership_result(plan, stable, authority):
    successor = stable.model_copy(update={"new_start_page_token": "token-refresh-successor"})
    return GoogleDriveCustodiedMembershipResultV1(
        resolution=resolve_google_drive_membership_v1(
            plan,
            action_sequence=0,
            prior=stable,
            successor=successor,
            authority=authority,
        ),
        prior_root_receipt_digest="a" * 64,
        successor_root_receipt_digest="b" * 64,
    )


def test_lifecycle_plan_admission_is_exact_idempotent_and_restriction_first(
    connection_factory,
) -> None:
    authority, *setup = _setup(connection_factory)
    stable = setup[-2]
    plan = _mixed_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))

    admitted = journal.admit(plan, stable=stable, authority=authority)
    replay = journal.admit(plan, stable=stable, authority=authority)

    assert replay == admitted
    assert admitted.action_count == 3
    restriction = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="drive-worker-a",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert restriction is not None
    assert restriction.action.change_sequence == 2
    assert restriction.action.action == "restrict_tracked_file"
    assert restriction.attempt_number == 1
    assert (
        journal.claim(
            tenant_id=authority.tenant_id,
            plan_digest=admitted.plan_digest,
            worker_id="drive-worker-b",
            lease_until=NOW + timedelta(minutes=1),
        )
        is None
    )

    restriction_receipt = GoogleDriveLifecycleRestrictionReceiptV1(
        plan_digest=admitted.plan_digest,
        authority_version=1,
        restricted_file_ids=("doc-child",),
        deferred_action_sequences=(0, 1),
    )
    completed = journal.complete_restriction(restriction, restriction_receipt)
    assert journal.complete_restriction(restriction, restriction_receipt) == completed
    with pytest.raises(ValueError, match="completion result collided"):
        journal.complete_restriction(
            restriction,
            restriction_receipt.model_copy(update={"authority_version": 2}),
        )

    first_refresh = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="drive-worker-a",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert first_refresh is not None
    assert first_refresh.action.change_sequence == 0
    assert first_refresh.action.action == "refresh_tracked_file"
    continuation = GoogleDriveTrackedContinuationResultV1(
        membership=_custodied_refresh_membership_result(plan, stable, authority),
        restriction=GoogleDriveRefreshRestrictionReceiptV1(
            plan_digest=admitted.plan_digest,
            action_sequence=0,
            file_id="doc-child",
            authority_version=2,
        ),
        prior_document_selection_digest=setup[8].selection_digest,
    )
    with pytest.raises(ValueError, match="refresh is not currently restricted"):
        journal.complete_tracked_continuation(first_refresh, continuation)
    AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            scope_kind="primary",
            reference_namespace="google_drive.file.id",
            reference_value="doc-child",
            authority_version=2,
            access_state="revoked",
            required_compartments=frozenset(),
        )
    )
    assert not journal.complete_tracked_continuation(first_refresh, continuation).plan_complete
    inspection = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="drive-worker-a",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert inspection is not None
    assert inspection.action.change_sequence == 1
    assert inspection.action.action == "inspect_file_membership"
    assert journal.complete_membership(
        inspection, _custodied_membership_result(plan, stable, authority)
    ).plan_complete
    assert (
        journal.claim(
            tenant_id=authority.tenant_id,
            plan_digest=admitted.plan_digest,
            worker_id="drive-worker-a",
            lease_until=NOW + timedelta(minutes=1),
        )
        is None
    )


def test_expired_lifecycle_lease_restarts_from_durable_attempt_history(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, *setup = _setup(connection_factory)
    stable = setup[-2]
    plan = _mixed_plan(authority, stable)
    first = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admitted = first.admit(plan, stable=stable, authority=authority)
    abandoned = first.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="crashed-worker",
        lease_until=NOW + timedelta(seconds=30),
    )
    assert abandoned is not None

    restarted = GoogleDriveLifecycleJournal(
        connection_factory, clock=FrozenClock(NOW + timedelta(minutes=1))
    )
    resumed = restarted.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="replacement-worker",
        lease_until=NOW + timedelta(minutes=2),
    )

    assert resumed is not None
    assert resumed.action == abandoned.action
    assert resumed.attempt_number == 2
    with pytest.raises(ValueError, match="lease is no longer current"):
        restarted.complete_restriction(
            abandoned,
            GoogleDriveLifecycleRestrictionReceiptV1(
                plan_digest=admitted.plan_digest,
                authority_version=1,
                restricted_file_ids=("doc-child",),
                deferred_action_sequences=(0, 1),
            ),
        )
    receipt = GoogleDriveLifecycleRestrictionReceiptV1(
        plan_digest=admitted.plan_digest,
        authority_version=1,
        restricted_file_ids=("doc-child",),
        deferred_action_sequences=(0, 1),
    )
    restarted.complete_restriction(resumed, receipt)
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT attempt_number, attempt_state, worker_id "
            "FROM connector_runtime.google_drive_lifecycle_action_attempts "
            "WHERE plan_digest=%s ORDER BY attempt_number",
            (admitted.plan_digest,),
        ).fetchall() == [
            (1, "LEASE_EXPIRED", "crashed-worker"),
            (2, "COMPLETE", "replacement-worker"),
        ]
        payload = connection.execute(
            "SELECT result_payload FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE plan_digest=%s AND change_sequence=2",
            (admitted.plan_digest,),
        ).fetchone()
        assert payload is not None and payload[0] == receipt.model_dump(mode="json")


def test_lifecycle_admission_rejects_noncurrent_authority_or_inventory_before_write(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, *setup = _setup(connection_factory)
    stable = setup[-2]
    plan = _mixed_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))

    with pytest.raises(ValueError, match="exact current inventory"):
        journal.admit(
            plan,
            stable=stable.model_copy(update={"new_start_page_token": "fabricated-token"}),
            authority=authority,
        )
    with pytest.raises(ValueError, match="exact current inventory"):
        journal.admit(
            plan,
            stable=stable,
            authority=authority.model_copy(update={"installation_generation": 2}),
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.google_drive_lifecycle_plans"
        ).fetchone() == (0,)


def test_installation_generation_change_fences_already_admitted_plan(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, *setup = _setup(connection_factory)
    stable = setup[-2]
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admitted = journal.admit(_mixed_plan(authority, stable), stable=stable, authority=authority)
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

    with pytest.raises(ValueError, match="plan is no longer current"):
        journal.claim(
            tenant_id=authority.tenant_id,
            plan_digest=admitted.plan_digest,
            worker_id="drive-worker",
            lease_until=NOW + timedelta(minutes=1),
        )


def test_result_migration_preserves_legacy_digest_only_completion(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, *setup = _setup(connection_factory)
    stable = setup[-2]
    admitted = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW)).admit(
        _mixed_plan(authority, stable), stable=stable, authority=authority
    )

    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            "UPDATE connector_runtime.google_drive_lifecycle_actions "
            "SET action_state='COMPLETE', attempt_number=1, result_digest=%s, "
            "completed_at=%s WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            ("f" * 64, NOW, str(authority.tenant_id), admitted.plan_digest),
        )
        connection.commit()
        assert connection.execute(
            "SELECT result_digest, result_payload "
            "FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), admitted.plan_digest),
        ).fetchone() == ("f" * 64, None)
