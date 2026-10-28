from __future__ import annotations

import hashlib
import json
from collections import deque
from dataclasses import dataclass
from typing import Protocol

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
    raw_object_key_v2,
)

from .client import (
    _GOOGLE_FOLDER_MIME_TYPE,
    GoogleDriveAcquisitionError,
    _authority_digest,
    _contract_digest,
    _discovered_file,
    _permission,
    _permission_digest,
)
from .content import GoogleDriveContentFamilyV1, classify_google_drive_file_v1
from .types import (
    GoogleDriveCapturedPageV1,
    GoogleDriveCapturedPermissionPageV1,
    GoogleDriveConsistentDocumentReadV1,
    GoogleDriveConsistentFilePermissionFenceV1,
    GoogleDriveConsistentFileReadV1,
    GoogleDriveConsistentPermissionFenceV1,
    GoogleDriveCustodiedPageV1,
    GoogleDriveCustodiedPermissionPageV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveFilePermissionCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDrivePermissionV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveRootInventoryV1,
    GoogleDriveStableRootCaptureV1,
    GoogleDriveStableRootInventoryV1,
    _strict_json_object,
)

_RAW_STREAM = "fyralis.v1.raw.google_drive"


class GoogleDriveRawCustody(RawObjectStore, Protocol):
    def read(self, key: str) -> bytes: ...


@dataclass
class _RawPage:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def custody_google_drive_permission_fence_v1(
    fence: GoogleDriveConsistentPermissionFenceV1,
    document_receipt: GoogleDriveDocumentCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: GoogleDriveRawCustody,
    broker: RawBroker,
) -> GoogleDrivePermissionCustodyReceiptV1:
    document = replay_google_drive_document_custody_v1(
        document_receipt, root_receipt, authority, objects=objects
    )
    if fence.document_read != document:
        raise GoogleDriveAcquisitionError("Google Drive permission custody lineage does not match")
    opening = _custody_permission_pages(
        fence.opening_pages,
        phase="opening",
        file_id=fence.file_id,
        authority=authority,
        objects=objects,
        broker=broker,
    )
    closing = _custody_permission_pages(
        fence.closing_pages,
        phase="closing",
        file_id=fence.file_id,
        authority=authority,
        objects=objects,
        broker=broker,
    )
    return GoogleDrivePermissionCustodyReceiptV1(
        authority_digest=_authority_digest(authority),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        selected_root_file_id=fence.selected_root_file_id,
        file_id=fence.file_id,
        document_receipt_digest=_receipt_digest(document_receipt),
        permissions_digest=fence.permissions_digest,
        opening_pages=opening,
        closing_pages=closing,
    )


def replay_google_drive_permission_custody_v1(
    receipt: GoogleDrivePermissionCustodyReceiptV1,
    document_receipt: GoogleDriveDocumentCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
) -> GoogleDriveConsistentPermissionFenceV1:
    if (
        receipt.authority_digest != _authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or receipt.selected_root_file_id != root_receipt.root_file_id
        or receipt.file_id != document_receipt.file_id
        or receipt.document_receipt_digest != _receipt_digest(document_receipt)
    ):
        raise GoogleDriveAcquisitionError("Google Drive permission custody lineage does not match")
    document = replay_google_drive_document_custody_v1(
        document_receipt, root_receipt, authority, objects=objects
    )
    opening_pages, opening_permissions = _replay_permission_pages(
        receipt.opening_pages,
        phase="opening",
        file_id=receipt.file_id,
        authority=authority,
        objects=objects,
    )
    closing_pages, closing_permissions = _replay_permission_pages(
        receipt.closing_pages,
        phase="closing",
        file_id=receipt.file_id,
        authority=authority,
        objects=objects,
    )
    if opening_permissions != closing_permissions:
        raise GoogleDriveAcquisitionError("Google Drive custodied permissions do not match")
    if _permission_digest(opening_permissions) != receipt.permissions_digest:
        raise GoogleDriveAcquisitionError("Google Drive permission custody digest does not match")
    if document.inventory_digest is None:
        raise GoogleDriveAcquisitionError("Google Drive permission custody lineage is incomplete")
    return GoogleDriveConsistentPermissionFenceV1(
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        inventory_digest=document.inventory_digest,
        document_read=document,
        opening_pages=opening_pages,
        closing_pages=closing_pages,
        permissions=opening_permissions,
        permissions_digest=receipt.permissions_digest,
    )


