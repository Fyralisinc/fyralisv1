"""Disposable Kafka proof for the exact WhatsApp question transport contracts."""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayInboundV1,
)
from fyralis.app.whatsapp_questions import final_reply_for_message_v1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawDeliveryV1,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.runtime.types import DurableDeliveryReceiptV1

pytestmark = pytest.mark.skipif(
    os.environ.get("FYRALIS_KAFKA_INTEGRATION") != "1",
    reason="set FYRALIS_KAFKA_INTEGRATION=1 with the disposable local broker",
)


def _commit(consumer: KafkaManualConsumer, delivery: RawDeliveryV1) -> None:
    consumer.commit_durable(
        DurableDeliveryReceiptV1(
            stream_name=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            message_digest=hashlib.sha256(delivery.message).hexdigest(),
            outcome="CONTROL_COMPLETE",
        )
    )


def _delivery_at(consumer: KafkaManualConsumer, *, partition: int, offset: int) -> RawDeliveryV1:
    for _ in range(200):
        delivery = consumer.poll()
        if delivery is None:
            continue
        if delivery.partition == partition and delivery.offset == offset:
            return delivery
        _commit(consumer, delivery)
    raise AssertionError("confirmed WhatsApp Kafka delivery was not observed")


def test_raw_question_and_exact_final_reply_cross_confirmed_kafka_boundaries() -> None:
    configuration = KafkaRuntimeConfig(
        bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP_SERVERS", "127.0.0.1:9092"),
        client_id="fyralis-whatsapp-question-proof-" + uuid4().hex,
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        publish_timeout_seconds=10,
        poll_timeout_seconds=0.25,
    )
    provision_ingestion_topics_v1(configuration)
    publisher = KafkaConfirmedPublisher(configuration)
    raw_consumer = KafkaManualConsumer(
        configuration,
        topics=(WHATSAPP_INBOUND_TOPIC_V1,),
        group_id="fyralis-whatsapp-question-raw-" + uuid4().hex,
    )
    control_consumer = KafkaManualConsumer(
        configuration,
        topics=(WHATSAPP_ACK_TOPIC_V1,),
        group_id="fyralis-whatsapp-question-control-" + uuid4().hex,
        accepted_stages=("control",),
    )
    try:
        inbound = WhatsAppGatewayInboundV1(
            event_id="7" * 64,
            tenant_id="tenant-whatsapp-kafka-proof",
            installation_id="company-whatsapp",
            installation_generation=1,
            provider_message_id="provider-kafka-proof",
            chat_jid="15550000004@s.whatsapp.net",
            sender_jid="15550000004@s.whatsapp.net",
            admission_mode="bot",
            from_me=False,
            paired_account_digest="a" * 64,
            sender_identity_digest="b" * 64,
            received_at=datetime(2026, 11, 19, tzinfo=UTC),
            message_kind="text",
            text="@ask-fyralis What is blocking F-77?",
        )
        inbound_bytes = inbound.model_dump_json().encode()
        raw_receipt = publisher.publish_confirmed(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            message_key=inbound.event_id,
            partition_key="c" * 64,
            message=inbound_bytes,
        )
        raw_delivery = _delivery_at(
            raw_consumer, partition=raw_receipt.partition, offset=raw_receipt.offset
        )
        assert raw_delivery.message == inbound_bytes
        _commit(raw_consumer, raw_delivery)

        reply = final_reply_for_message_v1(
            inbound,
            request_id="whatsapp-ask:" + inbound.event_id,
            kind="answer",
            text="F-77 is blocked by security sign-off.\n\nSources:\n- [1] Release record",
            now=datetime(2026, 11, 19, 0, 1, tzinfo=UTC),
        )
        reply_bytes = reply.model_dump_json().encode()
        control_receipt = publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=WHATSAPP_ACK_TOPIC_V1,
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=reply.reply_id,
                payload=reply_bytes,
            ),
            partition_key="c" * 64,
        )
        control_delivery = _delivery_at(
            control_consumer,
            partition=control_receipt.partition,
            offset=control_receipt.offset,
        )
        assert control_delivery.message == reply_bytes
        _commit(control_consumer, control_delivery)
    finally:
        raw_consumer.close()
        control_consumer.close()
        publisher.close()
