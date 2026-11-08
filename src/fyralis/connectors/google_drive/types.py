from __future__ import annotations

import ipaddress
import json
import unicodedata
from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import SourceHttpLimitsV1, validate_trial_base_url
from fyralis.connectors.runtime import RawCustodyReceiptV2
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Identity = Annotated[str, Field(min_length=1, max_length=1024)]
GoogleDriveId = Annotated[str, Field(min_length=1, max_length=256)]
PositiveInteger = Annotated[int, Field(ge=1)]
_FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"


def _drive_id(value: str) -> str:
    if not value.isascii() or not all(
        character.isalnum() or character in "_-" for character in value
    ):
        raise ValueError("Google Drive ID is malformed")
    return value


class GoogleDriveTrustedRootV1(Contract):
    """One explicitly selected Drive tree and its maximum configured visibility."""

    root_file_id: GoogleDriveId
    shared_drive_id: GoogleDriveId | None = None
    display_name: NonBlank
    access_ceiling: AccessLabel

    @field_validator("root_file_id", "shared_drive_id")
    @classmethod
    def drive_ids_are_opaque_and_path_safe(cls, value: str | None) -> str | None:
        return None if value is None else _drive_id(value)

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Drive root display name cannot be blank")
        return normalized

    @property
    def covers_entire_shared_drive(self) -> bool:
        return self.shared_drive_id is not None and self.root_file_id == self.shared_drive_id


class GoogleDriveSecretReferenceV1(Contract):
    """Opaque external-secret locator; never resolved Google credential bytes."""

    secret_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9+.-]*://[^\s]{1,240}$")]