def _custody_permission_pages(
    pages: tuple[GoogleDriveCapturedPermissionPageV1, ...],
    *,
    phase: str,
    file_id: str,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: GoogleDriveRawCustody,
    broker: RawBroker,
) -> tuple[GoogleDriveCustodiedPermissionPageV1, ...]:
    result: list[GoogleDriveCustodiedPermissionPageV1] = []
    for page in pages:
        command = _permission_command(authority, file_id, phase, page)
        custody_receipt = capture_raw_page_v2(
            command,
            _RawPage(authority.installation_generation, page.raw_response, page.raw_digest),
            objects=objects,
            broker=broker,
        )
        result.append(
            GoogleDriveCustodiedPermissionPageV1(
                sequence=page.sequence,
                request_cursor_digest=page.request_cursor_digest,
                custody_receipt=custody_receipt,
            )
        )
    return tuple(result)


def _replay_permission_pages(
    pages: tuple[GoogleDriveCustodiedPermissionPageV1, ...],
    *,
    phase: str,
    file_id: str,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: object,
) -> tuple[tuple[GoogleDriveCapturedPermissionPageV1, ...], tuple[GoogleDrivePermissionV1, ...]]:
    reader = getattr(objects, "read", None)
    if not callable(reader):
        raise GoogleDriveAcquisitionError("Google Drive raw custody reader is unavailable")
    captured: list[GoogleDriveCapturedPermissionPageV1] = []
    permissions: dict[str, GoogleDrivePermissionV1] = {}
    expected_cursor_digest: str | None = None
    for page in pages:
        part = page.custody_receipt
        descriptor = GoogleDriveCapturedPermissionPageV1(
            sequence=page.sequence,
            request_cursor_digest=page.request_cursor_digest,
            raw_response=b"placeholder",
            raw_digest=hashlib.sha256(b"placeholder").hexdigest(),
        )
        expected = _permission_command(
            authority, file_id, phase, descriptor, raw_digest=part.page_digest
        )
        if (
            page.request_cursor_digest != expected_cursor_digest
            or part.tenant_id != expected.tenant_id
            or part.source_instance_id != expected.source_instance_id
            or part.connector_installation_id != expected.connector_installation_id
            or part.installation_generation != expected.installation_generation
            or part.capture_id != expected.capture_id
            or part.ingress_kind != expected.ingress_kind
            or part.resource_kind != expected.resource_kind
            or part.resource_id != expected.resource_id
            or part.stream_name != expected.stream_name
            or part.object_receipt.object_key != raw_object_key_v2(expected)
        ):
            raise GoogleDriveAcquisitionError("Google Drive permission custody identity is invalid")
        try:
            raw = reader(part.object_receipt.object_key)
        except Exception as error:
            raise GoogleDriveAcquisitionError("Google Drive raw custody read failed") from error
        if (
            type(raw) is not bytes
            or hashlib.sha256(raw).hexdigest() != part.page_digest
            or len(raw) != part.object_receipt.content_length
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive raw custody failed integrity verification"
            )
        captured_page = descriptor.model_copy(
            update={"raw_response": raw, "raw_digest": part.page_digest}
        )
        captured.append(captured_page)
        payload = _strict_json_object(raw)
        if (
            not set(payload) <= {"kind", "permissions", "nextPageToken"}
            or payload.get("kind") != "drive#permissionList"
            or type(payload.get("permissions")) is not list
        ):
            raise GoogleDriveAcquisitionError("Google Drive permission custody page is malformed")
        raw_permissions = payload["permissions"]
        assert isinstance(raw_permissions, list)
        for raw_permission in raw_permissions:
            permission = _permission(raw_permission)
            if permission.permission_id in permissions:
                raise GoogleDriveAcquisitionError(
                    "Google Drive permission custody repeated an identity"
                )
            permissions[permission.permission_id] = permission
        next_cursor = payload.get("nextPageToken")
        if next_cursor is None:
            expected_cursor_digest = None
            if page.sequence != len(pages) - 1:
                raise GoogleDriveAcquisitionError(
                    "Google Drive permission custody has pages after its terminal page"
                )
        elif type(next_cursor) is str and next_cursor:
            expected_cursor_digest = hashlib.sha256(next_cursor.encode()).hexdigest()
        else:
            raise GoogleDriveAcquisitionError("Google Drive permission custody cursor is malformed")
    if expected_cursor_digest is not None:
        raise GoogleDriveAcquisitionError("Google Drive permission custody is incomplete")
    return tuple(captured), tuple(permissions[key] for key in sorted(permissions))


