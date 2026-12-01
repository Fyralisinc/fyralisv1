from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app.google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from fyralis.app.google_drive_lifecycle_successor_state import (
    GoogleDriveLifecycleSuccessorCaptureService,
    PostgresGoogleDriveLifecycleSuccessorState,
)
from fyralis.connectors import (
    GoogleDriveProviderFreeClientV1,
    PostgresGoogleDriveRootCustody,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_custodied_membership import _successor_receipt
from tests.app.test_google_drive_tracked_refresh import NOW, _setup
from tests.app.test_google_drive_visibility_loss import _refresh_plan
from tests.connectors.test_google_drive_provider_free_inventory import _config, _file, _raw
from tests.connectors.test_source_http import mock_source


def test_successor_capture_custodies_and_stages_mock_provider_inventory(
    connection_factory,
) -> None:
    authority, objects, broker, prior, _, _, _, _, _, _, stable, _ = _setup(connection_factory)
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admission = journal.admit(plan, stable=stable, authority=authority)
    folder = "application/vnd.google-apps.folder"
    document = "application/vnd.google-apps.document"
    responses = [
        (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-11"})),
        (200, {}, _raw(_file("folder-root", "Root", folder, parent=None))),
        (
            200,
            {},
            _raw({"files": [_file("doc-child", "Child", document, parent="folder-root")]}),
        ),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [],
                    "newStartPageToken": "token-12",
                }
            ),
        ),
    ]
    state = PostgresGoogleDriveLifecycleSuccessorState(connection_factory, clock=FrozenClock(NOW))
    with mock_source(responses) as (drive_url, requests):
        client = GoogleDriveProviderFreeClientV1(
            _config(drive_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        service = GoogleDriveLifecycleSuccessorCaptureService(
            client=client,
            successors=state,
            objects=objects,
            broker=broker,
        )
        staged = service.capture_and_stage(
            plan,
            prior_root_receipt=prior,
            authority=authority,
        )
        resumed = service.capture_and_stage(
            plan,
            prior_root_receipt=prior,
            authority=authority,
        )
        with pytest.raises(ValueError, match="capture authority does not match"):
            service.capture_and_stage(
                plan,
                prior_root_receipt=prior,
                authority=authority.model_copy(update={"enabled": False}),
            )

    assert staged.plan_digest == admission.plan_digest
    assert staged.successor_root_receipt.root_file_id == plan.root_file_id
    assert staged.successor_root_receipt.stable_inventory_digest != (prior.stable_inventory_digest)
    assert state.load(authority.tenant_id, admission.plan_digest) == staged
    assert resumed == staged
    assert len(requests) == 5


def test_successor_stage_is_exact_durable_and_idempotent(connection_factory) -> None:
    authority, objects, broker, prior, _, _, _, _, _, _, stable, _ = _setup(connection_factory)
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    admitted = journal.admit(plan, stable=stable, authority=authority)
    successor = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    state = PostgresGoogleDriveLifecycleSuccessorState(connection_factory, clock=FrozenClock(NOW))

    staged = state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )
    replay = state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=successor,
        authority=authority,
        objects=objects,
    )

    assert replay == staged
    assert staged.plan_digest == admitted.plan_digest
    assert staged.successor_root_receipt == successor
    assert state.load(authority.tenant_id, admitted.plan_digest) == staged


def test_successor_stage_rejects_collision_and_changed_current_root(connection_factory) -> None:
    authority, objects, broker, prior, _, _, _, _, _, _, stable, _ = _setup(connection_factory)
    plan = _refresh_plan(authority, stable)
    journal = GoogleDriveLifecycleJournal(connection_factory, clock=FrozenClock(NOW))
    journal.admit(plan, stable=stable, authority=authority)
    second_plan = plan.model_copy(update={"change_page_digest": "f" * 64})
    journal.admit(second_plan, stable=stable, authority=authority)
    first = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=False,
    )
    state = PostgresGoogleDriveLifecycleSuccessorState(connection_factory, clock=FrozenClock(NOW))
    state.stage(
        plan,
        prior_root_receipt=prior,
        successor_root_receipt=first,
        authority=authority,
        objects=objects,
    )
    different = _successor_receipt(
        authority,
        objects,
        broker,
        include_doc_child=True,
        include_doc_new=True,
    )
    with pytest.raises(ValueError, match="successor identity collided"):
        state.stage(
            plan,
            prior_root_receipt=prior,
            successor_root_receipt=different,
            authority=authority,
            objects=objects,
        )

    roots = PostgresGoogleDriveRootCustody(connection_factory)
    roots.select_current(
        authority,
        first,
        expected_previous_digest=prior.stable_inventory_digest,
        objects=objects,
        now=NOW + timedelta(minutes=1),
    )
    with pytest.raises(ValueError, match="exact current prior root"):
        state.stage(
            second_plan,
            prior_root_receipt=prior,
            successor_root_receipt=different,
            authority=authority,
            objects=objects,
        )