class GoogleDriveInstallationAuthorityV1(Contract):
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    provider_principal_id: Identity
    selected_roots: Annotated[
        tuple[GoogleDriveTrustedRootV1, ...], Field(min_length=1, max_length=100_000)
    ]

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "provider_principal_id",
    )
    @classmethod
    def normalize_authority_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Drive authority identity cannot be blank")
        return normalized

    @field_validator("selected_roots")
    @classmethod
    def roots_are_unique_and_sorted(
        cls, values: tuple[GoogleDriveTrustedRootV1, ...]
    ) -> tuple[GoogleDriveTrustedRootV1, ...]:
        identifiers = [value.root_file_id for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("selected Google Drive roots must be unique")
        return tuple(sorted(values, key=lambda value: value.root_file_id))

    @model_validator(mode="after")
    def root_access_matches_tenant(self) -> GoogleDriveInstallationAuthorityV1:
        if any(root.access_ceiling.tenant_id != self.tenant_id for root in self.selected_roots):
            raise ValueError("Google Drive root access must match the installation tenant")
        return self


def _provider_free_origin(value: str) -> str:
    normalized = validate_trial_base_url(value)
    parsed = urlsplit(normalized)
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError(
            "provider-free Google base URL must be a literal loopback HTTP origin"
        ) from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("provider-free Google base URL must be a literal loopback HTTP origin")
    return normalized


def _google_service_origin(value: str, *, official: str) -> str:
    normalized = validate_trial_base_url(value)
    if normalized == official:
        return normalized
    try:
        return _provider_free_origin(normalized)
    except ValueError as error:
        raise ValueError("Google API origin is not the exact service origin or loopback") from error


class GoogleDriveCrawlLimitsV1(Contract):
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_change_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_files: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_depth: Annotated[int, Field(ge=1, le=1_000)] = 100
    page_size: Annotated[int, Field(ge=1, le=1_000)] = 100
    max_permission_pages: Annotated[int, Field(ge=1, le=100_000)] = 1_000
    permission_page_size: Annotated[int, Field(ge=1, le=100)] = 100


class GoogleDriveDirectoryBindingV1(Contract):
    """Administrator-reviewed company identity mapped to one Fyralis access subject."""

    email_address: Annotated[str, Field(min_length=3, max_length=320)]
    grantee_type: Literal["user", "group"]
    fyralis_subject_id: Identity

    @field_validator("email_address")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value).casefold()
        if (
            normalized.count("@") != 1
            or normalized.startswith("@")
            or normalized.endswith("@")
            or any(character.isspace() or ord(character) < 32 for character in normalized)
        ):
            raise ValueError("Google Drive directory binding email is malformed")
        return normalized

    @field_validator("fyralis_subject_id")
    @classmethod
    def normalize_subject_id(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Drive Fyralis subject identity cannot be blank")
        return normalized


class GoogleDriveOnboardingTemplateV1(Contract):
    """Deployment-owned Drive identity and safety bounds; provider roots are discovered."""

    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    root_access_ceiling: AccessLabel
    directory_bindings: Annotated[
        tuple[GoogleDriveDirectoryBindingV1, ...], Field(min_length=1, max_length=100_000)
    ]
    drive_base_url: NonBlank
    docs_base_url: NonBlank
    sheets_base_url: NonBlank | None = None
    http_limits: SourceHttpLimitsV1
    crawl_limits: GoogleDriveCrawlLimitsV1 = Field(default_factory=GoogleDriveCrawlLimitsV1)
    max_shared_drive_pages: Annotated[int, Field(ge=1, le=1_000)] = 10

    @field_validator("directory_bindings")
    @classmethod
    def directory_bindings_are_unique_and_sorted(
        cls, values: tuple[GoogleDriveDirectoryBindingV1, ...]
    ) -> tuple[GoogleDriveDirectoryBindingV1, ...]:
        ordered = tuple(sorted(values, key=lambda item: (item.grantee_type, item.email_address)))
        emails = tuple(item.email_address for item in ordered)
        subjects = tuple((item.grantee_type, item.fyralis_subject_id) for item in ordered)
        if len(emails) != len(set(emails)) or len(subjects) != len(set(subjects)):
            raise ValueError("Google Drive directory bindings must be one-to-one")
        return ordered

    @field_validator("drive_base_url")
    @classmethod
    def drive_base_is_exact_or_loopback(cls, value: str) -> str:
        return _google_service_origin(value, official="https://www.googleapis.com")

    @field_validator("docs_base_url")
    @classmethod
    def docs_base_is_exact_or_loopback(cls, value: str) -> str:
        return _google_service_origin(value, official="https://docs.googleapis.com")

    @field_validator("sheets_base_url")
    @classmethod
    def optional_sheets_base_is_exact_or_loopback(cls, value: str | None) -> str | None:
        return (
            None
            if value is None
            else _google_service_origin(value, official="https://sheets.googleapis.com")
        )

    @model_validator(mode="after")
    def access_ceiling_matches_tenant(self) -> GoogleDriveOnboardingTemplateV1:
        if self.root_access_ceiling.tenant_id != self.tenant_id:
            raise ValueError("Google Drive onboarding access ceiling must match tenant")
        return self

    def configuration(
        self,
        *,
        provider_principal_id: str,
        selected_roots: tuple[GoogleDriveTrustedRootV1, ...],
        enabled: bool,
    ) -> GoogleDriveProviderFreeConfigV1:
        return GoogleDriveProviderFreeConfigV1(
            authority=GoogleDriveInstallationAuthorityV1(
                enabled=enabled,
                tenant_id=self.tenant_id,
                source_instance_id=self.source_instance_id,
                connector_installation_id=self.connector_installation_id,
                installation_generation=self.installation_generation,
                provider_principal_id=provider_principal_id,
                selected_roots=selected_roots,
            ),
            drive_base_url=self.drive_base_url,
            docs_base_url=self.docs_base_url,
            sheets_base_url=self.sheets_base_url,
            http_limits=self.http_limits,
            crawl_limits=self.crawl_limits,
        )


class GoogleDriveProviderFreeConfigV1(Contract):
    """Strict Drive/Docs/Sheets origins for provider-free and live qualification."""

    authority: GoogleDriveInstallationAuthorityV1
    drive_base_url: NonBlank
    docs_base_url: NonBlank
    sheets_base_url: NonBlank | None = None
    http_limits: SourceHttpLimitsV1
    crawl_limits: GoogleDriveCrawlLimitsV1 = Field(default_factory=GoogleDriveCrawlLimitsV1)

    @field_validator("drive_base_url")
    @classmethod
    def drive_base_is_exact_or_loopback(cls, value: str) -> str:
        return _google_service_origin(value, official="https://www.googleapis.com")

    @field_validator("docs_base_url")
    @classmethod
    def docs_base_is_exact_or_loopback(cls, value: str) -> str:
        return _google_service_origin(value, official="https://docs.googleapis.com")

    @field_validator("sheets_base_url")
    @classmethod
    def optional_sheets_base_is_exact_or_loopback(cls, value: str | None) -> str | None:
        return (
            None
            if value is None
            else _google_service_origin(value, official="https://sheets.googleapis.com")
        )


class GoogleDriveDiscoveredFileV1(Contract):
    file_id: GoogleDriveId
    parent_file_id: GoogleDriveId | None
    shared_drive_id: GoogleDriveId | None
    name: NonBlank
    mime_type: NonBlank
    created_time: NonBlank
    modified_time: NonBlank
    depth: Annotated[int, Field(ge=0, le=1_000)]

    @field_validator("file_id", "parent_file_id", "shared_drive_id")
    @classmethod
    def file_ids_are_opaque_and_path_safe(cls, value: str | None) -> str | None:
        return None if value is None else _drive_id(value)


class GoogleDriveRootInventoryV1(Contract):
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    root_file_id: GoogleDriveId
    files: Annotated[tuple[GoogleDriveDiscoveredFileV1, ...], Field(min_length=1)]
    page_count: Annotated[int, Field(ge=0)]
    file_count: Annotated[int, Field(ge=1)]
    folder_count: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def hierarchy_and_counts_match(self) -> GoogleDriveRootInventoryV1:
        identifiers = tuple(item.file_id for item in self.files)
        if identifiers != tuple(sorted(identifiers)) or len(set(identifiers)) != len(identifiers):
            raise ValueError("Google Drive inventory files must be unique and sorted")
        by_id = {item.file_id: item for item in self.files}
        root = by_id.get(self.root_file_id)
        if root is None or root.parent_file_id is not None or root.depth != 0:
            raise ValueError("Google Drive inventory root is malformed")
        for item in self.files:
            if item.file_id == self.root_file_id:
                continue
            parent = by_id.get(item.parent_file_id or "")
            if (
                parent is None
                or parent.mime_type != _FOLDER_MIME_TYPE
                or item.depth != parent.depth + 1
            ):
                raise ValueError("Google Drive inventory hierarchy is malformed")
        if self.file_count != len(self.files) or self.folder_count != sum(
            item.mime_type == _FOLDER_MIME_TYPE for item in self.files
        ):
            raise ValueError("Google Drive inventory counts are malformed")
        return self


class GoogleDriveStableRootInventoryV1(Contract):
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    inventory: GoogleDriveRootInventoryV1
    start_page_token: NonBlank
    new_start_page_token: NonBlank
    change_page_count: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def authority_matches_inventory(self) -> GoogleDriveStableRootInventoryV1:
        if self.authority_digest != self.inventory.authority_digest:
            raise ValueError("Google Drive stable inventory authority does not match")
        return self


GoogleDriveCapturedPageKindV1 = Literal[
    "provider_principal",
    "start_page_token",
    "root_metadata",
    "children_page",
    "change_page",
]


class GoogleDriveCapturedPageV1(Contract):
    sequence: Annotated[int, Field(ge=0)]
    kind: GoogleDriveCapturedPageKindV1
    scope_file_id: GoogleDriveId
    request_cursor_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    raw_response: bytes
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def bytes_match_digest(self) -> GoogleDriveCapturedPageV1:
        if sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Google Drive captured page digest does not match bytes")
        return self


class GoogleDriveStableRootCaptureV1(Contract):
    stable_inventory: GoogleDriveStableRootInventoryV1
    pages: Annotated[tuple[GoogleDriveCapturedPageV1, ...], Field(min_length=4)]
    stable_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def page_sequence_and_inventory_digest_match(self) -> GoogleDriveStableRootCaptureV1:
        if tuple(page.sequence for page in self.pages) != tuple(range(len(self.pages))):
            raise ValueError("Google Drive captured page sequence is malformed")
        digest = sha256(
            json.dumps(
                self.stable_inventory.model_dump(mode="json"),
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        if digest != self.stable_inventory_digest:
            raise ValueError("Google Drive stable inventory digest does not match")
        return self


class GoogleDriveChangeV1(Contract):
    """One source-reported Drive change; interpretation is deliberately deferred."""

    change_type: Literal["file", "drive"]
    file_id: GoogleDriveId | None = None
    removed: bool
    shared_drive_id: GoogleDriveId | None = None

    @field_validator("file_id", "shared_drive_id")
    @classmethod
    def change_ids_are_opaque_and_path_safe(cls, value: str | None) -> str | None:
        return None if value is None else _drive_id(value)

    @model_validator(mode="after")
    def identity_matches_change_type(self) -> GoogleDriveChangeV1:
        if self.change_type == "file" and self.file_id is None:
            raise ValueError("Google Drive file change requires a file identity")
        if self.change_type == "drive" and (
            self.file_id is not None or self.shared_drive_id is None
        ):
            raise ValueError("Google Drive drive change requires only a shared-drive identity")
        return self


class GoogleDriveChangePageV1(Contract):
    installation_generation: PositiveInteger
    root_file_id: GoogleDriveId
    request_cursor: NonBlank
    next_cursor: NonBlank
    complete: bool
    changes: tuple[GoogleDriveChangeV1, ...]
    raw_response: bytes
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def raw_response_matches_digest(self) -> GoogleDriveChangePageV1:
        if sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Google Drive change page digest does not match bytes")
        return self


class GoogleDriveCustodiedPageV1(Contract):
    sequence: Annotated[int, Field(ge=0)]
    kind: GoogleDriveCapturedPageKindV1
    scope_file_id: GoogleDriveId
    request_cursor_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    capture_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    custody_receipt: RawCustodyReceiptV2


class GoogleDriveRootCustodyReceiptV1(Contract):
    schema_version: Literal["google-drive-root-custody-v1"] = "google-drive-root-custody-v1"
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    root_file_id: GoogleDriveId
    stable_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    pages: Annotated[tuple[GoogleDriveCustodiedPageV1, ...], Field(min_length=4)]

    @model_validator(mode="after")
    def pages_are_contiguous(self) -> GoogleDriveRootCustodyReceiptV1:
        if tuple(page.sequence for page in self.pages) != tuple(range(len(self.pages))):
            raise ValueError("Google Drive custody page sequence is malformed")
        return self


class GoogleDriveConsistentDocumentReadV1(Contract):
    """One process-local selected-root read fenced by stable Drive metadata."""

    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    metadata_before_raw: bytes
    document_raw: bytes
    metadata_after_raw: bytes
    metadata_before_raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    document_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_after_raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @field_validator("selected_root_file_id", "file_id")
    @classmethod
    def root_id_is_opaque_and_path_safe(cls, value: str) -> str:
        return _drive_id(value)

    @model_validator(mode="after")
    def raw_responses_and_digests_match(self) -> GoogleDriveConsistentDocumentReadV1:
        before = _strict_json_object(self.metadata_before_raw)
        after = _strict_json_object(self.metadata_after_raw)
        document = _strict_json_object(self.document_raw)
        if before != after:
            raise ValueError("Google Drive metadata changed during content read")
        _validate_read_shape(before, document, self.file_id)
        if self.file_id != self.selected_root_file_id and self.inventory_digest is None:
            raise ValueError("Google descendant document read requires inventory lineage")
        expected = (
            sha256(self.metadata_before_raw).hexdigest(),
            sha256(
                json.dumps(
                    before, ensure_ascii=True, sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest(),
            sha256(self.document_raw).hexdigest(),
            sha256(self.metadata_after_raw).hexdigest(),
        )
        actual = (
            self.metadata_before_raw_digest,
            self.metadata_digest,
            self.document_digest,
            self.metadata_after_raw_digest,
        )
        if actual != expected:
            raise ValueError("Google Drive document-read digest does not match its raw response")
        return self

    @property
    def metadata(self) -> dict[str, object]:
        return _strict_json_object(self.metadata_before_raw)

    @property
    def document(self) -> dict[str, object]:
        return _strict_json_object(self.document_raw)


GoogleDriveAcquiredContentFamilyV1 = Literal["google_sheet", "pdf", "text"]


class GoogleDriveConsistentFileReadV1(Contract):
    """Exact inventory-issued Sheet or blob bytes fenced by stable Drive metadata."""

    schema_version: Literal["google-drive-consistent-file-read-v1"] = (
        "google-drive-consistent-file-read-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    mime_type: NonBlank
    content_family: GoogleDriveAcquiredContentFamilyV1
    content_type: NonBlank
    metadata_before_raw: bytes
    content_raw: bytes
    metadata_after_raw: bytes
    metadata_before_raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_after_raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @field_validator("selected_root_file_id", "file_id")
    @classmethod
    def file_ids_are_opaque_and_path_safe(cls, value: str) -> str:
        return _drive_id(value)

    @model_validator(mode="after")
    def exact_bytes_and_identity_match(self) -> GoogleDriveConsistentFileReadV1:
        before = _strict_json_object(self.metadata_before_raw)
        after = _strict_json_object(self.metadata_after_raw)
        if before != after:
            raise ValueError("Google Drive metadata changed during content read")
        if before.get("id") != self.file_id or before.get("mimeType") != self.mime_type:
            raise ValueError("Google Drive file-read identity does not match metadata")
        if self.content_family == "google_sheet":
            content = _strict_json_object(self.content_raw)
            if content.get("spreadsheetId") != self.file_id:
                raise ValueError("Google Drive Sheet identity does not match content")
        expected = (
            sha256(self.metadata_before_raw).hexdigest(),
            sha256(
                json.dumps(
                    before, ensure_ascii=True, sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest(),
            sha256(self.content_raw).hexdigest(),
            sha256(self.metadata_after_raw).hexdigest(),
        )
        actual = (
            self.metadata_before_raw_digest,
            self.metadata_digest,
            self.content_digest,
            self.metadata_after_raw_digest,
        )
        if actual != expected:
            raise ValueError("Google Drive file-read digest does not match its raw response")
        return self

    @property
    def metadata(self) -> dict[str, object]:
        return _strict_json_object(self.metadata_before_raw)

    @property
    def content(self) -> dict[str, object]:
        if self.content_family != "google_sheet":
            raise AttributeError("only Google Sheet content is a JSON object")
        return _strict_json_object(self.content_raw)


GoogleDrivePermissionRoleV1 = Literal[
    "owner",
    "organizer",
    "fileOrganizer",
    "writer",
    "commenter",
    "reader",
]
GoogleDrivePermissionGranteeTypeV1 = Literal["user", "group", "domain", "anyone"]
GoogleDrivePermissionTypeV1 = Literal["file", "member"]
GoogleDriveBindablePermissionGranteeV1 = Literal["user", "group"]


class GoogleDrivePermissionDetailV1(Contract):
    permission_type: GoogleDrivePermissionTypeV1
    inherited_from: GoogleDriveId | None = None
    role: GoogleDrivePermissionRoleV1
    inherited: bool

    @field_validator("inherited_from")
    @classmethod
    def inherited_id_is_opaque_and_path_safe(cls, value: str | None) -> str | None:
        return None if value is None else _drive_id(value)

    @model_validator(mode="after")
    def inherited_source_is_coherent(self) -> GoogleDrivePermissionDetailV1:
        if not self.inherited and self.inherited_from is not None:
            raise ValueError("direct Google Drive permission cannot name an inherited source")
        return self


class GoogleDrivePermissionV1(Contract):
    permission_id: Identity
    grantee_type: GoogleDrivePermissionGranteeTypeV1
    role: GoogleDrivePermissionRoleV1
    email_address: str | None = None
    domain: str | None = None
    deleted: bool = False
    details: tuple[GoogleDrivePermissionDetailV1, ...] = ()

    @field_validator("permission_id", "email_address", "domain")
    @classmethod
    def normalize_optional_identity(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Drive permission identity cannot be blank")
        return normalized

    @field_validator("details")
    @classmethod
    def permission_details_are_unique_and_sorted(
        cls, values: tuple[GoogleDrivePermissionDetailV1, ...]
    ) -> tuple[GoogleDrivePermissionDetailV1, ...]:
        ordered = tuple(
            sorted(
                values,
                key=lambda value: (
                    value.permission_type,
                    value.inherited_from or "",
                    value.role,
                    value.inherited,
                ),
            )
        )
        if len(set(ordered)) != len(ordered):
            raise ValueError("Google Drive permission details must be unique")
        return ordered

    @model_validator(mode="after")
    def grantee_shape_is_coherent(self) -> GoogleDrivePermissionV1:
        if self.grantee_type in {"user", "group"} and self.domain is not None:
            raise ValueError("Google Drive user/group permission cannot name a domain")
        if self.grantee_type == "domain" and (
            self.domain is None or self.email_address is not None
        ):
            raise ValueError("Google Drive domain permission is malformed")
        if self.grantee_type == "anyone" and (
            self.domain is not None or self.email_address is not None
        ):
            raise ValueError("Google Drive anyone permission is malformed")
        return self


class GoogleDrivePermissionBindingV1(Contract):
    permission_id: Identity
    grantee_type: GoogleDriveBindablePermissionGranteeV1
    fyralis_subject_id: Identity
    provider_email_address: Annotated[str, Field(min_length=3, max_length=320)] | None = None

    @field_validator("permission_id", "fyralis_subject_id")
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Drive permission binding identity cannot be blank")
        return normalized

    @field_validator("provider_email_address")
    @classmethod
    def normalize_provider_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = unicodedata.normalize("NFC", value).casefold()
        if (
            normalized.count("@") != 1
            or normalized.startswith("@")
            or normalized.endswith("@")
            or any(character.isspace() or ord(character) < 32 for character in normalized)
        ):
            raise ValueError("Google Drive permission binding email is malformed")
        return normalized


class GoogleDrivePermissionPolicyV1(Contract):
    """Trusted provider-identity bindings; never inferred from permission display data."""

    schema_version: Literal["google-drive-permission-policy-v1"] = (
        "google-drive-permission-policy-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    policy_version: NonBlank
    bindings: tuple[GoogleDrivePermissionBindingV1, ...] = ()

    @field_validator("policy_version")
    @classmethod
    def normalize_policy_version(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Drive permission policy version cannot be blank")
        return normalized

    @field_validator("bindings")
    @classmethod
    def bindings_are_unique_and_sorted(
        cls, values: tuple[GoogleDrivePermissionBindingV1, ...]
    ) -> tuple[GoogleDrivePermissionBindingV1, ...]:
        ordered = tuple(sorted(values, key=lambda value: value.permission_id))
        identifiers = tuple(value.permission_id for value in ordered)
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Google Drive permission bindings must be unique")
        return ordered

    @property
    def policy_digest(self) -> str:
        return sha256(
            json.dumps(
                self.model_dump(mode="json"),
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class GoogleDriveCapturedPermissionPageV1(Contract):
    sequence: Annotated[int, Field(ge=0)]
    request_cursor_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    raw_response: bytes
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def raw_bytes_match_digest(self) -> GoogleDriveCapturedPermissionPageV1:
        if sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Google Drive permission page digest does not match bytes")
        return self


class GoogleDriveConsistentPermissionFenceV1(Contract):
    """Process-local complete permission lists surrounding one consistent document read."""

    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    document_read: GoogleDriveConsistentDocumentReadV1
    opening_pages: Annotated[tuple[GoogleDriveCapturedPermissionPageV1, ...], Field(min_length=1)]
    closing_pages: Annotated[tuple[GoogleDriveCapturedPermissionPageV1, ...], Field(min_length=1)]
    permissions: tuple[GoogleDrivePermissionV1, ...]
    permissions_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def document_permissions_and_lineage_match(self) -> GoogleDriveConsistentPermissionFenceV1:
        if (
            self.authority_digest != self.document_read.authority_digest
            or self.selected_root_file_id != self.document_read.selected_root_file_id
            or self.file_id != self.document_read.file_id
            or self.inventory_digest != self.document_read.inventory_digest
        ):
            raise ValueError("Google Drive permission fence document lineage does not match")
        for pages in (self.opening_pages, self.closing_pages):
            if tuple(page.sequence for page in pages) != tuple(range(len(pages))):
                raise ValueError("Google Drive permission page sequence is malformed")
        identifiers = tuple(permission.permission_id for permission in self.permissions)
        if identifiers != tuple(sorted(identifiers)) or len(set(identifiers)) != len(identifiers):
            raise ValueError("Google Drive permissions must be unique and sorted")
        if self.permissions_digest != self.recomputed_permissions_digest:
            raise ValueError("Google Drive permission digest does not match")
        return self

    @property
    def recomputed_permissions_digest(self) -> str:
        return sha256(
            json.dumps(
                [permission.model_dump(mode="json") for permission in self.permissions],
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class GoogleDriveConsistentFilePermissionFenceV1(Contract):
    """Complete permission lists surrounding one consistent Sheet/blob file read."""

    schema_version: Literal["google-drive-consistent-file-permission-fence-v1"] = (
        "google-drive-consistent-file-permission-fence-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    file_read: GoogleDriveConsistentFileReadV1
    opening_pages: Annotated[tuple[GoogleDriveCapturedPermissionPageV1, ...], Field(min_length=1)]
    closing_pages: Annotated[tuple[GoogleDriveCapturedPermissionPageV1, ...], Field(min_length=1)]
    permissions: tuple[GoogleDrivePermissionV1, ...]
    permissions_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def file_permissions_and_lineage_match(self) -> GoogleDriveConsistentFilePermissionFenceV1:
        if (
            self.authority_digest != self.file_read.authority_digest
            or self.selected_root_file_id != self.file_read.selected_root_file_id
            or self.file_id != self.file_read.file_id
            or self.inventory_digest != self.file_read.inventory_digest
        ):
            raise ValueError("Google Drive permission fence file lineage does not match")
        for pages in (self.opening_pages, self.closing_pages):
            if tuple(page.sequence for page in pages) != tuple(range(len(pages))):
                raise ValueError("Google Drive permission page sequence is malformed")
        identifiers = tuple(permission.permission_id for permission in self.permissions)
        if identifiers != tuple(sorted(identifiers)) or len(set(identifiers)) != len(identifiers):
            raise ValueError("Google Drive permissions must be unique and sorted")
        if self.permissions_digest != self.recomputed_permissions_digest:
            raise ValueError("Google Drive permission digest does not match")
        return self

    @property
    def recomputed_permissions_digest(self) -> str:
        return sha256(
            json.dumps(
                [permission.model_dump(mode="json") for permission in self.permissions],
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class GoogleDriveCustodiedPermissionPageV1(Contract):
    sequence: Annotated[int, Field(ge=0)]
    request_cursor_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    custody_receipt: RawCustodyReceiptV2


class GoogleDrivePermissionCustodyReceiptV1(Contract):
    schema_version: Literal["google-drive-permission-custody-v1"] = (
        "google-drive-permission-custody-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    document_receipt_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    permissions_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    opening_pages: Annotated[tuple[GoogleDriveCustodiedPermissionPageV1, ...], Field(min_length=1)]
    closing_pages: Annotated[tuple[GoogleDriveCustodiedPermissionPageV1, ...], Field(min_length=1)]

    @field_validator("selected_root_file_id", "file_id")
    @classmethod
    def drive_ids_are_opaque_and_path_safe(cls, value: str) -> str:
        return _drive_id(value)

    @model_validator(mode="after")
    def permission_page_sequences_are_complete(self) -> GoogleDrivePermissionCustodyReceiptV1:
        for pages in (self.opening_pages, self.closing_pages):
            if tuple(page.sequence for page in pages) != tuple(range(len(pages))):
                raise ValueError("Google Drive permission custody page sequence is malformed")
        return self


class GoogleDriveDocumentCustodyReceiptV1(Contract):
    schema_version: Literal["google-drive-document-custody-v1"] = "google-drive-document-custody-v1"
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    selected_root_file_id: GoogleDriveId
    stable_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    root_receipt_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_before: RawCustodyReceiptV2
    document: RawCustodyReceiptV2
    metadata_after: RawCustodyReceiptV2

    @field_validator("selected_root_file_id", "file_id")
    @classmethod
    def drive_ids_are_opaque_and_path_safe(cls, value: str) -> str:
        return _drive_id(value)


class GoogleDriveFileCustodyReceiptV1(Contract):
    schema_version: Literal["google-drive-file-custody-v1"] = "google-drive-file-custody-v1"
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    selected_root_file_id: GoogleDriveId
    stable_inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    root_receipt_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    file_id: GoogleDriveId
    inventory_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    mime_type: NonBlank
    content_family: GoogleDriveAcquiredContentFamilyV1
    content_type: NonBlank
    metadata_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    metadata_before: RawCustodyReceiptV2
    content: RawCustodyReceiptV2
    metadata_after: RawCustodyReceiptV2

    @field_validator("selected_root_file_id", "file_id")
    @classmethod
    def drive_ids_are_opaque_and_path_safe(cls, value: str) -> str:
        return _drive_id(value)


class GoogleDriveFilePermissionCustodyReceiptV1(Contract):
    schema_version: Literal["google-drive-file-permission-custody-v1"] = (
        "google-drive-file-permission-custody-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    file_receipt_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    permissions_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    opening_pages: Annotated[tuple[GoogleDriveCustodiedPermissionPageV1, ...], Field(min_length=1)]
    closing_pages: Annotated[tuple[GoogleDriveCustodiedPermissionPageV1, ...], Field(min_length=1)]

    @field_validator("selected_root_file_id", "file_id")
    @classmethod
    def drive_ids_are_opaque_and_path_safe(cls, value: str) -> str:
        return _drive_id(value)

    @model_validator(mode="after")
    def permission_page_sequences_are_complete(
        self,
    ) -> GoogleDriveFilePermissionCustodyReceiptV1:
        for pages in (self.opening_pages, self.closing_pages):
            if tuple(page.sequence for page in pages) != tuple(range(len(pages))):
                raise ValueError("Google Drive permission custody page sequence is malformed")
        return self


class GoogleDriveCurrentDocumentSelectionV1(Contract):
    """Trusted current content, permission and mapping lineage for one Drive file."""

    schema_version: Literal["google-drive-current-document-selection-v1"] = (
        "google-drive-current-document-selection-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    root_receipt: GoogleDriveRootCustodyReceiptV1
    document_receipt: GoogleDriveDocumentCustodyReceiptV1
    permission_receipt: GoogleDrivePermissionCustodyReceiptV1
    permission_policy: GoogleDrivePermissionPolicyV1
    observed_at: datetime

    @model_validator(mode="after")
    def exact_lineage_matches(self) -> GoogleDriveCurrentDocumentSelectionV1:
        authority = (
            self.authority_digest,
            self.tenant_id,
            self.source_instance_id,
            self.connector_installation_id,
            self.installation_generation,
        )
        for value in (
            self.root_receipt,
            self.document_receipt,
            self.permission_receipt,
            self.permission_policy,
        ):
            if (
                value.authority_digest,
                value.tenant_id,
                value.source_instance_id,
                value.connector_installation_id,
                value.installation_generation,
            ) != authority:
                raise ValueError("Google Drive current document authority lineage does not match")
        if (
            self.root_receipt.root_file_id != self.selected_root_file_id
            or self.document_receipt.selected_root_file_id != self.selected_root_file_id
            or self.permission_receipt.selected_root_file_id != self.selected_root_file_id
            or self.document_receipt.file_id != self.file_id
            or self.permission_receipt.file_id != self.file_id
        ):
            raise ValueError("Google Drive current document file lineage does not match")
        if self.observed_at.tzinfo is None:
            raise ValueError("Google Drive current document observation must be timezone-aware")
        return self

    @property
    def selection_digest(self) -> str:
        return sha256(
            json.dumps(
                self.model_dump(mode="json"),
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class GoogleDriveCurrentFileSelectionV1(Contract):
    """Trusted current mixed-file content, permission and mapping lineage."""

    schema_version: Literal["google-drive-current-file-selection-v1"] = (
        "google-drive-current-file-selection-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    root_receipt: GoogleDriveRootCustodyReceiptV1
    file_receipt: GoogleDriveFileCustodyReceiptV1
    permission_receipt: GoogleDriveFilePermissionCustodyReceiptV1
    permission_policy: GoogleDrivePermissionPolicyV1
    observed_at: datetime

    @model_validator(mode="after")
    def exact_lineage_matches(self) -> GoogleDriveCurrentFileSelectionV1:
        authority = (
            self.authority_digest,
            self.tenant_id,
            self.source_instance_id,
            self.connector_installation_id,
            self.installation_generation,
        )
        for value in (
            self.root_receipt,
            self.file_receipt,
            self.permission_receipt,
            self.permission_policy,
        ):
            if (
                value.authority_digest,
                value.tenant_id,
                value.source_instance_id,
                value.connector_installation_id,
                value.installation_generation,
            ) != authority:
                raise ValueError("Google Drive current file authority lineage does not match")
        if (
            self.root_receipt.root_file_id != self.selected_root_file_id
            or self.file_receipt.selected_root_file_id != self.selected_root_file_id
            or self.permission_receipt.selected_root_file_id != self.selected_root_file_id
            or self.file_receipt.file_id != self.file_id
            or self.permission_receipt.file_id != self.file_id
        ):
            raise ValueError("Google Drive current file lineage does not match")
        if self.observed_at.tzinfo is None:
            raise ValueError("Google Drive current file observation must be timezone-aware")
        return self

    @property
    def selection_digest(self) -> str:
        return sha256(
            json.dumps(
                self.model_dump(mode="json"),
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


def _strict_json_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("Google Drive document read contains malformed JSON") from error
    if type(value) is not dict:
        raise ValueError("Google Drive document read contains non-object JSON")
    return value


def _validate_read_shape(
    metadata: dict[str, object], document: dict[str, object], root_file_id: str
) -> None:
    required_metadata = {
        "kind",
        "id",
        "name",
        "mimeType",
        "createdTime",
        "modifiedTime",
        "trashed",
    }
    if (
        not required_metadata <= set(metadata)
        or not set(metadata) <= required_metadata | {"parents", "driveId"}
        or metadata.get("kind") != "drive#file"
        or metadata.get("id") != root_file_id
        or metadata.get("mimeType") != "application/vnd.google-apps.document"
    ):
        raise ValueError("Google Drive document read contains malformed metadata")
    if set(document) != {"documentId", "title", "tabs"}:
        raise ValueError("Google Drive document read contains malformed document content")
    if document.get("documentId") != root_file_id:
        raise ValueError("Google document identity does not match its selected root")
    if type(document.get("title")) is not str or type(document.get("tabs")) is not list:
        raise ValueError("Google Drive document read contains malformed document content")
