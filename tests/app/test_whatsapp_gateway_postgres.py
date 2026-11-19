from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import psycopg
import pytest

from fyralis.answering import QuestionRequest
from fyralis.answering.product_requests import PostgresProductRequests
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayStoreV1,
    acknowledgement_for_message_v1,
    parse_whatsapp_ask_command_v1,
)
from fyralis.app.whatsapp_questions import (
    WhatsAppQuestionBridgeV1,
    WhatsAppQuestionStoreV1,
    WhatsAppQuestionWorkerV1,
    final_reply_for_message_v1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.semantic_loop import SemanticExecutionConfig

pytestmark = pytest.mark.skipif(
    os.environ.get("FYRALIS_WHATSAPP_POSTGRES_INTEGRATION") != "1",
    reason="set FYRALIS_WHATSAPP_POSTGRES_INTEGRATION=1 with the migrated local database",
)


def test_semantic_duplicate_survives_new_kafka_offset_and_pending_ack_restart() -> None:
    database_url = os.environ["FYRALIS_DATABASE_URL"]
    tenant = f"whatsapp-store-test-{uuid4().hex}"
    message = WhatsAppGatewayInboundV1(
        event_id="a" * 64,
        tenant_id=tenant,
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-1",
        chat_jid="15550000001@s.whatsapp.net",
        sender_jid="15550000001@s.whatsapp.net",
        admission_mode="company",
        from_me=False,
        paired_account_digest="b" * 64,
        sender_identity_digest="c" * 64,
        received_at=datetime(2026, 11, 19, tzinfo=UTC),
        message_kind="text",
        text="restart-safe",
    )
    wire = message.model_dump_json().encode()
    store = WhatsAppGatewayStoreV1(lambda: psycopg.connect(database_url), tenant_id=tenant)
    try:
        first = RawDeliveryV1(
            stream_name="fyralis.v1.raw.whatsapp", partition=0, offset=1, message=wire
        )
        assert store.prepare(message, first) == (None, False)
        acknowledgement = acknowledgement_for_message_v1(
            message, now=datetime(2026, 11, 19, tzinfo=UTC)
        )
        store.stage_acknowledgement(message, acknowledgement)

        replay = first.model_copy(update={"offset": 99})
        pending, published = store.prepare(message, replay)
        assert pending == acknowledgement and published is False

        store.record_acknowledgement(
            message,
            acknowledgement,
            NormalizationPublishReceiptV1(
                stream_name=WHATSAPP_ACK_TOPIC_V1,
                partition=2,
                offset=8,
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=acknowledgement.acknowledgement_id,
                message_digest="d" * 64,
            ),
        )
        completed, published = store.prepare(message, replay.model_copy(update={"offset": 100}))
        assert completed == acknowledgement and published is True

        changed = message.model_copy(update={"text": "changed"})
        with pytest.raises(ValueError, match="duplicate differs"):
            store.prepare(
                changed,
                replay.model_copy(
                    update={"offset": 101, "message": changed.model_dump_json().encode()}
                ),
            )
    finally:
        with psycopg.connect(database_url) as connection, connection.transaction():
            connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
            connection.execute(
                "DELETE FROM connector_runtime.whatsapp_gateway_messages WHERE tenant_id=%s",
                (tenant,),
            )


def test_question_link_product_request_outbox_and_replay_are_one_durable_flow() -> None:
    database_url = os.environ["FYRALIS_DATABASE_URL"]
    tenant = f"whatsapp-question-test-{uuid4().hex}"
    principal = PrincipalContext(
        tenant_id=TenantId(tenant),
        principal_id=PrincipalId("whatsapp-reader"),
        policy_version=1,
    )
    inbound = WhatsAppGatewayInboundV1(
        event_id="e" * 64,
        tenant_id=tenant,
        installation_id="company-whatsapp",
        installation_generation=1,
        provider_message_id="provider-question-1",
        chat_jid="15550000002@s.whatsapp.net",
        sender_jid="15550000002@s.whatsapp.net",
        admission_mode="bot",
        from_me=False,
        paired_account_digest="b" * 64,
        sender_identity_digest="c" * 64,
        received_at=datetime(2026, 11, 19, tzinfo=UTC),
        message_kind="text",
        text="@ask-fyralis What is blocking F-77?",
    )
    wire = inbound.model_dump_json().encode()
    first = RawDeliveryV1(
        stream_name="fyralis.v1.raw.whatsapp", partition=0, offset=10, message=wire
    )

    def connect() -> Any:
        return psycopg.connect(database_url)

    gateway_store = WhatsAppGatewayStoreV1(connect, tenant_id=tenant)
    question_store = WhatsAppQuestionStoreV1(
        connect,
        tenant_id=tenant,
        installation_id="company-whatsapp",
        installation_generation=1,
    )
    product_store = PostgresProductRequests(connect)

    class Questions:
        def __init__(self) -> None:
            self.submissions = 0

        def request(self, value: PrincipalContext, **fields: Any) -> QuestionRequest:
            return QuestionRequest(
                tenant_id=value.tenant_id,
                principal=value,
                question_run_id=RunId(fields["request_id"]),
                question=fields["question"],
                config=SemanticExecutionConfig(
                    provider_id="provider-free-test",
                    model_version="fixture-v1",
                    product_question=True,
                ),
            )

        def submit(self, request: QuestionRequest, *, body_digest: str) -> Any:
            self.submissions += 1
            return product_store.submit(request, body_digest, None)

    class Publisher:
        def publish_output_confirmed(self, output: Any, *, partition_key: str) -> Any:
            return NormalizationPublishReceiptV1(
                stream_name=output.stream_name,
                partition=3,
                offset=12,
                kind=output.kind,
                message_key=output.message_key,
                message_digest=hashlib.sha256(output.payload).hexdigest(),
            )

    questions = Questions()
    bridge = WhatsAppQuestionBridgeV1(
        question_store, questions, principal, clock=lambda: datetime(2026, 11, 19, tzinfo=UTC)
    )
    try:
        assert gateway_store.prepare(inbound, first) == (None, False)
        command = parse_whatsapp_ask_command_v1(inbound.text or "")
        bridge.accept(inbound, first, command)
        replay = first.model_copy(update={"offset": 99})
        assert gateway_store.prepare(inbound, replay) == (None, False)
        bridge.accept(inbound, replay, command)
        assert questions.submissions == 1

        row = product_store.read(principal, "whatsapp-ask:" + inbound.event_id)
        assert row["status"] == "pending"
        reply = final_reply_for_message_v1(
            inbound,
            request_id=row["request_id"],
            kind="answer",
            text="F-77 is blocked [1]\nCoverage: authorized.",
            now=datetime(2026, 11, 19, tzinfo=UTC),
        )
        question_store.stage_reply(inbound, reply)
        work = question_store.claim(owner="postgres-test", limit=1)[0]
        worker = WhatsAppQuestionWorkerV1(
            question_store,
            questions,
            Publisher(),
            principal,
            clock=lambda: datetime(2026, 11, 19, tzinfo=UTC),
            owner="postgres-test",
        )
        worker._publish(work)
        with connect() as connection:
            connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
            status = connection.execute(
                "SELECT status,reply_offset FROM connector_runtime.whatsapp_product_questions "
                "WHERE tenant_id=%s AND event_id=%s",
                (tenant, inbound.event_id),
            ).fetchone()
        assert status == ("reply_published", 12)
    finally:
        with connect() as connection, connection.transaction():
            connection.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (tenant,))
            connection.execute(
                "DELETE FROM connector_runtime.whatsapp_product_questions WHERE tenant_id=%s",
                (tenant,),
            )
            connection.execute(
                "DELETE FROM semantic_runs.product_ask_requests WHERE tenant_id=%s", (tenant,)
            )
            connection.execute(
                "DELETE FROM connector_runtime.whatsapp_gateway_messages WHERE tenant_id=%s",
                (tenant,),
            )