def _permission_command(
    authority: GoogleDriveInstallationAuthorityV1,
    file_id: str,
    phase: str,
    page: GoogleDriveCapturedPermissionPageV1,
    *,
    raw_digest: str | None = None,
) -> RawCaptureCommandV2:
    digest = page.raw_digest if raw_digest is None else raw_digest
    basis = (
        f"{_authority_digest(authority)}:{file_id}:{phase}:{page.sequence}:"
        f"{page.request_cursor_digest or ''}:{digest}"
    ).encode()
    return RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(basis).hexdigest()[:32],
        ingress_kind="google_drive_permission_read",
        resource_kind=f"google_drive_permission_{phase}",
        resource_id=f"{file_id}:{phase}:{page.sequence}",
        stream_name=_RAW_STREAM,
    )


def custody_google_drive_document_read_v1(
    read: GoogleDriveConsistentDocumentReadV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: GoogleDriveRawCustody,
    broker: RawBroker,
) -> GoogleDriveDocumentCustodyReceiptV1:
    _validate_document_lineage(read, root_receipt, authority, objects)
    receipts = tuple(
        capture_raw_page_v2(
            _document_command(authority, read.file_id, kind, digest),
            _RawPage(authority.installation_generation, raw, digest),
            objects=objects,
            broker=broker,
        )
        for kind, raw, digest in (
            ("metadata_before", read.metadata_before_raw, read.metadata_before_raw_digest),
            ("document", read.document_raw, read.document_digest),
            ("metadata_after", read.metadata_after_raw, read.metadata_after_raw_digest),
        )
    )
    assert read.inventory_digest is not None
    return GoogleDriveDocumentCustodyReceiptV1(
        authority_digest=_authority_digest(authority),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        selected_root_file_id=root_receipt.root_file_id,
        stable_inventory_digest=root_receipt.stable_inventory_digest,
        root_receipt_digest=_receipt_digest(root_receipt),
        file_id=read.file_id,
        inventory_digest=read.inventory_digest,
        metadata_digest=read.metadata_digest,
        metadata_before=receipts[0],
        document=receipts[1],
        metadata_after=receipts[2],
    )


def replay_google_drive_document_custody_v1(
    receipt: GoogleDriveDocumentCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
) -> GoogleDriveConsistentDocumentReadV1:
    if (
        receipt.authority_digest != _authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or receipt.selected_root_file_id != root_receipt.root_file_id
        or receipt.stable_inventory_digest != root_receipt.stable_inventory_digest
        or receipt.root_receipt_digest != _receipt_digest(root_receipt)
    ):
        raise GoogleDriveAcquisitionError("Google Drive document custody authority does not match")
    stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=objects)
    if receipt.inventory_digest != _contract_digest(stable.inventory) or not any(
        item.file_id == receipt.file_id for item in stable.inventory.files
    ):
        raise GoogleDriveAcquisitionError("Google Drive document custody lineage does not match")
    reader = getattr(objects, "read", None)
    if not callable(reader):
        raise GoogleDriveAcquisitionError("Google Drive raw custody reader is unavailable")
    raw_parts: list[bytes] = []
    for kind, part in (
        ("metadata_before", receipt.metadata_before),
        ("document", receipt.document),
        ("metadata_after", receipt.metadata_after),
    ):
        expected = _document_command(authority, receipt.file_id, kind, part.page_digest)
        if (
            part.tenant_id != expected.tenant_id
            or part.source_instance_id != expected.source_instance_id
            or part.connector_installation_id != expected.connector_installation_id
            or part.installation_generation != expected.installation_generation
            or part.capture_id != expected.capture_id
            or part.ingress_kind != expected.ingress_kind
            or part.resource_kind != expected.resource_kind
            or part.resource_id != expected.resource_id
            or part.stream_name != expected.stream_name
            or part.object_receipt.object_key != raw_object_key_v2(expected)
        ):
            raise GoogleDriveAcquisitionError("Google Drive document custody identity is invalid")
        try:
            raw = reader(part.object_receipt.object_key)
        except Exception as error:
            raise GoogleDriveAcquisitionError("Google Drive raw custody read failed") from error
        if (
            type(raw) is not bytes
            or hashlib.sha256(raw).hexdigest() != part.page_digest
            or len(raw) != part.object_receipt.content_length
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive raw custody failed integrity verification"
            )
        raw_parts.append(raw)
    read = GoogleDriveConsistentDocumentReadV1(
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        inventory_digest=receipt.inventory_digest,
        metadata_before_raw=raw_parts[0],
        document_raw=raw_parts[1],
        metadata_after_raw=raw_parts[2],
        metadata_before_raw_digest=receipt.metadata_before.page_digest,
        metadata_digest=receipt.metadata_digest,
        document_digest=receipt.document.page_digest,
        metadata_after_raw_digest=receipt.metadata_after.page_digest,
    )
    return read


