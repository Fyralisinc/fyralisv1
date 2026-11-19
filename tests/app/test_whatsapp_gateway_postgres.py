from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayStoreV1,
    acknowledgement_for_message_v1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)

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
