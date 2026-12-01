from __future__ import annotations

import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app.google_drive_lifecycle_journal import (
    GoogleDriveCustodiedMembershipResultV1,
)
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_newly_visible_document import (
    GoogleDriveNewlyVisibleDocumentService,
)
from fyralis.app.google_drive_successor_promotion import (
    GoogleDriveLifecycleSuccessorPromotionService,
)
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    GoogleDriveProviderFreeClientV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    SourceRuntimeCredentialV1,
    google_drive_authority_digest_v1,
)
from tests.app.test_google_drive_custodied_membership import (
    _leased_service,
    _successor_receipt,
)
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_document_normalization import FIXTURE
from tests.connectors.test_google_drive_permission_entitlement import _policy
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import _config, _file, _raw
from tests.connectors.test_source_http import mock_source


class _FenceClient:
    def __init__(self, fence) -> None:
        self.fence = fence
        self.calls: list[str] = []

    def read_custodied_google_doc_with_permissions(self, receipt, objects, file_id):
        self.calls.append(file_id)
        return self.fence


class _NoCallClient:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def read_custodied_google_doc_with_permissions(self, receipt, objects, file_id):
        self.calls.append(file_id)
        raise AssertionError("provider read must not occur")


def _new_document_fence(authority, roots, objects):
    document = "application/vnd.google-apps.document"
    metadata = _file("doc-new", "New document", document, parent="folder-root")
    user = _permission("user-1", "user", "reader", inherited=False)
    drive_responses = [
        (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
        (200, {}, _raw({"kind": "drive#permissionList", "permissions": [user]})),
        (200, {}, _raw(metadata)),
        (200, {}, _raw(metadata)),
        (200, {}, _raw({"kind": "drive#permissionList", "permissions": [user]})),
    ]
    document = json.loads(FIXTURE.read_text())
    document["documentId"] = "doc-new"
    document["title"] = "New document"
    document_response = _raw(document)
    with (
        mock_source(drive_responses) as (drive_url, _),
        mock_source([(200, {}, document_response)]) as (docs_url, _),
    ):
        client = GoogleDriveProviderFreeClientV1(
            _config(drive_url).model_copy(update={"docs_base_url": docs_url}),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda root: roots.current(authority, root),
        )
        current = roots.current(authority, "folder-root")
        assert current is not None
        return client.read_custodied_google_doc_with_permissions(current, objects, "doc-new")


def _promoted_entry(
    connection_factory,
    *,
    new_file_id="doc-new",
    new_mime_type="application/vnd.google-apps.document",
    new_name="New document",
):
    (
        authority,
        objects,
        broker,
        prior,
        successor,
        plan,
        journal,
        claim,
        membership,
    ) = _leased_service(
        connection_factory,
        new_file_id=new_file_id,
        new_mime_type=new_mime_type,
        new_name=new_name,
    )
    membership_completion = membership.resolve_and_complete(
        claim,
        plan=plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
    )
    roots = PostgresGoogleDriveRootCustody(connection_factory)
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
    return (
        authority,
        objects,
        broker,
        roots,
        successor,
        plan,
        membership_completion.result,
        promotion,
    )


def test_newly_visible_doc_enters_content_permission_custody_and_current_selection(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        roots,
        _,
        plan,
        membership,
        promotion,
    ) = _promoted_entry(connection_factory)
    fence = _new_document_fence(authority, roots, objects)
    client = _FenceClient(fence)
    policy = _policy(
        authority,
        google_drive_authority_digest_v1(authority),
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    documents = PostgresGoogleDriveDocumentState(connection_factory)
    service = GoogleDriveNewlyVisibleDocumentService(
        client=client,
        roots=roots,
        documents=documents,
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    )

    receipt = service.acquire(
        plan,
        membership=membership,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )
    counts = objects.write_count, broker.publish_count
    replay = service.acquire(
        plan,
        membership=membership,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        observed_at=NOW + timedelta(minutes=1),
        now=NOW + timedelta(minutes=1),
    )

    assert replay == receipt
    assert (objects.write_count, broker.publish_count) == counts
    assert client.calls == ["doc-new", "doc-new"]
    assert receipt.file_id == "doc-new"
    assert receipt.membership_result_digest
    assert receipt.promotion_digest
    assert documents.current(authority, "doc-new", objects=objects) == receipt.selection


def test_new_document_rejects_unbound_promotion_before_provider_read(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        roots,
        _,
        plan,
        membership,
        promotion,
    ) = _promoted_entry(connection_factory)
    client = _NoCallClient()
    service = GoogleDriveNewlyVisibleDocumentService(
        client=client,
        roots=roots,
        documents=PostgresGoogleDriveDocumentState(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    )

    with pytest.raises(ValueError, match="promotion does not match membership"):
        service.acquire(
            plan,
            membership=GoogleDriveCustodiedMembershipResultV1.model_validate(
                membership.model_dump(mode="python"), strict=True
            ),
            promotion=promotion.model_copy(update={"successor_root_receipt_digest": "f" * 64}),
            authority=authority,
            permission_policy=_policy(
                authority,
                google_drive_authority_digest_v1(authority),
            ),
            observed_at=NOW,
            now=NOW,
        )
    assert client.calls == []


def test_new_document_rejects_when_promoted_successor_is_no_longer_current(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        roots,
        successor,
        plan,
        membership,
        promotion,
    ) = _promoted_entry(connection_factory)
    competing = _successor_receipt(authority, objects, broker, name="Later successor document")
    roots.select_current(
        authority,
        competing,
        expected_previous_digest=successor.stable_inventory_digest,
        objects=objects,
        now=NOW + timedelta(minutes=1),
    )
    client = _NoCallClient()
    service = GoogleDriveNewlyVisibleDocumentService(
        client=client,
        roots=roots,
        documents=PostgresGoogleDriveDocumentState(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    )

    with pytest.raises(ValueError, match="successor is not current"):
        service.acquire(
            plan,
            membership=membership,
            promotion=promotion,
            authority=authority,
            permission_policy=_policy(
                authority,
                google_drive_authority_digest_v1(authority),
            ),
            observed_at=NOW,
            now=NOW,
        )
    assert client.calls == []


def test_new_document_rejects_missing_durable_successor_before_provider_read(
    connection_factory,
) -> None:
    (
        authority,
        objects,
        broker,
        roots,
        _,
        plan,
        membership,
        promotion,
    ) = _promoted_entry(connection_factory)
    with connection_factory() as connection:
        connection.execute(
            "DELETE FROM connector_runtime.google_drive_lifecycle_successors "
            "WHERE tenant_id=%s AND plan_digest=%s",
            (str(authority.tenant_id), promotion.plan_digest),
        )
    client = _NoCallClient()
    service = GoogleDriveNewlyVisibleDocumentService(
        client=client,
        roots=roots,
        documents=PostgresGoogleDriveDocumentState(connection_factory),
        successors=PostgresGoogleDriveLifecycleSuccessorState(connection_factory),
        objects=objects,
        broker=broker,
    )

    with pytest.raises(ValueError, match="successor is not staged"):
        service.acquire(
            plan,
            membership=membership,
            promotion=promotion,
            authority=authority,
            permission_policy=_policy(
                authority,
                google_drive_authority_digest_v1(authority),
            ),
            observed_at=NOW,
            now=NOW,
        )
    assert client.calls == []
