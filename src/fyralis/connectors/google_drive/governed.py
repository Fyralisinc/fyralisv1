from __future__ import annotations

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
)

from .types import GoogleDriveInstallationAuthorityV1, GoogleDriveSecretReferenceV1


def google_drive_acquisition_installation_v1(
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    authority_digest: str,
    credential_reference: GoogleDriveSecretReferenceV1,
) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="google_drive",
        authority_digest=authority_digest,
        credential_reference=credential_reference.secret_id,
        enabled=authority.enabled,
    )


def google_drive_selected_root_resources_v1(
    installation: AcquisitionInstallationV1,
    *,
    authority: GoogleDriveInstallationAuthorityV1,
) -> tuple[AcquisitionResourceV1, ...]:
    if (
        installation.source_type != "google_drive"
        or installation.tenant_id != authority.tenant_id
        or installation.source_instance_id != authority.source_instance_id
        or installation.connector_installation_id != authority.connector_installation_id
        or installation.installation_generation != authority.installation_generation
    ):
        raise ValueError("Google Drive authority does not match acquisition installation")
    return tuple(
        AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            resource_id=f"root/{root.root_file_id}/metadata",
            lane=AcquisitionLaneV1.LIVE,
        )
        for root in authority.selected_roots
    )
