"""SAP protocol binding to the existing native acquisition and custody owners."""

from __future__ import annotations

import contextlib
import hashlib
import json
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Protocol

from fyralis.connectors.erp.capture import complete_erp_capture_v1
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
)
from fyralis.connectors.runtime.s3 import RawObjectMissing
from fyralis.connectors.runtime.types import raw_object_key_v3

from .service_layer import decode_page, read_page
from .types import SapB1BoundsV1, SapB1ConfigV1, SapB1CredentialsV1


def sap_b1_authority_digest(config: SapB1ConfigV1) -> str:
    """Public approval binding; resource permission remains the native resource owner."""
    value = config.model_dump(mode="json", exclude={"resource"})
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class ObjectReader(Protocol):
    def read(self, key: str) -> bytes: ...


@dataclass
class SapB1CloudExecutorV1:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    config: SapB1ConfigV1
    resolve_credential: Callable[[str], SapB1CredentialsV1]
    objects: RawObjectStore
    reader: ObjectReader
    broker: RawBroker
    clock: Callable[[], datetime]
    provider_ssl_context: ssl.SSLContext | None = None
    bounds: SapB1BoundsV1 = field(default_factory=SapB1BoundsV1)
    owner_id: str = "sap-b1-cloud"
    after_stage: Callable[[str], None] = lambda _: None

    def _validate(self) -> None:
        if (
            self.installation.source_type != "sap_b1"
            or self.installation.authority_digest != sap_b1_authority_digest(self.config)
            or self.installation.credential_reference != self.config.credential_ref
        ):
            raise AcquisitionStateConflict("SAP approved configuration differs")

    def process_one(
        self, *, resource_id: str | None = None, start_new_cycle: bool = False
    ) -> AcquisitionCaptureResultV1 | None:
        self._validate()
        selected = resource_id or self.config.resource
        if selected not in {
            self.config.resource,
            self.config.resource + ":live",
            self.config.resource + ":backfill",
        }:
            raise AcquisitionStateConflict("SAP resource binding differs")
        try:
            lease = self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=self.clock(),
                ttl=timedelta(seconds=60),
                resource_id=selected,
            )
        except AcquisitionStateConflict as error:
            if str(error) == "no acquisition resource is currently eligible":
                # Completed bounded backfill is idle, never another source scan.
                for row in self.state.registered_resources(self.installation):
                    if (
                        row.resource_id == selected
                        and row.enabled
                        and row.lane.value == "backfill"
                        and self.state.cursor(self.installation, row).cycle_complete
                    ):
                        if start_new_cycle:
                            raise AcquisitionStateConflict(
                                "SAP provider attempt cursor changed: completed backfill cannot refresh"
                            ) from None
                        return None
            raise
        try:
            self.after_stage("leased")
            resource, position = self.state.leased_resource_position(
                self.installation, lease, now=self.clock()
            )
            if self.state.cycle_page_count(self.installation, resource) >= 64:
                raise AcquisitionStateConflict(
                    "SAP snapshot page limit64: approve a narrower resource scan"
                )
            # A later explicitly approved live scan proposes its first page while
            # retaining the prior durable terminal cursor until the new custody CAS.
            before = "" if position.cycle_complete else position.cursor_value or ""
            capture_id = hashlib.sha256(
                json.dumps(
                    [
                        "sap-b1-capture-v1",
                        str(self.installation.tenant_id),
                        str(self.installation.source_instance_id),
                        self.installation.connector_installation_id,
                        self.installation.installation_generation,
                        resource.resource_id,
                        lease.lane.value,
                        position.cursor_version,
                        before,
                    ],
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()[:32]
            attempt = None
            try:
                attempt = self.state.capture_attempt(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
            if attempt is not None and attempt.receipt is not None:
                # Durable custody already owns the original bytes; only the native
                # cursor handoff remains, under this fresh lease and current fences.
                return self.state.advance_cursor(
                    self.installation, lease, capture_id, now=self.clock()
                )
            if position.cycle_complete and attempt is None and not start_new_cycle:
                return None
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=self.clock(),
                ingress_kind="sap_b1_poll",
                resource_kind=self.config.resource.lower(),
                resource_id=resource.resource_id,
                stream_name="fyralis.v1.raw.sap_b1",
            )
            raw = None
            if attempt is not None:
                original = self.state.capture_command(self.installation, capture_id)
                if not isinstance(original, RawCaptureCommandV3):
                    raise AcquisitionStateConflict("SAP prepared command version differs")
                command = original
                with contextlib.suppress(KeyError, FileNotFoundError, RawObjectMissing):
                    raw = self.reader.read(raw_object_key_v3(command))
            if raw is None:
                self.state.reserve_sap_b1_provider_attempt(
                    self.installation,
                    lease,
                    expected_cursor_version=position.cursor_version,
                    now=self.clock(),
                    start_new_cycle=bool(position.cycle_complete and start_new_cycle),
                )
                with self.state.guard_leased_io(
                    self.installation, lease, clock=self.clock
                ) as check:
                    page = read_page(
                        self.config,
                        before,
                        self.resolve_credential,
                        self.provider_ssl_context or ssl.create_default_context(),
                        self.bounds,
                        check_authority=check,
                    )
                self.after_stage("response")
            else:
                page = decode_page(self.config, raw, self.bounds)
            affinity = hashlib.sha256(
                json.dumps(
                    [
                        "sap-b1-resource-affinity-v1",
                        str(command.tenant_id),
                        str(command.source_instance_id),
                        command.connector_installation_id,
                        command.installation_generation,
                        resource.resource_id,
                        lease.lane.value,
                    ],
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            return complete_erp_capture_v1(
                state=self.state,
                installation=self.installation,
                lease=lease,
                resource=resource,
                command=command,
                page=SimpleNamespace(
                    installation_generation=command.installation_generation,
                    raw_response=page.raw_response,
                    raw_digest=page.raw_digest,
                ),
                cursor_after=page.cursor_after,
                cycle_complete=page.cycle_complete,
                next_eligible_at=attempt.next_eligible_at if attempt else self.clock(),
                objects=self.objects,
                broker=self.broker,
                partition_key=affinity,
                clock=self.clock,
                after_stage=self.after_stage,
                provider_condition=(
                    attempt.provider_condition
                    if attempt
                    else "sap_session_cleanup_required"
                    if page.session_cleanup_required
                    else None
                ),
            )
        finally:
            with contextlib.suppress(AcquisitionStateConflict):
                self.state.release_lease(self.installation, lease, now=self.clock())
