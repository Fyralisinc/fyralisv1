"""WhatsApp intake, metadata acknowledgements and Product Ask command admission."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import Field, ValidationError, field_validator, model_validator

from fyralis.connectors import (
    DurableDeliveryReceiptV1,
    KafkaConfirmedPublisher,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawDeliveryV1,
)
from fyralis.connectors import NormalizationPublishReceiptV1
from fyralis.foundation import Contract

WHATSAPP_INBOUND_TOPIC_V1 = "fyralis.v1.raw.whatsapp"
WHATSAPP_ACK_TOPIC_V1 = "fyralis.v1.control.whatsapp"
WHATSAPP_DLQ_TOPIC_V1 = "fyralis.v1.dlq.whatsapp"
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
    admission_mode: Literal["company", "bot", "self-chat"]
    from_me: bool
    paired_account_digest: Sha256
    sender_identity_digest: Sha256
    received_at: datetime
    message_kind: Literal["text", "audio", "video", "file"]
    text: Annotated[str, Field(min_length=1, max_length=4_096)] | None = None
    caption: Annotated[str, Field(min_length=1, max_length=4_096)] | None = None
    media: WhatsAppGatewayMediaV1 | None = None
    voice_note: bool = Field(default=False, exclude_if=lambda value: not value)

    @field_validator("received_at")
    @classmethod
    def aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("received_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def payload_matches_kind(self) -> WhatsAppGatewayInboundV1:
        if self.voice_note and self.message_kind != "audio":
            raise ValueError("voice notes require an audio message")
        if self.message_kind == "text":
            if self.text is None or self.media is not None:
                raise ValueError("text messages require text and no media")
        elif self.media is None or self.text is not None:
            raise ValueError("media messages require an object and no text body")
        if self.admission_mode == "self-chat":
            if not self.from_me or self.sender_identity_digest != self.paired_account_digest:
                raise ValueError("self-chat provenance differs from the paired account")
        elif self.from_me or self.sender_identity_digest == self.paired_account_digest:
            raise ValueError("external admission provenance matches the paired account")
        return self


class WhatsAppGatewayFailureV1(Contract):
    schema_version: Literal["whatsapp-gateway-failure-v1"] = "whatsapp-gateway-failure-v1"
    failure_id: Sha256
    tenant_id: NonBlank
    installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    stage: Literal["inbound_capture", "raw_delivery", "control_delivery"]
    work_id: Sha256
    reason: Literal["invalid_contract", "unauthorized", "retry_exhausted"]
    attempt_count: Annotated[int, Field(ge=1)]
    failed_at: datetime
    source_topic: NonBlank | None = None
    source_partition: Annotated[int, Field(ge=0)] | None = None
    source_offset: Annotated[int, Field(ge=0)] | None = None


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


class WhatsAppGatewayReplyV1(Contract):
    """Final, typed Product Ask reply consumed by the WhatsApp edge."""

    schema_version: Literal["whatsapp-gateway-reply-v1"] = "whatsapp-gateway-reply-v1"
    reply_id: Sha256
    event_id: Sha256
    tenant_id: NonBlank
    installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    provider_message_id: NonBlank
    chat_jid: NonBlank
    product_ask_request_id: Annotated[str, Field(min_length=1, max_length=160)]
    reply_kind: Literal["answer", "clarification", "unavailable"]
    reply_text: Annotated[str, Field(min_length=1, max_length=8_192)]
    produced_at: datetime

    @field_validator("produced_at")
    @classmethod
    def produced_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("produced_at must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def identities_match_event(self) -> WhatsAppGatewayReplyV1:
        expected_reply_id = hashlib.sha256(
            b"fyralis-whatsapp-reply-v1\x00" + self.event_id.encode("ascii")
        ).hexdigest()
        if self.reply_id != expected_reply_id:
            raise ValueError("reply_id does not match the source event")
        if self.product_ask_request_id != "whatsapp-ask:" + self.event_id:
            raise ValueError("product_ask_request_id does not match the source event")
        return self


class WhatsAppAskCommandV1(Contract):
    disposition: Literal["non_command", "usage", "oversized", "question"]
    question: str | None = None

    @model_validator(mode="after")
    def disposition_matches_question(self) -> WhatsAppAskCommandV1:
        if (self.disposition == "question") != (self.question is not None):
            raise ValueError("only an admitted question carries question text")
        return self


def parse_whatsapp_ask_command_v1(text: str) -> WhatsAppAskCommandV1:
    """Parse only an exact leading ASCII-case-insensitive ``@ask-fyralis`` token."""

    candidate = text.lstrip()
    token = "@ask-fyralis"
    if candidate[: len(token)].lower() != token:
        return WhatsAppAskCommandV1(disposition="non_command")
    remainder = candidate[len(token) :]
    if remainder and not remainder[0].isspace():
        return WhatsAppAskCommandV1(disposition="non_command")
    question = remainder.strip()
    if not question:
        return WhatsAppAskCommandV1(disposition="usage")
    if len(question) > 4_000:
        return WhatsAppAskCommandV1(disposition="oversized")
    return WhatsAppAskCommandV1(disposition="question", question=question)


def parse_whatsapp_question_text_v1(text: str) -> WhatsAppAskCommandV1:
    """Plain authenticated chat/caption request, retaining optional legacy syntax."""
    command = parse_whatsapp_ask_command_v1(text)
    if command.disposition != "non_command":
        return command
    question = text.strip()
    if not question:
        return WhatsAppAskCommandV1(disposition="usage")
    if len(question) > 4_000:
        return WhatsAppAskCommandV1(disposition="oversized")
    return WhatsAppAskCommandV1(disposition="question", question=question)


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
    ) -> tuple[WhatsAppGatewayAcknowledgementV1 | None, bool]:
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
                    provider_message_id,chat_jid,sender_jid,admission_mode,from_me,
                    paired_account_digest,sender_identity_digest,received_at,message_kind,
                    inbound_topic,inbound_partition,inbound_offset,inbound_digest,
                    inbound_payload,status
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'received')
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
                    message.admission_mode,
                    message.from_me,
                    message.paired_account_digest,
                    message.sender_identity_digest,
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
                SELECT inbound_topic,inbound_digest,inbound_payload,status,acknowledgement_payload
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
            if row is None or row[:3] != (
                delivery.stream_name,
                digest,
                payload,
            ):
                raise ValueError("WhatsApp duplicate differs from durable inbound metadata")
            if row[3] == "ack_published":
                return (
                    WhatsAppGatewayAcknowledgementV1.model_validate_json(
                        json.dumps(row[4]), strict=True
                    ),
                    True,
                )
            if row[3] == "ack_pending":
                return (
                    WhatsAppGatewayAcknowledgementV1.model_validate_json(
                        json.dumps(row[4]), strict=True
                    ),
                    False,
                )
            if row[3] != "received" or row[4] is not None:
                raise ValueError("WhatsApp message status is invalid")
            return None, False

    def stage_acknowledgement(
        self,
        message: WhatsAppGatewayInboundV1,
        acknowledgement: WhatsAppGatewayAcknowledgementV1,
    ) -> None:
        payload = acknowledgement.model_dump(mode="json")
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
            if row == ("received", None):
                connection.execute(
                    """
                    UPDATE connector_runtime.whatsapp_gateway_messages
                    SET status='ack_pending',acknowledgement_payload=%s
                    WHERE tenant_id=%s AND installation_id=%s
                      AND installation_generation=%s AND event_id=%s
                    """,
                    (
                        Jsonb(payload),
                        message.tenant_id,
                        message.installation_id,
                        message.installation_generation,
                        message.event_id,
                    ),
                )
                return
            if row in (("ack_pending", payload), ("ack_published", payload)):
                return
            raise ValueError("WhatsApp acknowledgement staging conflicts with durable state")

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
            if row[0] == "ack_published":
                if row[1] != payload:
                    raise ValueError("stored WhatsApp acknowledgement differs")
                return
            if row != ("ack_pending", payload):
                raise ValueError("WhatsApp message cannot be acknowledged")
            connection.execute(
                """
                UPDATE connector_runtime.whatsapp_gateway_messages
                SET status='ack_published', acknowledgement_payload=%s,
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
        question_bridge: Any | None = None,
        media_bridge: Any | None = None,
        intake_allowed_senders: frozenset[str] | None = None,
    ) -> None:
        if intake_allowed_senders is not None and (not intake_allowed_senders or question_bridge):
            raise ValueError("Intake-only WhatsApp requires an allowlist and no question bridge")
        self.store, self.publisher, self.clock = store, publisher, clock
        self.tenant_id = tenant_id
        self.installation_id = installation_id
        self.installation_generation = installation_generation
        self.question_bridge = question_bridge
        self.media_bridge = media_bridge
        self.intake_allowed_senders = intake_allowed_senders

    def process(self, delivery: RawDeliveryV1) -> DurableDeliveryReceiptV1:
        try:
            message = WhatsAppGatewayInboundV1.model_validate_json(delivery.message, strict=True)
        except ValidationError:
            return self._dead_letter(delivery, reason="invalid_contract")
        if (
            message.tenant_id != self.tenant_id
            or message.installation_id != self.installation_id
            or message.installation_generation != self.installation_generation
            or (
                self.intake_allowed_senders is not None
                and (
                    message.admission_mode != "bot"
                    or not message.chat_jid.endswith(("@s.whatsapp.net", "@lid"))
                    or not message.sender_jid.endswith("@s.whatsapp.net")
                    or message.sender_jid.split("@", 1)[0] not in self.intake_allowed_senders
                )
            )
        ):
            return DurableDeliveryReceiptV1(
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                message_digest=hashlib.sha256(delivery.message).hexdigest(),
                outcome="NO_ROUTE_COMPLETE",
            )
        try:
            existing, published = self.store.prepare(message, delivery)
        except ValueError:
            return self._dead_letter(delivery, reason="invalid_contract")
        if message.media is not None and self.media_bridge is not None and existing is None:
            try:
                self.media_bridge.accept(message, delivery)
            except PermissionError:
                return self._dead_letter(delivery, reason="unauthorized")
            except ValueError:
                return self._dead_letter(delivery, reason="invalid_contract")
            return DurableDeliveryReceiptV1(
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                message_digest=hashlib.sha256(delivery.message).hexdigest(),
                outcome="WORK_STORED_PENDING_EXECUTION",
            )
        if self.intake_allowed_senders is not None:
            if message.media is not None:
                raise RuntimeError("Intake-only WhatsApp requires the media bridge for attachments")
            return DurableDeliveryReceiptV1(
                stream_name=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                message_digest=hashlib.sha256(delivery.message).hexdigest(),
                outcome="NO_ROUTE_COMPLETE",
            )
        if self.question_bridge is not None and existing is None:
            command = self.question_bridge.accepts(message)
            if command.disposition != "non_command":
                try:
                    self.question_bridge.accept(message, delivery, command)
                except PermissionError:
                    return self._dead_letter(delivery, reason="unauthorized")
                except ValueError:
                    return self._dead_letter(delivery, reason="invalid_contract")
                return DurableDeliveryReceiptV1(
                    stream_name=delivery.stream_name,
                    partition=delivery.partition,
                    offset=delivery.offset,
                    message_digest=hashlib.sha256(delivery.message).hexdigest(),
                    outcome="WORK_STORED_PENDING_EXECUTION",
                )
        if existing is None:
            acknowledgement = acknowledgement_for_message_v1(message, now=self.clock())
            self.store.stage_acknowledgement(message, acknowledgement)
        else:
            acknowledgement = existing
        if not published:
            output = NormalizationOutputV1(
                stream_name=WHATSAPP_ACK_TOPIC_V1,
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=acknowledgement.acknowledgement_id,
                payload=acknowledgement.model_dump_json().encode(),
            )
            receipt = self.publisher.publish_output_confirmed(
                output,
                partition_key=_chat_partition_key(message),
            )
            self.store.record_acknowledgement(message, acknowledgement, receipt)
        return DurableDeliveryReceiptV1(
            stream_name=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            message_digest=hashlib.sha256(delivery.message).hexdigest(),
            outcome="CONTROL_COMPLETE",
        )

    def _dead_letter(
        self,
        delivery: RawDeliveryV1,
        *,
        reason: Literal["invalid_contract", "unauthorized", "retry_exhausted"],
    ) -> DurableDeliveryReceiptV1:
        digest = hashlib.sha256(delivery.message).hexdigest()
        work_id = hashlib.sha256(
            f"{delivery.stream_name}\0{delivery.partition}\0{delivery.offset}\0{digest}".encode()
        ).hexdigest()
        failure_id = hashlib.sha256(
            f"fyralis-whatsapp-failure-v1\0{work_id}\0raw_delivery".encode()
        ).hexdigest()
        failure = WhatsAppGatewayFailureV1(
            failure_id=failure_id,
            tenant_id=self.tenant_id,
            installation_id=self.installation_id,
            installation_generation=self.installation_generation,
            stage="raw_delivery",
            work_id=work_id,
            reason=reason,
            attempt_count=1,
            failed_at=self.clock(),
            source_topic=delivery.stream_name,
            source_partition=delivery.partition,
            source_offset=delivery.offset,
        )
        self.publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=WHATSAPP_DLQ_TOPIC_V1,
                kind=NormalizationOutputKindV1.DLQ,
                message_key=failure.failure_id,
                payload=failure.model_dump_json().encode(),
            )
        )
        return DurableDeliveryReceiptV1(
            stream_name=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            message_digest=digest,
            outcome="QUARANTINED",
        )


def _chat_partition_key(message: WhatsAppGatewayInboundV1) -> str:
    return hashlib.sha256(
        "\0".join(
            (
                "fyralis-whatsapp-chat-v1",
                message.tenant_id,
                message.installation_id,
                str(message.installation_generation),
                message.chat_jid,
            )
        ).encode()
    ).hexdigest()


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
    "WHATSAPP_DLQ_TOPIC_V1",
    "WHATSAPP_INBOUND_TOPIC_V1",
    "WhatsAppAskCommandV1",
    "WhatsAppGatewayAcknowledgementV1",
    "WhatsAppGatewayCoreV1",
    "WhatsAppGatewayFailureV1",
    "WhatsAppGatewayInboundV1",
    "WhatsAppGatewayMediaV1",
    "WhatsAppGatewayReplyV1",
    "WhatsAppGatewayStoreV1",
    "acknowledgement_for_message_v1",
    "decoded_database_message_v1",
    "parse_whatsapp_ask_command_v1",
    "parse_whatsapp_question_text_v1",
]