def custody_google_drive_file_read_v1(
    read: GoogleDriveConsistentFileReadV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: GoogleDriveRawCustody,
    broker: RawBroker,
) -> GoogleDriveFileCustodyReceiptV1:
    _validate_file_lineage(read, root_receipt, authority, objects)
    receipts = tuple(
        capture_raw_page_v2(
            _file_command(authority, read.file_id, kind, digest),
            _RawPage(authority.installation_generation, raw, digest),
            objects=objects,
            broker=broker,
        )
        for kind, raw, digest in (
            ("metadata_before", read.metadata_before_raw, read.metadata_before_raw_digest),
            ("content", read.content_raw, read.content_digest),
            ("metadata_after", read.metadata_after_raw, read.metadata_after_raw_digest),
        )
    )
    return GoogleDriveFileCustodyReceiptV1(
        authority_digest=_authority_digest(authority),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        selected_root_file_id=root_receipt.root_file_id,
        stable_inventory_digest=root_receipt.stable_inventory_digest,
        root_receipt_digest=_receipt_digest(root_receipt),
        file_id=read.file_id,
        inventory_digest=read.inventory_digest,
        mime_type=read.mime_type,
        content_family=read.content_family,
        content_type=read.content_type,
        metadata_digest=read.metadata_digest,
        metadata_before=receipts[0],
        content=receipts[1],
        metadata_after=receipts[2],
    )


def replay_google_drive_file_custody_v1(
    receipt: GoogleDriveFileCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
) -> GoogleDriveConsistentFileReadV1:
    if (
        receipt.authority_digest != _authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or receipt.selected_root_file_id != root_receipt.root_file_id
        or receipt.stable_inventory_digest != root_receipt.stable_inventory_digest
        or receipt.root_receipt_digest != _receipt_digest(root_receipt)
    ):
        raise GoogleDriveAcquisitionError("Google Drive file custody authority does not match")
    stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=objects)
    issued = next(
        (item for item in stable.inventory.files if item.file_id == receipt.file_id), None
    )
    if (
        receipt.inventory_digest != _contract_digest(stable.inventory)
        or issued is None
        or issued.mime_type != receipt.mime_type
    ):
        raise GoogleDriveAcquisitionError("Google Drive file custody lineage does not match")
    manifest = classify_google_drive_file_v1(stable.inventory.root_file_id, issued)
    if manifest.content_family.value != receipt.content_family:
        raise GoogleDriveAcquisitionError("Google Drive file custody classification does not match")
    reader = getattr(objects, "read", None)
    if not callable(reader):
        raise GoogleDriveAcquisitionError("Google Drive raw custody reader is unavailable")
    raw_parts: list[bytes] = []
    for kind, part in (
        ("metadata_before", receipt.metadata_before),
        ("content", receipt.content),
        ("metadata_after", receipt.metadata_after),
    ):
        expected = _file_command(authority, receipt.file_id, kind, part.page_digest)
        if (
            part.tenant_id != expected.tenant_id
            or part.source_instance_id != expected.source_instance_id
            or part.connector_installation_id != expected.connector_installation_id
            or part.installation_generation != expected.installation_generation
            or part.capture_id != expected.capture_id
            or part.ingress_kind != expected.ingress_kind
            or part.resource_kind != expected.resource_kind
            or part.resource_id != expected.resource_id
            or part.stream_name != expected.stream_name
            or part.object_receipt.object_key != raw_object_key_v2(expected)
        ):
            raise GoogleDriveAcquisitionError("Google Drive file custody identity is invalid")
        try:
            raw = reader(part.object_receipt.object_key)
        except Exception as error:
            raise GoogleDriveAcquisitionError("Google Drive raw custody read failed") from error
        if (
            type(raw) is not bytes
            or hashlib.sha256(raw).hexdigest() != part.page_digest
            or len(raw) != part.object_receipt.content_length
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive raw custody failed integrity verification"
            )
        raw_parts.append(raw)
    return GoogleDriveConsistentFileReadV1(
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        inventory_digest=receipt.inventory_digest,
        mime_type=receipt.mime_type,
        content_family=receipt.content_family,
        content_type=receipt.content_type,
        metadata_before_raw=raw_parts[0],
        content_raw=raw_parts[1],
        metadata_after_raw=raw_parts[2],
        metadata_before_raw_digest=receipt.metadata_before.page_digest,
        metadata_digest=receipt.metadata_digest,
        content_digest=receipt.content.page_digest,
        metadata_after_raw_digest=receipt.metadata_after.page_digest,
    )


