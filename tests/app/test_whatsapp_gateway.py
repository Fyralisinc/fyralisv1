from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from pydantic import ValidationError

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_DLQ_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
    acknowledgement_for_message_v1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)

NOW = datetime(2026, 11, 19, 12, tzinfo=UTC)


def text_message() -> WhatsAppGatewayInboundV1:
    return WhatsAppGatewayInboundV1(
        event_id="a" * 64,
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-message-1",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="company",
        from_me=False,
        paired_account_digest="d" * 64,
        sender_identity_digest="e" * 64,
        received_at=NOW,
        message_kind="text",
        text="Hello Fyralis",
    )


def media_message(kind: str = "audio") -> WhatsAppGatewayInboundV1:
    return WhatsAppGatewayInboundV1(
        event_id="b" * 64,
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-message-2",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="company",
        from_me=False,
        paired_account_digest="d" * 64,
        sender_identity_digest="e" * 64,
        received_at=NOW,
        message_kind=cast(Any, kind),
        media=WhatsAppGatewayMediaV1(
            object_key="whatsapp/v1/tenant-a/company-whatsapp/generation-1/event/digest",
            sha256="c" * 64,
            byte_count=1_048_576,
            mime_type="audio/ogg; codecs=opus",
            file_name="question.ogg",
            duration_seconds=12,
        ),
    )


def test_contract_separates_text_from_object_backed_media() -> None:
    assert text_message().media is None
    assert media_message().text is None
    with pytest.raises(ValidationError, match="require an object"):
        media_message().model_copy(update={"media": None}).model_validate(
            media_message().model_copy(update={"media": None}).model_dump(), strict=True
        )
    with pytest.raises(ValidationError, match="require text"):
        WhatsAppGatewayInboundV1.model_validate(
            text_message().model_copy(update={"text": None}).model_dump(), strict=True
        )


def test_acknowledgement_reports_only_text_and_media_metadata() -> None:
    text = acknowledgement_for_message_v1(text_message(), now=NOW)
    assert "characters=13" in text.reply_text
    assert "Hello Fyralis" not in text.reply_text

    media = acknowledgement_for_message_v1(media_message(), now=NOW)
    assert "bytes=1048576" in media.reply_text
    assert "sha256=" + "c" * 64 in media.reply_text
    assert "object_key=whatsapp/v1/" in media.reply_text
    assert (
        media.acknowledgement_id
        == hashlib.sha256(b"fyralis-whatsapp-ack-v1\x00" + ("b" * 64).encode()).hexdigest()
    )


class Store:
    def __init__(self, existing=None, *, published=False):
        self.existing = existing
        self.published = published
        self.prepared = []
        self.staged = []
        self.recorded = []

    def prepare(self, message, delivery):
        self.prepared.append((message, delivery))
        return self.existing, self.published

    def stage_acknowledgement(self, message, acknowledgement):
        self.staged.append((message, acknowledgement))

    def record_acknowledgement(self, message, acknowledgement, receipt):
        self.recorded.append((message, acknowledgement, receipt))


class Publisher:
    def __init__(self):
        self.outputs = []
        self.partition_keys = []

    def publish_output_confirmed(self, output, *, partition_key=None):
        self.outputs.append(output)
        self.partition_keys.append(partition_key)
        return NormalizationPublishReceiptV1(
            stream_name=output.stream_name,
            partition=1,
            offset=4,
            kind=output.kind,
            message_key=output.message_key,
            message_digest=hashlib.sha256(output.payload).hexdigest(),
        )


def test_core_persists_then_publishes_metadata_acknowledgement() -> None:
    message = media_message()
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=2,
        offset=3,
        message=message.model_dump_json().encode(),
    )
    store, publisher = Store(), Publisher()
    core = WhatsAppGatewayCoreV1(
        cast(Any, store),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
    )

    receipt = core.process(delivery)

    assert store.prepared == [(message, delivery)]
    assert len(store.staged) == 1
    assert len(store.recorded) == len(publisher.outputs) == 1
    assert publisher.outputs[0].stream_name == WHATSAPP_ACK_TOPIC_V1
    assert publisher.outputs[0].kind is NormalizationOutputKindV1.CONTROL
    assert receipt.outcome == "CONTROL_COMPLETE"
    assert receipt.offset == 3


