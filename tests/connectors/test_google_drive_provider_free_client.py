from __future__ import annotations

import json
from hashlib import sha256

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveConsistentDocumentReadV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveTrustedRootV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import AccessLabel
from tests.connectors.test_source_http import mock_source


def _json(value: object, *, sort_keys: bool = True) -> bytes:
    return json.dumps(value, sort_keys=sort_keys, separators=(",", ":")).encode()


def _authority(*, generation: int = 3) -> GoogleDriveInstallationAuthorityV1:
    return GoogleDriveInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="google-drive:synthetic",
        connector_installation_id="google-drive-installation-synthetic",
        installation_generation=generation,
        provider_principal_id="provider-user-1042",
        selected_roots=(
            GoogleDriveTrustedRootV1(
                root_file_id="doc-root",
                display_name="Selected document",
                access_ceiling=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"drive-doc-root"}),
                ),
            ),
        ),
    )


def _metadata(*, modified_time: str = "2026-10-06T04:05:06.123Z") -> dict[str, object]:
    return {
        "kind": "drive#file",
        "id": "doc-root",
        "name": "Architecture brief",
        "mimeType": "application/vnd.google-apps.document",
        "createdTime": "2026-09-01T01:02:03.456Z",
        "modifiedTime": modified_time,
        "trashed": False,
        "parents": ["folder-parent"],
    }


def _configuration(drive_base_url: str, docs_base_url: str) -> GoogleDriveProviderFreeConfigV1:
    return GoogleDriveProviderFreeConfigV1(
        authority=_authority(),
        drive_base_url=drive_base_url,
        docs_base_url=docs_base_url,
        http_limits=SourceHttpLimitsV1(max_attempts=1, max_response_bytes=1_048_576),
    )


def test_configuration_accepts_only_exact_service_specific_live_origins() -> None:
    configuration = GoogleDriveProviderFreeConfigV1(
        authority=_authority(),
        drive_base_url="https://www.googleapis.com",
        docs_base_url="https://docs.googleapis.com",
        sheets_base_url="https://sheets.googleapis.com",
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )

    assert configuration.drive_base_url == "https://www.googleapis.com"
    assert configuration.docs_base_url == "https://docs.googleapis.com"
    assert configuration.sheets_base_url == "https://sheets.googleapis.com"
    for field, value in (
        ("drive_base_url", "https://docs.googleapis.com"),
        ("docs_base_url", "https://www.googleapis.com"),
        ("sheets_base_url", "https://evil.example"),
    ):
        with pytest.raises(ValueError, match="Google API origin"):
            GoogleDriveProviderFreeConfigV1(
                **{
                    **configuration.model_dump(mode="python"),
                    field: value,
                }
            )


