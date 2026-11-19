from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import boto3  # type: ignore[import-untyped]
import psycopg
from confluent_kafka import Consumer

from fyralis.app.whatsapp_gateway import decoded_database_message_v1


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required")
    return value


def database(limit: int) -> list[dict[str, Any]]:
    tenant = required("FYRALIS_TENANT_ID")
    installation = required("FYRALIS_WHATSAPP_INSTALLATION_ID")
    generation = int(os.environ.get("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", "1"))
    with psycopg.connect(required("FYRALIS_DATABASE_URL")) as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, false)", (tenant,))
        rows = connection.execute(
            """
            SELECT event_id,message_kind,received_at,status,inbound_payload,
                   acknowledgement_payload,inbound_topic,inbound_partition,inbound_offset,
                   acknowledgement_topic,acknowledgement_partition,acknowledgement_offset
            FROM connector_runtime.whatsapp_gateway_messages
            WHERE tenant_id=%s AND installation_id=%s AND installation_generation=%s
            ORDER BY received_at DESC,event_id DESC LIMIT %s
            """,
            (tenant, installation, generation, limit),
        ).fetchall()
    return [decoded_database_message_v1(row) for row in rows]


def objects(limit: int) -> list[dict[str, Any]]:
    tenant = quote(required("FYRALIS_TENANT_ID"), safe="~()*!.'-")
    installation = quote(required("FYRALIS_WHATSAPP_INSTALLATION_ID"), safe="~()*!.'-")
    generation = int(os.environ.get("FYRALIS_WHATSAPP_INSTALLATION_GENERATION", "1"))
    bucket = required("FYRALIS_WHATSAPP_S3_BUCKET")
    client = boto3.client(
        "s3",
        endpoint_url=os.environ.get("FYRALIS_WHATSAPP_S3_ENDPOINT") or None,
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )
    prefix = f"whatsapp/v1/{tenant}/{installation}/generation-{generation}/"
    response = client.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=limit)
    result = []
    for item in response.get("Contents", []):
        head = client.head_object(Bucket=bucket, Key=item["Key"])
        result.append(
            {
                "key": item["Key"],
                "bytes": item["Size"],
                "sha256": head.get("Metadata", {}).get("sha256"),
                "content_type": head.get("ContentType"),
            }
        )
    return result


def kafka(limit: int) -> list[dict[str, Any]]:
    tenant = required("FYRALIS_TENANT_ID")
    installation = required("FYRALIS_WHATSAPP_INSTALLATION_ID")
    config: dict[str, Any] = {
        "bootstrap.servers": required("FYRALIS_KAFKA_BOOTSTRAP_SERVERS"),
        "group.id": f"fyralis-whatsapp-inspect-{uuid4().hex}",
        "auto.offset.reset": "earliest",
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
    consumer = Consumer(config)
    consumer.subscribe(["fyralis.v1.raw.whatsapp", "fyralis.v1.control.whatsapp"])
    result: list[dict[str, Any]] = []
    deadline = time.monotonic() + 5
    try:
        while len(result) < limit and time.monotonic() < deadline:
            message = consumer.poll(0.5)
            if message is None or message.error() is not None or message.value() is None:
                continue
            value = json.loads(message.value())
            if value.get("tenant_id") != tenant or value.get("installation_id") != installation:
                continue
            result.append(
                {
                    "topic": message.topic(),
                    "partition": message.partition(),
                    "offset": message.offset(),
                    "value": value,
                }
            )
    finally:
        consumer.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    if not 1 <= args.limit <= 1_000:
        raise ValueError("limit must be between 1 and 1000")
    print(
        json.dumps(
            {"database": database(args.limit), "object_storage": objects(args.limit),
             "kafka": kafka(args.limit)},
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
