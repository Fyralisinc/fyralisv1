"""Metadata-only WhatsApp gateway intake and acknowledgement core."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import Field, field_validator, model_validator

from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    KafkaConfirmedPublisher,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawDeliveryV1,
)
from fyralis.connectors.runtime.types import NormalizationPublishReceiptV1
from fyralis.foundation import Contract

WHATSAPP_INBOUND_TOPIC_V1 = "fyralis.v1.raw.whatsapp"
WHATSAPP_ACK_TOPIC_V1 = "fyralis.v1.control.whatsapp"
Sha256 = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=8_192, pattern=r"\S")]
ConnectionFactory = Callable[[], Connection[tuple[Any, ...]]]


class WhatsAppGatewayMediaV1(Contract):
    object_key: Annotated[str, Field(min_length=1, max_length=2_048, pattern=r"^whatsapp/v1/")]
    sha256: Sha256
    byte_count: Annotated[int, Field(ge=0, le=268_435_456)]
    mime_type: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
    file_name: Annotated[str, Field(min_length=1, max_length=1_024)] | None = None
    duration_seconds: Annotated[int, Field(ge=0, le=604_800)] | None = None
    width: Annotated[int, Field(ge=0, le=100_000)] | None = None
    height: Annotated[int, Field(ge=0, le=100_000)] | None = None


class WhatsAppGatewayInboundV1(Contract):
    schema_version: Literal["whatsapp-gateway-inbound-v1"] = "whatsapp-gateway-inbound-v1"
    event_id: Sha256
    tenant_id: Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
    installation_id: Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
    installation_generation: Annotated[int, Field(ge=1)]
    provider_message_id: Annotated[str, Field(min_length=1, max_length=512, pattern=r"\S")]
    chat_jid: Annotated[str, Field(min_length=1, max_length=512, pattern=r"^[^\s@]+@[^\s@]+$")]
    sender_jid: Annotated[str, Field(min_length=1, max_length=512, pattern=r"^[^\s@]+@[^\s@]+$")]
    received_at: datetime
    message_kind: Literal["text", "audio", "video", "file"]
    text: Annotated[str, Field(min_length=1, max_length=4_096)] | None = None
    caption: Annotated[str, Field(min_length=1, max_length=4_096)] | None = None
    media: WhatsAppGatewayMediaV1 | None = None

    @field_validator("received_at")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def payload_matches_kind(self) -> WhatsAppGatewayInboundV1:
        if self.message_kind == "text":
            if self.text is None or self.media is not None:
                raise ValueError("text messages require text and no media")
        elif self.media is None or self.text is not None:
            raise ValueError("media messages require an object and no text body")
        return self


class WhatsAppGatewayAcknowledgementV1(Contract):
    schema_version: Literal["whatsapp-gateway-acknowledgement-v1"] = (
        "whatsapp-gateway-acknowledgement-v1"
    )
    acknowledgement_id: Sha256
    event_id: Sha256
    tenant_id: NonBlank
    installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    provider_message_id: NonBlank
    chat_jid: NonBlank
    reply_text: Annotated[str, Field(min_length=1, max_length=8_192)]
    acknowledged_at: datetime

    @field_validator("acknowledged_at")
    @classmethod
    def acknowledgement_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("acknowledged_at must be timezone-aware")
        return value.astimezone(UTC)


class WhatsAppGatewayStoreV1:
    """Durable inbound metadata and exact acknowledgement publication receipt."""

    def __init__(self, connect: ConnectionFactory, *, tenant_id: str) -> None:
        if not tenant_id.strip():
            raise ValueError("WhatsApp store requires a tenant")
        self._connect = connect
        self._tenant_id = tenant_id

    @staticmethod
    def _delivery_digest(delivery: RawDeliveryV1) -> str:
        return hashlib.sha256(delivery.message).hexdigest()

    def prepare(
        self, message: WhatsAppGatewayInboundV1, delivery: RawDeliveryV1
    ) -> WhatsAppGatewayAcknowledgementV1 | None:
        if message.tenant_id != self._tenant_id:
            raise PermissionError("WhatsApp message tenant differs")
        if delivery.stream_name != WHATSAPP_INBOUND_TOPIC_V1:
            raise ValueError("WhatsApp message arrived on another topic")
        payload = message.model_dump(mode="json")
        digest = self._delivery_digest(delivery)
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            connection.execute(
                """
                INSERT INTO connector_runtime.whatsapp_gateway_messages (
                    tenant_id,installation_id,installation_generation,event_id,
                    provider_message_id,chat_jid,sender_jid,received_at,message_kind,
                    inbound_topic,inbound_partition,inbound_offset,inbound_digest,
                    inbound_payload,status
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'received')
                ON CONFLICT (tenant_id,installation_id,installation_generation,event_id)
                DO NOTHING
                """,
                (
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                    message.provider_message_id,
                    message.chat_jid,
                    message.sender_jid,
                    message.received_at,
                    message.message_kind,
                    delivery.stream_name,
                    delivery.partition,
                    delivery.offset,
                    digest,
                    Jsonb(payload),
                ),
            )
            row = connection.execute(
                """
                SELECT inbound_topic,inbound_partition,inbound_offset,inbound_digest,
                       inbound_payload,status,acknowledgement_payload
                FROM connector_runtime.whatsapp_gateway_messages
                WHERE tenant_id=%s AND installation_id=%s
                  AND installation_generation=%s AND event_id=%s
                FOR UPDATE
                """,
                (
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                ),
            ).fetchone()
            if row is None or row[:5] != (
                delivery.stream_name,
                delivery.partition,
                delivery.offset,
                digest,
                payload,
            ):
                raise ValueError("WhatsApp duplicate differs from durable inbound metadata")
            if row[5] == "acknowledged":
                return WhatsAppGatewayAcknowledgementV1.model_validate(row[6], strict=True)
            if row[5] != "received" or row[6] is not None:
                raise ValueError("WhatsApp message status is invalid")
            return None

    def record_acknowledgement(
        self,
        message: WhatsAppGatewayInboundV1,
        acknowledgement: WhatsAppGatewayAcknowledgementV1,
        receipt: NormalizationPublishReceiptV1,
    ) -> None:
        if (
            acknowledgement.event_id != message.event_id
            or acknowledgement.tenant_id != message.tenant_id
            or receipt.stream_name != WHATSAPP_ACK_TOPIC_V1
            or receipt.kind is not NormalizationOutputKindV1.CONTROL
        ):
            raise ValueError("WhatsApp acknowledgement differs from inbound message")
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            row = connection.execute(
                """
                SELECT status,acknowledgement_payload
                FROM connector_runtime.whatsapp_gateway_messages
                WHERE tenant_id=%s AND installation_id=%s
                  AND installation_generation=%s AND event_id=%s
                FOR UPDATE
                """,
                (
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                ),
            ).fetchone()
            payload = acknowledgement.model_dump(mode="json")
            if row is None:
                raise ValueError("WhatsApp inbound metadata is unavailable")
            if row[0] == "acknowledged":
                if row[1] != payload:
                    raise ValueError("stored WhatsApp acknowledgement differs")
                return
            if row != ("received", None):
                raise ValueError("WhatsApp message cannot be acknowledged")
            connection.execute(
                """
                UPDATE connector_runtime.whatsapp_gateway_messages
                SET status='acknowledged', acknowledgement_payload=%s,
                    acknowledgement_topic=%s, acknowledgement_partition=%s,
                    acknowledgement_offset=%s, acknowledged_at=%s
                WHERE tenant_id=%s AND installation_id=%s
                  AND installation_generation=%s AND event_id=%s
                """,
                (
                    Jsonb(payload),
                    receipt.stream_name,
                    receipt.partition,
                    receipt.offset,
                    acknowledgement.acknowledged_at,
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                ),
            )


def acknowledgement_for_message_v1(
    message: WhatsAppGatewayInboundV1, *, now: datetime
) -> WhatsAppGatewayAcknowledgementV1:
    acknowledgement_id = hashlib.sha256(
        b"fyralis-whatsapp-ack-v1\x00" + message.event_id.encode("ascii")
    ).hexdigest()
    metadata = [f"type={message.message_kind}", f"message_id={message.provider_message_id}"]
    if message.message_kind == "text":
        assert message.text is not None
        metadata.append(f"characters={len(message.text)}")
    else:
        assert message.media is not None
        metadata.extend(
            (
                f"mime={message.media.mime_type}",
                f"bytes={message.media.byte_count}",
                f"sha256={message.media.sha256}",
                f"object_key={message.media.object_key}",
            )
        )
        if message.media.file_name:
            metadata.append(f"file={message.media.file_name}")
        if message.media.duration_seconds is not None:
            metadata.append(f"duration_seconds={message.media.duration_seconds}")
    return WhatsAppGatewayAcknowledgementV1(
        acknowledgement_id=acknowledgement_id,
        event_id=message.event_id,
        tenant_id=message.tenant_id,
        installation_id=message.installation_id,
        installation_generation=message.installation_generation,
        provider_message_id=message.provider_message_id,
        chat_jid=message.chat_jid,
        reply_text="Fyralis received your message. " + ", ".join(metadata),
        acknowledged_at=now,
    )


class WhatsAppGatewayCoreV1:
    def __init__(
        self,
        store: WhatsAppGatewayStoreV1,
        publisher: KafkaConfirmedPublisher,
        *,
        tenant_id: str,
        installation_id: str,
        installation_generation: int,
        clock: Callable[[], datetime],
    ) -> None:
        self.store, self.publisher, self.clock = store, publisher, clock
        self.tenant_id = tenant_id
        self.installation_id = installation_id
        self.installation_generation = installation_generation

    def process(self, delivery: RawDeliveryV1) -> DurableDeliveryReceiptV1:
        message = WhatsAppGatewayInboundV1.model_validate_json(delivery.message, strict=True)
        if (
            message.tenant_id != self.tenant_id
            or message.installation_id != self.installation_id
            or message.installation_generation != self.installation_generation
        ):
            raise PermissionError("WhatsApp message is outside the configured installation")
        existing = self.store.prepare(message, delivery)
        if existing is None:
            acknowledgement = acknowledgement_for_message_v1(message, now=self.clock())
            output = NormalizationOutputV1(
                stream_name=WHATSAPP_ACK_TOPIC_V1,
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=acknowledgement.acknowledgement_id,
                payload=acknowledgement.model_dump_json().encode(),
            )
            receipt = self.publisher.publish_output_confirmed(output)
            self.store.record_acknowledgement(message, acknowledgement, receipt)
        return DurableDeliveryReceiptV1(
            stream_name=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            message_digest=hashlib.sha256(delivery.message).hexdigest(),
            outcome="CONTROL_COMPLETE",
        )


def decoded_database_message_v1(row: tuple[Any, ...]) -> dict[str, Any]:
    """Stable inspection projection used by the local operator command."""
    return {
        "event_id": str(row[0]),
        "message_kind": str(row[1]),
        "received_at": row[2].isoformat(),
        "status": str(row[3]),
        "inbound_payload": row[4],
        "acknowledgement_payload": row[5],
        "kafka": {
            "inbound": {"topic": row[6], "partition": row[7], "offset": row[8]},
            "acknowledgement": {"topic": row[9], "partition": row[10], "offset": row[11]},
        },
    }


__all__ = [
    "WHATSAPP_ACK_TOPIC_V1",
    "WHATSAPP_INBOUND_TOPIC_V1",
    "WhatsAppGatewayAcknowledgementV1",
    "WhatsAppGatewayCoreV1",
    "WhatsAppGatewayInboundV1",
    "WhatsAppGatewayMediaV1",
    "WhatsAppGatewayStoreV1",
    "acknowledgement_for_message_v1",
    "decoded_database_message_v1",
]