def test_selected_google_doc_read_verifies_principal_and_metadata_content_fence() -> None:
    token = "synthetic-google-credential-never-log"
    before = _metadata()
    document = {
        "documentId": "doc-root",
        "title": "Architecture brief",
        "tabs": [{"tabProperties": {"tabId": "t.0"}, "documentTab": {"body": {}}}],
    }
    # Semantically identical metadata uses different JSON field ordering and whitespace.
    after = json.dumps(before, sort_keys=False, indent=2).encode()
    drive_responses = [
        (200, {}, _json({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _json(before)),
        (200, {}, after),
    ]
    with (
        mock_source(drive_responses) as (drive_url, drive_requests),
        mock_source([(200, {}, _json(document))]) as (docs_url, docs_requests),
    ):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _configuration(drive_url, docs_url),
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
            current_authority=lambda: authority,
        )

        result = client.read_selected_google_doc("doc-root")

    assert result.selected_root_file_id == "doc-root"
    assert result.file_id == "doc-root"
    assert result.metadata == before
    assert result.document == document
    assert result.metadata_before_raw == _json(before)
    assert result.metadata_after_raw == after
    assert result.document_raw == _json(document)
    assert len(result.metadata_digest) == 64
    assert len(result.document_digest) == 64
    assert token not in repr(client)
    assert drive_requests == [
        (
            "/drive/v3/about?fields=user%28permissionId%29",
            f"Bearer {token}",
        ),
        (
            "/drive/v3/files/doc-root?supportsAllDrives=true&fields="
            "kind%2Cid%2Cname%2CmimeType%2CcreatedTime%2CmodifiedTime%2Ctrashed%2Cparents%2CdriveId",
            f"Bearer {token}",
        ),
        (
            "/drive/v3/files/doc-root?supportsAllDrives=true&fields="
            "kind%2Cid%2Cname%2CmimeType%2CcreatedTime%2CmodifiedTime%2Ctrashed%2Cparents%2CdriveId",
            f"Bearer {token}",
        ),
    ]
    assert docs_requests == [
        (
            "/v1/documents/doc-root?includeTabsContent=true&fields=documentId%2Ctitle%2Ctabs",
            f"Bearer {token}",
        )
    ]


def test_document_read_rejects_unselected_root_before_http() -> None:
    with (
        mock_source([]) as (drive_url, drive_requests),
        mock_source([]) as (docs_url, docs_requests),
    ):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _configuration(drive_url, docs_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="outside selected roots"):
            client.read_selected_google_doc("other-document")

    assert drive_requests == []
    assert docs_requests == []


def test_document_read_rejects_wrong_provider_principal() -> None:
    with (
        mock_source([(200, {}, _json({"user": {"permissionId": "provider-user-other"}}))]) as (
            drive_url,
            drive_requests,
        ),
        mock_source([]) as (docs_url, docs_requests),
    ):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _configuration(drive_url, docs_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="provider principal"):
            client.read_selected_google_doc("doc-root")

    assert len(drive_requests) == 1
    assert docs_requests == []


def test_document_read_rejects_metadata_change_and_document_identity_mismatch() -> None:
    with (
        mock_source(
            [
                (200, {}, _json({"user": {"permissionId": "provider-user-1042"}})),
                (200, {}, _json(_metadata())),
                (
                    200,
                    {},
                    _json(_metadata(modified_time="2026-10-06T04:05:07.123Z")),
                ),
            ]
        ) as (drive_url, _),
        mock_source(
            [
                (
                    200,
                    {},
                    _json({"documentId": "doc-root", "title": "Architecture brief", "tabs": []}),
                )
            ]
        ) as (docs_url, _),
    ):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _configuration(drive_url, docs_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="changed during content read"):
            client.read_selected_google_doc("doc-root")

    with (
        mock_source(
            [
                (200, {}, _json({"user": {"permissionId": "provider-user-1042"}})),
                (200, {}, _json(_metadata())),
            ]
        ) as (drive_url, _),
        mock_source([(200, {}, _json({"documentId": "wrong", "title": "Wrong", "tabs": []}))]) as (
            docs_url,
            _,
        ),
    ):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _configuration(drive_url, docs_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="document identity"):
            client.read_selected_google_doc("doc-root")


def test_document_read_rejects_installation_generation_change() -> None:
    authorities = iter((_authority(), _authority(generation=4)))
    with (
        mock_source(
            [
                (200, {}, _json({"user": {"permissionId": "provider-user-1042"}})),
                (200, {}, _json(_metadata())),
                (200, {}, _json(_metadata())),
            ]
        ) as (drive_url, _),
        mock_source(
            [
                (
                    200,
                    {},
                    _json({"documentId": "doc-root", "title": "Architecture brief", "tabs": []}),
                )
            ]
        ) as (docs_url, _),
    ):
        client = GoogleDriveProviderFreeClientV1(
            _configuration(drive_url, docs_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: next(authorities),
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="authority changed"):
            client.read_selected_google_doc("doc-root")


def test_configuration_rejects_unapproved_non_loopback_origins() -> None:
    with pytest.raises(ValueError, match="Google API origin"):
        _configuration("https://drive.example", "http://127.0.0.1:7002")
    with pytest.raises(ValueError, match="Google API origin"):
        _configuration("http://127.0.0.1:7001", "https://docs.example")


def test_document_read_contract_rejects_raw_payload_substitution() -> None:
    before = _json(_metadata())
    document = _json({"documentId": "doc-root", "title": "Architecture brief", "tabs": []})
    payload = {
        "authority_digest": "a" * 64,
        "selected_root_file_id": "doc-root",
        "file_id": "doc-root",
        "metadata_before_raw": before,
        "document_raw": document,
        "metadata_after_raw": before,
        "metadata_before_raw_digest": sha256(before).hexdigest(),
        "metadata_digest": sha256(_json(_metadata())).hexdigest(),
        "document_digest": sha256(document).hexdigest(),
        "metadata_after_raw_digest": sha256(before).hexdigest(),
    }
    GoogleDriveConsistentDocumentReadV1(**payload)

    payload["document_raw"] = _json({"documentId": "doc-root", "title": "substituted", "tabs": []})
    with pytest.raises(ValueError, match="digest does not match"):
        GoogleDriveConsistentDocumentReadV1(**payload)

    malformed = _json({"documentId": "doc-root"})
    payload["document_raw"] = malformed
    payload["document_digest"] = sha256(malformed).hexdigest()
    with pytest.raises(ValueError, match="malformed document content"):
        GoogleDriveConsistentDocumentReadV1(**payload)
