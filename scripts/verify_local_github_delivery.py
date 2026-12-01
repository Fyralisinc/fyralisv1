"""Audit the current local GitHub generation without printing source content or credentials."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path

import psycopg
from confluent_kafka import Consumer, TopicPartition

from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import _object_configuration
from fyralis.connectors.runtime import RawCustodyReceiptV3, S3RawObjectStore


def main() -> None:
    runtime = load_source_onboarding_runtime_config_v1(
        Path(os.environ["FYRALIS_SOURCE_ONBOARDING_CONFIG"])
    )
    assert runtime.github is not None and runtime.github.policy is not None
    policy = runtime.github.policy
    with psycopg.connect(os.environ["FYRALIS_DATABASE_URL"]) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        current = connection.execute(
            """SELECT installation_generation,snapshot
               FROM connector_runtime.source_connection_snapshots
               WHERE tenant_id=%s AND connector_installation_id=%s
               ORDER BY installation_generation DESC LIMIT 1""",
            (policy.tenant_id, policy.connector_installation_id),
        ).fetchone()
        assert current is not None
        generation, snapshot = current
        assert snapshot["state"] in {"active", "healthy"}
        rows = connection.execute(
            """SELECT receipt_payload FROM connector_runtime.raw_capture_attempts
               WHERE tenant_id=%s AND connector_installation_id=%s AND installation_generation=%s
               AND status='complete' ORDER BY capture_id""",
            (policy.tenant_id, policy.connector_installation_id, generation),
        ).fetchall()
        normalized = connection.execute(
            """SELECT stream_name,partition_id,offset_id,normalized_wire_digest,outcome,
                      raw_lineage,evidence_id
               FROM ingestion.normalized_delivery_receipts WHERE tenant_id=%s""",
            (policy.tenant_id,),
        ).fetchall()
        capture_offsets = {
            (
                r[0]["broker_receipt"]["stream_name"],
                r[0]["broker_receipt"]["partition"],
                r[0]["broker_receipt"]["offset"],
            )
            for r in rows
        }
        generation_normalized = [
            r
            for r in normalized
            if (r[5]["raw_topic"], r[5]["partition"], r[5]["offset"]) in capture_offsets
        ]
        assert generation_normalized
        generation_evidence_ids = {r[6] for r in generation_normalized}
        canonical_row = connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s AND evidence_id=ANY(%s)",
            (policy.tenant_id, list(generation_evidence_ids)),
        ).fetchone()
        assert canonical_row is not None and canonical_row[0] == len(generation_evidence_ids)
        evidence_row = connection.execute(
            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
            (policy.tenant_id, policy.source_instance_id),
        ).fetchone()
        assert evidence_row is not None
        evidence = evidence_row[0]
        append_row = connection.execute(
            "SELECT count(*) FROM evidence.append_receipts WHERE tenant_id=%s", (policy.tenant_id,)
        ).fetchone()
        assert append_row is not None
        appends = append_row[0]
        incomplete_row = connection.execute(
            """SELECT count(*) FROM connector_runtime.ingestion_resources
               WHERE tenant_id=%s AND connector_installation_id=%s AND installation_generation=%s
               AND lane='backfill' AND NOT cycle_complete""",
            (policy.tenant_id, policy.connector_installation_id, generation),
        ).fetchone()
        assert incomplete_row is not None
        incomplete = incomplete_row[0]
    objects = S3RawObjectStore(_object_configuration(dict(os.environ)))
    consumer = Consumer(
        {
            "bootstrap.servers": os.environ["FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"],
            "group.id": "github-audit-" + uuid.uuid4().hex,
            "enable.auto.commit": False,
        }
    )

    def read_digest(topic: str, partition: int, offset: int) -> str:
        consumer.assign([TopicPartition(topic, partition, offset)])
        message = consumer.poll(15)
        assert message is not None and message.error() is None
        assert message.offset() == offset and message.partition() == partition
        payload = message.value()
        assert payload is not None
        return hashlib.sha256(payload).hexdigest()

    try:
        for row in rows:
            receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(row[0]), strict=True)
            raw = objects.read(receipt.object_receipt.object_key)
            assert hashlib.sha256(raw).hexdigest() == receipt.page_digest
            broker = receipt.broker_receipt
            assert (
                read_digest(broker.stream_name, broker.partition, broker.offset)
                == receipt.raw_message_digest
            )
        for topic, partition, offset, digest, outcome, _lineage, _evidence in normalized:
            assert read_digest(topic, partition, offset) == digest
            assert outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    finally:
        consumer.close()
        objects.close()
    assert rows and normalized and evidence and evidence == appends
    print(
        json.dumps(
            {
                "generation": generation,
                "lifecycle_state": snapshot["state"],
                "completed_captures_verified": len(rows),
                "s3_digest_checks": len(rows),
                "raw_kafka_digest_checks": len(rows),
                "normalized_kafka_digest_checks": len(normalized),
                "generation_normalized_deliveries": len(generation_normalized),
                "generation_canonical_evidence_items": len(generation_evidence_ids),
                "evidence_items": evidence,
                "append_receipts": appends,
                "incomplete_backfill_resources": incomplete,
                "quarantined_deliveries": 0,
                "canonical_outcome": "EVIDENCE_STORED_PENDING_GROUNDING",
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
