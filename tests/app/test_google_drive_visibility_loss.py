from __future__ import annotations

import hashlib
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from fyralis.app.google_drive_custodied_membership import (
    GoogleDriveCustodiedMembershipService,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_visibility_loss import GoogleDriveTrackedVisibilityLossService
from fyralis.connectors import (
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    PostgresGoogleDriveRootCustody,
    plan_google_drive_change_page_v1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_tracked_refresh import NOW, _setup


def _refresh_plan(authority, stable):
    raw = b'{"kind":"drive#changeList","newStartPageToken":"token-refresh"}'
    return plan_google_drive_change_page_v1(
        GoogleDriveChangePageV1(
            installation_generation=authority.installation_generation,
            root_file_id=stable.inventory.root_file_id,
            request_cursor=stable.new_start_page_token,
            next_cursor="token-refresh",
            complete=True,
            changes=(GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=False),),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        stable,
        authority,
    )


def _visibility_loss_setup(connection_factory, *, successor_visible=False):
    authority, objects, broker, prior_receipt, *setup = _setup(connection_factory)
    stable = setup[-2]
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admission = journal.admit(plan, stable=stable, authority=authority)
    claim = journal.claim(
        tenant_id=authority.tenant_id,
        plan_digest=admission.plan_digest,
        worker_id="visibility-loss-worker",
        lease_until=NOW + timedelta(minutes=1),
    )
    assert claim is not None and claim.action.action == "refresh_tracked_file"
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=successor_visible,
        include_doc_new=False,
    )
    resolver = GoogleDriveCustodiedMembershipService(
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        journal=journal,
        objects=objects,
    )
    service = GoogleDriveTrackedVisibilityLossService(
        membership=resolver,
        restrictions=GoogleDriveLifecycleRestrictionService(
            connection_factory, clock=FrozenClock(NOW)
        ),
        journal=journal,
    )
    return authority, prior_receipt, successor, plan, journal, claim, service


def _allow_file(connection_factory, authority, *, authority_version=1):
    AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            scope_kind="primary",
            reference_namespace="google_drive.file.id",
            reference_value="doc-child",
            authority_version=authority_version,
            access_state="allowed",
            required_compartments=frozenset(),
        )
    )


def test_custodied_visibility_loss_restricts_before_completing_refresh_lease(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, prior, successor, plan, _, claim, service = _visibility_loss_setup(
        connection_factory
    )
    _allow_file(connection_factory, authority)

    completed = service.restrict_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        authority_version=2,
    )
    replay = service.restrict_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        authority_version=2,
    )

    assert replay == completed
    assert completed.result.membership.resolution.disposition == ("not_visible_in_selected_root")
    assert completed.result.restriction.restricted_file_id == "doc-child"
    assert completed.completion.plan_complete
    with psycopg.connect(postgres_database_url) as connection:
        head = connection.execute(
            "SELECT authority_version, access_state "
            "FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND scope_kind='primary' AND reference_namespace='google_drive.file.id' "
            "AND reference_value='doc-child'",
            (str(authority.tenant_id), str(authority.source_instance_id)),
        ).fetchone()
        action = connection.execute(
            "SELECT action_state, result_payload "
            "FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), claim.plan_digest),
        ).fetchone()
    assert head == (2, "revoked")
    assert action == ("COMPLETE", completed.result.model_dump(mode="json"))


def test_still_visible_refresh_cannot_be_completed_as_visibility_loss(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, prior, successor, plan, _, claim, service = _visibility_loss_setup(
        connection_factory, successor_visible=True
    )
    _allow_file(connection_factory, authority)

    with pytest.raises(ValueError, match="does not require restriction"):
        service.restrict_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=prior,
            successor_root_receipt=successor,
            authority=authority,
            authority_version=2,
        )

    with psycopg.connect(postgres_database_url) as connection:
        head = connection.execute(
            "SELECT authority_version, access_state "
            "FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s "
            "AND reference_namespace='google_drive.file.id' "
            "AND reference_value='doc-child'",
            (str(authority.tenant_id), str(authority.source_instance_id)),
        ).fetchone()
        action = connection.execute(
            "SELECT action_state, result_payload "
            "FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), claim.plan_digest),
        ).fetchone()
    assert head == (1, "allowed")
    assert action == ("LEASED", None)


def test_stale_restriction_version_leaves_refresh_lease_incomplete(
    connection_factory,
    postgres_database_url: str,
) -> None:
    authority, prior, successor, plan, _, claim, service = _visibility_loss_setup(
        connection_factory
    )
    _allow_file(connection_factory, authority, authority_version=3)

    with pytest.raises(ValueError, match="authority version is stale"):
        service.restrict_and_complete(
            claim,
            plan=plan,
            prior_root_receipt=prior,
            successor_root_receipt=successor,
            authority=authority,
            authority_version=2,
        )

    with psycopg.connect(postgres_database_url) as connection:
        action = connection.execute(
            "SELECT action_state, result_payload "
            "FROM connector_runtime.google_drive_lifecycle_actions "
            "WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=0",
            (str(authority.tenant_id), claim.plan_digest),
        ).fetchone()
    assert action == ("LEASED", None)
