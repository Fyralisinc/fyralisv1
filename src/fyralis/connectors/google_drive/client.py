from __future__ import annotations

import hashlib
import json
from collections import deque
from collections.abc import Callable
from datetime import datetime

from pydantic import ValidationError

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)

from .content import (
    GoogleDriveContentDispositionV1,
    GoogleDriveContentFamilyV1,
    GoogleDriveFileManifestV1,
    classify_google_drive_file_v1,
)
from .types import (
    GoogleDriveAcquiredContentFamilyV1,
    GoogleDriveCapturedPageKindV1,
    GoogleDriveCapturedPageV1,
    GoogleDriveCapturedPermissionPageV1,
    GoogleDriveChangePageV1,
    GoogleDriveChangeV1,
    GoogleDriveConsistentDocumentReadV1,
    GoogleDriveConsistentFilePermissionFenceV1,
    GoogleDriveConsistentFileReadV1,
    GoogleDriveConsistentPermissionFenceV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveRootInventoryV1,
    GoogleDriveStableRootCaptureV1,
    GoogleDriveStableRootInventoryV1,
    GoogleDriveTrustedRootV1,
    _strict_json_object,
)

_FILE_FIELDS = "kind,id,name,mimeType,createdTime,modifiedTime,trashed,parents,driveId"
_DOCUMENT_FIELDS = "documentId,title,tabs"
_GOOGLE_DOCUMENT_MIME_TYPE = "application/vnd.google-apps.document"
_GOOGLE_FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
_LIST_FIELDS = f"nextPageToken,files({_FILE_FIELDS})"
_PERMISSION_FIELDS = (
    "kind,nextPageToken,"
    "permissions(id,type,role,emailAddress,domain,deleted,"
    "permissionDetails(permissionType,inheritedFrom,role,inherited))"
)


class GoogleDriveAcquisitionError(Exception):
    """Safe Google Drive acquisition failure without credentials or provider content."""


class GoogleDriveAcquisitionUnavailable(SourceHttpUnavailable, GoogleDriveAcquisitionError):
    """Bounded provider transport retries exhausted; retain acquisition error compatibility."""


