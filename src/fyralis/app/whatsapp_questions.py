"""Durable WhatsApp-to-Product-Ask question bridge and final reply outbox."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, cast
from uuid import uuid4

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.answering import QuestionAnsweringError, gap_principal_digest
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppAskCommandV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayReplyV1,
    _chat_partition_key,
    parse_whatsapp_question_text_v1,
)
from fyralis.connectors import (
    KafkaConfirmedPublisher,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    NormalizationPublishReceiptV1,
    RawDeliveryV1,
)
from fyralis.foundation import PrincipalContext

if TYPE_CHECKING:
    from fyralis.product import ProductAskApplication, ProductQuestionCoordinator

ConnectionFactory = Callable[[], Connection[tuple[Any, ...]]]
USAGE_REPLY = "Send one self-contained company question."
_CONVERSATION_LIMIT_REPLY = (
    "This conversation reached its 64-turn limit. Send /ask new to start a new "
    "conversation, then send your question again. Existing Work will keep its current state."
)
_WORKSPACE_SELECTION_EXPIRED_REPLY = (
    "The selected workspace source changed or expired. Repeat your /workspace workspace.detail "
    "command to read its current record, then ask again."
)
_CONVERSATION_RESET_REPLY = (
    "Started a new conversation. Send your next question. Earlier reviews and selected "
    "Work are no longer selected; existing Work keeps its current state."
)
_CONVERSATION_UNAVAILABLE_REPLY = (
    "The previous turn is not available as confirmed conversation context. "
    "Wait for its confirmed reply, or send /ask new to ask independently. "
    "Existing Work keeps its current state."
)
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


def whatsapp_workspace_thread_v1(
    message: WhatsAppGatewayInboundV1, principal: PrincipalContext
) -> str:
    """A chat never inherits another installation, pairing or principal's conversation."""
    parts = (
        message.tenant_id,
        message.installation_id,
        str(message.installation_generation),
        message.chat_jid,
        message.paired_account_digest,
        gap_principal_digest(principal),
    )
    from fyralis.gateway.channels.conversations import scoped_conversation_reference

    return scoped_conversation_reference("whatsapp", parts)


def _authorize_workspace_sender(
    message: WhatsAppGatewayInboundV1, trusted_digest: str | None
) -> None:
    if message.admission_mode == "self-chat":
        if not message.from_me or message.sender_identity_digest != message.paired_account_digest:
            raise PermissionError("Shared workspace requires the admitted paired account")
    elif (
        message.admission_mode != "bot"
        or trusted_digest is None
        or message.sender_identity_digest != trusted_digest
    ):
        raise PermissionError("Shared workspace requires a trusted principal-to-sender binding")


def _workspace_command(text: str) -> dict[str, Any] | None:
    if not text.startswith("/workspace"):
        return None
    prefix, separator, arguments = text.partition(" ")
    operation, separator, raw = arguments.partition(" ")
    if prefix != "/workspace" or not separator or not operation:
        raise ValueError("Use /workspace <operation> <JSON object>.")
    try:
        payload = json.loads(raw)
    except ValueError as error:
        raise ValueError("Use /workspace <operation> <JSON object>.") from error
    if not isinstance(payload, dict):
        raise ValueError("Workspace arguments must be a JSON object.")
    return {"operation": operation, "arguments": payload}


def _review_lines(value: Any, *, indent: int = 0) -> list[str]:
    """Present exact native review fields without another interpretation/model call."""
    prefix = "  " * indent
    if isinstance(value, dict):
        lines = []
        for key, child in value.items():
            if (
                key
                in {
                    "token",
                    "instruction_digest",
                    "tenant_id",
                    "principal_id",
                    "policy_version",
                    "compartments",
                }
                or child is None
            ):
                continue
            label = str(key).replace("_", " ").capitalize()
            if isinstance(child, (dict, list)):
                nested = _review_lines(child, indent=indent + 1)
                if nested:
                    lines.extend([prefix + label + ":", *nested])
            else:
                text = ("Yes" if child else "No") if isinstance(child, bool) else str(child)
                lines.append(prefix + label + ": " + text)
        return lines
    if isinstance(value, list):
        lines = []
        for child in value:
            nested = _review_lines(child, indent=indent + 1)
            if nested:
                lines.append(prefix + "• " + nested[0].lstrip())
                lines.extend(nested[1:])
        return lines
    return [prefix + str(value)]


