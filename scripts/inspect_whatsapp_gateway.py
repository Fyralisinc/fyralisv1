from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
from datetime import UTC, datetime
from typing import Any

import boto3  # type: ignore[import-untyped]
import psycopg
from confluent_kafka import Consumer, TopicPartition

RAW_TOPIC = "fyralis.v1.raw.whatsapp"
CONTROL_TOPIC = "fyralis.v1.control.whatsapp"
DLQ_TOPIC = "fyralis.v1.dlq.whatsapp"


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def parse_since(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("--since must include a UTC offset")
    return parsed.astimezone(UTC)


def _fingerprint(value: str, run_id: str) -> str:
    return hmac.new(run_id.encode(), value.encode(), hashlib.sha256).hexdigest()[:16]


def database(since: datetime, run_id: str, text_token: str | None) -> list[dict[str, Any]]:
    tenant = required("FYRALIS_TENANT_ID")
    installation = required("FYRALIS_WHATSAPP_INSTALLATION_ID")
    generation = int(os.environ.get("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", "1"))
    with psycopg.connect(required("FYRALIS_DATABASE_URL")) as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, false)", (tenant,))
        rows = connection.execute(
            """
            SELECT message.event_id,message.message_kind,message.received_at,message.status,
                   message.inbound_topic,message.inbound_partition,message.inbound_offset,
                   message.acknowledgement_topic,message.acknowledgement_partition,
                   message.acknowledgement_offset,message.inbound_payload,
                   message.admission_mode,message.from_me,message.paired_account_digest,
                   message.sender_identity_digest,delivery.state,delivery.provider_message_id,
                   question.status,question.command_disposition,
                   question.product_ask_request_id,question.reply_topic,
                   question.reply_partition,question.reply_offset,question.reply_payload,
                   ask.status,ask.answer
            FROM connector_runtime.whatsapp_gateway_messages message
            LEFT JOIN connector_runtime.whatsapp_gateway_ack_deliveries delivery
              ON delivery.tenant_id=message.tenant_id
             AND delivery.installation_id=message.installation_id
             AND delivery.installation_generation=message.installation_generation
             AND delivery.event_id=message.event_id
            LEFT JOIN connector_runtime.whatsapp_product_questions question
              ON question.tenant_id=message.tenant_id
             AND question.installation_id=message.installation_id
             AND question.installation_generation=message.installation_generation
             AND question.event_id=message.event_id
            LEFT JOIN semantic_runs.product_ask_requests ask
              ON ask.tenant_id=question.tenant_id
             AND ask.request_id=question.product_ask_request_id
            WHERE message.tenant_id=%s AND message.installation_id=%s
              AND message.installation_generation=%s AND message.received_at >= %s
            ORDER BY message.received_at,message.event_id
            """,
            (tenant, installation, generation, since),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        payload = row[10]
        media = payload.get("media") if isinstance(payload, dict) else None
        answer = row[25] if isinstance(row[25], dict) else {}
        question = (
            {
                "link_state": row[17],
                "command_disposition": row[18],
                "product_ask_request_id": row[19],
                "product_ask_state": row[24],
                "reply_kind": (row[23].get("reply_kind") if isinstance(row[23], dict) else None),
                "semantic_calls": answer.get("semantic_calls"),
                "searches": answer.get("searches"),
            }
            if row[17] is not None
            else None
        )
        result.append(
            {
                "event_id": row[0],
                "kind": row[1],
                "received_at": row[2].isoformat(),
                "core_state": row[3],
                "question": question,
                "admission": {
                    "mode": row[11],
                    "from_me": row[12],
                    "sender_fingerprint": _fingerprint(str(row[14]), run_id),
                    "paired_fingerprint": _fingerprint(str(row[13]), run_id),
                    "different_sender": row[13] != row[14],
                },
                "text_token_match": (
                    payload.get("text") == text_token
                    if text_token is not None and isinstance(payload, dict) and row[1] == "text"
                    else None
                ),
                "media": (
                    {
                        "byte_count": media.get("byte_count"),
                        "sha256": media.get("sha256"),
                        "mime_type": media.get("mime_type"),
                    }
                    if isinstance(media, dict)
                    else None
                ),
                "kafka": {
                    "raw": {"topic": row[4], "partition": row[5], "offset": row[6]},
                    "control": {
                        "topic": row[20] or row[7],
                        "partition": row[21] if row[20] is not None else row[8],
                        "offset": row[22] if row[20] is not None else row[9],
                    },
                },
                "provider_delivery": {
                    "state": row[15],
                    "provider_message_id_present": isinstance(row[16], str) and bool(row[16]),
                },
                "_object_key": media.get("object_key") if isinstance(media, dict) else None,
            }
        )
    return result


def object_matches(rows: list[dict[str, Any]]) -> None:
    client = boto3.client(
        "s3",
        endpoint_url=os.environ.get("FYRALIS_WHATSAPP_S3_ENDPOINT") or None,
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )
    bucket = required("FYRALIS_WHATSAPP_S3_BUCKET")
    for row in rows:
        key = row.pop("_object_key")
        media = row["media"]
        if key is None or media is None:
            row["object_head_match"] = None
            continue
        head = client.head_object(Bucket=bucket, Key=key)
        row["object_head_match"] = (
            head.get("ContentLength") == media["byte_count"]
            and head.get("Metadata", {}).get("sha256") == media["sha256"]
            and head.get("ContentType") == media["mime_type"]
        )


def kafka_config() -> dict[str, Any]:
    config: dict[str, Any] = {
        "bootstrap.servers": required("FYRALIS_KAFKA_BOOTSTRAP_SERVERS"),
        "group.id": f"fyralis-whatsapp-redacted-inspect-{os.getpid()}",
        "enable.auto.commit": False,
    }
    protocol = os.environ.get("FYRALIS_KAFKA_SECURITY_PROTOCOL", "PLAINTEXT")
    config["security.protocol"] = protocol
    if protocol.startswith("SASL"):
        config.update(
            {
                "sasl.mechanism": os.environ.get("FYRALIS_KAFKA_SASL_MECHANISM", "PLAIN"),
                "sasl.username": required("FYRALIS_KAFKA_SASL_USERNAME"),
                "sasl.password": required("FYRALIS_KAFKA_SASL_PASSWORD"),
            }
        )
    return config


def exact_kafka_matches(rows: list[dict[str, Any]]) -> None:
    consumer = Consumer(kafka_config())
    try:
        for row in rows:
            checks: dict[str, bool] = {}
            for label in ("raw", "control"):
                position = row["kafka"][label]
                if position["topic"] is None:
                    checks[f"{label}_event_match"] = False
                    continue
                partition = TopicPartition(
                    position["topic"], int(position["partition"]), int(position["offset"])
                )
                consumer.assign([partition])
                message = consumer.poll(5)
                encoded = message.value() if message is not None else None
                decoded = (
                    json.loads(encoded)
                    if message is not None and message.error() is None and encoded
                    else {}
                )
                checks[f"{label}_event_match"] = decoded.get("event_id") == row["event_id"]
                if label == "raw":
                    checks["raw_kind_match"] = decoded.get("message_kind") == row["kind"]
                else:
                    if row["question"] is not None:
                        expected = hashlib.sha256(
                            b"fyralis-whatsapp-reply-v1\x00" + row["event_id"].encode()
                        ).hexdigest()
                        checks["control_reply_identity_match"] = (
                            decoded.get("schema_version") == "whatsapp-gateway-reply-v1"
                            and decoded.get("reply_id") == expected
                            and decoded.get("product_ask_request_id")
                            == row["question"]["product_ask_request_id"]
                        )
                    else:
                        expected = hashlib.sha256(
                            b"fyralis-whatsapp-ack-v1\x00" + row["event_id"].encode()
                        ).hexdigest()
                        checks["control_ack_identity_match"] = (
                            decoded.get("acknowledgement_id") == expected
                        )
            row["kafka_exact_match"] = checks
    finally:
        consumer.close()


def dlq_total() -> int:
    consumer = Consumer(kafka_config())
    try:
        metadata = consumer.list_topics(DLQ_TOPIC, timeout=5)
        topic = metadata.topics[DLQ_TOPIC]
        total = 0
        for partition in topic.partitions:
            low, high = consumer.get_watermark_offsets(
                TopicPartition(DLQ_TOPIC, partition), timeout=5, cached=False
            )
            total += high - low
        return total
    finally:
        consumer.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Emit a run-correlated, identity-redacted WhatsApp custody proof"
    )
    parser.add_argument("--since", required=True, type=parse_since)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--text-token")
    parser.add_argument("--expected-count", type=int, default=4)
    parser.add_argument("--dlq-baseline", type=int, required=True)
    args = parser.parse_args()
    if not 1 <= args.expected_count <= 100:
        raise ValueError("--expected-count must be between 1 and 100")
    rows = database(args.since, args.run_id, args.text_token)
    object_matches(rows)
    exact_kafka_matches(rows)
    current_dlq = dlq_total()
    print(
        json.dumps(
            {
                "schema_version": "whatsapp-external-live-proof-v1",
                "run_id": args.run_id,
                "since": args.since.isoformat(),
                "expected_count": args.expected_count,
                "observed_count": len(rows),
                "dlq": {
                    "baseline": args.dlq_baseline,
                    "current": current_dlq,
                    "unchanged": current_dlq == args.dlq_baseline,
                },
                "events": rows,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
