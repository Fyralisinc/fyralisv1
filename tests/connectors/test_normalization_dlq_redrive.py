from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
    NormalizationDlqReasonV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV1,
    RawDeliveryV1,
    capture_raw_page_v1,
    deliver_raw_message_v1,
    deserialize_normalization_dlq_v1,
    ingestion_topic_v1,
    redrive_raw_message_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId


def _invalid_delivery() -> RawDeliveryV1:
    return RawDeliveryV1(
        stream_name=ingestion_topic_v1("raw", "jira"),
        partition=2,
        offset=17,
        message=b'{"schema_version":"raw-capture-message-v2"}',
    )


def _valid_delivery() -> tuple[InMemoryRawObjectStore, RawDeliveryV1]:
    from fyralis.connectors.runtime import InMemoryRawBroker

    command = RawCaptureCommandV1(
        tenant_id=TenantId("tenant-a"),
        source_instance_id=SourceInstanceId("jira:a"),
        connector_installation_id="installation-a",
        installation_generation=1,
        capture_id="0123456789abcdef0123456789abcdef",
        ingress_kind="jira_poll",
        stream_name=ingestion_topic_v1("raw", "jira"),
    )
    content = b"{}"
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    receipt = capture_raw_page_v1(
        command,
        SimpleNamespace(
            installation_generation=1,
            raw_response=content,
            raw_digest=hashlib.sha256(content).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    return objects, RawDeliveryV1(
        stream_name=receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[0],
    )


def test_dlq_contract_is_typed_metadata_only_and_strict() -> None:
    delivery = _invalid_delivery()
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=InMemoryRawObjectStore(),
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: pytest.fail("invalid input must not normalize"),
    )

    assert receipt.outcome == "dlq"
    assert broker.messages[0].stream_name == ingestion_topic_v1("dlq", "jira")
    record = deserialize_normalization_dlq_v1(broker.messages[0].payload)
    assert record.reason is NormalizationDlqReasonV1.INVALID_RAW_MESSAGE
    assert record.raw_stream_name == delivery.stream_name
    assert record.raw_partition == 2
    assert record.raw_offset == 17
    assert record.raw_message_digest == hashlib.sha256(delivery.message).hexdigest()
    assert record.object_key is None
    assert delivery.message not in broker.messages[0].payload
    assert broker.messages[0].payload == (
        b'{"attempt_generation":1,"object_content_digest":null,"object_key":null,'
        b'"raw_message_digest":"b9cad28f649c85c844b2c699132df961d4b35a18b6d1502bfecab21261639013",'
        b'"raw_offset":17,"raw_partition":2,"raw_stream_name":"fyralis.v1.raw.jira",'
        b'"reason":"invalid_raw_message","redrive_state":"parked",'
        b'"schema_version":"normalization-dlq-v1"}'
    )

    with pytest.raises(ValueError, match="invalid normalization DLQ"):
        deserialize_normalization_dlq_v1(broker.messages[0].payload[:-1] + b',"unknown":true}')


def test_redrive_is_generation_fenced_bounded_and_does_not_recommit_raw_offset() -> None:
    objects, delivery = _valid_delivery()
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    first = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: (),
    )
    prior = deserialize_normalization_dlq_v1(broker.messages[0].payload)
    output = NormalizationOutputV1(
        stream_name=ingestion_topic_v1("control", "jira"),
        kind=NormalizationOutputKindV1.CONTROL,
        message_key="b" * 64,
        payload=b'{"schema_version":"recovered-v1"}',
    )

    redrive = redrive_raw_message_v1(
        delivery,
        prior=prior,
        expected_attempt_generation=1,
        operator_id="operator-a",
        operator_reason="fixture repaired",
        max_attempt_generations=3,
        objects=objects,
        broker=broker,
        normalizer=lambda *_: (output,),
    )

    assert first.raw_offset == redrive.delivery_receipt.raw_offset
    assert redrive.attempt_generation == 2
    assert redrive.outcome == "resolved"
    assert redrive.audit_publish_receipt.kind is NormalizationOutputKindV1.CONTROL
    assert broker.messages[-1].stream_name == ingestion_topic_v1("control", "jira")
    assert b'"operator_id":"operator-a"' in broker.messages[-1].payload
    assert offsets.committed(delivery.stream_name, delivery.partition) == delivery.offset
    with pytest.raises(ValueError, match="generation"):
        redrive_raw_message_v1(
            delivery,
            prior=prior,
            expected_attempt_generation=2,
            operator_id="operator-a",
            operator_reason="wrong fence",
            max_attempt_generations=3,
            objects=objects,
            broker=broker,
            normalizer=lambda *_: (output,),
        )
    with pytest.raises(ValueError, match="limit"):
        redrive_raw_message_v1(
            delivery,
            prior=prior,
            expected_attempt_generation=1,
            operator_id="operator-a",
            operator_reason="ceiling reached",
            max_attempt_generations=1,
            objects=objects,
            broker=broker,
            normalizer=lambda *_: (output,),
        )


def test_non_envelope_bytes_are_parked_before_any_normalized_publish() -> None:
    objects, delivery = _valid_delivery()
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    invalid = NormalizationOutputV1(
        stream_name=ingestion_topic_v1("normalized", "jira"),
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key="c" * 64,
        payload=b'{"schema_version":1,"unknown":true}',
    )

    receipt = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: (invalid,),
    )

    assert receipt.outcome == "dlq"
    assert len(broker.messages) == 1
    assert broker.messages[0].kind is NormalizationOutputKindV1.DLQ
    assert (
        deserialize_normalization_dlq_v1(broker.messages[0].payload).reason
        is NormalizationDlqReasonV1.NORMALIZATION_REJECTED
    )