def _workspace_reply_text(payload: dict[str, Any]) -> str:
    from fyralis.app.whatsapp_staff_messages import render_staff_message

    staff_text = render_staff_message(payload)
    if staff_text is not None:
        return staff_text if 0 < len(staff_text) <= 8192 else OVERSIZED_ANSWER_REPLY
    if payload.get("operation") == "work.read":
        from fyralis_whatsapp.rendering import render_workspace_decision

        review = render_workspace_decision(payload)
        if review is not None:
            return review
    receipt = payload.get("message_receipt") or {}
    result = payload.get("result") or {}
    work = (
        payload.get("work")
        or receipt.get("work")
        or (result.get("work", result) if isinstance(result, dict) else {})
    )
    if isinstance(work, dict) and (
        (work.get("request") or {}).get("capability_id") or ""
    ).startswith("jagadamba-staff:"):
        from fyralis.app.jagadamba_staff_presets import PRESETS
        from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker
        from fyralis.execution import WorkFrame, decision_review_basis

        frame = WorkFrame.model_validate_json(json.dumps(work), strict=True)
        if (frame.request.capability_id or "").removeprefix("jagadamba-staff:") in PRESETS and (
            decision_review_basis(frame) is None
        ):
            return WhatsAppWorkspaceOutcomeWorker._text(frame)
    text = payload.get("answer") or payload.get("message")
    if not isinstance(text, str) or not text:
        text = "\n".join(_review_lines(payload))
    for review in (
        payload.get("staff_case_preview"),
        payload.get("proposed_action"),
        receipt.get("workflow"),
        receipt.get("work_proposal"),
    ):
        if review is not None:
            text += "\n\n" + "\n".join(_review_lines(review))
    if payload.get("staff_case_preview") is not None or (
        payload.get("operation") in {"preset.preview", "preset.review_setup", "preset.read"}
        and isinstance(payload.get("result"), dict)
        and payload["result"].get("token")
    ):
        text += "\n\nReply confirm to activate this exact review."
    work = payload.get("work") or receipt.get("work")
    if isinstance(work, dict):
        request = work.get("request") or {}
        current = {
            "work": request.get("command_id"),
            "revision": work.get("version"),
            "status": work.get("status"),
            "objective": request.get("outcome"),
            "results": work.get("results"),
            "completion_checks": request.get("checks"),
            "verified_checks": work.get("verified_checks"),
            "messages": work.get("messages"),
            "outcome": work.get("outcome"),
            "waiting_for": work.get("wait"),
        }
        text += "\n\n" + "\n".join(_review_lines(current))
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text if 0 < len(text) <= 8192 else OVERSIZED_ANSWER_REPLY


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
        *,
        workspace: bool = False,
        attachment_evidence_ids: tuple[str, ...] = (),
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
            cutoff_row = connection.execute(
                "SELECT LEAST(%s::timestamptz, clock_timestamp())", (message.received_at,)
            ).fetchone()
            assert cutoff_row is not None
            authority_cutoff = cutoff_row[0]
            workspace_context: dict[str, Any] | None = None
            if workspace:
                base_thread = whatsapp_workspace_thread_v1(message, principal)
                reset = question == "/ask new"
                thread_id = base_thread
                if reset:
                    thread_id = base_thread + ":reset:" + message.event_id
                else:
                    epochs = connection.execute(
                        """SELECT q.workspace_outcome->>'reset_thread_id',q.reply_payload
                        FROM connector_runtime.whatsapp_product_questions q
                        JOIN connector_runtime.whatsapp_gateway_ack_deliveries edge
                          ON edge.tenant_id=q.tenant_id AND edge.installation_id=q.installation_id
                         AND edge.installation_generation=q.installation_generation
                         AND edge.event_id=q.event_id
                         AND edge.acknowledgement_id=q.reply_payload->>'reply_id'
                        WHERE q.tenant_id=%s AND q.installation_id=%s AND q.installation_generation=%s
                          AND q.principal_digest=%s AND q.workspace_context->>'base_thread_id'=%s
                          AND q.status='reply_published' AND q.reply_published_at<=%s
                          AND edge.state='sent' AND edge.sent_at<=%s
                          AND q.workspace_outcome->>'reset_thread_id' IS NOT NULL
                        ORDER BY edge.sent_at DESC,q.created_at DESC,q.event_id DESC""",
                        (
                            self._tenant_id,
                            self._installation_id,
                            self._installation_generation,
                            principal_digest,
                            base_thread,
                            authority_cutoff,
                            authority_cutoff,
                        ),
                    ).fetchall()
                    for epoch, payload in epochs:
                        if self.confirmed_delivery_before(connection, payload, authority_cutoff):
                            thread_id = epoch
                            break
                workspace_context = {
                    "thread_id": thread_id,
                    "base_thread_id": base_thread,
                    "attachment_evidence_ids": list(attachment_evidence_ids),
                }
                if reset:
                    workspace_context.update(parent_request_id=None, selected_pending_action=None)
            connection.execute(
                """
                INSERT INTO connector_runtime.whatsapp_product_questions (
                    tenant_id,installation_id,installation_generation,event_id,
                    command_disposition,question,product_ask_request_id,principal_digest,
                    body_digest,status,workspace_context,authority_cutoff_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'received',%s,%s)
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
                    Jsonb(workspace_context) if workspace_context is not None else None,
                    authority_cutoff,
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
            if workspace and (row["workspace_context"] or {}).get(
                "attachment_evidence_ids", []
            ) != list(attachment_evidence_ids):
                raise ValueError("WhatsApp attachment provenance differs from durable custody")
            if workspace != (row["workspace_context"] is not None) or any(
                row[key] != value for key, value in expected.items()
            ):
                raise ValueError("WhatsApp question duplicate differs from durable custody")
            return dict(row)

    def confirmed_delivery_before(
        self,
        connection: Connection[tuple[Any, ...]],
        payload: dict[str, Any] | None,
        cutoff: datetime | None,
    ) -> bool:
        """Only an exact native edge send receipt can supply prior chat authority."""
        from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkOutcomeV1

        if not isinstance(payload, dict) or cutoff is None or cutoff.utcoffset() is None:
            return False
        try:
            reply: WhatsAppGatewayReplyV1 | WhatsAppWorkOutcomeV1
            encoded = json.dumps(payload)
            if payload.get("schema_version") == "whatsapp-gateway-reply-v1":
                reply = WhatsAppGatewayReplyV1.model_validate_json(encoded, strict=True)
            elif payload.get("schema_version") == "whatsapp-gateway-work-outcome-v1":
                reply = WhatsAppWorkOutcomeV1.model_validate_json(encoded, strict=True)
            else:
                return False
        except (TypeError, ValueError):
            return False
        if (
            reply.tenant_id != self._tenant_id
            or reply.installation_id != self._installation_id
            or reply.installation_generation != self._installation_generation
        ):
            return False
        digest = hashlib.sha256(reply.model_dump_json().encode()).hexdigest()
        return (
            connection.execute(
                """SELECT 1 FROM connector_runtime.whatsapp_gateway_ack_deliveries
            WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
              AND event_id=%s AND acknowledgement_id=%s AND payload_digest=%s
              AND acknowledgement_payload=%s AND state='sent' AND sent_at<=%s""",
                (
                    self._tenant_id,
                    self._installation_id,
                    self._installation_generation,
                    reply.event_id,
                    reply.reply_id,
                    digest,
                    Jsonb(payload),
                    cutoff,
                ),
            ).fetchone()
            is not None
        )

    def bind_workspace_context(self, row: dict[str, Any]) -> dict[str, Any]:
        """Freeze the native parent once, after earlier turns finish, before dispatch."""
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            key = (
                self._tenant_id,
                self._installation_id,
                self._installation_generation,
                row["event_id"],
            )
            current = connection.execute(
                """SELECT workspace_context,authority_cutoff_at FROM connector_runtime.whatsapp_product_questions
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                AND event_id=%s FOR UPDATE""",
                key,
            ).fetchone()
            assert current is not None
            context = dict(current[0])
            cutoff = current[1]
            if "parent_request_id" in context:
                return context
            previous = connection.execute(
                """SELECT workspace_outcome,status,reply_published_at,reply_payload FROM connector_runtime.whatsapp_product_questions
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                AND principal_digest=%s AND workspace_context->>'thread_id'=%s
                AND workspace_outcome IS NOT NULL
                AND (created_at,event_id)<(
                    SELECT created_at,event_id FROM connector_runtime.whatsapp_product_questions
                    WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s AND event_id=%s
                ) ORDER BY created_at DESC,event_id DESC LIMIT 1""",
                (*key[:3], row["principal_digest"], context["thread_id"], *key),
            ).fetchone()
            from fyralis.gateway.channels.delivery import observed_before

            observed_publication = bool(
                previous and previous[1] == "reply_published"
            ) and observed_before(
                published_at=previous[2] if previous else None,
                cutoff=cutoff,
                verify_native_receipt=lambda: self.confirmed_delivery_before(
                    connection, cast(tuple[Any, ...], previous)[3], cutoff
                ),
            )
            context["parent_request_id"] = (
                previous[0].get("conversation_id") if previous and observed_publication else None
            )
            context["selected_pending_action"] = (
                previous[0].get("pending_action") if previous and observed_publication else None
            )
            if previous and observed_publication and previous[0].get("workspace_scope") is not None:
                from fyralis.answering import WorkspaceAskScope

                context["selected_workspace_scope"] = WorkspaceAskScope.model_validate_json(
                    json.dumps(previous[0]["workspace_scope"]), strict=True
                ).model_dump(mode="json")
            native_work = previous[0].get("work_id") if previous else None
            native_version = previous[0].get("work_version") if previous else None
            observed_work = bool(
                observed_publication and previous and previous[0].get("work_displayed", True)
            )
            displayed = None
            if isinstance(native_work, str):
                displayed = connection.execute(
                    """SELECT (notice.reply_payload->>'work_version')::bigint,notice.reply_payload
                    FROM connector_runtime.whatsapp_workspace_outcomes notice
                    JOIN connector_runtime.whatsapp_product_questions origin USING
                      (tenant_id,installation_id,installation_generation,event_id)
                    JOIN connector_runtime.whatsapp_gateway_ack_deliveries delivery
                      ON delivery.tenant_id=notice.tenant_id
                      AND delivery.installation_id=notice.installation_id
                      AND delivery.installation_generation=notice.installation_generation
                      AND delivery.event_id=notice.event_id
                      AND delivery.acknowledgement_id=notice.reply_id
                      AND delivery.acknowledgement_payload=notice.reply_payload
                      AND delivery.state='sent' AND delivery.sent_at <= %s
                    WHERE notice.tenant_id=%s AND notice.installation_id=%s
                      AND notice.installation_generation=%s AND notice.published_at IS NOT NULL
                      AND notice.published_at <= %s
                      AND origin.principal_digest=%s
                      AND origin.workspace_context->>'thread_id'=%s
                      AND notice.reply_payload->>'work_id'=%s
                    ORDER BY (notice.reply_payload->>'work_version')::bigint DESC LIMIT 1""",
                    (
                        cutoff,
                        *key[:3],
                        cutoff,
                        row["principal_digest"],
                        context["thread_id"],
                        native_work,
                    ),
                ).fetchone()
                if displayed and not self.confirmed_delivery_before(
                    connection, displayed[1], cutoff
                ):
                    displayed = None
            if isinstance(native_work, str) and (
                (observed_work and isinstance(native_version, int)) or displayed is not None
            ):
                context["selected_work_id"] = native_work
                context["selected_work_version"] = max(
                    native_version if observed_work and isinstance(native_version, int) else 0,
                    displayed[0] if displayed else 0,
                )
            connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions SET workspace_context=%s
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s AND event_id=%s""",
                (Jsonb(context), *key),
            )
            return context

    def record_workspace_outcome(self, row: dict[str, Any], outcome: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            updated = connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions SET workspace_outcome=%s
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s AND event_id=%s
                AND (workspace_outcome IS NULL OR workspace_outcome=%s)""",
                (
                    Jsonb(outcome),
                    self._tenant_id,
                    self._installation_id,
                    self._installation_generation,
                    row["event_id"],
                    Jsonb(outcome),
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("WhatsApp workspace outcome conflicts with durable custody")

    def authorize_workspace_reference(self, row: dict[str, Any], request_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            target = connection.execute(
                """SELECT 1 FROM connector_runtime.whatsapp_product_questions
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                AND principal_digest=%s AND workspace_context->>'thread_id'=%s
                AND product_ask_request_id=%s""",
                (
                    self._tenant_id,
                    self._installation_id,
                    self._installation_generation,
                    row["principal_digest"],
                    row["workspace_context"]["thread_id"],
                    request_id.removeprefix("product-ask:"),
                ),
            ).fetchone()
            if target is None:
                raise PermissionError("Ask control must refer to this admitted conversation")

    def suppress_reply(self, row: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute(
                "SELECT set_config('fyralis.tenant_id', %s, true)", (self._tenant_id,)
            )
            connection.execute(
                """UPDATE connector_runtime.whatsapp_product_questions SET status='terminal_suppressed',
                suppression_reason='authorization_or_projection_changed',lease_owner=NULL,lease_expires_at=NULL,
                updated_at=clock_timestamp() WHERE tenant_id=%s AND installation_id=%s
                AND installation_generation=%s AND event_id=%s AND status IN ('reply_prepared','terminal_failed')""",
                (
                    self._tenant_id,
                    self._installation_id,
                    self._installation_generation,
                    row["event_id"],
                ),
            )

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
                  AND (question.workspace_context IS NULL
                    OR question.question ~ '^/ask (status|cancel) product-ask:whatsapp-ask:[a-f0-9]{64}$'
                    OR NOT EXISTS (
                      SELECT 1 FROM connector_runtime.whatsapp_product_questions earlier
                      WHERE earlier.tenant_id=question.tenant_id
                        AND earlier.installation_id=question.installation_id
                        AND earlier.installation_generation=question.installation_generation
                        AND earlier.workspace_context->>'thread_id'=question.workspace_context->>'thread_id'
                        AND (earlier.created_at,earlier.event_id)<(question.created_at,question.event_id)
                        AND earlier.status IN ('received','ask_submitted')
                  ))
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
                       updated_at=clock_timestamp(),reply_published_at=clock_timestamp()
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
                   lease_owner=CASE WHEN workspace_context IS NULL THEN NULL ELSE lease_owner END,
                   lease_expires_at=CASE WHEN workspace_context IS NULL THEN NULL ELSE lease_expires_at END,
                   updated_at=clock_timestamp()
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
        application: ProductAskApplication | None = None,
        trusted_sender_identity_digest: str | None = None,
    ) -> None:
        self.trusted_sender_identity_digest = trusted_sender_identity_digest
        self.application = application
        self.store, self.questions, self.principal, self.clock = store, questions, principal, clock

    def accepts(self, message: WhatsAppGatewayInboundV1) -> WhatsAppAskCommandV1:
        if message.admission_mode not in {"bot", "self-chat"} or message.message_kind != "text":
            return WhatsAppAskCommandV1(disposition="non_command")
        assert message.text is not None
        return parse_whatsapp_question_text_v1(message.text)

    def accept(
        self,
        message: WhatsAppGatewayInboundV1,
        delivery: RawDeliveryV1,
        command: WhatsAppAskCommandV1,
    ) -> None:
        if self.application is not None:
            _authorize_workspace_sender(message, self.trusted_sender_identity_digest)
            self.store.receive(message, delivery, command, self.principal, workspace=True)
            return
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

    def accept_media(
        self,
        message: WhatsAppGatewayInboundV1,
        delivery: RawDeliveryV1,
        question: str,
        evidence_ids: tuple[str, ...] = (),
    ) -> None:
        if self.application is None:
            raise PermissionError(
                "Media workspace commands require the configured shared application"
            )
        _authorize_workspace_sender(message, self.trusted_sender_identity_digest)
        self.store.receive(
            message,
            delivery,
            WhatsAppAskCommandV1(disposition="question", question=question),
            self.principal,
            workspace=True,
            attachment_evidence_ids=tuple(evidence_ids),
        )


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
        application: ProductAskApplication | None = None,
        workspace_actions: Any = None,
        trusted_sender_identity_digest: str | None = None,
        delivery: Any = None,
    ) -> None:
        self.trusted_sender_identity_digest = trusted_sender_identity_digest
        self.application, self.workspace_actions = application, workspace_actions
        self.delivery = delivery
        self.store, self.questions, self.publisher = store, questions, publisher
        self.principal, self.clock = principal, clock
        self.owner = owner or uuid4().hex

    def run_once(self, *, limit: int = 10) -> int:
        processed = 0
        rows = self.store.claim(owner=self.owner, limit=limit)
        try:
            for row in rows:
                if row.get("workspace_context") is not None and row["status"] in {
                    "received",
                    "ask_submitted",
                }:
                    self._run_workspace(row)
                elif row["status"] == "received":
                    self._recover_submission(row)
                elif row["status"] == "ask_submitted":
                    self._prepare_terminal_reply(row)
                elif row["status"] in {"reply_prepared", "terminal_failed"}:
                    try:
                        self._publish(row)
                    except PermissionError:
                        # Retain original bytes for uncertain-send audit, but do not loop forever.
                        self.store.suppress_reply(row)
                        continue
                processed += 1
        finally:
            for row in rows:
                self.store.release(row, owner=self.owner)
        return processed

    @staticmethod
    def _message(row: dict[str, Any]) -> WhatsAppGatewayInboundV1:
        return WhatsAppGatewayInboundV1.model_validate_json(
            json.dumps(row["inbound_payload"]), strict=True
        )

    def _workspace_projection(self, payload: dict[str, Any]) -> dict[str, Any]:
        receipt = payload.get("message_receipt") or {}
        if payload.get("work") or receipt.get("work"):
            return payload
        workflow = receipt.get("workflow") or payload.get("workflow") or payload.get("result") or {}
        if isinstance(workflow, dict) and isinstance(workflow.get("trial_work"), dict):
            return {**payload, "work": workflow["trial_work"]}
        pursuit = receipt.get("goal_pursuit") or {}
        selected = pursuit.get("work_id") if isinstance(pursuit, dict) else None
        selected = (
            selected
            or payload.get("message_work_id")
            or (workflow.get("trial_work_id") if isinstance(workflow, dict) else None)
        )
        if selected and self.application is not None and self.application.work is not None:
            frame = self.application.work.read(self.principal, selected)
            return {**payload, "work": frame.model_dump(mode="json")}
        return payload

    def _run_workspace(self, row: dict[str, Any]) -> None:
        if self.delivery is not None:
            with self.delivery.admitted_ingress(self._message(row), row):
                self._run_workspace_native(row)
            return
        self._run_workspace_native(row)

    def _run_workspace_native(self, row: dict[str, Any]) -> None:
        from fyralis.product import ProductAskRequest

        message = self._message(row)
        _authorize_workspace_sender(message, self.trusted_sender_identity_digest)
        if row["principal_digest"] != gap_principal_digest(self.principal):
            raise PermissionError("WhatsApp workspace principal differs from admitted custody")
        if self.application is None:
            raise RuntimeError("A shared WhatsApp request requires its configured application")
        request_id = row["product_ask_request_id"]
        if row["command_disposition"] != "question":
            self._recover_submission(row)
            return
        if row["question"] == "/ask new":
            # The reset has no business effect and consumes no old review/context.
            # Only its confirmed publication can select this epoch for later ingress.
            self.store.record_workspace_outcome(
                row, {"reset_thread_id": row["workspace_context"]["thread_id"]}
            )
            self.store.stage_reply(
                message,
                final_reply_for_message_v1(
                    message,
                    request_id=request_id,
                    kind="unavailable",
                    text=_CONVERSATION_RESET_REPLY,
                    now=self.clock(),
                ),
            )
            return
        context = self.store.bind_workspace_context(row)
        try:
            payload: dict[str, Any]
            command = _workspace_command(row["question"])
            confirming = row["question"].strip().lower().rstrip(".!?") in {
                "confirm",
                "yes",
                "do it",
            }
            pending = context.get("selected_pending_action")
            no_review = confirming and pending is None
            if (
                confirming
                and isinstance(pending, dict)
                and (
                    pending.get("operation") == "preset.confirm"
                    or (
                        pending.get("operation") == "work.control"
                        and pending.get("owner") == "native-work-review"
                    )
                )
            ):
                command = pending
            contextual_work = context.get("selected_work_id")
            short = row["question"].strip().casefold().rstrip(".!?")
            if command is None and isinstance(contextual_work, str):
                if short in {"status", "work status"}:
                    command = {"operation": "work.read", "arguments": {"work_id": contextual_work}}
                elif short in {"cancel", "cancel work", "cancel it"}:
                    command = {
                        "operation": "work.control",
                        "arguments": {
                            "work_id": contextual_work,
                            "expected_version": context["selected_work_version"],
                            "kind": "cancel",
                        },
                    }
            control = re.fullmatch(
                r"/ask (status|cancel) (product-ask:whatsapp-ask:[a-f0-9]{64})", row["question"]
            )
            if no_review:
                payload = {
                    "answer": "There is no delivered pending review to confirm. Ask to preview the current action first."
                }
            elif control is not None:
                target_id = control[2]
                self.store.authorize_workspace_reference(row, target_id)
                result = getattr(self.application, "read" if control[1] == "status" else "cancel")(
                    self.principal, target_id
                )
                payload = result.payload if result.status < 400 else {"answer": UNAVAILABLE_REPLY}
            elif command is not None:
                if self.workspace_actions is None:
                    payload = {
                        "answer": "Workspace controls are unavailable in this configured host."
                    }
                elif (row.get("workspace_outcome") or {}).get("action_receipt") is not None:
                    payload = row["workspace_outcome"]["action_receipt"]
                else:
                    payload = self.workspace_actions.execute(
                        self.principal,
                        command["operation"],
                        command["arguments"],
                        request_id=request_id,
                    )
            else:
                from fyralis.answering import WorkspaceAskScope

                selected_scope = context.get("selected_workspace_scope")
                ask = ProductAskRequest(
                    request_id=request_id,
                    thread_id=context["thread_id"],
                    parent_request_id=context["parent_request_id"],
                    question=row["question"],
                    message_text=row["question"],
                    attachment_evidence_ids=tuple(context.get("attachment_evidence_ids", [])),
                    work_id=contextual_work
                    if selected_scope is None
                    and short in {"why", "why is that", "why did that happen"}
                    else None,
                    workspace_scope=WorkspaceAskScope.model_validate_json(
                        json.dumps(selected_scope), strict=True
                    )
                    if selected_scope is not None
                    else None,
                )
                accepted = self.application.accept(self.principal, ask)
                if accepted.status >= 400:
                    payload = {
                        "answer": _WORKSPACE_SELECTION_EXPIRED_REPLY
                        if accepted.payload.get("error") == "workspace_scope_expired"
                        else _CONVERSATION_LIMIT_REPLY
                        if accepted.payload.get("error") == "conversation_context_limit"
                        else _CONVERSATION_UNAVAILABLE_REPLY
                        if accepted.payload.get("error") == "conversation_changed"
                        else UNAVAILABLE_REPLY
                    }
                else:
                    self.store.mark_submitted(message, request_id)
                    result = (
                        self.application.run(self.principal, "product-ask:" + request_id)
                        if accepted.payload.get("status") in {"pending", "running"}
                        else accepted
                    )
                    payload = result.payload
                    if payload.get("status") in {"pending", "running"}:
                        return
                    if result.payload.get("error") == "workspace_scope_expired":
                        payload = {"answer": _WORKSPACE_SELECTION_EXPIRED_REPLY}
                    elif result.payload.get("error") == "conversation_context_limit":
                        payload = {"answer": _CONVERSATION_LIMIT_REPLY}
                    elif result.payload.get("error") == "conversation_changed":
                        payload = {"answer": _CONVERSATION_UNAVAILABLE_REPLY}
                    elif result.status >= 400:
                        payload = {"answer": UNAVAILABLE_REPLY}
            payload = self._workspace_projection(payload)
            # Keep native references and immutable response receipts for delivery
            # recovery; native owners retain mutable business/workflow state.
            outcome: dict[str, Any] = {
                key: payload[key]
                for key in ("conversation_id", "pending_action")
                if payload.get(key) is not None
            }
            if payload.get("workspace_scope") is not None:
                from fyralis.answering import WorkspaceAskScope

                outcome["workspace_scope"] = WorkspaceAskScope.model_validate_json(
                    json.dumps(payload["workspace_scope"]), strict=True
                ).model_dump(mode="json")
            receipt: dict[str, Any] = payload.get("message_receipt") or {}
            action_result: Any = payload.get("result") or {}
            work = (
                payload.get("work")
                or receipt.get("work")
                or (
                    action_result.get("work", action_result)
                    if isinstance(action_result, dict)
                    else {}
                )
            )
            if isinstance(work, dict):
                work_id = (work.get("request") or {}).get("command_id") or work.get("work_id")
                if work_id is not None and isinstance(work.get("version"), int):
                    outcome["work_id"] = work_id
                    outcome["work_version"] = work["version"]
                if command is not None and command["operation"] == "work.read":
                    from fyralis.execution import WorkFrame, decision_review_basis

                    frame = WorkFrame.model_validate_json(json.dumps(work), strict=True)
                    if decision_review_basis(frame) is not None and frame.wait is not None:
                        assert frame.wait.decision is not None
                        outcome["pending_action"] = {
                            "owner": "native-work-review",
                            "operation": "work.control",
                            "arguments": {
                                "work_id": frame.request.command_id,
                                "expected_version": frame.version,
                                "kind": "reply",
                                "wait_key": frame.wait.key,
                                "decision": {
                                    "choice": "approve",
                                    "basis_digest": frame.wait.decision.basis_digest,
                                },
                            },
                        }
            preview = payload.get("staff_case_preview")
            if command is not None and command["operation"] in {
                "preset.preview",
                "preset.review_setup",
                "preset.read",
            }:
                preview = payload.get("result")
            if isinstance(preview, dict) and preview.get("token"):
                from fyralis.product import StaffCasePreview

                StaffCasePreview.model_validate_json(json.dumps(preview))
                outcome["pending_action"] = {
                    "operation": "preset.confirm",
                    "arguments": {"token": preview["token"]},
                }
            if "pending_action" not in outcome and (
                payload.get("proposed_action") is not None
                or (payload.get("message_receipt") or {}).get("workflow") is not None
            ):
                outcome["pending_action"] = {
                    "owner": "ask",
                    "request_id": outcome.get("conversation_id"),
                }
            if command is not None and self.workspace_actions is not None:
                outcome["action_receipt"] = payload
                outcome["action_command"] = command
                if context["parent_request_id"] is not None:
                    outcome["conversation_id"] = context["parent_request_id"]
            if "conversation_id" not in outcome and context["parent_request_id"] is not None:
                outcome["conversation_id"] = context["parent_request_id"]
            text = _workspace_reply_text(payload)
            from fyralis.app.whatsapp_staff_messages import UNDISPLAYABLE_STAFF_REVIEW_REPLY

            if text in {OVERSIZED_ANSWER_REPLY, UNDISPLAYABLE_STAFF_REVIEW_REPLY}:
                # A bounded guidance reply did not deliver the native review.
                outcome.pop("pending_action", None)
                outcome.pop("workspace_scope", None)
                # Retain admitted Work for later native outcomes, but an unseen
                # version cannot become a selected control/approval basis.
                if "work_id" in outcome:
                    outcome["work_displayed"] = False
            if not no_review:
                self.store.record_workspace_outcome(row, outcome)
            self.store.stage_reply(
                message,
                final_reply_for_message_v1(
                    message,
                    request_id=request_id,
                    kind="unavailable"
                    if text
                    in {
                        UNAVAILABLE_REPLY,
                        _CONVERSATION_LIMIT_REPLY,
                        _CONVERSATION_UNAVAILABLE_REPLY,
                        _WORKSPACE_SELECTION_EXPIRED_REPLY,
                    }
                    or no_review
                    else "answer",
                    text=text,
                    now=self.clock(),
                ),
            )
        except (PermissionError, ValueError, LookupError, QuestionAnsweringError) as error:
            text = UNAVAILABLE_REPLY
            from fyralis.execution import WorkNotFound

            if isinstance(error, WorkNotFound) or (
                isinstance(error, LookupError) and not isinstance(error, KeyError)
            ):
                text = "That native record is unavailable under your current access. Read the current workspace list and choose its exact identifier."
            elif isinstance(error, KeyError):
                text = "The workspace command is missing a required field. Read the current review and send its exact fields."
            elif isinstance(error, ValueError) and not isinstance(error, PermissionError):
                from pydantic import ValidationError

                from fyralis.app import ReviewPending
                from fyralis.execution import WorkConflict

                if isinstance(error, ValidationError):
                    fields = ", ".join(
                        ".".join(map(str, item["loc"]))
                        for item in error.errors(include_input=False)
                    )
                    text = (
                        "Correct the workspace command fields: "
                        + fields[:1000]
                        + ". Review the current native request before retrying."
                    )
                elif isinstance(error, (WorkConflict, ReviewPending)) or str(error).startswith(
                    ("Use ", "Unsupported ", "Unexpected ", "Workspace arguments")
                ):
                    text = str(error)[:2000]
                else:
                    text = "The command no longer matches the current native review. Read its current status, correct the exact version and confirmation fields, then send a new message."
            self.store.stage_reply(
                message,
                final_reply_for_message_v1(
                    message,
                    request_id=request_id,
                    kind="unavailable",
                    text=text,
                    now=self.clock(),
                ),
                terminal_failed=True,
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
        # Publication is a new release boundary, including recovery of cached reply bytes.
        if reply.reply_kind in {"answer", "clarification"}:
            if row.get("workspace_context") is not None:
                _authorize_workspace_sender(message, self.trusted_sender_identity_digest)
                if row.get("principal_digest") != gap_principal_digest(self.principal):
                    raise PermissionError("WhatsApp workspace principal differs")
                command = _workspace_command(cast(str, row["question"]))
                if (
                    command is None
                    and (row.get("workspace_outcome") or {}).get("action_receipt") is not None
                ):
                    command = (row.get("workspace_outcome") or {}).get("action_command") or row[
                        "workspace_context"
                    ].get("selected_pending_action")
                if command is not None and self.workspace_actions is not None:
                    self.workspace_actions.authorize(
                        self.principal,
                        command["operation"],
                        command["arguments"],
                        row["workspace_outcome"]["action_receipt"],
                    )
                elif command is None:
                    if self.application is None:
                        raise PermissionError("Shared Ask publication requires its configured host")
                    native_id = (row.get("workspace_outcome") or {}).get(
                        "conversation_id"
                    ) or "product-ask:" + row["product_ask_request_id"]
                    result = self.application.read(self.principal, native_id)
                    if (
                        result.status >= 400
                        or result.payload.get("saved_reply_unavailable")
                        or _workspace_reply_text(self._workspace_projection(result.payload))
                        != reply.reply_text
                    ):
                        raise PermissionError(
                            "Shared Ask reply is no longer the authorized projection"
                        )
            else:
                ask = self.questions.read(self.principal, row["product_ask_request_id"])
                answer = self.questions.answer(self.principal, ask)
                if (
                    answer is None
                    or answer.rendered_text.replace("\r\n", "\n").replace("\r", "\n")
                    != reply.reply_text
                ):
                    raise PermissionError("Legacy Ask reply is no longer the authorized projection")
        receipt = (
            self.delivery.publish_reply(reply)
            if self.delivery is not None
            else self.publisher.publish_output_confirmed(
                NormalizationOutputV1(
                    stream_name=WHATSAPP_ACK_TOPIC_V1,
                    kind=NormalizationOutputKindV1.CONTROL,
                    message_key=reply.reply_id,
                    payload=reply.model_dump_json().encode(),
                ),
                partition_key=_chat_partition_key(message),
            )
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
