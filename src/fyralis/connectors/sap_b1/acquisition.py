"""SAP protocol binding to the existing native acquisition and custody owners."""

from __future__ import annotations

import contextlib
import hashlib
import json
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field, replace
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

from .alternate_types import (
    SapB1AlternateConfig,
    alternate_ingress,
    sap_b1_alternate_authority_digest,
)
from .extraction import decode_extraction
from .extraction_v2 import decode_native_extraction_v2
from .extraction_v3 import decode_native_extraction_v3
from .real_types import (
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV2,
    SapB1RealConfigV2,
    sap_b1_real_authority_digest,
)
from .real_types_v3 import (
    SapB1DatabaseConfigV3,
    SapB1DiApiConfigV3,
    SapB1ExpandedConfigV3,
    sap_b1_expanded_authority_digest,
)
from .service_layer import decode_page
from .service_layer import read_page as read_page
from .types import SapB1BoundsV1, SapB1ConfigV1, SapB1CredentialsV1, SapB1Failure, SapB1PageV1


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
    config: SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3
    resolve_credential: Callable[[str], SapB1CredentialsV1]
    objects: RawObjectStore
    reader: ObjectReader
    broker: RawBroker
    clock: Callable[[], datetime]
    provider_ssl_context: ssl.SSLContext | None = None
    bounds: SapB1BoundsV1 = field(default_factory=SapB1BoundsV1)
    owner_id: str = "sap-b1-cloud"
    after_stage: Callable[[str], None] = lambda _: None

    alternate_page_reader: Callable[[str, Callable[[], None]], SapB1PageV1] | None = None
    fresh_page_reader: Callable[[str, Callable[[], None]], SapB1PageV1] | None = None

    @property
    def authority_digest(self) -> str:
        return (
            sap_b1_authority_digest(self.config)
            if isinstance(self.config, SapB1ConfigV1)
            else sap_b1_expanded_authority_digest(self.config)
            if isinstance(self.config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3))
            else sap_b1_real_authority_digest(self.config)
            if isinstance(self.config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
            else sap_b1_alternate_authority_digest(self.config)
        )

    @property
    def ingress_kind(self) -> str:
        return (
            "sap_b1_poll"
            if isinstance(self.config, SapB1ConfigV1)
            else {"database": "sap_b1_database_poll", "di_api": "sap_b1_di_api_poll"}[
                self.config.method
            ]
            if isinstance(
                self.config,
                (
                    SapB1DatabaseConfigV2,
                    SapB1DiApiConfigV2,
                    SapB1DatabaseConfigV3,
                    SapB1DiApiConfigV3,
                ),
            )
            else alternate_ingress(self.config)
        )

    def decode_retained_page(self, raw: bytes, *, cursor_before: str | None = None) -> SapB1PageV1:
        if isinstance(self.config, SapB1ConfigV1):
            return decode_page(self.config, raw, self.bounds)
        if isinstance(self.config, (SapB1DatabaseConfigV3, SapB1DiApiConfigV3)):
            return decode_native_extraction_v3(
                self.config, raw, expected_cursor_before=cursor_before
            )
        if isinstance(self.config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2)):
            return decode_native_extraction_v2(
                self.config, raw, expected_cursor_before=cursor_before
            )
        return decode_extraction(self.config, raw, expected_cursor_before=cursor_before)

    def _validate(self) -> None:
        if (
            self.installation.source_type != "sap_b1"
            or self.installation.authority_digest != self.authority_digest
            or self.installation.credential_reference != self.config.credential_ref
        ):
            raise AcquisitionStateConflict("SAP approved configuration differs")
        if (
            not isinstance(self.config, SapB1ConfigV1)
            and self.alternate_page_reader is None
            and self.fresh_page_reader is None
        ):
            raise AcquisitionStateConflict("SAP alternate reader not registered")

    def _validate_command(self, command: object, resource_id: str, capture_id: str) -> None:
        fields = (
            "tenant_id",
            "source_instance_id",
            "connector_installation_id",
            "installation_generation",
            "capture_id",
            "ingress_kind",
            "resource_kind",
            "resource_id",
            "stream_name",
        )
        expected = (
            self.installation.tenant_id,
            self.installation.source_instance_id,
            self.installation.connector_installation_id,
            self.installation.installation_generation,
            capture_id,
            self.ingress_kind,
            self.config.resource.lower(),
            resource_id,
            "fyralis.v1.raw.sap_b1",
        )
        if (
            not isinstance(command, RawCaptureCommandV3)
            or tuple(getattr(command, f) for f in fields) != expected
        ):
            raise AcquisitionStateConflict("SAP prepared command binding differs")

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
            original = None
            if attempt is not None:
                original = self.state.capture_command(self.installation, capture_id)
                self._validate_command(original, resource.resource_id, capture_id)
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
                ingress_kind=self.ingress_kind,
                resource_kind=self.config.resource.lower(),
                resource_id=resource.resource_id,
                stream_name="fyralis.v1.raw.sap_b1",
            )
            raw = None
            if attempt is not None:
                assert isinstance(original, RawCaptureCommandV3)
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
                    if isinstance(self.config, SapB1ConfigV1):
                        if self.fresh_page_reader is None:
                            page = read_page(
                                self.config,
                                before,
                                self.resolve_credential,
                                self.provider_ssl_context or ssl.create_default_context(),
                                self.bounds,
                                check_authority=check,
                            )
                        else:
                            returned = self.fresh_page_reader(before, check)
                            counters = (
                                returned.physical_contacts,
                                returned.login_contacts,
                                returned.read_contacts,
                                returned.logout_contacts,
                            )
                            if (
                                any(type(value) is not int or value < 0 for value in counters)
                                or counters[0] != sum(counters[1:])
                                or counters[0] > self.bounds.max_physical_contacts
                                or any(value > 1 for value in counters[1:])
                                or type(returned.session_cleanup_required) is not bool
                            ):
                                raise SapB1Failure("invalid_extraction")
                            page = replace(
                                decode_page(
                                    self.config,
                                    returned.raw_response,
                                    self.bounds,
                                    physical_contacts=counters[0],
                                    login_contacts=counters[1],
                                    read_contacts=counters[2],
                                    logout_contacts=counters[3],
                                ),
                                session_cleanup_required=returned.session_cleanup_required,
                            )
                    else:
                        reader = self.fresh_page_reader or self.alternate_page_reader
                        assert reader is not None
                        returned = reader(before, check)
                        counters = (
                            returned.physical_contacts,
                            returned.login_contacts,
                            returned.read_contacts,
                            returned.logout_contacts,
                        )
                        if (
                            any(type(value) is not int or value < 0 for value in counters)
                            or returned.physical_contacts > self.config.bounds.max_physical_calls
                            or returned.login_contacts > self.config.bounds.max_connect_calls
                            or returned.logout_contacts > self.config.bounds.max_cleanup_calls
                            or returned.physical_contacts != sum(counters[1:])
                            or type(returned.session_cleanup_required) is not bool
                        ):
                            raise SapB1Failure("invalid_extraction")
                        # The exact retained bytes, not callback metadata, own progress.
                        page = replace(
                            self.decode_retained_page(returned.raw_response, cursor_before=before),
                            physical_contacts=returned.physical_contacts,
                            login_contacts=returned.login_contacts,
                            read_contacts=returned.read_contacts,
                            logout_contacts=returned.logout_contacts,
                            session_cleanup_required=returned.session_cleanup_required,
                        )
                self.after_stage("response")
            else:
                page = self.decode_retained_page(raw, cursor_before=before)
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
