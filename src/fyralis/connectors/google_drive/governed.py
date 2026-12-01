from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV2,
    capture_and_advance_raw_page_v2,
)

from .client import GoogleDriveAcquisitionError, GoogleDriveProviderFreeClientV1, _authority_digest
from .custody import (
    GoogleDriveRawCustody,
    custody_google_drive_root_capture_v1,
    replay_google_drive_root_custody_v1,
)
from .state import PostgresGoogleDriveRootCustody
from .types import (
    GoogleDriveChangePageV1,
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


def google_drive_incremental_change_resource_v1(
    installation: AcquisitionInstallationV1, *, root_file_id: str
) -> AcquisitionResourceV1:
    if not root_file_id.isascii() or not all(
        character.isalnum() or character in "_-" for character in root_file_id
    ):
        raise ValueError("Google Drive root identity is malformed")
    return AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id=f"root/{root_file_id}/changes",
        lane=AcquisitionLaneV1.LIVE,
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

    def process_one(
        self, *, now: datetime
    ) -> GoogleDriveRootCustodyReceiptV1 | AcquisitionCaptureResultV1 | None:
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
            if resource.resource_id.endswith("/changes"):
                return self._process_change(resource, lease, now=now)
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
            self.state.register_resource(
                google_drive_incremental_change_resource_v1(
                    self.installation, root_file_id=root_file_id
                ),
                now=now + timedelta(microseconds=1),
            )
            self.state.defer_leased_resource(
                self.installation,
                lease,
                next_eligible_at=now + self.live_poll_interval,
                now=now,
            )
            return selected
        finally:
            self.state.release_lease(self.installation, lease, now=now)

    def _process_change(
        self, resource: AcquisitionResourceV1, lease: AcquisitionLeaseV1, *, now: datetime
    ) -> AcquisitionCaptureResultV1:
        root_file_id = _change_root_file_id(resource)
        root_receipt = self.custody_state.current(self.authority, root_file_id)
        if root_receipt is None:
            raise GoogleDriveAcquisitionError(
                "Google Drive change feed has no current root custody"
            )
        stable = replay_google_drive_root_custody_v1(
            root_receipt, self.authority, objects=self.objects
        )
        if self.state.cycle_page_count(self.installation, resource) >= self.client.max_change_pages:
            raise GoogleDriveAcquisitionError("Google Drive change page bound exceeded")
        cursor = self.state.cursor(self.installation, resource)
        request_cursor = cursor.cursor_value or stable.new_start_page_token
        capture_id = hashlib.sha256(
            json.dumps(
                [
                    self.installation.tenant_id,
                    self.installation.source_instance_id,
                    self.installation.connector_installation_id,
                    self.installation.installation_generation,
                    resource.resource_id,
                    cursor.cursor_version,
                    request_cursor,
                ],
                ensure_ascii=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()[:32]
        resumed = self._resume_change(root_file_id, request_cursor, capture_id)
        if resumed is None:
            page = self.client.fetch_change_page(root_file_id, request_cursor)
            next_eligible = (
                now + self.live_poll_interval if page.complete else now + timedelta(microseconds=1)
            )
        else:
            page, next_eligible = resumed
        command = RawCaptureCommandV2(
            tenant_id=self.installation.tenant_id,
            source_instance_id=self.installation.source_instance_id,
            connector_installation_id=self.installation.connector_installation_id,
            installation_generation=self.installation.installation_generation,
            capture_id=capture_id,
            ingress_kind="google_drive_change_poll",
            resource_kind="google_drive_change_page",
            resource_id=resource.resource_id,
            stream_name="fyralis.v1.raw.google_drive",
        )

        def after_capture_stage(stage: str) -> None:
            if stage == "receipt_persisted":
                self.client.assert_current_authority()
                if self.custody_state.current(self.authority, root_file_id) != root_receipt:
                    raise GoogleDriveAcquisitionError(
                        "Google Drive root custody changed during polling"
                    )
            if self.after_stage is not None:
                self.after_stage(stage)

        result = capture_and_advance_raw_page_v2(
            self.state,
            self.installation,
            lease,
            command,
            page,
            cursor_after=page.next_cursor,
            cycle_complete=page.complete,
            next_eligible_at=next_eligible,
            objects=self.objects,
            broker=self.broker,
            now=now,
            after_stage=after_capture_stage,
        )
        self.client.assert_current_authority()
        if self.custody_state.current(self.authority, root_file_id) != root_receipt:
            raise GoogleDriveAcquisitionError("Google Drive root custody changed during polling")
        return result

    def _resume_change(
        self, root_file_id: str, cursor: str, capture_id: str
    ) -> tuple[GoogleDriveChangePageV1, datetime] | None:
        try:
            attempt = self.state.capture_attempt(self.installation, capture_id)
        except AcquisitionStateConflict as error:
            if str(error) == "capture attempt is not prepared":
                return None
            raise
        if attempt.receipt is None:
            return None
        raw = self.objects.read(attempt.receipt.object_receipt.object_key)
        if hashlib.sha256(raw).hexdigest() != attempt.page_digest:
            raise GoogleDriveAcquisitionError(
                "durable Google Drive change custody failed integrity verification"
            )
        return (
            self.client.replay_change_page(root_file_id, cursor, raw),
            attempt.next_eligible_at,
        )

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


def _change_root_file_id(resource: AcquisitionResourceV1) -> str:
    prefix = "root/"
    suffix = "/changes"
    if (
        resource.lane is not AcquisitionLaneV1.LIVE
        or not resource.resource_id.startswith(prefix)
        or not resource.resource_id.endswith(suffix)
    ):
        raise GoogleDriveAcquisitionError("Google Drive change resource is malformed")
    root_file_id = resource.resource_id[len(prefix) : -len(suffix)]
    if not root_file_id or "/" in root_file_id:
        raise GoogleDriveAcquisitionError("Google Drive change resource is malformed")
    return root_file_id
