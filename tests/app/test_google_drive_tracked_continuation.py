from __future__ import annotations

from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from fyralis.app.google_drive_lifecycle_journal import (
    GoogleDriveLifecycleJournal,
    GoogleDriveTrackedContinuationResultV1,
)
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.app.google_drive_tracked_continuation import GoogleDriveTrackedContinuationService
from fyralis.app.google_drive_tracked_refresh import GoogleDriveRefreshRestrictionReceiptV1
from fyralis.connectors import PostgresGoogleDriveRootCustody
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_tracked_refresh import NOW, _setup
from tests.app.test_google_drive_visibility_loss import _refresh_plan


def test_still_visible_tracked_action_completes_before_successor_promotion(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        _,
        _,
        _,
        _,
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
        worker_id="tracked-continuation-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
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
    service = GoogleDriveTrackedContinuationService(
        connection_factory,
        membership=GoogleDriveCustodiedMembershipService(
            roots=PostgresGoogleDriveRootCustody(connection_factory),
            journal=journal,
            objects=objects,
        ),
        documents=documents,
        journal=journal,
        clock=FrozenClock(NOW),
    )

    completed = service.restrict_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        authority_version=2,
        objects=objects,
    )
    replay = service.restrict_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        authority_version=2,
        objects=objects,
    )

    assert replay == completed
    assert completed.completion.plan_complete
    assert completed.result.prior_document_selection_digest == initial.selection_digest
    assert completed.result.membership.resolution.disposition == (
        "remains_visible_in_selected_root"
    )
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    successors.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    GoogleDriveLifecycleSuccessorPromotionService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=objects,
        successors=successors,
    ).promote(
        plan,
        prior_root_receipt=prior,
        authority=authority,
        now=NOW,
    )

    assert documents.current(authority, "doc-child", objects=objects) is None
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE reference_namespace='google_drive.file.id' AND reference_value='doc-child'"
        ).fetchone() == (2, "revoked")
        payload = connection.execute(
            "SELECT result_payload FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE plan_digest=%s AND change_sequence=0",
            (claim.plan_digest,),
        ).fetchone()
    assert payload is not None
    assert payload[0] == completed.result.model_dump(mode="json")


def test_continuation_completion_rejects_changed_document_head(connection_factory) -> None:
    (
        authority,
        objects,
        broker,
        prior,
        _,
        document_receipt,
        permission_receipt,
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
        worker_id="tracked-continuation-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    membership = GoogleDriveCustodiedMembershipService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=objects,
    ).resolve(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
    )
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
    documents.select_current(
        authority,
        document_receipt,
        permission_receipt,
        prior,
        policy.model_copy(update={"policy_version": "competing-v2"}),
        observed_at=NOW + timedelta(seconds=1),
        expected_previous_digest=initial.selection_digest,
        objects=objects,
        now=NOW + timedelta(seconds=1),
    )
    result = GoogleDriveTrackedContinuationResultV1(
        membership=membership,
        restriction=GoogleDriveRefreshRestrictionReceiptV1(
            plan_digest=claim.plan_digest,
            action_sequence=claim.action.change_sequence,
            file_id="doc-child",
            authority_version=2,
        ),
        prior_document_selection_digest=initial.selection_digest,
    )

    with pytest.raises(ValueError, match="document selection is not current"):
        journal.complete_tracked_continuation(claim, result)
