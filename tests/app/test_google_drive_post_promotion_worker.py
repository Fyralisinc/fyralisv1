from __future__ import annotations

from datetime import timedelta

import pytest

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionV1,
    GoogleDrivePostPromotionFileResultV1,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_newly_visible_document import (
    GoogleDriveNewlyVisibleDocumentService,
)
from fyralis.app.google_drive_post_promotion_work import (
    PostgresGoogleDrivePostPromotionWork,
)
from fyralis.app.google_drive_post_promotion_worker import GoogleDrivePostPromotionWorker
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    PostgresGoogleDriveDocumentState,
    google_drive_authority_digest_v1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_newly_visible_document import (
    _FenceClient,
    _new_document_fence,
    _promoted_entry,
)
from tests.app.test_google_drive_promoted_refresh import _promoted_refresh
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_permission_entitlement import _policy


class _Acquisition:
    def __init__(self, result: GoogleDriveCurrentFileAcquisitionV1) -> None:
        self.result = result
        self.calls = 0

    def acquire(self, **kwargs) -> GoogleDriveCurrentFileAcquisitionV1:
        self.calls += 1
        assert kwargs["file_id"] == self.result.file_id
        return self.result


def test_worker_executes_tracked_refresh_from_frozen_claim_and_replays_idle(
    connection_factory,
) -> None:
    authority, objects, _, _, _, refreshed, _, plan, _, promotion, _, policy = _promoted_refresh(
        connection_factory
    )
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW + timedelta(minutes=2)),
    )
    state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    acquisition = _Acquisition(
        GoogleDriveCurrentFileAcquisitionV1(
            file_id=refreshed.file_id,
            outcome="selected",
            selection=refreshed.selection,
        )
    )
    worker = GoogleDrivePostPromotionWorker(
        work=state,
        current_files=acquisition,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
    )

    completed = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        authority=authority,
        objects=objects,
        worker_id="post-effect-worker",
        lease_until=NOW + timedelta(minutes=3),
        now=NOW + timedelta(minutes=2),
    )
    idle = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        authority=authority,
        objects=objects,
        worker_id="post-effect-replay",
        lease_until=NOW + timedelta(minutes=4),
        now=NOW + timedelta(minutes=2),
    )

    assert completed.outcome == "completed"
    assert completed.work_kind == "refresh_tracked_file"
    assert (
        completed.result_digest
        == state.completed_results(
            tenant_id=authority.tenant_id, plan_digest=promotion.plan_digest
        )[0].result_digest
    )
    stored = state.completed_results(
        tenant_id=authority.tenant_id, plan_digest=promotion.plan_digest
    )[0].result
    assert isinstance(stored, GoogleDrivePostPromotionFileResultV1)
    assert stored.acquisition == acquisition.result
    assert acquisition.calls == 1
    assert idle.outcome == "idle"


def test_worker_executes_new_document_from_frozen_claim(connection_factory) -> None:
    authority, objects, broker, roots, _, plan, membership, promotion = _promoted_entry(
        connection_factory
    )
    policy = _policy(
        authority,
        google_drive_authority_digest_v1(authority),
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    state = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        clock=FrozenClock(NOW),
    )
    state.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=2,
        objects=objects,
    )
    documents = PostgresGoogleDriveDocumentState(connection_factory)
    selected = GoogleDriveNewlyVisibleDocumentService(
        client=_FenceClient(_new_document_fence(authority, roots, objects)),
        roots=roots,
        documents=documents,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    ).acquire(
        plan,
        membership=membership,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )
    acquisition = _Acquisition(
        GoogleDriveCurrentFileAcquisitionV1(
            file_id=selected.file_id,
            outcome="selected",
            selection=selected.selection,
        )
    )
    worker = GoogleDrivePostPromotionWorker(
        work=state,
        current_files=acquisition,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
    )

    with pytest.raises(ValueError, match="authority is invalid"):
        worker.run_once(
            tenant_id="tenant-other",
            plan=plan,
            authority=authority,
            objects=objects,
            worker_id="cross-tenant-worker",
            lease_until=NOW + timedelta(minutes=1),
            now=NOW + timedelta(minutes=1),
        )
    completed = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        authority=authority,
        objects=objects,
        worker_id="new-document-worker",
        lease_until=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )

    assert completed.outcome == "completed"
    assert completed.work_kind == "acquire_new_document"
    stored = state.completed_results(
        tenant_id=authority.tenant_id, plan_digest=promotion.plan_digest
    )[0].result
    assert isinstance(stored, GoogleDrivePostPromotionFileResultV1)
    assert stored.acquisition == acquisition.result
    assert documents.current(authority, "doc-new", objects=objects) is not None
