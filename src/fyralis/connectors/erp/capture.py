"""One native completion boundary shared by synthetic and SAP acquisition."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawObjectStore,
    capture_raw_page_v3,
)
from fyralis.connectors.runtime.custody import AcquiredRawPage
from fyralis.connectors.runtime.types import (
    RawBrokerReceiptV1,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
)


@dataclass
class _FencedObjects:
    objects: RawObjectStore
    check: Callable[[], None]

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        self.check()
        return self.objects.put_if_absent(key, content, content_digest)


@dataclass
class _FencedBroker:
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


def complete_erp_capture_v1(
    *,
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    lease: AcquisitionLeaseV1,
    resource: AcquisitionResourceV1,
    command: RawCaptureCommandV3,
    page: AcquiredRawPage,
    cursor_after: str,
    cycle_complete: bool,
    next_eligible_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
    partition_key: str,
    clock: Callable[[], datetime],
    after_stage: Callable[[str], None],
    provider_condition: Literal["sap_session_cleanup_required"] | None = None,
) -> AcquisitionCaptureResultV1:
    attempt = state.prepare_capture(
        installation,
        lease,
        resource,
        command,
        page_digest=page.raw_digest,
        cursor_after=cursor_after,
        cycle_complete=cycle_complete,
        next_eligible_at=next_eligible_at,
        now=clock(),
        provider_condition=provider_condition,
    )
    after_stage("prepared")
    if attempt.receipt is None:
        with state.guard_leased_io(installation, lease, clock=clock) as check:
            receipt = capture_raw_page_v3(
                command,
                page,
                objects=_FencedObjects(objects, check),
                broker=_FencedBroker(broker, check),
                partition_key=partition_key,
            )
        after_stage("custody_confirmed")
        attempt = state.record_custody(installation, lease, command, receipt, now=clock())
    after_stage("receipt_persisted")
    return state.advance_cursor(installation, lease, command.capture_id, now=clock())
