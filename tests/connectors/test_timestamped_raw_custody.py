from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawCaptureMessageV3,
    RawCustodyConflict,
    RawCustodyReceiptV3,
    capture_and_advance_raw_page_v3,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
    deserialize_raw_capture_message_v3,
    raw_broker_message_bytes_v3,
    raw_capture_identity_digest_v3,
)
from fyralis.foundation import SourceInstanceId, TenantId


@dataclass(frozen=True)
class Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _page() -> Page:
    content = b'{"issues":[],"startAt":0,"total":0}'
    return Page(7, content, hashlib.sha256(content).hexdigest())


def _command(
    *,
    captured_at: datetime,
    capture_id: str = "0123456789abcdef0123456789abcdef",
) -> RawCaptureCommandV3:
    return RawCaptureCommandV3(
        tenant_id=TenantId("tenant-timestamped-custody"),
        source_instance_id=SourceInstanceId("jira:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id=capture_id,
        captured_at=captured_at,
        ingress_kind="jira_issues",
        resource_kind="jira_project_issues",
        resource_id="10001",
        stream_name="fyralis.v1.raw.jira",
    )


def test_v3_custody_preserves_one_canonical_acquisition_timestamp() -> None:
    instant = datetime(2026, 11, 3, 9, 15, 0, 123456, tzinfo=UTC)
    offset_equivalent = instant.astimezone(timezone(timedelta(hours=5, minutes=45)))
    first = _command(captured_at=instant)
    equivalent = _command(captured_at=offset_equivalent)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    receipt = capture_raw_page_v3(first, _page(), objects=objects, broker=broker)
    replay = capture_raw_page_v3(equivalent, _page(), objects=objects, broker=broker)
    message = deserialize_raw_capture_message_v3(broker.messages[0])

    assert isinstance(receipt, RawCustodyReceiptV3)
    assert replay == receipt
    assert message.captured_at == instant
    assert message.captured_at.tzinfo is UTC
    assert raw_broker_message_bytes_v3(receipt) == broker.messages[0]
    assert deserialize_raw_capture_message(broker.messages[0]) == message
    assert objects.write_count == broker.publish_count == 1


def test_v3_custody_separates_capture_identity_from_partition_affinity() -> None:
    instant = datetime(2026, 11, 3, 9, 15, tzinfo=UTC)
    first = _command(captured_at=instant)
    second = _command(
        captured_at=instant + timedelta(microseconds=1),
        capture_id="fedcba9876543210fedcba9876543210",
    )
    broker = InMemoryRawBroker(partition_count=7)
    objects = InMemoryRawObjectStore()

    first_receipt = capture_raw_page_v3(
        first,
        _page(),
        objects=objects,
        broker=broker,
        partition_key="c" * 64,
    )
    second_receipt = capture_raw_page_v3(
        second,
        _page(),
        objects=objects,
        broker=broker,
        partition_key="c" * 64,
    )

    assert first_receipt.broker_receipt.message_key == raw_capture_identity_digest_v3(first)
    assert second_receipt.broker_receipt.message_key == raw_capture_identity_digest_v3(second)
    assert first_receipt.broker_receipt.message_key != second_receipt.broker_receipt.message_key
    assert first_receipt.broker_receipt.partition == second_receipt.broker_receipt.partition
    assert first_receipt.broker_receipt.offset == 0
    assert second_receipt.broker_receipt.offset == 1


def test_v3_capture_timestamp_is_strict_and_not_part_of_capture_identity() -> None:
    instant = datetime(2026, 11, 3, 9, 15, tzinfo=UTC)
    command = _command(captured_at=instant)
    changed_time = _command(captured_at=instant + timedelta(seconds=1))

    assert raw_capture_identity_digest_v3(command) == raw_capture_identity_digest_v3(changed_time)
    with pytest.raises(ValidationError):
        _command(captured_at=instant.replace(tzinfo=None))

    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    capture_raw_page_v3(command, _page(), objects=objects, broker=broker)
    with pytest.raises(RawCustodyConflict, match="different message"):
        capture_raw_page_v3(changed_time, _page(), objects=objects, broker=broker)


def test_v3_wire_rejects_unknown_fields_and_noncanonical_timezones() -> None:
    command = _command(captured_at=datetime(2026, 11, 3, 9, 15, tzinfo=UTC))
    broker = InMemoryRawBroker()
    receipt = capture_raw_page_v3(command, _page(), objects=InMemoryRawObjectStore(), broker=broker)
    payload = raw_broker_message_bytes_v3(receipt)

    assert b'"schema_version":"raw-capture-message-v3"' in payload
    assert b'"captured_at":"2026-11-03T09:15:00Z"' in payload
    with pytest.raises(ValueError, match="canonical"):
        deserialize_raw_capture_message_v3(payload + b" ")
    with pytest.raises(ValueError, match="contract"):
        deserialize_raw_capture_message_v3(payload[:-1] + b',"unexpected":true}')

    offset_payload = payload.replace(b"2026-11-03T09:15:00Z", b"2026-11-03T15:00:00+05:45")
    with pytest.raises(ValueError, match="canonical"):
        deserialize_raw_capture_message_v3(offset_payload)


def test_v3_message_model_requires_a_timestamp_and_v3_object_key() -> None:
    values = {
        "schema_version": "raw-capture-message-v3",
        "tenant_id": TenantId("tenant-timestamped-custody"),
        "source_instance_id": SourceInstanceId("jira:synthetic"),
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "capture_id": "0123456789abcdef0123456789abcdef",
        "captured_at": datetime(2026, 11, 3, 9, 15, tzinfo=UTC),
        "ingress_kind": "jira_issues",
        "resource_kind": "jira_project_issues",
        "resource_id": "10001",
        "stream_name": "fyralis.v1.raw.jira",
        "object_key": f"raw/v3/{'a' * 64}",
        "object_content_digest": "b" * 64,
        "object_content_length": 12,
    }
    assert RawCaptureMessageV3.model_validate(values, strict=True).captured_at.tzinfo is UTC
    with pytest.raises(ValidationError):
        RawCaptureMessageV3.model_validate({k: v for k, v in values.items() if k != "captured_at"})
    with pytest.raises(ValidationError):
        RawCaptureMessageV3.model_validate(
            {**values, "object_key": f"raw/v2/{'a' * 64}"}, strict=True
        )


def test_v3_timestamp_survives_durable_capture_replay(connection_factory) -> None:
    now = datetime(2026, 11, 3, 9, 16, tzinfo=UTC)
    captured_at = datetime(2026, 11, 3, 9, 15, 55, 654321, tzinfo=UTC)
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId("tenant-timestamped-postgres"),
        source_instance_id=SourceInstanceId("jira:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        source_type="jira",
        authority_digest="a" * 64,
        credential_reference="secret://fyralis/jira/api-token",
        enabled=True,
    )
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id="10001",
        lane=AcquisitionLaneV1.LIVE,
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=now)
    state.register_resource(resource, now=now)
    lease = state.acquire_next_lease(
        installation, owner_id="timestamped-capture", now=now, ttl=timedelta(minutes=1)
    )
    command = _command(captured_at=captured_at).model_copy(
        update={"tenant_id": installation.tenant_id}
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    result = capture_and_advance_raw_page_v3(
        state,
        installation,
        lease,
        command,
        _page(),
        cursor_after=None,
        cycle_complete=True,
        next_eligible_at=now + timedelta(minutes=1),
        objects=objects,
        broker=broker,
        now=now,
    )
    replay = state.capture_attempt(installation, command.capture_id)

    assert isinstance(result.receipt, RawCustodyReceiptV3)
    assert isinstance(replay.receipt, RawCustodyReceiptV3)
    assert replay.receipt.captured_at == captured_at
    assert replay.receipt == result.receipt
