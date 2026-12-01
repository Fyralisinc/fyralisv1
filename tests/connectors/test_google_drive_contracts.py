from __future__ import annotations

import pytest

from fyralis.connectors import (
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveSecretReferenceV1,
    GoogleDriveTrustedRootV1,
    google_drive_acquisition_installation_v1,
    google_drive_selected_root_resources_v1,
)
from fyralis.foundation import AccessLabel


def _root(
    root_file_id: str,
    *,
    shared_drive_id: str | None = None,
    tenant_id: str = "tenant-synthetic",
) -> GoogleDriveTrustedRootV1:
    return GoogleDriveTrustedRootV1(
        root_file_id=root_file_id,
        shared_drive_id=shared_drive_id,
        display_name=f"Root {root_file_id}",
        access_ceiling=AccessLabel(
            tenant_id=tenant_id,
            required_compartments=frozenset({f"drive-{root_file_id}"}),
        ),
    )


def _authority() -> GoogleDriveInstallationAuthorityV1:
    return GoogleDriveInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="google-drive:synthetic",
        connector_installation_id="google-drive-installation-synthetic",
        installation_generation=3,
        provider_principal_id="provider-user-1042",
        selected_roots=(
            _root("shared-root", shared_drive_id="shared-root"),
            _root("my-drive-folder"),
        ),
    )


def test_drive_authority_sorts_roots_and_binds_access_to_tenant() -> None:
    authority = GoogleDriveInstallationAuthorityV1(
        **{
            **_authority().model_dump(mode="python"),
            "selected_roots": (
                _root("z-folder", shared_drive_id="shared-drive"),
                _root("a-folder"),
            ),
        }
    )

    assert tuple(root.root_file_id for root in authority.selected_roots) == (
        "a-folder",
        "z-folder",
    )
    assert authority.enabled is True

    with pytest.raises(ValueError, match="must match the installation tenant"):
        GoogleDriveInstallationAuthorityV1(
            **{
                **authority.model_dump(mode="python"),
                "selected_roots": (_root("wrong-tenant", tenant_id="tenant-other"),),
            }
        )
    with pytest.raises(ValueError, match="must be unique"):
        GoogleDriveInstallationAuthorityV1(
            **{
                **authority.model_dump(mode="python"),
                "selected_roots": (_root("same"), _root("same")),
            }
        )


def test_drive_root_classifies_scope_and_rejects_malformed_identity() -> None:
    with pytest.raises(ValueError, match="Google Drive ID is malformed"):
        _root("folder", shared_drive_id="shared/drive")

    whole_drive = _root("shared-drive", shared_drive_id="shared-drive")
    nested = _root("nested-folder", shared_drive_id="shared-drive")
    assert whole_drive.covers_entire_shared_drive is True
    assert nested.covers_entire_shared_drive is False
    assert _root("my-drive-folder").covers_entire_shared_drive is False


def test_selected_drive_resources_are_deterministic_and_generation_bound() -> None:
    authority = _authority()
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest="a" * 64,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://synthetic/google-drive/token"
        ),
    )

    resources = google_drive_selected_root_resources_v1(
        installation,
        authority=authority,
    )

    assert installation.source_type == "google_drive"
    assert tuple(resource.resource_id for resource in resources) == (
        "root/my-drive-folder/metadata",
        "root/shared-root/metadata",
    )
    assert all(resource.lane.value == "live" for resource in resources)

    changed = authority.model_copy(update={"installation_generation": 4})
    with pytest.raises(ValueError, match="authority does not match"):
        google_drive_selected_root_resources_v1(installation, authority=changed)


def test_drive_authority_defaults_disabled_and_rejects_blank_provider_principal() -> None:
    payload = _authority().model_dump(mode="python")
    payload.pop("enabled")
    assert GoogleDriveInstallationAuthorityV1(**payload).enabled is False

    payload["provider_principal_id"] = "   "
    with pytest.raises(ValueError, match="identity cannot be blank"):
        GoogleDriveInstallationAuthorityV1(**payload)

    with pytest.raises(ValueError, match="match pattern"):
        GoogleDriveSecretReferenceV1(secret_id="resolved-token-must-not-be-stored")
