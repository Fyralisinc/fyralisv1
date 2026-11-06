"""Replay one live Notion tenant from raw Kafka custody into canonical Evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Consumer
from psycopg import Connection

from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.connectors import (
    DurableDeliveryReceiptV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message,
)
from fyralis.foundation import SystemClock

RAW_TOPIC = "fyralis.v1.raw.notion"


def _required(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} is required")
    return value


class _TenantConsumer:
    def __init__(self, tenant_id: str) -> None:
        self._tenant_id = tenant_id
        self._consumer = Consumer(
            {
                "bootstrap.servers": "127.0.0.1:9092",
                "group.id": f"notion-live-aggregate-{uuid.uuid4().hex}",
                "client.id": f"notion-live-aggregate-{uuid.uuid4().hex[:8]}",
                "security.protocol": "PLAINTEXT",
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
                "auto.offset.reset": "earliest",
                "allow.auto.create.topics": False,
                "partition.assignment.strategy": "cooperative-sticky",
                "max.poll.interval.ms": 3_600_000,
            }
        )
        self._consumer.subscribe([RAW_TOPIC])
        self._pending: tuple[Any, RawDeliveryV1] | None = None
        self.skipped_foreign = 0

    def poll(self) -> RawDeliveryV1 | None:
        if self._pending is not None:
            raise RuntimeError("Notion aggregate delivery was polled before acknowledgement")
        while True:
            message = self._consumer.poll(1)
            if message is None:
                return None
            if message.error() is not None:
                raise RuntimeError("Kafka returned an aggregate replay error")
            payload = message.value()
            if not isinstance(payload, bytes):
                raise RuntimeError("Kafka returned a non-byte Notion delivery")
            decoded = deserialize_raw_capture_message(payload)
            if not isinstance(decoded, RawCaptureMessageV3):
                self._consumer.commit(message=message, asynchronous=False)
                self.skipped_foreign += 1
                continue
            if decoded.tenant_id != self._tenant_id:
                self._consumer.commit(message=message, asynchronous=False)
                self.skipped_foreign += 1
                continue
            topic = message.topic()
            partition = message.partition()
            offset = message.offset()
            if (
                not isinstance(topic, str)
                or not isinstance(partition, int)
                or not isinstance(offset, int)
            ):
                raise RuntimeError("Kafka returned invalid Notion delivery metadata")
            delivery = RawDeliveryV1(
                stream_name=topic,
                partition=partition,
                offset=offset,
                message=payload,
            )
            self._pending = (message, delivery)
            return delivery

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        if self._pending is None:
            raise RuntimeError("Notion aggregate acknowledgement has no pending delivery")
        message, delivery = self._pending
        if (
            receipt.stream_name != delivery.stream_name
            or receipt.partition != delivery.partition
            or receipt.offset != delivery.offset
            or receipt.message_digest != hashlib.sha256(delivery.message).hexdigest()
        ):
            raise RuntimeError("Notion aggregate acknowledgement does not match delivery")
        self._consumer.commit(message=message, asynchronous=False)
        self._pending = None

    def close(self) -> None:
        self._consumer.close()


def _connect_factory(database_url: str) -> Callable[[], Connection[Any]]:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    connect = _connect_factory(_required("FYRALIS_DATABASE_URL"))
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
            endpoint_url="http://127.0.0.1:9000",
            allow_insecure_http=True,
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            retention_class="native-notion-live",
        )
    )
    consumer = _TenantConsumer(args.tenant)
    worker = NotionAggregateWorker(
        consumer=consumer,
        installation_loader=PostgresNotionAcquisitionInstallationLoader(connect),
        capability=build_persisted_notion_aggregate_capability(
            connect, objects=objects, clock=SystemClock()
        ),
    )
    projected = not_ready = ignored = deliveries = empty_polls = 0
    while empty_polls < 10:
        outcome = worker.process_one()
        if outcome is None:
            empty_polls += 1
            continue
        empty_polls = 0
        deliveries += 1
        if outcome.status is NotionAggregateDeliveryStatusV1.PROJECTED:
            projected += outcome.projection_count
        elif outcome.status is NotionAggregateDeliveryStatusV1.NOT_READY:
            not_ready += 1
        else:
            ignored += 1
        if deliveries % 250 == 0:
            print(
                json.dumps(
                    {
                        "stage": "aggregate-replay",
                        "deliveries": deliveries,
                        "projected_documents": projected,
                    }
                ),
                flush=True,
            )
    receipt = {
        "schema_version": "notion-native-live-aggregate-v1",
        "completed_at": datetime.now(UTC).isoformat(),
        "deliveries": deliveries,
        "projected_documents": projected,
        "not_ready_triggers": not_ready,
        "ignored_deliveries": ignored,
        "foreign_deliveries_skipped": consumer.skipped_foreign,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, sort_keys=True))
    consumer.close()
    objects.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
