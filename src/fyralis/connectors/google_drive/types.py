from __future__ import annotations

import unicodedata
from typing import Annotated

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Identity = Annotated[str, Field(min_length=1, max_length=1024)]
GoogleDriveId = Annotated[str, Field(min_length=1, max_length=256)]
PositiveInteger = Annotated[int, Field(ge=1)]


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
