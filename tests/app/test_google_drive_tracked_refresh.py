from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.google_drive_tracked_refresh import GoogleDriveTrackedRefreshService
from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    custody_google_drive_permission_fence_v1,
    google_drive_acquisition_installation_v1,
    plan_google_drive_change_page_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.foundation import FrozenClock
from tests.connectors.test_google_drive_document_normalization import FIXTURE
from tests.connectors.test_google_drive_permission_custody import _captured_fence
from tests.connectors.test_google_drive_permission_entitlement import _policy

NOW = datetime(2030, 1, 1, tzinfo=UTC)


class _RefreshClient:
    def __init__(self, fence: object, *, before_return=None) -> None:
        self._fence = fence
        self._before_return = before_return
        self.calls: list[str] = []

    def read_custodied_google_doc_with_permissions(self, receipt, objects, file_id):
        self.calls.append(file_id)
        if self._before_return is not None:
            self._before_return()
        return self._fence


def _setup(connection_factory):
    authority, objects, broker, root_receipt, pair = _captured_fence(
        document_raw=FIXTURE.read_bytes()
    )
    fence, document_receipt = pair
    permission_receipt = custody_google_drive_permission_fence_v1(
        fence,
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    policy = _policy(
        authority,
        permission_receipt.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=root_receipt.authority_digest,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    PostgresAcquisitionState(connection_factory).register_installation(installation, now=NOW)
    PostgresGoogleDriveRootCustody(connection_factory).select_current(
        authority,
        root_receipt,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    state = PostgresGoogleDriveDocumentState(connection_factory)
    initial = state.select_current(
        authority,
        document_receipt,
        permission_receipt,
        root_receipt,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=objects)
    raw = b'{"kind":"drive#changeList","newStartPageToken":"token-next"}'
    refresh_plan = plan_google_drive_change_page_v1(
        GoogleDriveChangePageV1(
            installation_generation=authority.installation_generation,
            root_file_id=root_receipt.root_file_id,
            request_cursor=stable.new_start_page_token,
            next_cursor="token-next",
            complete=True,
            changes=(GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=False),),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        stable,
        authority,
    )
    return (
        authority,
        objects,
        broker,
        root_receipt,
        fence,
        document_receipt,
        permission_receipt,
        policy,
        state,
        initial,
        stable,
        refresh_plan,
    )


def test_tracked_refresh_custodies_and_atomically_advances_current_selection(
    connection_factory,
    postgres_database_url: str,
) -> None:
    (
        authority,
        objects,
        broker,
        root_receipt,
        fence,
        _,
        _,
        policy,
        state,
        initial,
        _,
        plan,
    ) = _setup(connection_factory)
    client = _RefreshClient(fence)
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
    service = GoogleDriveTrackedRefreshService(
        client=client,
        documents=state,
        objects=objects,
        broker=broker,
        connect=connection_factory,
        clock=FrozenClock(NOW),
    )

    receipt = service.refresh(
        plan,
        action_sequence=0,
        root_receipt=root_receipt,
        authority=authority,
        permission_policy=policy,
        authority_version=2,
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )
    custody_counts = (objects.write_count, broker.publish_count)
    replay = service.refresh(
        plan,
        action_sequence=0,
        root_receipt=root_receipt,
        authority=authority,
        permission_policy=policy,
        authority_version=2,
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )

    assert replay == receipt
    assert (objects.write_count, broker.publish_count) == custody_counts
    assert client.calls == ["doc-child", "doc-child"]
    assert receipt.file_id == "doc-child"
    assert receipt.selection.selection_digest != initial.selection_digest
    assert state.current(authority, "doc-child", objects=objects) == receipt.selection
    assert receipt.document_receipt.file_id == "doc-child"
    assert receipt.permission_receipt.document_receipt_digest
    assert receipt.restriction.authority_version == 2
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT authority_version, access_state FROM ingestion.scope_authorization_heads "
            "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary' "
            "AND reference_namespace='google_drive.file.id' AND reference_value='doc-child'",
            (str(authority.tenant_id), str(authority.source_instance_id)),
        ).fetchone() == (2, "revoked")


def test_refresh_compare_and_swap_prevents_overwriting_a_concurrent_selection(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        root_receipt,
        fence,
        document_receipt,
        permission_receipt,
        policy,
        state,
        initial,
        _,
        plan,
    ) = _setup(connection_factory)
    competing_policy = GoogleDrivePermissionPolicyV1(
        **{
            **policy.model_dump(mode="python"),
            "policy_version": "synthetic-directory-v2",
        }
    )
    competing = None

    def advance() -> None:
        nonlocal competing
        competing = state.select_current(
            authority,
            document_receipt,
            permission_receipt,
            root_receipt,
            competing_policy,
            observed_at=NOW + timedelta(seconds=30),
            expected_previous_digest=initial.selection_digest,
            objects=objects,
            now=NOW + timedelta(seconds=30),
        )

    service = GoogleDriveTrackedRefreshService(
        client=_RefreshClient(fence, before_return=advance),
        documents=state,
        objects=objects,
        broker=broker,
        connect=connection_factory,
        clock=FrozenClock(NOW),
    )

    with pytest.raises(GoogleDriveAcquisitionError, match="expected predecessor"):
        service.refresh(
            plan,
            action_sequence=0,
            root_receipt=root_receipt,
            authority=authority,
            permission_policy=policy,
            authority_version=1,
            observed_at=NOW + timedelta(minutes=1),
            now=NOW + timedelta(minutes=1),
        )
    assert competing is not None
    assert state.current(authority, "doc-child", objects=objects) == competing


def test_refresh_rejects_non_refresh_actions_and_policy_drift_before_provider_read(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        root_receipt,
        fence,
        _,
        _,
        policy,
        state,
        _,
        stable,
        refresh_plan,
    ) = _setup(connection_factory)
    raw = b'{"kind":"drive#changeList","newStartPageToken":"token-next"}'
    restriction = plan_google_drive_change_page_v1(
        GoogleDriveChangePageV1(
            installation_generation=authority.installation_generation,
            root_file_id=root_receipt.root_file_id,
            request_cursor=stable.new_start_page_token,
            next_cursor="token-next",
            complete=True,
            changes=(GoogleDriveChangeV1(change_type="file", file_id="doc-child", removed=True),),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        stable,
        authority,
    )
    client = _RefreshClient(fence)
    service = GoogleDriveTrackedRefreshService(
        client=client,
        documents=state,
        objects=objects,
        broker=broker,
        connect=connection_factory,
        clock=FrozenClock(NOW),
    )

    with pytest.raises(ValueError, match="not a tracked-file refresh"):
        service.refresh(
            restriction,
            action_sequence=0,
            root_receipt=root_receipt,
            authority=authority,
            permission_policy=policy,
            authority_version=1,
            observed_at=NOW + timedelta(minutes=1),
            now=NOW + timedelta(minutes=1),
        )
    changed_policy = policy.model_copy(update={"installation_generation": 99})
    with pytest.raises(ValueError, match="policy authority"):
        service.refresh(
            refresh_plan,
            action_sequence=0,
            root_receipt=root_receipt,
            authority=authority,
            permission_policy=changed_policy,
            authority_version=1,
            observed_at=NOW + timedelta(minutes=1),
            now=NOW + timedelta(minutes=1),
        )
    assert client.calls == []


def test_refresh_rejects_stale_restriction_before_provider_read(connection_factory) -> None:
    (
        authority,
        objects,
        broker,
        root_receipt,
        fence,
        _,
        _,
        policy,
        state,
        _,
        _,
        plan,
    ) = _setup(connection_factory)
    AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW)).record_scope_access(
        ScopeAuthorizationV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            scope_kind="primary",
            reference_namespace="google_drive.file.id",
            reference_value="doc-child",
            authority_version=2,
            access_state="allowed",
            required_compartments=frozenset(),
        )
    )
    client = _RefreshClient(fence)
    service = GoogleDriveTrackedRefreshService(
        client=client,
        documents=state,
        objects=objects,
        broker=broker,
        connect=connection_factory,
        clock=FrozenClock(NOW),
    )

    with pytest.raises(ValueError, match="authority version is stale"):
        service.refresh(
            plan,
            action_sequence=0,
            root_receipt=root_receipt,
            authority=authority,
            permission_policy=policy,
            authority_version=1,
            observed_at=NOW + timedelta(minutes=1),
            now=NOW + timedelta(minutes=1),
        )
    assert client.calls == []
