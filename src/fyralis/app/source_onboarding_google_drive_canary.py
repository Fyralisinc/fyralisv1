"""Disabled Drive setup probes one real body without issuing inventory or custody."""

from collections import deque
from collections.abc import Callable
from urllib.parse import quote

from fyralis.connectors import (
    GOOGLE_DRIVE_DOCUMENT_FIELDS as _DOCUMENT_FIELDS,
)
from fyralis.connectors import (
    GOOGLE_DRIVE_FILE_FIELDS as _FILE_FIELDS,
)
from fyralis.connectors import (
    GOOGLE_DRIVE_PERMISSION_FIELDS as _PERMISSION_FIELDS,
)
from fyralis.connectors import (
    GoogleDriveContentFamilyV1,
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveTrustedRootV1,
    SourceHttpClient,
    classify_google_drive_file_v1,
    normalize_google_drive_sheet_response_v1,
)
from fyralis.connectors import append_google_document_tab_blocks as _append_tab_blocks
from fyralis.connectors import (
    google_drive_discovered_file as _discovered_file,
)
from fyralis.connectors import (
    google_drive_file_metadata as _file_metadata,
)
from fyralis.connectors import (
    google_drive_permission as _permission,
)
from fyralis.evidence import DocumentBlock


def _permissions(
    http: SourceHttpClient, file_id: str, configuration: GoogleDriveProviderFreeConfigV1, limit: int
) -> tuple[GoogleDrivePermissionV1, ...]:
    cursor: str | None = None
    seen = set()
    permissions = {}
    for _ in range(min(limit, configuration.crawl_limits.max_permission_pages)):
        query: dict[str, str | int] = {
            "fields": _PERMISSION_FIELDS,
            "supportsAllDrives": "true",
            "pageSize": configuration.crawl_limits.permission_page_size,
        }
        if cursor is not None:
            query["pageToken"] = cursor
        payload = http.get(
            f"/drive/v3/files/{quote(file_id, safe='')}/permissions", query=query
        ).payload
        if (
            not set(payload) <= {"kind", "permissions", "nextPageToken"}
            or payload.get("kind") != "drive#permissionList"
            or type(payload.get("permissions")) is not list
        ):
            raise ValueError("Drive canary permission page is malformed")
        raw_permissions = payload["permissions"]
        assert isinstance(raw_permissions, list)
        if len(raw_permissions) > configuration.crawl_limits.permission_page_size:
            raise ValueError("Drive canary permission page exceeded its bound")
        for raw in raw_permissions:
            permission = _permission(raw)
            if permission.permission_id in permissions:
                raise ValueError("Drive canary permission identity repeated")
            permissions[permission.permission_id] = permission
        next_cursor = payload.get("nextPageToken")
        if next_cursor is None:
            return tuple(permissions[key] for key in sorted(permissions))
        if type(next_cursor) is not str or not next_cursor or next_cursor in seen:
            raise ValueError("Drive canary permission cursor is malformed")
        seen.add(next_cursor)
        cursor = next_cursor
    raise ValueError("Drive canary permission sample exceeded its bound")


