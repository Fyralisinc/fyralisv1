"""Broker custody is staged delivery; exact physical sent evidence stays native edge-owned."""

import hashlib
import json
from datetime import datetime
from typing import Any

from fyralis.app.whatsapp_gateway import WHATSAPP_ACK_TOPIC_V1, WhatsAppGatewayReplyV1
from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkOutcomeV1
from fyralis.connectors import NormalizationOutputKindV1, NormalizationOutputV1
from fyralis.gateway.contracts.channel import DeliveryEvidence, RenderPlan


class WhatsAppTransport:
    def __init__(self, store: Any, publisher: Any) -> None:
        self.store, self.publisher = store, publisher

    def deliver(self, plan: RenderPlan) -> DeliveryEvidence:
        schema = json.loads(plan.payload).get("schema_version")
        reply = (
            WhatsAppGatewayReplyV1.model_validate_json(plan.payload, strict=True)
            if schema == "whatsapp-gateway-reply-v1"
            else WhatsAppWorkOutcomeV1.model_validate_json(plan.payload, strict=True)
        )
        if (
            reply.reply_id != plan.response_id
            or reply.chat_jid != plan.destination
            or hashlib.sha256(plan.payload).hexdigest() != plan.payload_sha256
        ):
            raise ValueError("Delivery plan differs from retained native reply bytes")
        partition_key = hashlib.sha256(
            "\0".join(
                (
                    "fyralis-whatsapp-chat-v1",
                    reply.tenant_id,
                    reply.installation_id,
                    str(reply.installation_generation),
                    reply.chat_jid,
                )
            ).encode()
        ).hexdigest()
        output = NormalizationOutputV1(
            stream_name=WHATSAPP_ACK_TOPIC_V1,
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=reply.reply_id,
            payload=plan.payload,
        )
        receipt = self.publisher.publish_output_confirmed(output, partition_key=partition_key)
        return DeliveryEvidence(
            plan.installation,
            plan.response_id,
            plan.destination,
            plan.payload_sha256,
            "broker_confirmed",
            "broker_custody",
            receipt.model_dump_json(),
        )

    def verify_delivery(
        self, plan: RenderPlan, evidence: DeliveryEvidence, cutoff: datetime
    ) -> bool:
        if evidence.state != "sent" or evidence.assurance != "native_edge_sent":
            return False
        if evidence.native_receipt_reference != "whatsapp-edge:" + plan.response_id:
            return False
        with self.store._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT set_config('fyralis.tenant_id',%s,true)", (plan.installation.tenant_id,)
            )
            return bool(
                self.store.confirmed_delivery_before(connection, json.loads(plan.payload), cutoff)
            )
