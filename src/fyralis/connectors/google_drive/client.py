from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

from .types import (
    GoogleDriveConsistentDocumentReadV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveTrustedRootV1,
)

_FILE_FIELDS = "kind,id,name,mimeType,createdTime,modifiedTime,trashed,parents,driveId"
_DOCUMENT_FIELDS = "documentId,title,tabs"
_GOOGLE_DOCUMENT_MIME_TYPE = "application/vnd.google-apps.document"


class GoogleDriveAcquisitionError(Exception):
    """Safe Google Drive acquisition failure without credentials or provider content."""


class GoogleDriveProviderFreeClientV1:
    """Read one selected root document through a read-only metadata consistency fence."""

    def __init__(
        self,
        configuration: GoogleDriveProviderFreeConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        current_authority: Callable[[], GoogleDriveInstallationAuthorityV1],
    ) -> None:
        self._configuration = configuration
        self._current_authority = current_authority
        self._drive = SourceHttpClient(
            base_url=configuration.drive_base_url,
            credential=credential,
            limits=configuration.http_limits,
        )
        self._docs = SourceHttpClient(
            base_url=configuration.docs_base_url,
            credential=credential,
            limits=configuration.http_limits,
        )

    def __repr__(self) -> str:
        return f"GoogleDriveProviderFreeClientV1(drive={self._drive!r}, docs={self._docs!r})"

    def read_selected_google_doc(self, root_file_id: str) -> GoogleDriveConsistentDocumentReadV1:
        expected = self._configuration.authority
        self._assert_current(expected)
        if not expected.enabled:
            raise GoogleDriveAcquisitionError("Google Drive connector is disabled")
        root = next(
            (item for item in expected.selected_roots if item.root_file_id == root_file_id),
            None,
        )
        if root is None:
            raise GoogleDriveAcquisitionError("Google Drive resource is outside selected roots")

        try:
            self._verify_provider_principal(expected)
            before_response = self._drive.get(
                f"/drive/v3/files/{root_file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            before = _file_metadata(before_response.payload, root)
            document_response = self._docs.get(
                f"/v1/documents/{root_file_id}",
                query={"includeTabsContent": "true", "fields": _DOCUMENT_FIELDS},
            )
            _document(document_response.payload, root_file_id)
            after_response = self._drive.get(
                f"/drive/v3/files/{root_file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            after = _file_metadata(after_response.payload, root)
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error

        if before != after:
            raise GoogleDriveAcquisitionError("Google Drive metadata changed during content read")
        self._assert_current(expected)
        metadata_bytes = _canonical_json(before)
        return GoogleDriveConsistentDocumentReadV1(
            authority_digest=hashlib.sha256(
                _canonical_json(expected.model_dump(mode="json"))
            ).hexdigest(),
            root_file_id=root_file_id,
            metadata_before_raw=before_response.raw,
            document_raw=document_response.raw,
            metadata_after_raw=after_response.raw,
            metadata_before_raw_digest=hashlib.sha256(before_response.raw).hexdigest(),
            metadata_digest=hashlib.sha256(metadata_bytes).hexdigest(),
            document_digest=hashlib.sha256(document_response.raw).hexdigest(),
            metadata_after_raw_digest=hashlib.sha256(after_response.raw).hexdigest(),
        )

    def _assert_current(self, expected: GoogleDriveInstallationAuthorityV1) -> None:
        if self._current_authority() != expected:
            raise GoogleDriveAcquisitionError("Google Drive authority changed during read")

    def _verify_provider_principal(self, authority: GoogleDriveInstallationAuthorityV1) -> None:
        payload = self._drive.get("/drive/v3/about", query={"fields": "user(permissionId)"}).payload
        if set(payload) != {"user"} or type(payload["user"]) is not dict:
            raise GoogleDriveAcquisitionError("Google Drive returned malformed provider identity")
        user = payload["user"]
        assert isinstance(user, dict)
        if set(user) != {"permissionId"} or type(user["permissionId"]) is not str:
            raise GoogleDriveAcquisitionError("Google Drive returned malformed provider identity")
        if user["permissionId"] != authority.provider_principal_id:
            raise GoogleDriveAcquisitionError(
                "Google Drive provider principal does not match authority"
            )


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def _file_metadata(payload: dict[str, object], root: GoogleDriveTrustedRootV1) -> dict[str, object]:
    required = {
        "kind",
        "id",
        "name",
        "mimeType",
        "createdTime",
        "modifiedTime",
        "trashed",
    }
    allowed = required | {"parents", "driveId"}
    if not required <= set(payload) or not set(payload) <= allowed:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed file metadata")
    if (
        payload["kind"] != "drive#file"
        or payload["id"] != root.root_file_id
        or type(payload["name"]) is not str
        or not payload["name"]
        or payload["mimeType"] != _GOOGLE_DOCUMENT_MIME_TYPE
        or type(payload["trashed"]) is not bool
    ):
        raise GoogleDriveAcquisitionError("Google Drive returned malformed file metadata")
    if payload["trashed"] is True:
        raise GoogleDriveAcquisitionError("selected Google Drive document is trashed")
    for field in ("createdTime", "modifiedTime"):
        value = payload[field]
        if type(value) is not str or not _aware_rfc3339(value):
            raise GoogleDriveAcquisitionError("Google Drive returned malformed file metadata")
    parents = payload.get("parents", [])
    if (
        type(parents) is not list
        or len(parents) > 1
        or any(type(value) is not str or not value for value in parents)
    ):
        raise GoogleDriveAcquisitionError("Google Drive returned malformed file metadata")
    drive_id = payload.get("driveId")
    if root.shared_drive_id is None:
        if drive_id is not None:
            raise GoogleDriveAcquisitionError("Google Drive file escaped its selected root scope")
    elif drive_id != root.shared_drive_id:
        raise GoogleDriveAcquisitionError("Google Drive file escaped its selected Shared Drive")
    return payload


def _aware_rfc3339(value: str) -> bool:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _document(payload: dict[str, object], root_file_id: str) -> dict[str, object]:
    if set(payload) != {"documentId", "title", "tabs"}:
        raise GoogleDriveAcquisitionError("Google Docs returned malformed document content")
    if payload["documentId"] != root_file_id:
        raise GoogleDriveAcquisitionError("Google Docs document identity does not match request")
    if type(payload["title"]) is not str or type(payload["tabs"]) is not list:
        raise GoogleDriveAcquisitionError("Google Docs returned malformed document content")
    return payload