class GoogleDriveProviderFreeClientV1:
    """Read one selected root document through a read-only metadata consistency fence."""

    def __init__(
        self,
        configuration: GoogleDriveProviderFreeConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        current_authority: Callable[[], GoogleDriveInstallationAuthorityV1],
        current_custody: Callable[[str], GoogleDriveRootCustodyReceiptV1 | None] | None = None,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
    ) -> None:
        self._configuration = configuration
        self._current_authority = current_authority
        self._current_custody = current_custody
        self._issued_inventory_digests: dict[str, str] = {}
        self._drive = SourceHttpClient(
            base_url=configuration.drive_base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
        )
        self._docs = SourceHttpClient(
            base_url=configuration.docs_base_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
        )
        self._sheets = (
            None
            if configuration.sheets_base_url is None
            else SourceHttpClient(
                base_url=configuration.sheets_base_url,
                credential=credential,
                credential_refresh=credential_refresh,
                limits=configuration.http_limits,
            )
        )

    def __repr__(self) -> str:
        return (
            "GoogleDriveProviderFreeClientV1("
            f"drive={self._drive!r}, docs={self._docs!r}, sheets={self._sheets!r})"
        )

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
        return self._read_google_doc(expected, root, root_file_id, inventory_digest=None)

    def read_inventory_google_doc(
        self, stable: GoogleDriveStableRootInventoryV1, file_id: str
    ) -> GoogleDriveConsistentDocumentReadV1:
        expected, root, inventory_digest = self._inventory_document_context(stable, file_id)
        return self._read_google_doc(expected, root, file_id, inventory_digest=inventory_digest)

    def read_custodied_google_doc_with_permissions(
        self, receipt: GoogleDriveRootCustodyReceiptV1, objects: object, file_id: str
    ) -> GoogleDriveConsistentPermissionFenceV1:
        from .custody import replay_google_drive_root_custody_v1

        current_custody = self._current_custody
        if current_custody is None or current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody receipt is not current")
        stable = replay_google_drive_root_custody_v1(
            receipt, self._configuration.authority, objects=objects
        )
        self._issued_inventory_digests[stable.inventory.root_file_id] = _contract_digest(stable)
        expected, root, inventory_digest = self._inventory_document_context(stable, file_id)
        result = self._read_google_doc_with_permissions(
            expected, root, file_id, inventory_digest=inventory_digest
        )
        if current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody changed during read")
        return result

    def crawl_selected_root_consistently(
        self, root_file_id: str
    ) -> GoogleDriveStableRootInventoryV1:
        return self._stable_selected_root(root_file_id, pages=None)

    def assert_current_authority(self) -> None:
        self._assert_current(self._configuration.authority)

    @property
    def max_change_pages(self) -> int:
        return self._configuration.crawl_limits.max_change_pages

    def capture_selected_root_consistently(
        self, root_file_id: str
    ) -> GoogleDriveStableRootCaptureV1:
        pages: list[GoogleDriveCapturedPageV1] = []
        stable = self._stable_selected_root(root_file_id, pages=pages)
        return GoogleDriveStableRootCaptureV1(
            stable_inventory=stable,
            pages=tuple(pages),
            stable_inventory_digest=_contract_digest(stable),
        )

    def fetch_change_page(self, root_file_id: str, cursor: str) -> GoogleDriveChangePageV1:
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
        if not cursor:
            raise GoogleDriveAcquisitionError("Google Drive change cursor is malformed")
        query: dict[str, str | int] = {
            "pageToken": cursor,
            "pageSize": min(self._configuration.crawl_limits.page_size, 1_000),
            "spaces": "drive",
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
            "includeRemoved": "true",
            "fields": (
                "kind,nextPageToken,newStartPageToken,changes(changeType,fileId,removed,driveId)"
            ),
        }
        if root.shared_drive_id is None:
            query["restrictToMyDrive"] = "true"
        else:
            query["driveId"] = root.shared_drive_id
        try:
            response = self._drive.get("/drive/v3/changes", query=query)
        except SourceHttpUnavailable as error:
            raise GoogleDriveAcquisitionUnavailable(
                "Google Drive provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error
        page = self._change_page(expected, root, cursor, response.payload, response.raw)
        self._assert_current(expected)
        return page

    def replay_change_page(
        self, root_file_id: str, cursor: str, raw_response: bytes
    ) -> GoogleDriveChangePageV1:
        expected = self._configuration.authority
        self._assert_current(expected)
        root = next(
            (item for item in expected.selected_roots if item.root_file_id == root_file_id),
            None,
        )
        if root is None:
            raise GoogleDriveAcquisitionError("Google Drive resource is outside selected roots")
        page = self._change_page(
            expected, root, cursor, _strict_json_object(raw_response), raw_response
        )
        self._assert_current(expected)
        return page

    def _change_page(
        self,
        expected: GoogleDriveInstallationAuthorityV1,
        root: GoogleDriveTrustedRootV1,
        cursor: str,
        payload: dict[str, object],
        raw_response: bytes,
    ) -> GoogleDriveChangePageV1:
        if (
            not set(payload) <= {"kind", "changes", "nextPageToken", "newStartPageToken"}
            or payload.get("kind") != "drive#changeList"
            or type(payload.get("changes")) is not list
        ):
            raise GoogleDriveAcquisitionError("Google Drive returned malformed change list")
        raw_changes = payload["changes"]
        assert isinstance(raw_changes, list)
        changes = tuple(_change(item) for item in raw_changes)
        if any(
            change.shared_drive_id != root.shared_drive_id
            or (change.change_type == "drive" and root.shared_drive_id is None)
            for change in changes
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive change escaped its selected drive scope"
            )
        next_token = payload.get("nextPageToken")
        new_token = payload.get("newStartPageToken")
        if next_token is None:
            if type(new_token) is not str or not new_token:
                raise GoogleDriveAcquisitionError(
                    "Google Drive returned incomplete terminal change list"
                )
            next_cursor = new_token
            complete = True
        else:
            if new_token is not None or type(next_token) is not str or not next_token:
                raise GoogleDriveAcquisitionError(
                    "Google Drive returned malformed change pagination"
                )
            if next_token == cursor:
                raise GoogleDriveAcquisitionError("Google Drive repeated a change cursor")
            next_cursor = next_token
            complete = False
        return GoogleDriveChangePageV1(
            installation_generation=expected.installation_generation,
            root_file_id=root.root_file_id,
            request_cursor=cursor,
            next_cursor=next_cursor,
            complete=complete,
            changes=changes,
            raw_response=raw_response,
            raw_digest=hashlib.sha256(raw_response).hexdigest(),
        )

    def _stable_selected_root(
        self,
        root_file_id: str,
        *,
        pages: list[GoogleDriveCapturedPageV1] | None,
    ) -> GoogleDriveStableRootInventoryV1:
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
            self._verify_provider_principal(expected, pages=pages, root=root)
            start_page_token = self._start_page_token(root, pages=pages)
            inventory = self._crawl_selected_root(expected, root, pages=pages)
            new_start_page_token, change_page_count = self._unchanged_since(
                root, start_page_token, pages=pages
            )
        except SourceHttpUnavailable as error:
            raise GoogleDriveAcquisitionUnavailable(
                "Google Drive provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error
        self._assert_current(expected)
        stable = GoogleDriveStableRootInventoryV1(
            authority_digest=_authority_digest(expected),
            inventory=inventory,
            start_page_token=start_page_token,
            new_start_page_token=new_start_page_token,
            change_page_count=change_page_count,
        )
        self._issued_inventory_digests[root_file_id] = _contract_digest(stable)
        return stable

    def read_custodied_google_doc(
        self, receipt: GoogleDriveRootCustodyReceiptV1, objects: object, file_id: str
    ) -> GoogleDriveConsistentDocumentReadV1:
        from .custody import replay_google_drive_root_custody_v1

        current_custody = self._current_custody
        if current_custody is None or current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody receipt is not current")
        stable = replay_google_drive_root_custody_v1(
            receipt, self._configuration.authority, objects=objects
        )
        self._issued_inventory_digests[stable.inventory.root_file_id] = _contract_digest(stable)
        result = self.read_inventory_google_doc(stable, file_id)
        if current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody changed during read")
        return result

    def read_custodied_file(
        self, receipt: GoogleDriveRootCustodyReceiptV1, objects: object, file_id: str
    ) -> GoogleDriveConsistentFileReadV1:
        """Read an inventory-issued Sheet or downloadable blob through exact root custody."""
        from .custody import replay_google_drive_root_custody_v1

        current_custody = self._current_custody
        if current_custody is None or current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody receipt is not current")
        stable = replay_google_drive_root_custody_v1(
            receipt, self._configuration.authority, objects=objects
        )
        self._issued_inventory_digests[stable.inventory.root_file_id] = _contract_digest(stable)
        expected, root, inventory_digest, manifest = self._inventory_file_context(stable, file_id)
        result = self._read_file(
            expected,
            root,
            manifest,
            inventory_digest=inventory_digest,
        )
        if current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody changed during read")
        return result

    def read_custodied_file_with_permissions(
        self, receipt: GoogleDriveRootCustodyReceiptV1, objects: object, file_id: str
    ) -> GoogleDriveConsistentFilePermissionFenceV1:
        """Fence one inventory-issued Sheet/blob read with complete permission snapshots."""
        from .custody import replay_google_drive_root_custody_v1

        current_custody = self._current_custody
        if current_custody is None or current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody receipt is not current")
        stable = replay_google_drive_root_custody_v1(
            receipt, self._configuration.authority, objects=objects
        )
        self._issued_inventory_digests[stable.inventory.root_file_id] = _contract_digest(stable)
        expected, root, inventory_digest, manifest = self._inventory_file_context(stable, file_id)
        self._verify_provider_principal(expected)
        opening_pages, opening_permissions = self._read_permissions(file_id)
        file_read = self._read_file(
            expected,
            root,
            manifest,
            inventory_digest=inventory_digest,
            verify_provider_principal=False,
        )
        closing_pages, closing_permissions = self._read_permissions(file_id)
        if opening_permissions != closing_permissions:
            raise GoogleDriveAcquisitionError(
                "Google Drive permissions changed during content read"
            )
        self._assert_current(expected)
        if current_custody(receipt.root_file_id) != receipt:
            raise GoogleDriveAcquisitionError("Google Drive custody changed during read")
        return GoogleDriveConsistentFilePermissionFenceV1(
            authority_digest=_authority_digest(expected),
            selected_root_file_id=root.root_file_id,
            file_id=file_id,
            inventory_digest=inventory_digest,
            file_read=file_read,
            opening_pages=opening_pages,
            closing_pages=closing_pages,
            permissions=opening_permissions,
            permissions_digest=_permission_digest(opening_permissions),
        )

    def _read_file(
        self,
        expected: GoogleDriveInstallationAuthorityV1,
        root: GoogleDriveTrustedRootV1,
        manifest: GoogleDriveFileManifestV1,
        *,
        inventory_digest: str,
        verify_provider_principal: bool = True,
    ) -> GoogleDriveConsistentFileReadV1:
        if manifest.content_family is GoogleDriveContentFamilyV1.GOOGLE_SHEET:
            if self._sheets is None:
                raise GoogleDriveAcquisitionError("Google Drive Sheet endpoint is not configured")
            family: GoogleDriveAcquiredContentFamilyV1 = "google_sheet"
        elif manifest.content_family is GoogleDriveContentFamilyV1.PDF:
            family = "pdf"
        elif manifest.content_family is GoogleDriveContentFamilyV1.TEXT:
            family = "text"
        else:
            raise GoogleDriveAcquisitionError(
                "Google Drive inventory file is not content-acquirable"
            )

        try:
            if verify_provider_principal:
                self._verify_provider_principal(expected)
            before_response = self._drive.get(
                f"/drive/v3/files/{manifest.file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            before = _file_metadata(before_response.payload, root, manifest)
            if family == "google_sheet":
                assert self._sheets is not None
                content_response = self._sheets.get(
                    f"/v4/spreadsheets/{manifest.file_id}",
                    query={"includeGridData": "true"},
                )
                if content_response.payload.get("spreadsheetId") != manifest.file_id:
                    raise GoogleDriveAcquisitionError(
                        "Google Drive Sheet identity does not match inventory"
                    )
                content_type = "application/json"
                content_raw = content_response.raw
            else:
                binary_response = self._drive.get_bytes(
                    f"/drive/v3/files/{manifest.file_id}",
                    query={"alt": "media", "supportsAllDrives": "true"},
                )
                content_type = binary_response.content_type
                content_raw = binary_response.raw
                if family == "pdf" and content_type.split(";", 1)[0].strip() != "application/pdf":
                    raise GoogleDriveAcquisitionError(
                        "Google Drive PDF download returned an unexpected content type"
                    )
            after_response = self._drive.get(
                f"/drive/v3/files/{manifest.file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            after = _file_metadata(after_response.payload, root, manifest)
        except SourceHttpUnavailable as error:
            raise GoogleDriveAcquisitionUnavailable(
                "Google Drive provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error
        if before != after:
            raise GoogleDriveAcquisitionError("Google Drive metadata changed during content read")
        self._assert_current(expected)
        metadata_bytes = _canonical_json(before)
        return GoogleDriveConsistentFileReadV1(
            authority_digest=_authority_digest(expected),
            selected_root_file_id=root.root_file_id,
            file_id=manifest.file_id,
            inventory_digest=inventory_digest,
            mime_type=manifest.mime_type,
            content_family=family,
            content_type=content_type,
            metadata_before_raw=before_response.raw,
            content_raw=content_raw,
            metadata_after_raw=after_response.raw,
            metadata_before_raw_digest=hashlib.sha256(before_response.raw).hexdigest(),
            metadata_digest=hashlib.sha256(metadata_bytes).hexdigest(),
            content_digest=hashlib.sha256(content_raw).hexdigest(),
            metadata_after_raw_digest=hashlib.sha256(after_response.raw).hexdigest(),
        )

    def _read_google_doc(
        self,
        expected: GoogleDriveInstallationAuthorityV1,
        root: GoogleDriveTrustedRootV1,
        file_id: str,
        *,
        inventory_digest: str | None,
        verify_provider_principal: bool = True,
    ) -> GoogleDriveConsistentDocumentReadV1:

        try:
            if verify_provider_principal:
                self._verify_provider_principal(expected)
            before_response = self._drive.get(
                f"/drive/v3/files/{file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            before = _document_metadata(before_response.payload, root, file_id)
            document_response = self._docs.get(
                f"/v1/documents/{file_id}",
                query={"includeTabsContent": "true", "fields": _DOCUMENT_FIELDS},
            )
            _document(document_response.payload, file_id)
            after_response = self._drive.get(
                f"/drive/v3/files/{file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            after = _document_metadata(after_response.payload, root, file_id)
        except SourceHttpUnavailable as error:
            raise GoogleDriveAcquisitionUnavailable(
                "Google Drive provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error

        if before != after:
            raise GoogleDriveAcquisitionError("Google Drive metadata changed during content read")
        self._assert_current(expected)
        metadata_bytes = _canonical_json(before)
        return GoogleDriveConsistentDocumentReadV1(
            authority_digest=_authority_digest(expected),
            selected_root_file_id=root.root_file_id,
            file_id=file_id,
            inventory_digest=inventory_digest,
            metadata_before_raw=before_response.raw,
            document_raw=document_response.raw,
            metadata_after_raw=after_response.raw,
            metadata_before_raw_digest=hashlib.sha256(before_response.raw).hexdigest(),
            metadata_digest=hashlib.sha256(metadata_bytes).hexdigest(),
            document_digest=hashlib.sha256(document_response.raw).hexdigest(),
            metadata_after_raw_digest=hashlib.sha256(after_response.raw).hexdigest(),
        )

    def _read_google_doc_with_permissions(
        self,
        expected: GoogleDriveInstallationAuthorityV1,
        root: GoogleDriveTrustedRootV1,
        file_id: str,
        *,
        inventory_digest: str,
    ) -> GoogleDriveConsistentPermissionFenceV1:
        self._verify_provider_principal(expected)
        opening_pages, opening_permissions = self._read_permissions(file_id)
        document = self._read_google_doc(
            expected,
            root,
            file_id,
            inventory_digest=inventory_digest,
            verify_provider_principal=False,
        )
        closing_pages, closing_permissions = self._read_permissions(file_id)
        if opening_permissions != closing_permissions:
            raise GoogleDriveAcquisitionError(
                "Google Drive permissions changed during content read"
            )
        self._assert_current(expected)
        return GoogleDriveConsistentPermissionFenceV1(
            authority_digest=_authority_digest(expected),
            selected_root_file_id=root.root_file_id,
            file_id=file_id,
            inventory_digest=inventory_digest,
            document_read=document,
            opening_pages=opening_pages,
            closing_pages=closing_pages,
            permissions=opening_permissions,
            permissions_digest=_permission_digest(opening_permissions),
        )

    def _read_permissions(
        self, file_id: str
    ) -> tuple[
        tuple[GoogleDriveCapturedPermissionPageV1, ...], tuple[GoogleDrivePermissionV1, ...]
    ]:
        limits = self._configuration.crawl_limits
        cursor: str | None = None
        seen_cursors: set[str] = set()
        pages: list[GoogleDriveCapturedPermissionPageV1] = []
        permissions: dict[str, GoogleDrivePermissionV1] = {}
        for sequence in range(limits.max_permission_pages):
            query: dict[str, str | int] = {
                "pageSize": limits.permission_page_size,
                "supportsAllDrives": "true",
                "fields": _PERMISSION_FIELDS,
            }
            if cursor is not None:
                query["pageToken"] = cursor
            try:
                response = self._drive.get(f"/drive/v3/files/{file_id}/permissions", query=query)
            except SourceHttpUnavailable as error:
                raise GoogleDriveAcquisitionUnavailable(
                    "Google Drive provider temporarily unavailable",
                    retry_after_seconds=error.retry_after_seconds,
                ) from error
            except (SourceHttpError, SourceMalformedResponse) as error:
                raise GoogleDriveAcquisitionError(str(error)) from error
            pages.append(
                GoogleDriveCapturedPermissionPageV1(
                    sequence=sequence,
                    request_cursor_digest=(
                        None if cursor is None else hashlib.sha256(cursor.encode()).hexdigest()
                    ),
                    raw_response=response.raw,
                    raw_digest=hashlib.sha256(response.raw).hexdigest(),
                )
            )
            payload = response.payload
            if (
                not set(payload) <= {"kind", "permissions", "nextPageToken"}
                or payload.get("kind") != "drive#permissionList"
                or type(payload.get("permissions")) is not list
            ):
                raise GoogleDriveAcquisitionError(
                    "Google Drive returned malformed permission pagination"
                )
            raw_permissions = payload["permissions"]
            assert isinstance(raw_permissions, list)
            for raw_permission in raw_permissions:
                permission = _permission(raw_permission)
                if permission.permission_id in permissions:
                    raise GoogleDriveAcquisitionError("Google Drive repeated a permission identity")
                permissions[permission.permission_id] = permission
            next_cursor = payload.get("nextPageToken")
            if next_cursor is None:
                return tuple(pages), tuple(
                    permissions[permission_id] for permission_id in sorted(permissions)
                )
            if type(next_cursor) is not str or not next_cursor:
                raise GoogleDriveAcquisitionError(
                    "Google Drive returned malformed permission pagination"
                )
            if next_cursor in seen_cursors:
                raise GoogleDriveAcquisitionError("Google Drive repeated a permission cursor")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        raise GoogleDriveAcquisitionError("Google Drive permission page bound exceeded")

    def _inventory_document_context(
        self, stable: GoogleDriveStableRootInventoryV1, file_id: str
    ) -> tuple[GoogleDriveInstallationAuthorityV1, GoogleDriveTrustedRootV1, str]:
        expected = self._configuration.authority
        self._assert_current(expected)
        if not expected.enabled:
            raise GoogleDriveAcquisitionError("Google Drive connector is disabled")
        inventory = stable.inventory
        if inventory.authority_digest != _authority_digest(expected):
            raise GoogleDriveAcquisitionError("Google Drive inventory authority does not match")
        stable_digest = _contract_digest(stable)
        if self._issued_inventory_digests.get(inventory.root_file_id) != stable_digest:
            raise GoogleDriveAcquisitionError(
                "Google Drive inventory was not issued by this client"
            )
        root = next(
            (
                item
                for item in expected.selected_roots
                if item.root_file_id == inventory.root_file_id
            ),
            None,
        )
        if root is None:
            raise GoogleDriveAcquisitionError("Google Drive inventory root is no longer selected")
        issued = next((item for item in inventory.files if item.file_id == file_id), None)
        if issued is None:
            raise GoogleDriveAcquisitionError("Google Drive file was not issued by the inventory")
        if issued.mime_type != _GOOGLE_DOCUMENT_MIME_TYPE:
            raise GoogleDriveAcquisitionError("Google Drive inventory file is not a Google Doc")
        return expected, root, _contract_digest(inventory)

    def _inventory_file_context(
        self, stable: GoogleDriveStableRootInventoryV1, file_id: str
    ) -> tuple[
        GoogleDriveInstallationAuthorityV1,
        GoogleDriveTrustedRootV1,
        str,
        GoogleDriveFileManifestV1,
    ]:
        expected = self._configuration.authority
        self._assert_current(expected)
        if not expected.enabled:
            raise GoogleDriveAcquisitionError("Google Drive connector is disabled")
        inventory = stable.inventory
        if inventory.authority_digest != _authority_digest(expected):
            raise GoogleDriveAcquisitionError("Google Drive inventory authority does not match")
        stable_digest = _contract_digest(stable)
        if self._issued_inventory_digests.get(inventory.root_file_id) != stable_digest:
            raise GoogleDriveAcquisitionError(
                "Google Drive inventory was not issued by this client"
            )
        root = next(
            (
                item
                for item in expected.selected_roots
                if item.root_file_id == inventory.root_file_id
            ),
            None,
        )
        if root is None:
            raise GoogleDriveAcquisitionError("Google Drive inventory root is no longer selected")
        issued = next((item for item in inventory.files if item.file_id == file_id), None)
        if issued is None:
            raise GoogleDriveAcquisitionError("Google Drive file was not issued by the inventory")
        manifest = classify_google_drive_file_v1(inventory.root_file_id, issued)
        if (
            manifest.disposition
            not in {
                GoogleDriveContentDispositionV1.STRUCTURED_API,
                GoogleDriveContentDispositionV1.BLOB_DOWNLOAD,
            }
            or manifest.content_family is GoogleDriveContentFamilyV1.GOOGLE_DOC
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive inventory file is not content-acquirable"
            )
        return expected, root, _contract_digest(inventory), manifest

    def crawl_selected_root(self, root_file_id: str) -> GoogleDriveRootInventoryV1:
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
            return self._crawl_selected_root(expected, root, pages=None)
        except SourceHttpUnavailable as error:
            raise GoogleDriveAcquisitionUnavailable(
                "Google Drive provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error

    def _crawl_selected_root(
        self,
        expected: GoogleDriveInstallationAuthorityV1,
        root: GoogleDriveTrustedRootV1,
        *,
        pages: list[GoogleDriveCapturedPageV1] | None,
    ) -> GoogleDriveRootInventoryV1:
        limits = self._configuration.crawl_limits
        try:
            root_response = self._drive.get(
                f"/drive/v3/files/{root.root_file_id}",
                query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
            )
            _append_page(pages, "root_metadata", root.root_file_id, None, root_response.raw)
            root_payload = root_response.payload
            root_record = _discovered_file(root_payload, root, parent_file_id=None, depth=0)
            records = {root.root_file_id: root_record}
            folders: deque[GoogleDriveDiscoveredFileV1] = deque()
            if root_record.mime_type == _GOOGLE_FOLDER_MIME_TYPE:
                folders.append(root_record)
            page_count = 0
            while folders:
                parent = folders.popleft()
                if parent.depth >= limits.max_depth:
                    raise GoogleDriveAcquisitionError("Google Drive crawl depth bound exceeded")
                cursor: str | None = None
                seen_cursors: set[str] = set()
                child_folders: list[GoogleDriveDiscoveredFileV1] = []
                while True:
                    if page_count >= limits.max_pages:
                        raise GoogleDriveAcquisitionError("Google Drive crawl page bound exceeded")
                    query: dict[str, str | int] = {
                        "q": f"'{parent.file_id}' in parents and trashed = false",
                        "spaces": "drive",
                        "pageSize": limits.page_size,
                        "supportsAllDrives": "true",
                        "includeItemsFromAllDrives": "true",
                        "fields": _LIST_FIELDS,
                    }
                    if root.shared_drive_id is not None:
                        query["corpora"] = "drive"
                        query["driveId"] = root.shared_drive_id
                    if cursor is not None:
                        query["pageToken"] = cursor
                    response = self._drive.get("/drive/v3/files", query=query)
                    _append_page(pages, "children_page", parent.file_id, cursor, response.raw)
                    payload = response.payload
                    page_count += 1
                    if (
                        not set(payload) <= {"files", "nextPageToken"}
                        or type(payload.get("files")) is not list
                    ):
                        raise GoogleDriveAcquisitionError(
                            "Google Drive returned malformed file pagination"
                        )
                    files = payload["files"]
                    assert isinstance(files, list)
                    for raw in files:
                        if type(raw) is not dict:
                            raise GoogleDriveAcquisitionError(
                                "Google Drive returned malformed file metadata"
                            )
                        item = _discovered_file(
                            raw, root, parent_file_id=parent.file_id, depth=parent.depth + 1
                        )
                        if item.file_id in records:
                            raise GoogleDriveAcquisitionError(
                                "Google Drive repeated a file identity"
                            )
                        records[item.file_id] = item
                        if len(records) > limits.max_files:
                            raise GoogleDriveAcquisitionError(
                                "Google Drive crawl file bound exceeded"
                            )
                        if item.mime_type == _GOOGLE_FOLDER_MIME_TYPE:
                            child_folders.append(item)
                    raw_cursor = payload.get("nextPageToken")
                    if raw_cursor is None:
                        break
                    if type(raw_cursor) is not str or not raw_cursor:
                        raise GoogleDriveAcquisitionError(
                            "Google Drive returned malformed file pagination"
                        )
                    if raw_cursor in seen_cursors:
                        raise GoogleDriveAcquisitionError(
                            "Google Drive repeated a pagination cursor"
                        )
                    seen_cursors.add(raw_cursor)
                    cursor = raw_cursor
                folders.extend(sorted(child_folders, key=lambda item: item.file_id))
        except SourceHttpUnavailable as error:
            raise GoogleDriveAcquisitionUnavailable(
                "Google Drive provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except (SourceHttpError, SourceMalformedResponse) as error:
            raise GoogleDriveAcquisitionError(str(error)) from error
        self._assert_current(expected)
        ordered = tuple(records[file_id] for file_id in sorted(records))
        inventory = GoogleDriveRootInventoryV1(
            authority_digest=_authority_digest(expected),
            root_file_id=root.root_file_id,
            files=ordered,
            page_count=page_count,
            file_count=len(ordered),
            folder_count=sum(item.mime_type == _GOOGLE_FOLDER_MIME_TYPE for item in ordered),
        )
        return inventory

    def _start_page_token(
        self,
        root: GoogleDriveTrustedRootV1,
        *,
        pages: list[GoogleDriveCapturedPageV1] | None = None,
    ) -> str:
        query: dict[str, str] = {"supportsAllDrives": "true", "fields": "kind,startPageToken"}
        if root.shared_drive_id is not None:
            query["driveId"] = root.shared_drive_id
        response = self._drive.get("/drive/v3/changes/startPageToken", query=query)
        _append_page(pages, "start_page_token", root.root_file_id, None, response.raw)
        payload = response.payload
        if (
            set(payload) != {"kind", "startPageToken"}
            or payload.get("kind") != "drive#startPageToken"
        ):
            raise GoogleDriveAcquisitionError("Google Drive returned malformed start page token")
        token = payload.get("startPageToken")
        if type(token) is not str or not token:
            raise GoogleDriveAcquisitionError("Google Drive returned malformed start page token")
        return token

    def _unchanged_since(
        self,
        root: GoogleDriveTrustedRootV1,
        start_page_token: str,
        *,
        pages: list[GoogleDriveCapturedPageV1] | None = None,
    ) -> tuple[str, int]:
        cursor = start_page_token
        seen = {start_page_token}
        limits = self._configuration.crawl_limits
        for page_count in range(1, limits.max_change_pages + 1):
            query: dict[str, str | int] = {
                "pageToken": cursor,
                "pageSize": min(limits.page_size, 1_000),
                "spaces": "drive",
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
                "includeRemoved": "true",
                "fields": (
                    "kind,nextPageToken,newStartPageToken,"
                    "changes(changeType,fileId,removed,driveId)"
                ),
            }
            if root.shared_drive_id is None:
                query["restrictToMyDrive"] = "true"
            else:
                query["driveId"] = root.shared_drive_id
            response = self._drive.get("/drive/v3/changes", query=query)
            _append_page(pages, "change_page", root.root_file_id, cursor, response.raw)
            payload = response.payload
            if (
                not set(payload) <= {"kind", "changes", "nextPageToken", "newStartPageToken"}
                or payload.get("kind") != "drive#changeList"
                or type(payload.get("changes")) is not list
            ):
                raise GoogleDriveAcquisitionError("Google Drive returned malformed change list")
            if payload["changes"]:
                raise GoogleDriveAcquisitionError("Google Drive changed during selected-root crawl")
            next_token = payload.get("nextPageToken")
            new_token = payload.get("newStartPageToken")
            if next_token is None:
                if type(new_token) is not str or not new_token:
                    raise GoogleDriveAcquisitionError(
                        "Google Drive returned incomplete terminal change list"
                    )
                return new_token, page_count
            if new_token is not None or type(next_token) is not str or not next_token:
                raise GoogleDriveAcquisitionError(
                    "Google Drive returned malformed change pagination"
                )
            if next_token in seen:
                raise GoogleDriveAcquisitionError("Google Drive repeated a change cursor")
            seen.add(next_token)
            cursor = next_token
        raise GoogleDriveAcquisitionError("Google Drive change page bound exceeded")

    def _assert_current(self, expected: GoogleDriveInstallationAuthorityV1) -> None:
        if self._current_authority() != expected:
            raise GoogleDriveAcquisitionError("Google Drive authority changed during read")

    def _verify_provider_principal(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        *,
        pages: list[GoogleDriveCapturedPageV1] | None = None,
        root: GoogleDriveTrustedRootV1 | None = None,
    ) -> None:
        response = self._drive.get("/drive/v3/about", query={"fields": "user(permissionId)"})
        if root is not None:
            _append_page(pages, "provider_principal", root.root_file_id, None, response.raw)
        payload = response.payload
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


def _append_page(
    pages: list[GoogleDriveCapturedPageV1] | None,
    kind: GoogleDriveCapturedPageKindV1,
    scope_file_id: str,
    request_cursor: str | None,
    raw: bytes,
) -> None:
    if pages is None:
        return
    pages.append(
        GoogleDriveCapturedPageV1(
            sequence=len(pages),
            kind=kind,
            scope_file_id=scope_file_id,
            request_cursor_digest=(
                None
                if request_cursor is None
                else hashlib.sha256(request_cursor.encode()).hexdigest()
            ),
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )
    )


def _authority_digest(authority: GoogleDriveInstallationAuthorityV1) -> str:
    return _contract_digest(authority)


def google_drive_authority_digest_v1(authority: GoogleDriveInstallationAuthorityV1) -> str:
    return _authority_digest(authority)


def google_drive_stable_inventory_digest_v1(
    stable: GoogleDriveStableRootInventoryV1,
) -> str:
    return _contract_digest(stable)


def _contract_digest(
    value: (
        GoogleDriveInstallationAuthorityV1
        | GoogleDriveRootInventoryV1
        | GoogleDriveStableRootInventoryV1
    ),
) -> str:
    return hashlib.sha256(_canonical_json(value.model_dump(mode="json"))).hexdigest()


def _discovered_file(
    payload: dict[str, object],
    root: GoogleDriveTrustedRootV1,
    *,
    parent_file_id: str | None,
    depth: int,
) -> GoogleDriveDiscoveredFileV1:
    _base_file_metadata(payload, root)
    parents = payload.get("parents", [])
    if parent_file_id is None and payload["id"] != root.root_file_id:
        raise GoogleDriveAcquisitionError("Google Drive root identity does not match authority")
    if parent_file_id is not None and parents != [parent_file_id]:
        raise GoogleDriveAcquisitionError("Google Drive file escaped its requested parent")
    return GoogleDriveDiscoveredFileV1(
        file_id=str(payload["id"]),
        parent_file_id=parent_file_id,
        shared_drive_id=root.shared_drive_id,
        name=str(payload["name"]),
        mime_type=str(payload["mimeType"]),
        created_time=str(payload["createdTime"]),
        modified_time=str(payload["modifiedTime"]),
        depth=depth,
    )


def _document_metadata(
    payload: dict[str, object], root: GoogleDriveTrustedRootV1, file_id: str
) -> dict[str, object]:
    _base_file_metadata(payload, root)
    if payload["id"] != file_id or payload["mimeType"] != _GOOGLE_DOCUMENT_MIME_TYPE:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed file metadata")
    return payload


def _file_metadata(
    payload: dict[str, object],
    root: GoogleDriveTrustedRootV1,
    manifest: GoogleDriveFileManifestV1,
) -> dict[str, object]:
    _base_file_metadata(payload, root)
    expected_parents = [] if manifest.parent_file_id is None else [manifest.parent_file_id]
    if (
        payload["id"] != manifest.file_id
        or payload["mimeType"] != manifest.mime_type
        or payload.get("parents", []) != expected_parents
    ):
        raise GoogleDriveAcquisitionError("Google Drive returned malformed file metadata")
    return payload


def _base_file_metadata(payload: dict[str, object], root: GoogleDriveTrustedRootV1) -> None:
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
        or type(payload["id"]) is not str
        or not payload["id"]
        or not payload["id"].isascii()
        or not all(character.isalnum() or character in "_-" for character in payload["id"])
        or type(payload["name"]) is not str
        or not payload["name"]
        or type(payload["mimeType"]) is not str
        or not payload["mimeType"]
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


def _permission(raw: object) -> GoogleDrivePermissionV1:
    if type(raw) is not dict:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed permission")
    required = {"id", "type", "role"}
    allowed = required | {"emailAddress", "domain", "deleted", "permissionDetails"}
    if not required <= set(raw) or not set(raw) <= allowed:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed permission")
    raw_details = raw.get("permissionDetails", [])
    if type(raw_details) is not list:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed permission")
    details: list[dict[str, object]] = []
    for detail in raw_details:
        if type(detail) is not dict:
            raise GoogleDriveAcquisitionError("Google Drive returned malformed permission")
        detail_required = {"permissionType", "role", "inherited"}
        detail_allowed = detail_required | {"inheritedFrom"}
        if not detail_required <= set(detail) or not set(detail) <= detail_allowed:
            raise GoogleDriveAcquisitionError("Google Drive returned malformed permission")
        details.append(
            {
                "permission_type": detail["permissionType"],
                "inherited_from": detail.get("inheritedFrom"),
                "role": detail["role"],
                "inherited": detail["inherited"],
            }
        )
    try:
        return GoogleDrivePermissionV1.model_validate(
            {
                "permission_id": raw["id"],
                "grantee_type": raw["type"],
                "role": raw["role"],
                "email_address": raw.get("emailAddress"),
                "domain": raw.get("domain"),
                "deleted": raw.get("deleted", False),
                "details": tuple(details),
            },
            strict=True,
        )
    except ValidationError as error:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed permission") from error


def _change(raw: object) -> GoogleDriveChangeV1:
    if type(raw) is not dict:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed change record")
    required = {"changeType", "removed"}
    allowed = required | {"fileId", "driveId"}
    if not required <= set(raw) or not set(raw) <= allowed:
        raise GoogleDriveAcquisitionError("Google Drive returned malformed change record")
    try:
        return GoogleDriveChangeV1.model_validate(
            {
                "change_type": raw["changeType"],
                "file_id": raw.get("fileId"),
                "removed": raw["removed"],
                "shared_drive_id": raw.get("driveId"),
            },
            strict=True,
        )
    except ValidationError as error:
        raise GoogleDriveAcquisitionError(
            "Google Drive returned malformed change record"
        ) from error


def _permission_digest(permissions: tuple[GoogleDrivePermissionV1, ...]) -> str:
    return hashlib.sha256(
        _canonical_json([permission.model_dump(mode="json") for permission in permissions])
    ).hexdigest()
