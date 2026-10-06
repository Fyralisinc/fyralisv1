from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
)

from .client import GoogleDriveAcquisitionError, GoogleDriveProviderFreeClientV1, _authority_digest
from .custody import GoogleDriveRawCustody, custody_google_drive_root_capture_v1
from .state import PostgresGoogleDriveRootCustody
from .types import (
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveSecretReferenceV1,
)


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


@dataclass
class GoogleDriveGovernedAcquisitionWorker:
    state: PostgresAcquisitionState
    custody_state: PostgresGoogleDriveRootCustody
    installation: AcquisitionInstallationV1
    authority: GoogleDriveInstallationAuthorityV1
    client: GoogleDriveProviderFreeClientV1
    objects: GoogleDriveRawCustody
    broker: RawBroker
    owner_id: str
    lease_ttl: timedelta = timedelta(minutes=5)
    live_poll_interval: timedelta = timedelta(minutes=5)
    after_stage: Callable[[str], None] | None = None

    def process_one(self, *, now: datetime) -> GoogleDriveRootCustodyReceiptV1 | None:
        self._assert_installation()
        try:
            lease = self.state.acquire_next_lease(
                self.installation, owner_id=self.owner_id, now=now, ttl=self.lease_ttl
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                return None
            raise
        try:
            resource = self.state.resource_for_lease(self.installation, lease, now=now)
            root_file_id = _root_file_id(resource)
            previous = self.custody_state.current(self.authority, root_file_id)
            expected_previous = None if previous is None else previous.stable_inventory_digest
            capture = self.client.capture_selected_root_consistently(root_file_id)
            self.state.assert_lease(self.installation, lease, now=now)
            receipt = custody_google_drive_root_capture_v1(
                capture,
                self.authority,
                objects=self.objects,
                broker=self.broker,
            )
            if self.after_stage is not None:
                self.after_stage("bundle_custodied")
            self.client.assert_current_authority()
            self.state.assert_lease(self.installation, lease, now=now)
            selected = self.custody_state.select_current(
                self.authority,
                receipt,
                expected_previous_digest=expected_previous,
                objects=self.objects,
                now=now,
            )
            if self.after_stage is not None:
                self.after_stage("bundle_selected")
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + self.live_poll_interval,
                now=now,
            )
            return selected
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _assert_installation(self) -> None:
        if self.live_poll_interval <= timedelta(0):
            raise ValueError("Google Drive live poll interval must be positive")
        if (
            self.installation.source_type != "google_drive"
            or self.installation.tenant_id != self.authority.tenant_id
            or self.installation.source_instance_id != self.authority.source_instance_id
            or self.installation.connector_installation_id
            != self.authority.connector_installation_id
            or self.installation.installation_generation != self.authority.installation_generation
            or self.installation.authority_digest != _authority_digest(self.authority)
            or not self.installation.enabled
            or not self.authority.enabled
        ):
            raise GoogleDriveAcquisitionError(
                "Google Drive worker installation authority does not match"
            )


def _root_file_id(resource: AcquisitionResourceV1) -> str:
    prefix = "root/"
    suffix = "/metadata"
    if (
        resource.lane is not AcquisitionLaneV1.LIVE
        or not resource.resource_id.startswith(prefix)
        or not resource.resource_id.endswith(suffix)
    ):
        raise GoogleDriveAcquisitionError("Google Drive worker resource is malformed")
    root_file_id = resource.resource_id[len(prefix) : -len(suffix)]
    if not root_file_id or "/" in root_file_id:
        raise GoogleDriveAcquisitionError("Google Drive worker resource is malformed")
    return root_file_id