def test_enabled_media_path_precedes_acknowledgement_and_question_routing() -> None:
    message = media_message("video")
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=2,
        offset=4,
        message=message.model_dump_json().encode(),
    )
    store, publisher = Store(), Publisher()

    class MediaBridge:
        def __init__(self):
            self.accepted = []

        def accept(self, accepted, source_delivery):
            self.accepted.append((accepted, source_delivery))

    class QuestionBridge:
        def accepts(self, _message):
            raise AssertionError("media reached text Ask routing")

    media = MediaBridge()
    core = WhatsAppGatewayCoreV1(
        cast(Any, store),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
        media_bridge=media,
        question_bridge=QuestionBridge(),
    )

    assert core.process(delivery).outcome == "WORK_STORED_PENDING_EXECUTION"
    assert media.accepted == [(message, delivery)]
    assert store.staged == [] and publisher.outputs == []


def test_core_recovery_does_not_republish_a_recorded_acknowledgement() -> None:
    message = text_message()
    existing = acknowledgement_for_message_v1(message, now=NOW)
    store, publisher = Store(existing, published=True), Publisher()
    core = WhatsAppGatewayCoreV1(
        cast(Any, store),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
    )
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=0,
        message=message.model_dump_json().encode(),
    )

    assert core.process(delivery).outcome == "CONTROL_COMPLETE"
    assert publisher.outputs == []
    assert store.recorded == []


def test_core_filters_another_installation_without_stalling_the_shared_topic() -> None:
    message = text_message().model_copy(update={"installation_id": "other"})
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=0,
        message=message.model_dump_json().encode(),
    )
    store, publisher = Store(), Publisher()
    core = WhatsAppGatewayCoreV1(
        cast(Any, store),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
    )
    assert core.process(delivery).outcome == "NO_ROUTE_COMPLETE"
    assert store.prepared == [] and publisher.outputs == []


def test_core_republishes_a_durable_pending_acknowledgement() -> None:
    message = text_message()
    existing = acknowledgement_for_message_v1(message, now=NOW)
    store, publisher = Store(existing, published=False), Publisher()
    core = WhatsAppGatewayCoreV1(
        cast(Any, store),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
    )
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=8,
        message=message.model_dump_json().encode(),
    )

    assert core.process(delivery).outcome == "CONTROL_COMPLETE"
    assert len(publisher.outputs) == len(store.recorded) == 1
    assert store.staged == []
    assert publisher.partition_keys[0] is not None


def test_core_moves_invalid_raw_contract_to_dlq_and_completes_offset() -> None:
    store, publisher = Store(), Publisher()
    core = WhatsAppGatewayCoreV1(
        cast(Any, store),
        cast(Any, publisher),
        tenant_id="tenant-a",
        installation_id="company-whatsapp",
        installation_generation=1,
        clock=lambda: NOW,
    )
    delivery = RawDeliveryV1(
        stream_name=WHATSAPP_INBOUND_TOPIC_V1,
        partition=0,
        offset=9,
        message=b'{"schema_version":"wrong"}',
    )

    assert core.process(delivery).outcome == "QUARANTINED"
    assert publisher.outputs[0].stream_name == WHATSAPP_DLQ_TOPIC_V1
    assert publisher.outputs[0].kind is NormalizationOutputKindV1.DLQ


def test_external_and_self_chat_provenance_are_not_interchangeable() -> None:
    with pytest.raises(ValidationError, match="external admission"):
        WhatsAppGatewayInboundV1.model_validate(
            text_message().model_copy(update={"sender_identity_digest": "d" * 64}).model_dump(),
            strict=True,
        )
    self_chat = text_message().model_copy(
        update={"admission_mode": "self-chat", "from_me": True, "sender_identity_digest": "d" * 64}
    )
    assert self_chat.admission_mode == "self-chat"