def probe_disabled_drive_body_v1(
    *,
    configuration: GoogleDriveProviderFreeConfigV1,
    root: GoogleDriveTrustedRootV1,
    limit: int,
    drive: SourceHttpClient,
    docs: SourceHttpClient,
    sheets: SourceHttpClient | None,
    bindings: tuple[GoogleDrivePermissionBindingV1, ...],
    validate_current: Callable[[], None],
) -> int:
    """A sampled body is not a complete root inventory, capture, or canonical publication."""
    if configuration.authority.enabled or root not in configuration.authority.selected_roots:
        raise ValueError("Drive canary requires exact disabled selected root")
    remaining = min(limit, configuration.crawl_limits.max_files)
    pending: deque[tuple[str, int, str | None]] = deque([(root.root_file_id, 0, None)])
    ancestors: dict[str, tuple[str, dict[str, object]]] = {}
    seen_files: set[str] = set()
    seen_pages: set[tuple[str, str | None]] = set()
    for _ in range(min(limit, configuration.crawl_limits.max_pages)):
        if not pending or remaining <= 0:
            break
        parent, depth, cursor = pending.popleft()
        if (parent, cursor) in seen_pages:
            raise ValueError("Drive canary traversal repeated")
        seen_pages.add((parent, cursor))
        page_size = min(remaining, configuration.crawl_limits.page_size)
        query: dict[str, str | int] = {
            "q": f"'{parent}' in parents and trashed = false",
            "pageSize": page_size,
            "fields": f"files({_FILE_FIELDS}),nextPageToken",
            "supportsAllDrives": "true",
        }
        if root.shared_drive_id is not None:
            query.update(
                {
                    "corpora": "drive",
                    "driveId": root.shared_drive_id,
                    "includeItemsFromAllDrives": "true",
                }
            )
        if cursor is not None:
            query["pageToken"] = cursor
        validate_current()
        payload = drive.get("/drive/v3/files", query=query).payload
        files = payload.get("files", [])
        if type(files) is not list or len(files) > page_size:
            raise ValueError("Drive canary inventory sample exceeded its bound")
        next_page = payload.get("nextPageToken")
        if next_page is not None:
            if type(next_page) is not str or not next_page:
                raise ValueError("Drive canary traversal cursor is malformed")
            pending.append((parent, depth, next_page))
        for row in files:
            remaining -= 1
            if type(row) is not dict:
                raise ValueError("Drive canary file metadata is malformed")
            discovered = _discovered_file(row, root, parent_file_id=parent, depth=depth + 1)
            if discovered.file_id in seen_files:
                raise ValueError("Drive canary file identity repeated")
            seen_files.add(discovered.file_id)
            manifest = classify_google_drive_file_v1(root.root_file_id, discovered)
            if manifest.content_family is GoogleDriveContentFamilyV1.FOLDER:
                if depth + 1 < configuration.crawl_limits.max_depth:
                    ancestors[discovered.file_id] = (parent, row)
                    pending.append((discovered.file_id, depth + 1, None))
                continue
            if manifest.content_family not in {
                GoogleDriveContentFamilyV1.GOOGLE_DOC,
                GoogleDriveContentFamilyV1.GOOGLE_SHEET,
            }:
                continue
            opening = _permissions(drive, manifest.file_id, configuration, limit)
            mapped = {binding.permission_id: binding for binding in bindings}
            if not any(
                not permission.deleted
                and permission.permission_id in mapped
                and mapped[permission.permission_id].grantee_type == permission.grantee_type
                for permission in opening
            ):
                raise ValueError("Drive canary has no reviewed readable permission")
            path = f"/drive/v3/files/{quote(manifest.file_id, safe='')}"
            before = _file_metadata(
                drive.get(
                    path, query={"supportsAllDrives": "true", "fields": _FILE_FIELDS}
                ).payload,
                root,
                manifest,
            )
            if before != row:
                raise ValueError("Drive canary listed metadata changed")
            if manifest.content_family is GoogleDriveContentFamilyV1.GOOGLE_DOC:
                body = docs.get(
                    f"/v1/documents/{quote(manifest.file_id, safe='')}",
                    query={"includeTabsContent": "true", "fields": _DOCUMENT_FIELDS},
                ).payload
                if (
                    body.get("documentId") != manifest.file_id
                    or type(body.get("title")) is not str
                    or not str(body.get("title")).strip()
                ):
                    raise ValueError("Drive canary document identity is malformed")
                tabs = body.get("tabs")
                if type(tabs) is not list or not tabs:
                    raise ValueError("Drive canary document tabs are malformed")
                blocks: list[DocumentBlock] = []
                tab_ids: set[str] = set()
                for tab in tabs:
                    _append_tab_blocks(
                        tab,
                        blocks,
                        "https://docs.google.com/document/d/" + manifest.file_id,
                        tab_ids,
                        depth=0,
                    )
                if not any(":range:" in (block.native_block_id or "") for block in blocks):
                    raise ValueError("Drive canary document has no supported body")
            else:
                if sheets is None:
                    raise ValueError("Drive canary Sheets API is not configured")
                raw = sheets.get(
                    f"/v4/spreadsheets/{quote(manifest.file_id, safe='')}",
                    query={"includeGridData": "true"},
                ).raw
                if normalize_google_drive_sheet_response_v1(manifest, raw).nonempty_cell_count < 1:
                    raise ValueError("Drive canary spreadsheet has no supported cells")
            after = _file_metadata(
                drive.get(
                    path, query={"supportsAllDrives": "true", "fields": _FILE_FIELDS}
                ).payload,
                root,
                manifest,
            )
            ancestor = parent
            while ancestor != root.root_file_id:
                ancestor_parent, original_metadata = ancestors[ancestor]
                current_metadata = drive.get(
                    f"/drive/v3/files/{quote(ancestor, safe='')}",
                    query={"supportsAllDrives": "true", "fields": _FILE_FIELDS},
                ).payload
                if current_metadata != original_metadata:
                    raise ValueError("Drive canary ancestor changed during body read")
                ancestor = ancestor_parent
            closing = _permissions(drive, manifest.file_id, configuration, limit)
            if before != after or opening != closing:
                raise ValueError("Drive canary metadata or permissions changed during body read")
            validate_current()
            return 1
    raise ValueError("Drive canary found no supported body within its sample bound")
