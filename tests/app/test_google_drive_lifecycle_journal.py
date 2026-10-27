from __future__ import annotations

import hashlib
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.connectors import GoogleDriveChangePageV1, GoogleDriveChangeV1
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
                GoogleDriveChangeV1(
                    change_type="file", file_id="doc-child", removed=False
                ),
                GoogleDriveChangeV1(change_type="file", file_id="doc-new", removed=False),
                GoogleDriveChangeV1(
                    change_type="file", file_id="doc-child", removed=True
                ),
            ),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        stable,
        authority,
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

    completed = journal.complete(restriction, result_digest="1" * 64)
    assert journal.complete(restriction, result_digest="1" * 64) == completed
    with pytest.raises(ValueError, match="completion result collided"):
        journal.complete(restriction, result_digest="2" * 64)

    first_refresh = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="drive-worker-a",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert first_refresh is not None
    assert first_refresh.action.change_sequence == 0
    assert first_refresh.action.action == "refresh_tracked_file"
    assert not journal.complete(first_refresh, result_digest="3" * 64).plan_complete
    inspection = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="drive-worker-a",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert inspection is not None
    assert inspection.action.change_sequence == 1
    assert inspection.action.action == "inspect_file_membership"
    assert journal.complete(inspection, result_digest="4" * 64).plan_complete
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
        restarted.complete(abandoned, result_digest="3" * 64)
    restarted.complete(resumed, result_digest="3" * 64)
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
