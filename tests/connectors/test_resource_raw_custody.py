from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    RawCaptureCommandV2,
    RawCustodyReceiptV2,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    capture_and_advance_raw_page_v2,
    capture_raw_page_v2,
    deserialize_raw_capture_message_v2,
    provision_ingestion_topics_v1,
    raw_broker_message_bytes_v2,
    raw_object_key_v2,
)
from fyralis.foundation import SourceInstanceId, TenantId

NOW = datetime(2026, 10, 1, 8, 0, tzinfo=UTC)


@dataclass(frozen=True)
class Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _page() -> Page:
    raw = b'{"comments":[],"maxResults":100,"startAt":0,"total":0}'
    return Page(7, raw, hashlib.sha256(raw).hexdigest())


def _command(
    *, resource_id: str = "20001", tenant_id: str = "tenant-resource-custody"
) -> RawCaptureCommandV2:
    return RawCaptureCommandV2(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId("jira:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id="0123456789abcdef0123456789abcdef",
        ingress_kind="jira_comments",
        resource_kind="jira_issue_comments",
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.jira",
    )


def test_v2_custody_binds_resource_context_into_object_and_broker_identity() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    receipt = capture_raw_page_v2(_command(), _page(), objects=objects, broker=broker)
    message = deserialize_raw_capture_message_v2(broker.messages[0])

    assert isinstance(receipt, RawCustodyReceiptV2)
    assert message.resource_kind == "jira_issue_comments"
    assert message.resource_id == "20001"
    assert message.object_key == receipt.object_receipt.object_key
    assert objects.read(message.object_key) == _page().raw_response
    assert raw_broker_message_bytes_v2(receipt) == broker.messages[0]
    assert raw_object_key_v2(_command(resource_id="20002")) != raw_object_key_v2(_command())


def test_v2_wire_is_canonical_strict_and_v1_cannot_silently_decode_it() -> None:
    broker = InMemoryRawBroker()
    receipt = capture_raw_page_v2(
        _command(), _page(), objects=InMemoryRawObjectStore(), broker=broker
    )
    payload = raw_broker_message_bytes_v2(receipt)

    assert b'"schema_version":"raw-capture-message-v2"' in payload
    with pytest.raises(ValueError, match="canonical"):
        deserialize_raw_capture_message_v2(payload + b" ")
    with pytest.raises(ValueError, match="contract"):
        deserialize_raw_capture_message_v2(payload[:-1] + b',"unexpected":true}')
    values = receipt.model_dump(mode="python")
    values["resource_id"] = "different"
    with pytest.raises(ValidationError):
        RawCustodyReceiptV2.model_validate(values, strict=True)


def test_v2_resource_context_is_bounded_and_contains_no_secret_or_content() -> None:
    with pytest.raises(ValidationError):
        RawCaptureCommandV2.model_validate(
            {**_command().model_dump(mode="python"), "resource_id": "x" * 513}, strict=True
        )

    receipt = capture_raw_page_v2(
        _command(), _page(), objects=InMemoryRawObjectStore(), broker=InMemoryRawBroker()
    )
    rendered = receipt.model_dump_json()
    assert '"comments":[]' not in rendered
    assert "credential" not in rendered
    assert "secret" not in rendered


def test_v2_resource_custody_resumes_cursor_last_through_postgres(connection_factory) -> None:
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId("tenant-resource-postgres"),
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
        resource_id="20001",
        lane=AcquisitionLaneV1.LIVE,
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    state.register_resource(resource, now=NOW)
    lease = state.acquire_next_lease(
        installation, owner_id="jira-comments-a", now=NOW, ttl=timedelta(minutes=1)
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    result = capture_and_advance_raw_page_v2(
        state,
        installation,
        lease,
        _command(tenant_id=str(installation.tenant_id)),
        _page(),
        cursor_after=None,
        cycle_complete=True,
        next_eligible_at=NOW + timedelta(minutes=1),
        objects=objects,
        broker=broker,
        now=NOW,
    )
    replay = capture_and_advance_raw_page_v2(
        PostgresAcquisitionState(connection_factory),
        installation,
        lease,
        _command(tenant_id=str(installation.tenant_id)),
        _page(),
        cursor_after=None,
        cycle_complete=True,
        next_eligible_at=NOW + timedelta(minutes=1),
        objects=objects,
        broker=broker,
        now=NOW,
    )

    assert result == replay
    assert result.cursor.cycle_complete is True
    assert state.cycle_page_count(installation, resource) == 0
    assert objects.write_count == broker.publish_count == 1

    wrong = _command(resource_id="20002", tenant_id=str(installation.tenant_id))
    with pytest.raises(AcquisitionStateConflict, match="resource identity"):
        capture_and_advance_raw_page_v2(
            state,
            installation,
            lease,
            wrong,
            _page(),
            cursor_after=None,
            cycle_complete=True,
            next_eligible_at=NOW + timedelta(minutes=1),
            objects=objects,
            broker=broker,
            now=NOW,
        )


@pytest.mark.skipif(
    not all(
        os.environ.get(name)
        for name in (
            "FYRALIS_C4_S3_ENDPOINT",
            "FYRALIS_C4_KAFKA_BOOTSTRAP_SERVERS",
        )
    ),
    reason="set disposable S3 and Kafka endpoints for V2 resource custody composition",
)
def test_v2_resource_custody_crosses_disposable_s3_and_kafka(connection_factory) -> None:
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId(f"tenant-resource-real-{uuid.uuid4().hex}"),
        source_instance_id=SourceInstanceId("jira:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        source_type="jira",
        authority_digest="e" * 64,
        credential_reference="secret://fyralis/jira/api-token",
        enabled=True,
    )
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        resource_id="20001",
        lane=AcquisitionLaneV1.LIVE,
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    state.register_resource(resource, now=NOW)
    lease = state.acquire_next_lease(
        installation, owner_id="jira-v2-real", now=NOW, ttl=timedelta(minutes=1)
    )
    kafka = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_C4_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="fyralis-c12b-v2",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
    )
    provision_ingestion_topics_v1(kafka)
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket="fyralis-v1-raw",
            endpoint_url=os.environ["FYRALIS_C4_S3_ENDPOINT"],
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
        )
    )
    broker = KafkaConfirmedPublisher(kafka)
    command = _command(tenant_id=str(installation.tenant_id))
    try:
        result = capture_and_advance_raw_page_v2(
            state,
            installation,
            lease,
            command,
            _page(),
            cursor_after=None,
            cycle_complete=True,
            next_eligible_at=NOW + timedelta(minutes=1),
            objects=objects,
            broker=broker,
            now=NOW,
        )
        assert objects.read(result.receipt.object_receipt.object_key) == _page().raw_response
        assert result.receipt.broker_receipt.stream_name == "fyralis.v1.raw.jira"
    finally:
        broker.close()
        objects.close()
