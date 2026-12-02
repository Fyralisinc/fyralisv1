"""Durable WhatsApp-to-Product-Ask question bridge and final reply outbox."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal, cast
from uuid import uuid4

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering import QuestionAnsweringError
from fyralis.answering.goal_gap_store import gap_principal_digest
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppAskCommandV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayReplyV1,
    _chat_partition_key,
    parse_whatsapp_ask_command_v1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawDeliveryV1,
)
from fyralis.connectors.runtime.types import NormalizationPublishReceiptV1
from fyralis.foundation import PrincipalContext
from fyralis.product.questions import ProductQuestionCoordinator

ConnectionFactory = Callable[[], Connection[tuple[Any, ...]]]
USAGE_REPLY = "Send one self-contained company question."
OVERSIZED_QUESTION_REPLY = (
    "Your question is longer than 4,000 characters. Please send a narrower, "
    "self-contained company question."
)
UNAVAILABLE_REPLY = (
    "Fyralis couldn't answer that question safely. Please try a new, self-contained question."
)
OVERSIZED_ANSWER_REPLY = (
    "Fyralis found an answer, but it is too long to send safely in one message. "
    "Please ask a narrower question."
)


def whatsapp_product_request_id_v1(event_id: str) -> str:
    return "whatsapp-ask:" + event_id


def whatsapp_reply_id_v1(event_id: str) -> str:
    return hashlib.sha256(b"fyralis-whatsapp-reply-v1\x00" + event_id.encode("ascii")).hexdigest()


def whatsapp_question_body_digest_v1(
    message: WhatsAppGatewayInboundV1,
    question: str,
    principal: PrincipalContext,
) -> str:
    canonical = json.dumps(
        {
            "inbound_text": message.text,
            "question": question,
            "principal": principal.model_dump(mode="json"),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def final_reply_for_message_v1(
    message: WhatsAppGatewayInboundV1,
    *,
    request_id: str,
    kind: Literal["answer", "clarification", "unavailable"],
    text: str,
    now: datetime,
) -> WhatsAppGatewayReplyV1:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized or len(normalized) > 8_192:
        raise ValueError("WhatsApp final reply is outside the control boundary")
    return WhatsAppGatewayReplyV1(
        reply_id=whatsapp_reply_id_v1(message.event_id),
        event_id=message.event_id,
        tenant_id=message.tenant_id,
        installation_id=message.installation_id,
        installation_generation=message.installation_generation,
        provider_message_id=message.provider_message_id,
        chat_jid=message.chat_jid,
        product_ask_request_id=request_id,
        reply_kind=kind,
        reply_text=normalized,
        produced_at=now,
    )


class WhatsAppQuestionStoreV1:
    """One durable event-to-Ask link and exact final-reply publication receipt."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        tenant_id: str,
        installation_id: str,
        installation_generation: int,
    ) -> None:
        self._connect = connect
        self._tenant_id = tenant_id
        self._installation_id = installation_id
        self._installation_generation = installation_generation

    def receive(
        self,
        message: WhatsAppGatewayInboundV1,
        delivery: RawDeliveryV1,
        command: WhatsAppAskCommandV1,
        principal: PrincipalContext,
    ) -> dict[str, Any]:
        if (
            message.tenant_id != self._tenant_id
            or str(principal.tenant_id) != self._tenant_id
            or message.installation_id != self._installation_id
            or message.installation_generation != self._installation_generation
        ):
            raise PermissionError("WhatsApp question authority differs")
        if delivery.stream_name != WHATSAPP_INBOUND_TOPIC_V1 or (
            WhatsAppGatewayInboundV1.model_validate_json(delivery.message, strict=True) != message
        ):
            raise ValueError("WhatsApp question delivery differs from the admitted message")
        question = command.question
        request_id = whatsapp_product_request_id_v1(message.event_id)
        body_digest = (
            whatsapp_question_body_digest_v1(message, question, principal)
            if question is not None
            else hashlib.sha256(
                json.dumps(
                    {
                        "inbound_text": message.text,
                        "disposition": command.disposition,
                        "principal": principal.model_dump(mode="json"),
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
        )
        principal_digest = gap_principal_digest(principal)
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            connection.execute(
                """
                INSERT INTO connector_runtime.whatsapp_product_questions (
                    tenant_id,installation_id,installation_generation,event_id,
                    command_disposition,question,product_ask_request_id,principal_digest,
                    body_digest,status
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'received')
                ON CONFLICT (tenant_id,installation_id,installation_generation,event_id)
                DO NOTHING
                """,
                (
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                    command.disposition,
                    question,
                    request_id,
                    principal_digest,
                    body_digest,
                ),
            )
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                SELECT * FROM connector_runtime.whatsapp_product_questions
                WHERE tenant_id=%s AND installation_id=%s
                  AND installation_generation=%s AND event_id=%s FOR UPDATE
                """,
                    (
                        message.tenant_id,
                        message.installation_id,
                        message.installation_generation,
                        message.event_id,
                    ),
                )
                row = cursor.fetchone()
            assert row is not None
            expected = {
                "command_disposition": command.disposition,
                "question": question,
                "product_ask_request_id": request_id,
                "principal_digest": principal_digest,
                "body_digest": body_digest,
            }
            if any(row[key] != value for key, value in expected.items()):
                raise ValueError("WhatsApp question duplicate differs from durable custody")
            return dict(row)

    def mark_submitted(self, message: WhatsAppGatewayInboundV1, request_id: str) -> None:
        self._transition(message, "received", "ask_submitted", request_id=request_id)

    def stage_reply(
        self,
        message: WhatsAppGatewayInboundV1,
        reply: WhatsAppGatewayReplyV1,
        *,
        terminal_failed: bool = False,
    ) -> None:
        payload = reply.model_dump(mode="json")
        target_status = "terminal_failed" if terminal_failed else "reply_prepared"
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            row = connection.execute(
                """SELECT status,reply_payload FROM connector_runtime.whatsapp_product_questions
                   WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                     AND event_id=%s FOR UPDATE""",
                (
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                ),
            ).fetchone()
            if row is None:
                raise ValueError("WhatsApp question link is unavailable")
            if row[0] in {"reply_prepared", "terminal_failed", "reply_published"} and (
                row[1] == payload
            ):
                return
            if row[0] not in {"received", "ask_submitted"} or row[1] is not None:
                raise ValueError("WhatsApp final reply conflicts with durable state")
            connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions
                   SET status=%s,reply_payload=%s,lease_owner=NULL,
                       lease_expires_at=NULL,updated_at=clock_timestamp()
                   WHERE tenant_id=%s AND installation_id=%s
                     AND installation_generation=%s AND event_id=%s""",
                (
                    target_status,
                    Jsonb(payload),
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                ),
            )

    def claim(self, *, owner: str, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            with connection.cursor(row_factory=dict_row) as cursor:
                cursor.execute(
                    """
                SELECT question.*,message.inbound_payload
                FROM connector_runtime.whatsapp_product_questions question
                JOIN connector_runtime.whatsapp_gateway_messages message
                  USING (tenant_id,installation_id,installation_generation,event_id)
                WHERE question.tenant_id=%s
                  AND question.installation_id=%s
                  AND question.installation_generation=%s
                  AND question.status IN (
                    'received','ask_submitted','reply_prepared','terminal_failed'
                  )
                  AND (question.lease_expires_at IS NULL
                       OR question.lease_expires_at < clock_timestamp())
                ORDER BY question.created_at,question.event_id
                FOR UPDATE OF question SKIP LOCKED LIMIT %s
                """,
                    (
                        self._tenant_id,
                        self._installation_id,
                        self._installation_generation,
                        limit,
                    ),
                )
                rows = cursor.fetchall()
            for row in rows:
                connection.execute(
                    """UPDATE connector_runtime.whatsapp_product_questions
                       SET lease_owner=%s,lease_expires_at=clock_timestamp() + interval '20 minutes'
                       WHERE tenant_id=%s AND installation_id=%s
                         AND installation_generation=%s AND event_id=%s""",
                    (
                        owner,
                        row["tenant_id"],
                        row["installation_id"],
                        row["installation_generation"],
                        row["event_id"],
                    ),
                )
            return [dict(row) for row in rows]

    def release(self, row: dict[str, Any], *, owner: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions
                   SET lease_owner=NULL,lease_expires_at=NULL,updated_at=clock_timestamp()
                   WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                     AND event_id=%s AND lease_owner=%s""",
                (
                    row["tenant_id"],
                    row["installation_id"],
                    row["installation_generation"],
                    row["event_id"],
                    owner,
                ),
            )

    def record_published(
        self,
        reply: WhatsAppGatewayReplyV1,
        receipt: NormalizationPublishReceiptV1,
    ) -> None:
        if receipt.stream_name != WHATSAPP_ACK_TOPIC_V1 or (
            receipt.kind is not NormalizationOutputKindV1.CONTROL
        ):
            raise ValueError("WhatsApp reply publication used the wrong boundary")
        payload = reply.model_dump(mode="json")
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            row = connection.execute(
                """SELECT status,reply_payload FROM connector_runtime.whatsapp_product_questions
                   WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                     AND event_id=%s FOR UPDATE""",
                (
                    reply.tenant_id,
                    reply.installation_id,
                    reply.installation_generation,
                    reply.event_id,
                ),
            ).fetchone()
            if row == ("reply_published", payload):
                return
            if row != ("reply_prepared", payload) and row != ("terminal_failed", payload):
                raise ValueError("WhatsApp reply publication differs from the durable outbox")
            connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions
                   SET status='reply_published',reply_topic=%s,reply_partition=%s,
                       reply_offset=%s,lease_owner=NULL,lease_expires_at=NULL,
                       updated_at=clock_timestamp()
                   WHERE tenant_id=%s AND installation_id=%s
                     AND installation_generation=%s AND event_id=%s""",
                (
                    receipt.stream_name,
                    receipt.partition,
                    receipt.offset,
                    reply.tenant_id,
                    reply.installation_id,
                    reply.installation_generation,
                    reply.event_id,
                ),
            )

    def _transition(
        self,
        message: WhatsAppGatewayInboundV1,
        before: str,
        after: str,
        *,
        request_id: str,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            row = connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions SET status=%s,
                   lease_owner=NULL,lease_expires_at=NULL,updated_at=clock_timestamp()
                   WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                     AND event_id=%s AND product_ask_request_id=%s AND status=%s""",
                (
                    after,
                    message.tenant_id,
                    message.installation_id,
                    message.installation_generation,
                    message.event_id,
                    request_id,
                    before,
                ),
            )
            if row.rowcount == 0:
                current = connection.execute(
                    """SELECT status,product_ask_request_id
                       FROM connector_runtime.whatsapp_product_questions WHERE tenant_id=%s
                       AND installation_id=%s AND installation_generation=%s AND event_id=%s""",
                    (
                        message.tenant_id,
                        message.installation_id,
                        message.installation_generation,
                        message.event_id,
                    ),
                ).fetchone()
                if (
                    current is None
                    or current[1] != request_id
                    or current[0]
                    not in {after, "reply_prepared", "terminal_failed", "reply_published"}
                ):
                    raise ValueError("WhatsApp question transition conflicts with durable state")


class WhatsAppQuestionBridgeV1:
    """Raw-consumer admission: durable link first, idempotent Ask submission second."""

    def __init__(
        self,
        store: WhatsAppQuestionStoreV1,
        questions: ProductQuestionCoordinator,
        principal: PrincipalContext,
        *,
        clock: Callable[[], datetime],
    ) -> None:
        self.store, self.questions, self.principal, self.clock = store, questions, principal, clock

    def accepts(self, message: WhatsAppGatewayInboundV1) -> WhatsAppAskCommandV1:
        if message.admission_mode not in {"bot", "self-chat"} or message.message_kind != "text":
            return WhatsAppAskCommandV1(disposition="non_command")
        assert message.text is not None
        command = parse_whatsapp_ask_command_v1(message.text)
        if command.disposition != "non_command":
            return command
        question = message.text.strip()
        if not question:
            return WhatsAppAskCommandV1(disposition="usage")
        if len(question) > 4_000:
            return WhatsAppAskCommandV1(disposition="oversized")
        return WhatsAppAskCommandV1(disposition="question", question=question)

    def accept(
        self,
        message: WhatsAppGatewayInboundV1,
        delivery: RawDeliveryV1,
        command: WhatsAppAskCommandV1,
    ) -> None:
        row = self.store.receive(message, delivery, command, self.principal)
        if row["status"] != "received":
            return
        request_id = row["product_ask_request_id"]
        if command.disposition in {"usage", "oversized"}:
            text = USAGE_REPLY if command.disposition == "usage" else OVERSIZED_QUESTION_REPLY
            self.store.stage_reply(
                message,
                final_reply_for_message_v1(
                    message, request_id=request_id, kind="unavailable", text=text, now=self.clock()
                ),
            )
            return
        assert command.question is not None
        request = self.questions.request(
            self.principal,
            request_id=request_id,
            question=command.question,
        )
        self.questions.submit(request, body_digest=row["body_digest"])
        self.store.mark_submitted(message, request_id)


class WhatsAppQuestionWorkerV1:
    """Recover Product Ask work and publish exact final replies outside Kafka intake."""

    def __init__(
        self,
        store: WhatsAppQuestionStoreV1,
        questions: ProductQuestionCoordinator,
        publisher: KafkaConfirmedPublisher,
        principal: PrincipalContext,
        *,
        clock: Callable[[], datetime],
        owner: str | None = None,
    ) -> None:
        self.store, self.questions, self.publisher = store, questions, publisher
        self.principal, self.clock = principal, clock
        self.owner = owner or uuid4().hex

    def run_once(self, *, limit: int = 10) -> int:
        processed = 0
        for row in self.store.claim(owner=self.owner, limit=limit):
            try:
                if row["status"] == "received":
                    self._recover_submission(row)
                elif row["status"] == "ask_submitted":
                    self._prepare_terminal_reply(row)
                elif row["status"] in {"reply_prepared", "terminal_failed"}:
                    self._publish(row)
                processed += 1
            finally:
                self.store.release(row, owner=self.owner)
        return processed

    @staticmethod
    def _message(row: dict[str, Any]) -> WhatsAppGatewayInboundV1:
        return WhatsAppGatewayInboundV1.model_validate_json(
            json.dumps(row["inbound_payload"]), strict=True
        )

    def _recover_submission(self, row: dict[str, Any]) -> None:
        message = self._message(row)
        disposition = row["command_disposition"]
        if disposition in {"usage", "oversized"}:
            text = USAGE_REPLY if disposition == "usage" else OVERSIZED_QUESTION_REPLY
            self.store.stage_reply(
                message,
                final_reply_for_message_v1(
                    message,
                    request_id=row["product_ask_request_id"],
                    kind="unavailable",
                    text=text,
                    now=self.clock(),
                ),
            )
            return
        request = self.questions.request(
            self.principal,
            request_id=row["product_ask_request_id"],
            question=cast(str, row["question"]),
        )
        self.questions.submit(request, body_digest=row["body_digest"])
        self.store.mark_submitted(message, row["product_ask_request_id"])

    def _prepare_terminal_reply(self, row: dict[str, Any]) -> None:
        message = self._message(row)
        request_id = row["product_ask_request_id"]
        self.questions.run(self.principal, request_id)
        ask = self.questions.read(self.principal, request_id)
        if ask["status"] in {"pending", "running"}:
            return
        kind: Literal["answer", "clarification", "unavailable"] = "unavailable"
        text = UNAVAILABLE_REPLY
        terminal_failed = ask["status"] != "completed"
        if ask["status"] == "completed":
            try:
                answer = self.questions.answer(self.principal, ask)
                if answer is not None:
                    candidate = answer.rendered_text.replace("\r\n", "\n").replace("\r", "\n")
                    if len(candidate) <= 8_192:
                        text = candidate
                        kind = (
                            "clarification" if answer.answer_origin == "clarification" else "answer"
                        )
                        terminal_failed = False
                    else:
                        text = OVERSIZED_ANSWER_REPLY
                        terminal_failed = True
            except (PermissionError, QuestionAnsweringError):
                # Product Ask retains the diagnostic. Never leak it into the transport reply.
                terminal_failed = True
        self.store.stage_reply(
            message,
            final_reply_for_message_v1(
                message, request_id=request_id, kind=kind, text=text, now=self.clock()
            ),
            terminal_failed=terminal_failed,
        )

    def _publish(self, row: dict[str, Any]) -> None:
        message = self._message(row)
        reply = WhatsAppGatewayReplyV1.model_validate_json(
            json.dumps(row["reply_payload"]), strict=True
        )
        receipt = self.publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=WHATSAPP_ACK_TOPIC_V1,
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=reply.reply_id,
                payload=reply.model_dump_json().encode(),
            ),
            partition_key=_chat_partition_key(message),
        )
        self.store.record_published(reply, receipt)


__all__ = [
    "OVERSIZED_ANSWER_REPLY",
    "OVERSIZED_QUESTION_REPLY",
    "UNAVAILABLE_REPLY",
    "USAGE_REPLY",
    "WhatsAppQuestionBridgeV1",
    "WhatsAppQuestionStoreV1",
    "WhatsAppQuestionWorkerV1",
    "final_reply_for_message_v1",
    "whatsapp_product_request_id_v1",
    "whatsapp_question_body_digest_v1",
    "whatsapp_reply_id_v1",
]
