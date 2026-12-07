"""SQL stand-in for recorded edge sends; no handset or provider contact occurs.

Real PostgresCustody transition tests separately cover the production edge methods.
This helper supplies their resulting rows to provider-free conversation fixtures.
"""

import hashlib
import json
from typing import Any

from psycopg.types.json import Jsonb


def confirm_recorded_outputs(connect, publisher, *, state="sent", start=0) -> int:
    """Record existing exact core publications without upgrading retained edge states."""
    if state not in {"sent", "pending", "ambiguous"}:
        raise ValueError("Choose sent, pending or ambiguous fixture custody")
    recorded = 0
    for item in publisher.outputs[start:]:
        output = item[0] if isinstance(item, tuple) else item
        payload: dict[str, Any] = json.loads(output.payload)
        if payload.get("schema_version") not in {
            "whatsapp-gateway-reply-v1",
            "whatsapp-gateway-work-outcome-v1",
        }:
            continue
        scope = (
            payload["tenant_id"],
            payload["installation_id"],
            payload["installation_generation"],
        )
        reply_id = payload["reply_id"]
        with connect() as connection, connection.transaction():
            connection.execute("SELECT set_config('fyralis.tenant_id',%s,true)", (scope[0],))
            original = connection.execute(
                """SELECT inbound_payload,inbound_topic,inbound_partition,inbound_offset
                FROM connector_runtime.whatsapp_gateway_messages
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s AND event_id=%s""",
                (*scope, payload["event_id"]),
            ).fetchone()
            assert original is not None, "Fixture delivery requires its stored original ingress"
            inbound, raw_topic, raw_partition, raw_offset = original
            assert (inbound["provider_message_id"], inbound["chat_jid"]) == (
                payload["provider_message_id"],
                payload["chat_jid"],
            ), "Fixture delivery must use the exact originating chat/provider message"
            receipt = connection.execute(
                """SELECT reply_partition,reply_offset
                FROM connector_runtime.whatsapp_product_questions
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                  AND event_id=%s AND reply_payload=%s AND reply_published_at IS NOT NULL
                UNION ALL
                SELECT reply_partition,reply_offset
                FROM connector_runtime.whatsapp_workspace_outcomes
                WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
                  AND reply_id=%s AND reply_payload=%s AND published_at IS NOT NULL""",
                (*scope, payload["event_id"], Jsonb(payload), *scope, reply_id, Jsonb(payload)),
            ).fetchone()
            assert receipt is not None, "Fixture send requires an exact confirmed core publication"
            connection.execute(
                """INSERT INTO connector_runtime.whatsapp_gateway_sessions
                (tenant_id,installation_id,installation_generation,lifecycle_state,
                 encryption_key_id,paired_account_digest)
                VALUES (%s,%s,%s,'active','provider-free-fixture',%s) ON CONFLICT DO NOTHING""",
                (*scope, inbound["paired_account_digest"]),
            )
            connection.execute(
                """INSERT INTO connector_runtime.whatsapp_gateway_edge_inbox
                (tenant_id,installation_id,installation_generation,event_id,provider_message_id,
                 chat_jid,sender_jid,admission_mode,from_me,paired_account_digest,
                 sender_identity_digest,inbound_payload,state,raw_topic,raw_partition,raw_offset)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'published',%s,%s,%s)
                ON CONFLICT DO NOTHING""",
                (
                    *scope,
                    payload["event_id"],
                    inbound["provider_message_id"],
                    inbound["chat_jid"],
                    inbound["sender_jid"],
                    inbound["admission_mode"],
                    inbound["from_me"],
                    inbound["paired_account_digest"],
                    inbound["sender_identity_digest"],
                    Jsonb(inbound),
                    raw_topic,
                    raw_partition,
                    raw_offset,
                ),
            )
            provider_id = "provider-free-confirmed-" + reply_id if state == "sent" else None
            inserted = connection.execute(
                """INSERT INTO connector_runtime.whatsapp_gateway_ack_deliveries
                (tenant_id,installation_id,installation_generation,acknowledgement_id,event_id,
                 payload_digest,acknowledgement_payload,control_topic,control_partition,control_offset,
                 state,provider_message_id,sent_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                        CASE WHEN %s='sent' THEN clock_timestamp() ELSE NULL END)
                ON CONFLICT DO NOTHING RETURNING acknowledgement_id""",
                (
                    *scope,
                    reply_id,
                    payload["event_id"],
                    hashlib.sha256(output.payload).hexdigest(),
                    Jsonb(payload),
                    output.stream_name,
                    *receipt,
                    state,
                    provider_id,
                    state,
                ),
            ).fetchone()
            if inserted is not None:
                recorded += 1
                if state == "sent":
                    connection.execute(
                        """INSERT INTO connector_runtime.whatsapp_gateway_sent_provider_ids
                        (tenant_id,installation_id,installation_generation,provider_message_id,
                         acknowledgement_id,source) VALUES (%s,%s,%s,%s,%s,'durable')
                        ON CONFLICT DO NOTHING""",
                        (*scope, provider_id, reply_id),
                    )
    return recorded
