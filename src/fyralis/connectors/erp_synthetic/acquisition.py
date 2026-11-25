"""One bounded synthetic cloud page through the existing native custody owners."""

from __future__ import annotations

import contextlib
import hashlib
import json
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionCursorV1,
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.connectors.runtime.s3 import RawObjectMissing
from fyralis.connectors.runtime.types import (
    RawBrokerReceiptV1,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
    raw_object_key_v3,
)

from .synthetic import SyntheticCorpus, read_page
from .types import ErpBoundsV1, ErpProviderFailure, ErpRawPageV1, decode_page


def erp_resource_partition_key_v1(command: RawCaptureCommandV3, *, lane: AcquisitionLaneV1) -> str:
    """Stable transport affinity; immutable capture identity remains a separate key."""
    scope = [
        "erp-synthetic-resource-affinity-v1",
        str(command.tenant_id),
        str(command.source_instance_id),
        command.connector_installation_id,
        command.installation_generation,
        command.resource_kind,
        command.resource_id,
        lane.value,
    ]
    return hashlib.sha256(
        json.dumps(scope, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


class ObjectReader(Protocol):
    def read(self, key: str) -> bytes: ...


@dataclass
class _LeasedObjects:
    objects: RawObjectStore
    check: Callable[[], None]

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        self.check()
        return self.objects.put_if_absent(key, content, content_digest)


@dataclass
class _LeasedBroker:
    broker: RawBroker
    check: Callable[[], None]

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        self.check()
        return self.broker.publish_confirmed(
            stream_name=stream_name,
            message_key=message_key,
            message=message,
            partition_key=partition_key,
        )


@dataclass
class ErpCloudExecutorV1:
    state: PostgresAcquisitionState
    installation: AcquisitionInstallationV1
    company_id: str
    resource_kind: str
    endpoint: str
    corpus: SyntheticCorpus
    resolve_credential: Callable[[], str]
    objects: RawObjectStore
    reader: ObjectReader
    broker: RawBroker
    clock: Callable[[], datetime]
    owner_id: str = "erp-synthetic-cloud"
    bounds: ErpBoundsV1 = field(default_factory=ErpBoundsV1)
    lease_ttl: timedelta = timedelta(seconds=60)
    resource_id: str | None = None
    provider_ssl_context: ssl.SSLContext | None = None
    after_stage: Callable[[str], None] = lambda _: None
    on_lease: Callable[[AcquisitionLeaseV1], None] = lambda _: None
    on_position: Callable[[AcquisitionLeaseV1, AcquisitionCursorV1], None] = (
        lambda _lease, _cursor: None
    )
    on_failure: Callable[[AcquisitionLeaseV1, ErpProviderFailure, int], None] | None = None

    def _stage(self, name: str) -> None:
        self.after_stage(name)

    def _validate_binding(self) -> None:
        if (
            self.installation.source_type != "erp_synthetic"
            or str(self.installation.tenant_id) != self.company_id
            or str(self.installation.source_instance_id) != f"erp_synthetic:{self.company_id}"
        ):
            raise AcquisitionStateConflict("synthetic installation binding differs")

    def complete(
        self,
        lease: AcquisitionLeaseV1,
        command: RawCaptureCommandV3,
        page: ErpRawPageV1,
        *,
        cursor_after: str,
        cycle_complete: bool,
        next_eligible_at: datetime,
    ) -> AcquisitionCaptureResultV1:
        self._validate_binding()
        if (
            page.envelope.company_id != self.company_id
            or page.envelope.resource_kind != self.resource_kind
            or lease.resource_id != (self.resource_id or self.resource_kind)
        ):
            raise AcquisitionStateConflict("synthetic completion scope differs")
        resource, position = self.state.leased_resource_position(
            self.installation, lease, now=self.clock()
        )
        try:
            previous = self.state.capture_attempt(self.installation, command.capture_id)
        except AcquisitionStateConflict as error:
            if str(error) != "capture attempt is not prepared":
                raise
            previous = None
        before = previous.cursor_before if previous is not None else position.cursor_value
        if before is None:
            version = (
                previous.cursor_version_before if previous is not None else position.cursor_version
            )
            if version != 0:
                raise AcquisitionStateConflict("synthetic initial cursor version differs")
            before = self.corpus.initial_cursor(
                self.company_id, self.resource_kind, lease.lane.value
            )
        return self._complete_bound(
            lease,
            command,
            page,
            resource=resource,
            before=before,
            cursor_after=cursor_after,
            cycle_complete=cycle_complete,
            next_eligible_at=next_eligible_at,
        )

    def _complete_bound(
        self,
        lease: AcquisitionLeaseV1,
        command: RawCaptureCommandV3,
        page: ErpRawPageV1,
        *,
        resource: AcquisitionResourceV1,
        before: str,
        cursor_after: str,
        cycle_complete: bool,
        next_eligible_at: datetime,
    ) -> AcquisitionCaptureResultV1:
        # Reuse only this executor's bound page context. Native preparation and all
        # subsequent I/O/cursor owners still perform their fresh authority checks.
        entry = self.corpus.entry(self.company_id, self.resource_kind, lease.lane.value, before)
        verified = decode_page(
            page.raw_response,
            company_id=self.company_id,
            resource_kind=self.resource_kind,
            cursor_before=before,
            installation_generation=lease.installation_generation,
            bounds=self.bounds,
        )
        if (
            page.raw_digest != verified.raw_digest
            or page.envelope != verified.envelope
            or page.installation_generation != lease.installation_generation
            or command.capture_id != entry["capture_id"]
            or command.resource_kind != self.resource_kind
            or command.ingress_kind != "erp_synthetic_poll"
            or command.captured_at
            != datetime.fromisoformat(entry["captured_at"].replace("Z", "+00:00"))
            or cursor_after != verified.envelope.cursor_after
            or cycle_complete != verified.envelope.cycle_complete
            or cursor_after != entry["cursor_after"]
            or cycle_complete != entry["cycle_complete"]
        ):
            raise AcquisitionStateConflict("synthetic completion content or cursor differs")
        attempt = self.state.prepare_capture(
            self.installation,
            lease,
            resource,
            command,
            page_digest=page.raw_digest,
            cursor_after=cursor_after,
            cycle_complete=cycle_complete,
            next_eligible_at=next_eligible_at,
            now=self.clock(),
        )
        self._stage("prepared")
        if attempt.receipt is None:
            with self.state.guard_leased_io(self.installation, lease, clock=self.clock) as check:
                receipt = capture_raw_page_v3(
                    command,
                    page,
                    objects=_LeasedObjects(self.objects, check),
                    broker=_LeasedBroker(self.broker, check),
                    partition_key=erp_resource_partition_key_v1(command, lane=lease.lane),
                )
            self._stage("custody_confirmed")
            attempt = self.state.record_custody(
                self.installation, lease, command, receipt, now=self.clock()
            )
        self._stage("receipt_persisted")
        return self.state.advance_cursor(
            self.installation, lease, command.capture_id, now=self.clock()
        )

    def process_one(self, *, resource_id: str | None = None) -> AcquisitionCaptureResultV1 | None:
        self._validate_binding()
        selected_id = resource_id or self.resource_id or self.resource_kind
        if selected_id != (self.resource_id or self.resource_kind):
            raise AcquisitionStateConflict("synthetic resource binding differs")
        lease = self.state.acquire_next_lease(
            self.installation,
            owner_id=self.owner_id,
            now=self.clock(),
            ttl=self.lease_ttl,
            resource_id=selected_id,
        )
        try:
            self.on_lease(lease)
            self._stage("leased")
            resource = self.state.resource_for_lease(self.installation, lease, now=self.clock())
            position = self.state.cursor(self.installation, resource)
            self.on_position(lease, position)
            if position.cycle_complete:
                return None
            before = position.cursor_value
            if before is None:
                if position.cursor_version != 0:
                    raise AcquisitionStateConflict("synthetic initial cursor version differs")
                before = self.corpus.initial_cursor(
                    self.company_id, self.resource_kind, lease.lane.value
                )
            entry = self.corpus.entry(self.company_id, self.resource_kind, lease.lane.value, before)
            capture_id = str(entry["capture_id"])
            try:
                attempt = self.state.capture_attempt(self.installation, capture_id)
            except AcquisitionStateConflict as error:
                if str(error) != "capture attempt is not prepared":
                    raise
                attempt = None
            captured_at = datetime.fromisoformat(entry["captured_at"].replace("Z", "+00:00"))
            command = RawCaptureCommandV3(
                tenant_id=self.installation.tenant_id,
                source_instance_id=self.installation.source_instance_id,
                connector_installation_id=self.installation.connector_installation_id,
                installation_generation=self.installation.installation_generation,
                capture_id=capture_id,
                captured_at=captured_at,
                ingress_kind="erp_synthetic_poll",
                resource_kind=self.resource_kind,
                resource_id=resource.resource_id,
                stream_name="fyralis.v1.raw.erp_synthetic",
            )
            raw = None
            if attempt is not None:
                original = self.state.capture_command(self.installation, capture_id)
                if not isinstance(original, RawCaptureCommandV3) or original != command:
                    raise AcquisitionStateConflict("synthetic prepared command differs")
                command = original
                with contextlib.suppress(KeyError, FileNotFoundError, RawObjectMissing):
                    raw = self.reader.read(raw_object_key_v3(command))
            if raw is None:
                self.state.reserve_provider_attempt(
                    self.installation,
                    lease,
                    expected_cursor_version=position.cursor_version,
                    now=self.clock(),
                )
                with self.state.guard_leased_io(
                    self.installation, lease, clock=self.clock
                ) as check:

                    def credential() -> str:
                        check()
                        value = self.resolve_credential()
                        check()
                        return value

                    page = read_page(
                        endpoint=self.endpoint,
                        company_id=self.company_id,
                        resource_kind=self.resource_kind,
                        lane=lease.lane.value,
                        cursor_before=before,
                        installation_generation=lease.installation_generation,
                        resolve_credential=credential,
                        ssl_context=self.provider_ssl_context,
                        bounds=self.bounds,
                    )
                self._stage("response")
            else:
                page = decode_page(
                    raw,
                    company_id=self.company_id,
                    resource_kind=self.resource_kind,
                    cursor_before=before,
                    installation_generation=lease.installation_generation,
                    bounds=self.bounds,
                )
            if (
                page.envelope.cursor_after != entry["cursor_after"]
                or page.envelope.cycle_complete != entry["cycle_complete"]
            ):
                raise ErpProviderFailure("scope_or_cursor_mismatch")
            return self._complete_bound(
                lease,
                command,
                page,
                resource=resource,
                before=before,
                cursor_after=page.envelope.cursor_after,
                cycle_complete=page.envelope.cycle_complete,
                next_eligible_at=attempt.next_eligible_at if attempt is not None else self.clock(),
            )
        except ErpProviderFailure as error:
            if self.on_failure is not None:
                self.on_failure(lease, error, position.cursor_version)
            elif error.retry_after_seconds is not None:
                self.state.defer_leased_resource(
                    self.installation,
                    lease,
                    next_eligible_at=self.clock() + timedelta(seconds=error.retry_after_seconds),
                    now=self.clock(),
                )
            raise
        finally:
            # A revoked/expired worker must not replace the original meaningful failure.
            with contextlib.suppress(AcquisitionStateConflict):
                self.state.release_lease(self.installation, lease, now=self.clock())