def _validate_file_lineage(
    read: GoogleDriveConsistentFileReadV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: object,
) -> None:
    stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=objects)
    issued = next((item for item in stable.inventory.files if item.file_id == read.file_id), None)
    if (
        read.authority_digest != _authority_digest(authority)
        or read.selected_root_file_id != root_receipt.root_file_id
        or read.inventory_digest != _contract_digest(stable.inventory)
        or issued is None
        or issued.mime_type != read.mime_type
    ):
        raise GoogleDriveAcquisitionError("Google Drive file custody lineage does not match")
    manifest = classify_google_drive_file_v1(stable.inventory.root_file_id, issued)
    if (
        manifest.content_family is GoogleDriveContentFamilyV1.GOOGLE_DOC
        or manifest.content_family.value != read.content_family
    ):
        raise GoogleDriveAcquisitionError("Google Drive file custody classification does not match")


def _file_command(
    authority: GoogleDriveInstallationAuthorityV1,
    file_id: str,
    kind: str,
    digest: str,
) -> RawCaptureCommandV2:
    basis = f"{_authority_digest(authority)}:{file_id}:{kind}:{digest}".encode()
    return RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(basis).hexdigest()[:32],
        ingress_kind="google_drive_file_read",
        resource_kind=f"google_drive_file_{kind}",
        resource_id=f"{file_id}:{kind}",
        stream_name=_RAW_STREAM,
    )


def custody_google_drive_file_permission_fence_v1(
    fence: GoogleDriveConsistentFilePermissionFenceV1,
    file_receipt: GoogleDriveFileCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: GoogleDriveRawCustody,
    broker: RawBroker,
) -> GoogleDriveFilePermissionCustodyReceiptV1:
    file_read = replay_google_drive_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    if fence.file_read != file_read:
        raise GoogleDriveAcquisitionError(
            "Google Drive file permission custody lineage does not match"
        )
    opening = _custody_permission_pages(
        fence.opening_pages,
        phase="opening",
        file_id=fence.file_id,
        authority=authority,
        objects=objects,
        broker=broker,
    )
    closing = _custody_permission_pages(
        fence.closing_pages,
        phase="closing",
        file_id=fence.file_id,
        authority=authority,
        objects=objects,
        broker=broker,
    )
    return GoogleDriveFilePermissionCustodyReceiptV1(
        authority_digest=_authority_digest(authority),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        selected_root_file_id=fence.selected_root_file_id,
        file_id=fence.file_id,
        file_receipt_digest=_receipt_digest(file_receipt),
        permissions_digest=fence.permissions_digest,
        opening_pages=opening,
        closing_pages=closing,
    )


def replay_google_drive_file_permission_custody_v1(
    receipt: GoogleDriveFilePermissionCustodyReceiptV1,
    file_receipt: GoogleDriveFileCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
) -> GoogleDriveConsistentFilePermissionFenceV1:
    if (
        receipt.authority_digest != _authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or receipt.selected_root_file_id != root_receipt.root_file_id
        or receipt.file_id != file_receipt.file_id
        or receipt.file_receipt_digest != _receipt_digest(file_receipt)
    ):
        raise GoogleDriveAcquisitionError(
            "Google Drive file permission custody lineage does not match"
        )
    file_read = replay_google_drive_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    opening_pages, opening_permissions = _replay_permission_pages(
        receipt.opening_pages,
        phase="opening",
        file_id=receipt.file_id,
        authority=authority,
        objects=objects,
    )
    closing_pages, closing_permissions = _replay_permission_pages(
        receipt.closing_pages,
        phase="closing",
        file_id=receipt.file_id,
        authority=authority,
        objects=objects,
    )
    if opening_permissions != closing_permissions:
        raise GoogleDriveAcquisitionError("Google Drive custodied permissions do not match")
    if _permission_digest(opening_permissions) != receipt.permissions_digest:
        raise GoogleDriveAcquisitionError("Google Drive permission custody digest does not match")
    return GoogleDriveConsistentFilePermissionFenceV1(
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        inventory_digest=file_read.inventory_digest,
        file_read=file_read,
        opening_pages=opening_pages,
        closing_pages=closing_pages,
        permissions=opening_permissions,
        permissions_digest=receipt.permissions_digest,
    )


