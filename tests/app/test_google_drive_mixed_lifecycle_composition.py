from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
    GoogleDrivePostPromotionFileResultV1,
)
from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.app.google_drive_post_promotion_work import PostgresGoogleDrivePostPromotionWork
from fyralis.app.google_drive_post_promotion_worker import GoogleDrivePostPromotionWorker
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.connectors import (
    GoogleDriveMixedNormalizationStatusV1,
    GoogleDrivePermissionBindingV1,
    GoogleDriveProviderFreeClientV1,
    PostgresGoogleDriveDocumentState,
    SourceRuntimeCredentialV1,
    google_drive_authority_digest_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import _principal, _register_source
from tests.app.test_google_drive_newly_visible_document import _promoted_entry
from tests.app.test_google_drive_post_promotion_authorization import _authorization_worker
from tests.app.test_google_drive_tracked_refresh import NOW
from tests.connectors.test_google_drive_file_content_custody import _sheet_payload
from tests.connectors.test_google_drive_pdf_parser import _pdf
from tests.connectors.test_google_drive_permission_entitlement import _policy
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import _config, _file, _raw
from tests.connectors.test_source_http import mock_source


class _MixedClient:
    def __init__(self, fence: object) -> None:
        self.fence = fence
        self.calls = 0

    def read_custodied_file_with_permissions(
        self, receipt: object, objects: object, file_id: str
    ) -> object:
        self.calls += 1
        return self.fence


def _mixed_fence(authority, roots, objects, *, file_id, name, mime_type, content):
    metadata = _file(file_id, name, mime_type, parent="folder-root")
    user = _permission("user-1", "user", "reader", inherited=False)
    drive_responses = [
        (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
        (200, {}, _raw({"kind": "drive#permissionList", "permissions": [user]})),
        (200, {}, _raw(metadata)),
    ]
    if mime_type != "application/vnd.google-apps.spreadsheet":
        drive_responses.append((200, {"Content-Type": mime_type}, content))
    drive_responses.extend(
        [
            (200, {}, _raw(metadata)),
            (200, {}, _raw({"kind": "drive#permissionList", "permissions": [user]})),
        ]
    )
    sheet_payload = _sheet_payload()
    sheet_payload["spreadsheetId"] = file_id
    sheet_payload["properties"]["title"] = name  # type: ignore[index]
    with (
        mock_source(drive_responses) as (drive_url, _),
        mock_source([(200, {"Content-Type": "application/json"}, _raw(sheet_payload))]) as (
            sheets_url,
            _,
        ),
    ):
        client = GoogleDriveProviderFreeClientV1(
            _config(drive_url).model_copy(update={"sheets_base_url": sheets_url}),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda root: roots.current(authority, root),
        )
        current = roots.current(authority, "folder-root")
        assert current is not None
        return client.read_custodied_file_with_permissions(current, objects, file_id)


def _prepared_worker(
    connection_factory,
    *,
    authority,
    objects,
    broker,
    roots,
    plan,
    promotion,
    policy,
    fence,
):
    successors = PostgresGoogleDriveLifecycleSuccessorState(connection_factory)
    work = PostgresGoogleDrivePostPromotionWork(
        connection_factory,
        journal=GoogleDriveLifecycleJournal(connection_factory),
        successors=successors,
        clock=FrozenClock(NOW),
    )
    preparation = work.prepare(
        plan,
        promotion=promotion,
        authority=authority,
        permission_policy=policy,
        source_authority_version=3,
        objects=objects,
    )
    documents = PostgresGoogleDriveDocumentState(connection_factory)
    client = _MixedClient(fence)
    worker = GoogleDrivePostPromotionWorker(
        work=work,
        current_files=GoogleDriveCurrentFileAcquisitionService(
            client=client,
            roots=roots,
            documents=documents,
            objects=objects,
            broker=broker,
        ),
        successors=successors,
    )
    return preparation, work, documents, client, worker


@pytest.mark.parametrize(
    ("file_id", "mime_type", "name", "content", "content_family"),
    [
        (
            "sheet-new",
            "application/vnd.google-apps.spreadsheet",
            "Quarterly Metrics",
            b"",
            "google_sheet",
        ),
        (
            "pdf-new",
            "application/pdf",
            "Signed Agreement.pdf",
            _pdf("Signed agreement"),
            "pdf",
        ),
        (
            "text-new",
            "text/markdown",
            "Meeting summary.md",
            b"Decision: ship the Drive path.\nOwner: Platform",
            "text",
        ),
    ],
)
def test_new_mixed_file_composes_through_grounding_and_authorization(
    connection_factory,
    file_id: str,
    mime_type: str,
    name: str,
    content: bytes,
    content_family: str,
) -> None:
    authority, objects, broker, roots, _, plan, _, promotion = _promoted_entry(
        connection_factory,
        new_file_id=file_id,
        new_mime_type=mime_type,
        new_name=name,
    )
    fence = _mixed_fence(
        authority,
        roots,
        objects,
        file_id=file_id,
        name=name,
        mime_type=mime_type,
        content=content,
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
    preparation, work, documents, client, worker = _prepared_worker(
        connection_factory,
        authority=authority,
        objects=objects,
        broker=broker,
        roots=roots,
        plan=plan,
        promotion=promotion,
        policy=policy,
        fence=fence,
    )

    completed = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        authority=authority,
        objects=objects,
        worker_id=f"{content_family}-post-promotion",
        lease_until=NOW + timedelta(minutes=1),
        now=NOW,
    )
    stored = work.completed_results(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
    )[0].result
    assert isinstance(stored, GoogleDrivePostPromotionFileResultV1)
    assert preparation.work_count == 1
    assert completed.outcome == "completed"
    assert stored.acquisition.outcome == "selected"
    assert stored.acquisition.normalization is not None
    assert stored.acquisition.normalization.content_family == content_family
    assert client.calls == 1

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    authorization = _authorization_worker(connection_factory, work, documents, evidence)
    pending = authorization.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )
    assert [item.outcome for item in pending.items] == ["pending_grounding"]

    grounding = ExactGroundingWorker(
        connection_factory, evidence, clock=FrozenClock(NOW)
    ).run_batch(
        worker_id=f"{content_family}-grounder",
        limit=100,
        lease_until=NOW + timedelta(minutes=1),
    )
    authorized = authorization.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert grounding.claimed > 0
    assert [item.outcome for item in authorized.items] == ["authorized"]
    assert authorized.items[0].authorization is not None
    assert authorized.items[0].authorization.ready_evidence_ids


def test_image_only_pdf_parks_without_evidence_or_grounding(connection_factory) -> None:
    authority, objects, broker, roots, _, plan, _, promotion = _promoted_entry(
        connection_factory,
        new_file_id="pdf-new",
        new_mime_type="application/pdf",
        new_name="Scanned Agreement.pdf",
    )
    fence = _mixed_fence(
        authority,
        roots,
        objects,
        file_id="pdf-new",
        name="Scanned Agreement.pdf",
        mime_type="application/pdf",
        content=_pdf(),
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
    preparation, work, documents, client, worker = _prepared_worker(
        connection_factory,
        authority=authority,
        objects=objects,
        broker=broker,
        roots=roots,
        plan=plan,
        promotion=promotion,
        policy=policy,
        fence=fence,
    )

    completed = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        authority=authority,
        objects=objects,
        worker_id="pdf-post-promotion",
        lease_until=NOW + timedelta(minutes=1),
        now=NOW,
    )
    replay = worker.run_once(
        tenant_id=authority.tenant_id,
        plan=plan,
        authority=authority,
        objects=objects,
        worker_id="pdf-post-promotion-replay",
        lease_until=NOW + timedelta(minutes=2),
        now=NOW,
    )
    stored = work.completed_results(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
    )[0].result
    assert isinstance(stored, GoogleDrivePostPromotionFileResultV1)
    assert preparation.work_count == 1
    assert completed.outcome == "completed"
    assert replay.outcome == "idle"
    assert stored.acquisition.outcome == "parked"
    assert stored.acquisition.normalization is not None
    assert (
        stored.acquisition.normalization.status
        is GoogleDriveMixedNormalizationStatusV1.OCR_REQUIRED
    )
    assert documents.current_selection(authority, "pdf-new", objects=objects) is None
    assert client.calls == 1

    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    authorization = _authorization_worker(connection_factory, work, documents, evidence)
    terminal = authorization.authorize_completed(
        tenant_id=authority.tenant_id,
        plan_digest=promotion.plan_digest,
        authority=authority,
        objects=objects,
        principal=_principal(),
    )

    assert [item.outcome for item in terminal.items] == ["parked"]
