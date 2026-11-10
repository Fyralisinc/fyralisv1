from __future__ import annotations

import hashlib
import json
from datetime import timedelta

import pytest

from fyralis.app.google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from fyralis.app.google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from fyralis.app.google_drive_lifecycle_action_worker import GoogleDriveLifecycleActionWorker
from fyralis.app.google_drive_lifecycle_journal import (
    GoogleDriveLifecycleJournal,
    GoogleDriveSelectedRootRefreshResultV1,
)
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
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
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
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
        successors=successors,
        promotion=GoogleDriveLifecycleSuccessorPromotionService(
            roots=roots,
            journal=journal,
            objects=objects,
            successors=successors,
        ),
        clock=FrozenClock(NOW),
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

    restriction = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        authority_version=2,
        objects=objects,
        worker_id="drive-lifecycle-worker-restriction",
        lease_until=NOW + timedelta(minutes=1),
    )
    PostgresGoogleDriveLifecycleSuccessorState(connection_factory).stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    results = (
        restriction,
        *(
            worker.run_once(
                tenant_id=authority.tenant_id,
                plan=plan,
                stable=stable,
                prior_root_receipt=prior,
                authority=authority,
                authority_version=2,
                objects=objects,
                worker_id=f"drive-lifecycle-worker-{index}",
                lease_until=NOW + timedelta(minutes=1),
            )
            for index in range(2)
        ),
    )
    idle = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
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
    assert roots.current(authority, plan.root_file_id) == successor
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


def test_action_worker_completes_selected_root_refresh_from_staged_successor(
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
    admission = journal.admit(root_refresh, stable=stable, authority=authority)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    PostgresGoogleDriveLifecycleSuccessorState(connection_factory).stage(
        root_refresh,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    worker = _worker(
        connection_factory,
        journal=journal,
        roots=roots,
        documents=documents,
        objects=objects,
    )

    result = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=root_refresh,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        authority_version=2,
        objects=objects,
        worker_id="drive-lifecycle-worker",
        lease_until=NOW + timedelta(minutes=1),
    )

    assert result.outcome == "completed"
    assert result.action == "refresh_selected_root"
    assert (
        PostgresGoogleDriveRootCustody(connection_factory).current(
            authority, root_refresh.root_file_id
        )
        == successor
    )
    assert journal.completed_result_payloads(
        tenant_id=authority.tenant_id,
        plan_digest=admission.plan_digest,
    ) == (
        {
            "schema_version": "google-drive-selected-root-refresh-result-v1",
            "plan_digest": admission.plan_digest,
            "action_sequence": root_refresh.actions[0].change_sequence,
            "root_file_id": root_refresh.root_file_id,
            "prior_root_receipt_digest": hashlib.sha256(
                json.dumps(
                    prior.model_dump(mode="json"),
                    ensure_ascii=True,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest(),
            "successor_root_receipt_digest": hashlib.sha256(
                json.dumps(
                    successor.model_dump(mode="json"),
                    ensure_ascii=True,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest(),
        },
    )


def test_action_worker_rejects_missing_successor_before_claim(connection_factory) -> None:
    authority, objects, _, prior, _, _, _, _, documents, _, stable, plan = _setup(
        connection_factory
    )
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admission = journal.admit(plan, stable=stable, authority=authority)
    worker = _worker(
        connection_factory,
        journal=journal,
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        documents=documents,
        objects=objects,
    )

    with pytest.raises(ValueError, match="successor is not staged"):
        worker.run_once(
            tenant_id=authority.tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior,
            authority=authority,
            authority_version=2,
            objects=objects,
            worker_id="drive-lifecycle-worker",
            lease_until=NOW + timedelta(minutes=1),
        )

    claim = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admission.plan_digest,
        worker_id="proof-no-prior-claim",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    assert claim.attempt_number == 1


def test_action_worker_recovers_completed_plan_before_terminal_promotion(
    connection_factory,
    monkeypatch,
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
    admission = journal.admit(root_refresh, stable=stable, authority=authority)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    PostgresGoogleDriveLifecycleSuccessorState(connection_factory).stage(
        root_refresh,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    claim = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admission.plan_digest,
        worker_id="crash-before-promotion",
        lease_until=NOW + timedelta(minutes=1),
        require_successor_stage=True,
    )
    assert claim is not None
    journal.complete_selected_root_refresh(
        claim,
        GoogleDriveSelectedRootRefreshResultV1(
            plan_digest=admission.plan_digest,
            action_sequence=claim.action.change_sequence,
            root_file_id=root_refresh.root_file_id,
            prior_root_receipt_digest=_receipt_digest(prior),
            successor_root_receipt_digest=_receipt_digest(successor),
        ),
    )
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    assert roots.current(authority, root_refresh.root_file_id) == prior
    real_is_complete = journal.is_complete
    completion_checks = 0

    def complete_during_claim(**kwargs):
        nonlocal completion_checks
        completion_checks += 1
        return False if completion_checks == 1 else real_is_complete(**kwargs)

    monkeypatch.setattr(journal, "is_complete", complete_during_claim)

    result = _worker(
        connection_factory,
        journal=journal,
        roots=roots,
        documents=documents,
        objects=objects,
    ).run_once(
        tenant_id=authority.tenant_id,
        plan=root_refresh,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        authority_version=2,
        objects=objects,
        worker_id="recover-terminal-promotion",
        lease_until=NOW + timedelta(minutes=2),
    )

    assert result.outcome == "idle"
    assert completion_checks == 2
    assert roots.current(authority, root_refresh.root_file_id) == successor
    with connection_factory() as connection:
        updated_at = connection.execute(
            """
            SELECT updated_at
            FROM connector_runtime.current_google_drive_root_custody
            WHERE tenant_id=%s AND source_instance_id=%s
              AND connector_installation_id=%s AND root_file_id=%s
            """,
            (
                str(authority.tenant_id),
                str(authority.source_instance_id),
                authority.connector_installation_id,
                root_refresh.root_file_id,
            ),
        ).fetchone()
    assert updated_at == (NOW,)


def _receipt_digest(receipt) -> str:
    return hashlib.sha256(
        json.dumps(
            receipt.model_dump(mode="json"),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
