from __future__ import annotations

from datetime import timedelta

import pytest

from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_post_promotion import (
    GoogleDriveLifecyclePostPromotionCoordinator,
)
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_post_promotion_work import (
    PostgresGoogleDrivePostPromotionWork,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.connectors import PostgresGoogleDriveRootCustody
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_lifecycle_action_worker import _worker
from tests.app.test_google_drive_tracked_refresh import NOW, _setup


def test_coordinator_recovers_promotion_before_preparation_crash(connection_factory) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        _,
        _,
        _,
        policy,
        documents,
        _,
        stable,
        plan,
    ) = _setup(connection_factory)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    journal.admit(plan, stable=stable, authority=authority)
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    successors.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    actions = _worker(
        connection_factory,
        journal=journal,
        roots=roots,
        documents=documents,
        objects=objects,
    )
    completed = actions.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        authority_version=2,
        objects=objects,
        worker_id="crash-after-promotion",
        lease_until=NOW + timedelta(minutes=1),
    )
    work = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=journal,
        successors=successors,
        clock=FrozenClock(NOW),
    )
    assert completed.outcome == "completed"
    assert (
        work.claim(
            tenant_id=authority.tenant_id,
            plan_digest=completed.plan_digest,
            worker_id="nothing-prepared",
            lease_until=NOW + timedelta(minutes=1),
        )
        is None
    )

    coordinator = GoogleDriveLifecyclePostPromotionCoordinator(
        actions=actions,
        journal=journal,
        promotion=GoogleDriveLifecycleSuccessorPromotionService(
            roots=roots,
            journal=journal,
            objects=objects,
            successors=successors,
        ),
        work=work,
        clock=FrozenClock(NOW),
    )
    with pytest.raises(ValueError, match="must follow lifecycle authority version"):
        coordinator.run_once(
            tenant_id=authority.tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior,
            authority=authority,
            permission_policy=policy,
            lifecycle_authority_version=2,
            post_promotion_authority_version=2,
            objects=objects,
            worker_id="invalid-restoration-version",
            lease_until=NOW + timedelta(minutes=2),
        )
    recovered = coordinator.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        stable=stable,
        prior_root_receipt=prior,
        authority=authority,
        permission_policy=policy,
        lifecycle_authority_version=2,
        post_promotion_authority_version=3,
        objects=objects,
        worker_id="recover-post-promotion-preparation",
        lease_until=NOW + timedelta(minutes=2),
    )
    claim = work.claim(
        tenant_id=authority.tenant_id,
        plan_digest=completed.plan_digest,
        worker_id="prepared-effect",
        lease_until=NOW + timedelta(minutes=1),
    )

    assert recovered.lifecycle.outcome == "idle"
    assert recovered.preparation is not None
    assert recovered.preparation.work_count == 1
    assert claim is not None
    assert claim.work_kind == "refresh_tracked_file"
    assert claim.permission_policy == policy
