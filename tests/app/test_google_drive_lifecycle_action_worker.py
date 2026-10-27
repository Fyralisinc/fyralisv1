from __future__ import annotations

from datetime import timedelta

import pytest

from fyralis.app.google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from fyralis.app.google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from fyralis.app.google_drive_lifecycle_action_worker import GoogleDriveLifecycleActionWorker
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_tracked_continuation import GoogleDriveTrackedContinuationService
from fyralis.app.google_drive_visibility_loss import GoogleDriveTrackedVisibilityLossService
from fyralis.connectors import PostgresGoogleDriveRootCustody
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_lifecycle_journal import _mixed_plan
from tests.app.test_google_drive_tracked_refresh import NOW, _setup


def _worker(connection_factory, *, journal, roots, documents, objects):
    restrictions = GoogleDriveLifecycleRestrictionService(
        connection_factory, clock=FrozenClock(NOW)
    )
    membership = GoogleDriveCustodiedMembershipService(
        roots=roots,
        journal=journal,
        objects=objects,
    )
    return GoogleDriveLifecycleActionWorker(
        journal=journal,
        restrictions=restrictions,
        membership=membership,
        tracked=GoogleDriveTrackedContinuationService(
            connection_factory,
            membership=membership,
            documents=documents,
            journal=journal,
            clock=FrozenClock(NOW),
        ),
        visibility_loss=GoogleDriveTrackedVisibilityLossService(
            membership=membership,
            restrictions=restrictions,
            journal=journal,
        ),
    )


def test_action_worker_restarts_from_journal_and_completes_each_ordered_action(
    connection_factory,
) -> None:
    authority, objects, broker, prior, _, _, _, _, documents, _, stable, _ = _setup(
        connection_factory
    )
    plan = _mixed_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admitted = journal.admit(plan, stable=stable, authority=authority)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=True,
    )
    worker = _worker(
        connection_factory,
        journal=journal,
        roots=roots,
        documents=documents,
        objects=objects,
    )

    results = tuple(
        worker.run_once(
            tenant_id=authority.tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior,
            successor_root_receipt=successor,
            authority=authority,
            authority_version=2,
            objects=objects,
            worker_id=f"drive-lifecycle-worker-{index}",
            lease_until=NOW + timedelta(minutes=1),
        )
        for index in range(3)
    )
    idle = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        authority_version=2,
        objects=objects,
        worker_id="drive-lifecycle-worker-restart",
        lease_until=NOW + timedelta(minutes=2),
    )

    assert [item.action_sequence for item in results] == [2, 0, 1]
    assert [item.action for item in results] == [
        "restrict_tracked_file",
        "refresh_tracked_file",
        "inspect_file_membership",
    ]
    assert all(item.outcome == "completed" for item in results)
    assert idle.outcome == "idle"
    assert idle.plan_digest == admitted.plan_digest
    assert [
        item["schema_version"]
        for item in journal.completed_result_payloads(
            tenant_id=authority.tenant_id,
            plan_digest=admitted.plan_digest,
        )
    ] == [
        "google-drive-tracked-continuation-result-v1",
        "google-drive-custodied-membership-result-v1",
        "google-drive-lifecycle-restriction-receipt-v1",
    ]


def test_action_worker_rejects_unimplemented_selected_root_refresh_before_claim(
    connection_factory,
) -> None:
    authority, objects, broker, prior, _, _, _, _, documents, _, stable, plan = _setup(
        connection_factory
    )
    root_refresh = plan.model_copy(
        update={
            "actions": (
                plan.actions[0].model_copy(
                    update={
                        "action": "refresh_selected_root",
                        "file_id": None,
                        "selected_root_file_id": plan.root_file_id,
                    }
                ),
            )
        }
    )
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    worker = _worker(
        connection_factory,
        journal=journal,
        roots=roots,
        documents=documents,
        objects=objects,
    )

    with pytest.raises(ValueError, match="selected-root refresh execution is not implemented"):
        worker.run_once(
            tenant_id=authority.tenant_id,
            plan=root_refresh,
            stable=stable,
            prior_root_receipt=prior,
            successor_root_receipt=successor,
            authority=authority,
            authority_version=2,
            objects=objects,
            worker_id="drive-lifecycle-worker",
            lease_until=NOW + timedelta(minutes=1),
        )