def _validate_document_lineage(
    read: GoogleDriveConsistentDocumentReadV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: object,
) -> None:
    stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=objects)
    if (
        read.authority_digest != _authority_digest(authority)
        or read.selected_root_file_id != root_receipt.root_file_id
        or read.inventory_digest != _contract_digest(stable.inventory)
        or not any(item.file_id == read.file_id for item in stable.inventory.files)
    ):
        raise GoogleDriveAcquisitionError("Google Drive document custody lineage does not match")


def _document_command(
    authority: GoogleDriveInstallationAuthorityV1,
    file_id: str,
    kind: str,
    digest: str,
) -> RawCaptureCommandV2:
    basis = f"{_authority_digest(authority)}:{file_id}:{kind}:{digest}".encode()
    return RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(basis).hexdigest()[:32],
        ingress_kind="google_drive_document_read",
        resource_kind=f"google_drive_{kind}",
        resource_id=f"{file_id}:{kind}",
        stream_name=_RAW_STREAM,
    )


def _receipt_digest(
    receipt: (
        GoogleDriveRootCustodyReceiptV1
        | GoogleDriveDocumentCustodyReceiptV1
        | GoogleDriveFileCustodyReceiptV1
    ),
) -> str:
    return hashlib.sha256(
        json.dumps(
            receipt.model_dump(mode="json"),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def custody_google_drive_root_capture_v1(
    capture: GoogleDriveStableRootCaptureV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: GoogleDriveRawCustody,
    broker: RawBroker,
) -> GoogleDriveRootCustodyReceiptV1:
    stable = capture.stable_inventory
    if stable.authority_digest != _authority_digest(authority):
        raise GoogleDriveAcquisitionError("Google Drive capture authority does not match")
    root_file_id = stable.inventory.root_file_id
    if not any(root.root_file_id == root_file_id for root in authority.selected_roots):
        raise GoogleDriveAcquisitionError("Google Drive capture root is no longer selected")
    pages: list[GoogleDriveCustodiedPageV1] = []
    for page in capture.pages:
        capture_id = _page_capture_id(authority, root_file_id, page)
        command = _command(authority, root_file_id, page, capture_id)
        custody_receipt = capture_raw_page_v2(
            command,
            _RawPage(
                installation_generation=authority.installation_generation,
                raw_response=page.raw_response,
                raw_digest=page.raw_digest,
            ),
            objects=objects,
            broker=broker,
        )
        pages.append(
            GoogleDriveCustodiedPageV1(
                sequence=page.sequence,
                kind=page.kind,
                scope_file_id=page.scope_file_id,
                request_cursor_digest=page.request_cursor_digest,
                capture_id=capture_id,
                custody_receipt=custody_receipt,
            )
        )
    return GoogleDriveRootCustodyReceiptV1(
        authority_digest=_authority_digest(authority),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        root_file_id=root_file_id,
        stable_inventory_digest=capture.stable_inventory_digest,
        pages=tuple(pages),
    )


def replay_google_drive_root_custody_v1(
    receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
) -> GoogleDriveStableRootInventoryV1:
    expected = (
        _authority_digest(authority),
        authority.tenant_id,
        authority.source_instance_id,
        authority.connector_installation_id,
        authority.installation_generation,
    )
    actual = (
        receipt.authority_digest,
        receipt.tenant_id,
        receipt.source_instance_id,
        receipt.connector_installation_id,
        receipt.installation_generation,
    )
    if actual != expected or not authority.enabled:
        raise GoogleDriveAcquisitionError("Google Drive custody authority does not match")
    root = next(
        (item for item in authority.selected_roots if item.root_file_id == receipt.root_file_id),
        None,
    )
    if root is None:
        raise GoogleDriveAcquisitionError("Google Drive custody root is no longer selected")
    reader = getattr(objects, "read", None)
    if not callable(reader):
        raise GoogleDriveAcquisitionError("Google Drive raw custody reader is unavailable")
    captured: list[GoogleDriveCapturedPageV1] = []
    for page in receipt.pages:
        object_receipt = page.custody_receipt.object_receipt
        descriptor = GoogleDriveCapturedPageV1(
            sequence=page.sequence,
            kind=page.kind,
            scope_file_id=page.scope_file_id,
            request_cursor_digest=page.request_cursor_digest,
            raw_response=b"placeholder",
            raw_digest=hashlib.sha256(b"placeholder").hexdigest(),
        )
        expected_capture_id = _page_capture_id(
            authority,
            receipt.root_file_id,
            descriptor,
            raw_digest=object_receipt.content_digest,
        )
        command = _command(authority, receipt.root_file_id, descriptor, expected_capture_id)
        page_authority = (
            page.custody_receipt.tenant_id,
            page.custody_receipt.source_instance_id,
            page.custody_receipt.connector_installation_id,
            page.custody_receipt.installation_generation,
            page.custody_receipt.capture_id,
            page.custody_receipt.ingress_kind,
            page.custody_receipt.resource_kind,
            page.custody_receipt.resource_id,
            page.custody_receipt.stream_name,
        )
        expected_page_authority = (
            command.tenant_id,
            command.source_instance_id,
            command.connector_installation_id,
            command.installation_generation,
            command.capture_id,
            command.ingress_kind,
            command.resource_kind,
            command.resource_id,
            command.stream_name,
        )
        if (
            page_authority != expected_page_authority
            or page.custody_receipt.page_digest != object_receipt.content_digest
            or page.capture_id != expected_capture_id
            or object_receipt.object_key != raw_object_key_v2(command)
        ):
            raise GoogleDriveAcquisitionError("Google Drive custody page identity is invalid")
        try:
            raw = reader(object_receipt.object_key)
        except Exception as error:
            raise GoogleDriveAcquisitionError("Google Drive raw custody read failed") from error
        if (
            type(raw) is not bytes
            or hashlib.sha256(raw).hexdigest() != object_receipt.content_digest
            or len(raw) != object_receipt.content_length
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive raw custody failed integrity verification"
            )
        captured.append(
            descriptor.model_copy(
                update={"raw_response": raw, "raw_digest": object_receipt.content_digest}
            )
        )
    stable = _replay_capture(authority, receipt.root_file_id, tuple(captured))
    if _contract_digest(stable) != receipt.stable_inventory_digest:
        raise GoogleDriveAcquisitionError("Google Drive custody stable inventory is invalid")
    return stable


def _replay_capture(
    authority: GoogleDriveInstallationAuthorityV1,
    root_file_id: str,
    pages: tuple[GoogleDriveCapturedPageV1, ...],
) -> GoogleDriveStableRootInventoryV1:
    root = next(item for item in authority.selected_roots if item.root_file_id == root_file_id)
    if len(pages) < 4 or tuple(page.sequence for page in pages) != tuple(range(len(pages))):
        raise GoogleDriveAcquisitionError("Google Drive custody page sequence is invalid")
    principal, start, root_page = pages[:3]
    if (
        principal.kind != "provider_principal"
        or start.kind != "start_page_token"
        or root_page.kind != "root_metadata"
        or any(page.scope_file_id != root_file_id for page in (principal, start, root_page))
        or any(page.request_cursor_digest is not None for page in (principal, start, root_page))
    ):
        raise GoogleDriveAcquisitionError("Google Drive custody page order is invalid")
    principal_payload = _strict_json_object(principal.raw_response)
    if principal_payload != {"user": {"permissionId": authority.provider_principal_id}}:
        raise GoogleDriveAcquisitionError("Google Drive custody principal is invalid")
    start_payload = _strict_json_object(start.raw_response)
    if (
        set(start_payload) != {"kind", "startPageToken"}
        or start_payload.get("kind") != "drive#startPageToken"
    ):
        raise GoogleDriveAcquisitionError("Google Drive custody start token is invalid")
    start_token = start_payload.get("startPageToken")
    if type(start_token) is not str or not start_token:
        raise GoogleDriveAcquisitionError("Google Drive custody start token is invalid")
    root_record = _discovered_file(
        _strict_json_object(root_page.raw_response), root, parent_file_id=None, depth=0
    )
    records = {root_file_id: root_record}
    folders: deque[GoogleDriveDiscoveredFileV1] = deque()
    if root_record.mime_type == _GOOGLE_FOLDER_MIME_TYPE:
        folders.append(root_record)
    index = 3
    page_count = 0
    while folders:
        parent = folders.popleft()
        cursor: str | None = None
        seen_child_cursors: set[str] = set()
        child_folders: list[GoogleDriveDiscoveredFileV1] = []
        while True:
            if index >= len(pages):
                raise GoogleDriveAcquisitionError("Google Drive custody children are incomplete")
            page = pages[index]
            index += 1
            if (
                page.kind != "children_page"
                or page.scope_file_id != parent.file_id
                or page.request_cursor_digest != _cursor_digest(cursor)
            ):
                raise GoogleDriveAcquisitionError("Google Drive custody child page is invalid")
            payload = _strict_json_object(page.raw_response)
            if (
                not set(payload) <= {"files", "nextPageToken"}
                or type(payload.get("files")) is not list
            ):
                raise GoogleDriveAcquisitionError("Google Drive custody child page is malformed")
            page_count += 1
            files = payload["files"]
            assert isinstance(files, list)
            for raw_file in files:
                if type(raw_file) is not dict:
                    raise GoogleDriveAcquisitionError("Google Drive custody file is malformed")
                item = _discovered_file(
                    raw_file, root, parent_file_id=parent.file_id, depth=parent.depth + 1
                )
                if item.file_id in records:
                    raise GoogleDriveAcquisitionError("Google Drive custody repeated a file")
                records[item.file_id] = item
                if item.mime_type == _GOOGLE_FOLDER_MIME_TYPE:
                    child_folders.append(item)
            cursor_value = payload.get("nextPageToken")
            if cursor_value is None:
                break
            if type(cursor_value) is not str or not cursor_value:
                raise GoogleDriveAcquisitionError("Google Drive custody child cursor is malformed")
            if cursor_value in seen_child_cursors:
                raise GoogleDriveAcquisitionError("Google Drive custody repeated a child cursor")
            seen_child_cursors.add(cursor_value)
            cursor = cursor_value
        folders.extend(sorted(child_folders, key=lambda item: item.file_id))
    change_count = 0
    cursor = start_token
    seen_change_cursors = {start_token}
    new_token: str | None = None
    while index < len(pages):
        page = pages[index]
        index += 1
        if (
            page.kind != "change_page"
            or page.scope_file_id != root_file_id
            or page.request_cursor_digest != _cursor_digest(cursor)
        ):
            raise GoogleDriveAcquisitionError("Google Drive custody change page is invalid")
        payload = _strict_json_object(page.raw_response)
        if (
            not set(payload) <= {"kind", "changes", "nextPageToken", "newStartPageToken"}
            or payload.get("kind") != "drive#changeList"
            or payload.get("changes") != []
        ):
            raise GoogleDriveAcquisitionError("Google Drive custody change page is malformed")
        change_count += 1
        next_token = payload.get("nextPageToken")
        terminal = payload.get("newStartPageToken")
        if next_token is None:
            if type(terminal) is not str or not terminal:
                raise GoogleDriveAcquisitionError("Google Drive custody change chain is incomplete")
            new_token = terminal
            break
        if terminal is not None or type(next_token) is not str or not next_token:
            raise GoogleDriveAcquisitionError("Google Drive custody change cursor is malformed")
        if next_token in seen_change_cursors:
            raise GoogleDriveAcquisitionError("Google Drive custody repeated a change cursor")
        seen_change_cursors.add(next_token)
        cursor = next_token
    if new_token is None or index != len(pages):
        raise GoogleDriveAcquisitionError("Google Drive custody change chain is incomplete")
    ordered = tuple(records[file_id] for file_id in sorted(records))
    inventory = GoogleDriveRootInventoryV1(
        authority_digest=_authority_digest(authority),
        root_file_id=root_file_id,
        files=ordered,
        page_count=page_count,
        file_count=len(ordered),
        folder_count=sum(item.mime_type == _GOOGLE_FOLDER_MIME_TYPE for item in ordered),
    )
    return GoogleDriveStableRootInventoryV1(
        authority_digest=_authority_digest(authority),
        inventory=inventory,
        start_page_token=start_token,
        new_start_page_token=new_token,
        change_page_count=change_count,
    )


def _page_capture_id(
    authority: GoogleDriveInstallationAuthorityV1,
    root_file_id: str,
    page: GoogleDriveCapturedPageV1,
    *,
    raw_digest: str | None = None,
) -> str:
    value = {
        "authority_digest": _authority_digest(authority),
        "root_file_id": root_file_id,
        "sequence": page.sequence,
        "kind": page.kind,
        "scope_file_id": page.scope_file_id,
        "request_cursor_digest": page.request_cursor_digest,
        "raw_digest": raw_digest or page.raw_digest,
    }
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:32]


def _command(
    authority: GoogleDriveInstallationAuthorityV1,
    root_file_id: str,
    page: GoogleDriveCapturedPageV1,
    capture_id: str,
) -> RawCaptureCommandV2:
    return RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=capture_id,
        ingress_kind="google_drive_root_crawl",
        resource_kind=f"google_drive_{page.kind}",
        resource_id=f"{root_file_id}:{page.sequence}",
        stream_name=_RAW_STREAM,
    )


def _cursor_digest(cursor: str | None) -> str | None:
    return None if cursor is None else hashlib.sha256(cursor.encode()).hexdigest()
