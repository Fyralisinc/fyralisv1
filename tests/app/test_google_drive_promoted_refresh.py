from __future__ import annotations

from datetime import timedelta

import psycopg

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_promoted_refresh import GoogleDrivePromotedRefreshService
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.app.google_drive_tracked_continuation import GoogleDriveTrackedContinuationService
from fyralis.connectors import PostgresGoogleDriveRootCustody
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_tracked_refresh import NOW, _RefreshClient, _setup
from tests.app.test_google_drive_visibility_loss import _refresh_plan


def _promoted_refresh(connection_factory):
    (
        authority,
        objects,
        broker,
        prior,
        fence,
        _,
        _,
        policy,
        documents,
        initial,
        stable,
        _,
    ) = _setup(connection_factory)
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admitted = journal.admit(plan, stable=stable, authority=authority)
    claim = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admitted.plan_digest,
        worker_id="promoted-refresh-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    roots = PostgresGoogleDriveRootCustody(connection_factory)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            scope_kind="primary",
            reference_namespace="google_drive.file.id",
            reference_value="doc-child",
            authority_version=1,
            access_state="allowed",
            required_compartments=frozenset(),
        )
    )
    membership = GoogleDriveCustodiedMembershipService(
        roots=roots,
        journal=journal,
        objects=objects,
    )
    continuation = (
        GoogleDriveTrackedContinuationService(
            connection_factory,
            membership=membership,
            documents=documents,
            journal=journal,
            clock=FrozenClock(NOW),
        )
        .restrict_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=prior,
            successor_root_receipt=successor,
            authority=authority,
            authority_version=2,
            objects=objects,
        )
        .result
    )
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    successors.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    promotion = GoogleDriveLifecycleSuccessorPromotionService(
        roots=roots,
        journal=journal,
        objects=objects,
        successors=successors,
    ).promote(
        plan,
        prior_root_receipt=prior,
        authority=authority,
        now=NOW,
    )
    service = GoogleDrivePromotedRefreshService(
        client=_RefreshClient(fence),
        roots=roots,
        documents=documents,
        objects=objects,
        broker=broker,
    )

    refreshed = service.refresh(
        plan,
        continuation=continuation,
        promotion=promotion,
        successor_root_receipt=successor,
        authority=authority,
        permission_policy=policy,
        observed_at=NOW + timedelta(minutes=2),
        now=NOW + timedelta(minutes=2),
    )
    return (
        authority,
        objects,
        broker,
        documents,
        initial,
        refreshed,
        service,
        plan,
        continuation,
        promotion,
        successor,
        policy,
    )


def test_promoted_successor_refresh_becomes_current_while_access_stays_revoked(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        objects,
        broker,
        documents,
        initial,
        refreshed,
        service,
        plan,
        continuation,
        promotion,
        successor,
        policy,
    ) = _promoted_refresh(connection_factory)
    counts = objects.write_count, broker.publish_count
    replay = service.refresh(
        plan,
        continuation=continuation,
        promotion=promotion,
        successor_root_receipt=successor,
        authority=authority,
        permission_policy=policy,
        observed_at=NOW + timedelta(minutes=2),
        now=NOW + timedelta(minutes=2),
    )

    assert replay == refreshed
    assert (objects.write_count, broker.publish_count) == counts
    assert refreshed.predecessor_selection_digest == initial.selection_digest
    assert refreshed.selection.root_receipt == successor
    assert documents.current(authority, "doc-child", objects=objects) == refreshed.selection
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-child'"
        ).fetchone() == (2, "revoked")
