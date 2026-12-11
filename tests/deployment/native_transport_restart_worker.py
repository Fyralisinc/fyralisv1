"""Owned process used by the explicit native transport/restart qualification only."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import psycopg
from confluent_kafka import Consumer, TopicPartition

from fyralis.app.database_access import bind_tenant_session
from fyralis.connectors.jira import normalize_jira_raw_page_v1
from fyralis.connectors.runtime import (
    RawDeliveryV1,
    RawObjectIntegrityError,
    RawObjectMissing,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.ingestion import IngestionCoordinator, NormalizedDeliveryV1
from tests.connectors.test_jira_normalization_delivery import NOW, _authority, _versions
from tests.ingestion.test_coordinator_postgres import _descriptor


def write(path: str, value: dict) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
        json.dump(value, output, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())


def main() -> int:
    value = json.loads(Path(sys.argv[1]).read_text())
    assert value["broker"].startswith("127.0.0.1:")
    assert value["objects"]["endpoint_url"].startswith("http://127.0.0.1:")
    assert value["database"]["host"] == "127.0.0.1"
    consumer = Consumer(
        {
            "bootstrap.servers": value["broker"],
            "group.id": value["group"],
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "allow.auto.create.topics": False,
            "session.timeout.ms": 6000,
            "heartbeat.interval.ms": 1000,
        }
    )
    objects = S3RawObjectStore(S3RawObjectStoreConfig(**value["objects"]))
    try:
        consumer.subscribe([value["topic"]])
        deadline = time.monotonic() + 35
        message = None
        while message is None and time.monotonic() < deadline:
            message = consumer.poll(0.2)
        assert message is not None and message.error() is None
        assert message.topic() == value["topic"] and message.partition() == message.offset() == 0
        raw_delivery = RawDeliveryV1.model_validate_json(value["raw_delivery"], strict=True)
        raw = deserialize_raw_capture_message_v1(raw_delivery.message)
        try:
            body = objects.read_verified(raw.object_key, expected_digest=raw.object_content_digest)
        except (RawObjectMissing, RawObjectIntegrityError) as error:
            write(
                value["receipt"],
                {
                    "status": "raw_custody_rejected",
                    "error": type(error).__name__,
                    "correction": "Restore the exact retained raw object and digest, then retry this unacknowledged delivery.",
                    "acknowledged": False,
                },
            )
            return 3
        (output,) = normalize_jira_raw_page_v1(
            raw,
            raw_page=body,
            delivery=raw_delivery,
            authority=_authority(),
            producer_versions=_versions(),
            normalized_at=NOW,
        )
        assert output.payload == message.value()
        assert hashlib.sha256(message.value()).hexdigest() == value["normalized_digest"]

        def connect():
            c = psycopg.connect(**value["database"], connect_timeout=5)
            bind_tenant_session(c, "tenant-synthetic")
            return c

        with connect() as c:
            assert c.execute(
                "SELECT rolsuper,rolbypassrls,rolinherit FROM pg_roles WHERE rolname=current_user"
            ).fetchone() == (False, False, False)
            assert c.execute(
                "SELECT pg_get_userbyid(relowner)=current_user FROM pg_class WHERE oid='evidence.items'::regclass"
            ).fetchone() == (False,)
        coordinator = IngestionCoordinator(
            connect, EvidenceLedger(connect, clock=FrozenClock(NOW)), clock=lambda: NOW
        )
        delivery = NormalizedDeliveryV1(
            cluster_id=value["logical_cluster_id"],
            stream_name=message.topic(),
            partition=message.partition(),
            offset=message.offset(),
            envelope_bytes=message.value(),
        )
        outcome = coordinator.coordinate_jira_v1(
            delivery, authority=_authority(), active_descriptor=_descriptor()
        )
        assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        record = {
            "status": "canonical_committed",
            "outcome": outcome.model_dump(mode="json"),
            "position": [message.topic(), message.partition(), message.offset()],
            "body_digest": hashlib.sha256(body).hexdigest(),
            "acknowledged": False,
        }
        if value["mode"] == "hold_before_ack":
            write(value["receipt"], record)
            print("CANONICAL_COMMITTED_BEFORE_ACK", flush=True)
            # Parent kills only this owned process after independently verifying durability.
            sys.stdin.buffer.read(1)
            raise AssertionError("owned crash probe must be terminated before acknowledgment")
        assert value["mode"] == "recover_and_ack"
        result = consumer.commit(
            offsets=[TopicPartition(message.topic(), message.partition(), message.offset() + 1)],
            asynchronous=False,
        )
        assert len(result) == 1 and result[0].offset == 1 and result[0].error is None
        record.update(acknowledged=True, next_offset=1)
        write(value["receipt"], record)
        return 0
    finally:
        objects.close()
        consumer.close()


if __name__ == "__main__":
    raise SystemExit(main())
