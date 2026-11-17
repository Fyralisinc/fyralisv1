"""Disabled sample bounds and permission/body consistency controls."""

import json

import pytest
from pydantic import SecretStr

from fyralis.app.source_onboarding_google_drive_canary import probe_disabled_drive_body_v1
from fyralis.connectors.google_drive.client import GoogleDriveAcquisitionError
from fyralis.connectors.google_drive.types import GoogleDrivePermissionBindingV1
from fyralis.connectors.http import SourceHttpClient, SourceRuntimeCredentialV1
from tests.app.google_drive_canary_fixtures import metadata, probe_responses, response
from tests.connectors.test_google_drive_provider_free_inventory import _config
from tests.connectors.test_source_http import mock_source


def probe(origin):
    original = _config(origin)
    configuration = original.model_copy(
        update={
            "authority": original.authority.model_copy(update={"enabled": False}),
            "sheets_base_url": origin,
        }
    )
    client = SourceHttpClient(
        base_url=origin,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        limits=configuration.http_limits,
    )
    return probe_disabled_drive_body_v1(
        configuration=configuration,
        root=configuration.authority.selected_roots[0],
        limit=2,
        drive=client,
        docs=client,
        sheets=client,
        bindings=(
            GoogleDrivePermissionBindingV1(
                permission_id="permission-alice",
                grantee_type="user",
                fyralis_subject_id="principal-alice",
                provider_email_address="alice@example.com",
            ),
        ),
        validate_current=lambda: None,
    )


@pytest.mark.parametrize(
    "fault",
    [
        "empty",
        "clipped",
        "foreign-parent",
        "metadata",
        "permissions",
        "permission-bound",
        "docs-malformed",
    ],
)
def test_sample_failures_never_qualify_body(fault):
    responses = probe_responses(root="folder-root")
    if fault == "empty":
        responses = [response({"files": []})]
    elif fault == "clipped":
        rows = []
        for index in range(2):
            item = metadata(root="folder-root")
            item.update(id=f"unsupported{index}", mimeType="application/x-unsupported")
            rows.append(item)
        responses = [response({"files": rows, "nextPageToken": "not-an-inventory"})]
    elif fault == "foreign-parent":
        item = metadata(root="folder-root", parent="foreign")
        responses = [response({"files": [item]})]
    elif fault == "metadata":
        changed = metadata(root="folder-root")
        changed["modifiedTime"] = "2026-11-08T00:00:00Z"
        responses[-2] = response(changed)
    elif fault == "permission-bound":
        responses = [
            responses[0],
            response({"kind": "drive#permissionList", "permissions": [], "nextPageToken": "page1"}),
            response({"kind": "drive#permissionList", "permissions": [], "nextPageToken": "page2"}),
        ]
    elif fault == "permissions":
        responses[-1] = response({"kind": "drive#permissionList", "permissions": []})
    else:
        responses = [
            *responses[:3],
            response({"documentId": "doc_1", "title": "Not a body", "tabs": []}),
        ]
    expected_requests = len(responses)
    with mock_source(responses) as (origin, requests):
        with pytest.raises((ValueError, GoogleDriveAcquisitionError)):
            probe(origin)
        assert len(requests) <= expected_requests


@pytest.mark.parametrize("moved", [False, True])
def test_bounded_nested_folder_finds_real_body_without_complete_root_claim(moved):
    folder = metadata(root="folder-root")
    folder.update(id="nested", mimeType="application/vnd.google-apps.folder")
    responses = probe_responses(root="folder-root")
    for index in (0, 2, 4):
        payload = json.loads(responses[index][2])
        if index == 0:
            payload["files"][0]["parents"] = ["nested"]
        else:
            payload["parents"] = ["nested"]
        responses[index] = response(payload)
    responses.insert(0, response({"files": [folder]}))
    closing_folder = dict(folder)
    if moved:
        closing_folder["parents"] = ["foreign-root"]
    responses.insert(-1, response(closing_folder))
    with mock_source(responses) as (origin, requests):
        if moved:
            with pytest.raises(ValueError, match="ancestor changed"):
                probe(origin)
            assert len(requests) == 7
        else:
            assert probe(origin) == 1
            assert len(requests) == 8
        assert "pageSize=2" in requests[0][0] and "pageSize=1" in requests[1][0]
