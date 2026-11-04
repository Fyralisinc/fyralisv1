from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawObjectStore,
    capture_raw_page_v3,
)

from .errors import SignalNativeError
from .parsing import parse_signal_cli_event_v1
from .types import (
    SignalNativeAuthorityV1,
    SignalNativeCoverageReceiptV1,
    SignalNativeObservationV1,
)

SIGNAL_RAW_STREAM_V1 = "fyralis.v1.raw.signal"


@dataclass(frozen=True)
class SignalCustodiedObservationV1:
    custody_receipt: RawCustodyReceiptV3
    observation: SignalNativeObservationV1


class _SignalEventPage:
    def __init__(self, installation_generation: int, raw_event: bytes) -> None:
        self.installation_generation = installation_generation
        self.raw_response = raw_event
        self.raw_digest = hashlib.sha256(raw_event).hexdigest()


def custody_and_parse_signal_event_v1(
    authority: SignalNativeAuthorityV1,
    raw_event: bytes,
    *,
    captured_at: datetime,
    objects: RawObjectStore,
    broker: RawBroker,
    current_authority: Callable[[], SignalNativeAuthorityV1],
) -> SignalCustodiedObservationV1:
    """Custody exact bridge bytes before strict parsing and recheck authority after both."""

    if not authority.enabled:
        raise SignalNativeError("Signal native acquisition is disabled")
    if current_authority() != authority:
        raise SignalNativeError("Signal native authority changed before capture")
    if type(raw_event) is not bytes or not raw_event:
        raise SignalNativeError("Signal native event is empty")
    if len(raw_event) > authority.maximum_event_bytes:
        raise SignalNativeError("Signal native event exceeded configured limit")
    event_digest = hashlib.sha256(raw_event).hexdigest()
    receipt = capture_raw_page_v3(
        RawCaptureCommandV3(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            capture_id=event_digest[:32],
            captured_at=captured_at,
            ingress_kind="signal_linked_device_event",
            resource_kind="signal_cli_receive_notification",
            resource_id=event_digest,
            stream_name=SIGNAL_RAW_STREAM_V1,
        ),
        _SignalEventPage(authority.installation_generation, raw_event),
        objects=objects,
        broker=broker,
        partition_key=authority.authority_digest,
    )
    if current_authority() != authority:
        raise SignalNativeError("Signal native authority changed during capture")
    observation = parse_signal_cli_event_v1(authority, raw_event)
    if current_authority() != authority:
        raise SignalNativeError("Signal native authority changed during replay")
    return SignalCustodiedObservationV1(receipt, observation)


def signal_coverage_receipt_v1(
    authority: SignalNativeAuthorityV1,
    observations: Iterable[SignalNativeObservationV1],
    *,
    observed_at: datetime,
) -> SignalNativeCoverageReceiptV1:
    ordered = tuple(observations)
    if len(ordered) > authority.maximum_events_per_run:
        raise SignalNativeError("Signal native event run exceeded configured limit")
    if any(item.account_aci != authority.account_aci for item in ordered):
        raise SignalNativeError("Signal coverage contains an event outside account authority")
    digests = tuple(item.bridge_event_digest for item in ordered)
    unique_count = len(set(digests))
    return SignalNativeCoverageReceiptV1(
        account_aci=authority.account_aci,
        installation_generation=authority.installation_generation,
        observed_at=observed_at,
        event_count=len(ordered),
        unique_event_count=unique_count,
        replayed_event_count=len(ordered) - unique_count,
        event_kinds=tuple(sorted({item.event_kind for item in ordered}, key=str)),
        exact_event_digests=digests,
    )
