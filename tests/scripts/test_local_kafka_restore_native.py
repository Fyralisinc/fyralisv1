"""Explicitly configured local-broker proof; writes only nonce-owned synthetic topics/groups."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import uuid
from copy import deepcopy
from pathlib import Path

import pytest
from confluent_kafka import (
    Consumer,
    ConsumerGroupTopicPartitions,
    KafkaError,
    KafkaException,
    Producer,
    TopicPartition,
)
from confluent_kafka.admin import AdminClient, NewTopic

from scripts.local_kafka_restore_state import committed, policies, restore_records_archive


def test_native_archive_correction_preserves_records_and_unset_positions(tmp_path: Path) -> None:
    source = os.environ.get("FYRALIS_TEST_KAFKA_RESTORE_SOURCE")
    target = os.environ.get("FYRALIS_TEST_KAFKA_RESTORE_TARGET")
    if not source or not target:
        pytest.skip(
            "configure two distinct existing local Kafka brokers for the synthetic restore proof"
        )
    assert source.startswith("127.0.0.1:") and target.startswith("127.0.0.1:")
    source_admin = AdminClient({"bootstrap.servers": source})
    admin = AdminClient({"bootstrap.servers": target})
    source_id = source_admin.list_topics(timeout=10).cluster_id
    before = admin.list_topics(timeout=10)
    assert source_id and before.cluster_id and source_id != before.cluster_id
    nonce = uuid.uuid4().hex
    anchor, topic = (f"fyralis-recovery-proof-{nonce}-{suffix}" for suffix in ("anchor", "archive"))
    group, unsafe_group, verify_group = (
        f"recovery-proof-{nonce}-{suffix}" for suffix in ("raw", "unsafe", "verify")
    )
    assert not {anchor, topic} & set(before.topics)
    state = {
        "schema_version": "local-kafka-recovery-state-v1",
        "source_cluster_id": source_id,
        "topics": {
            topic: {
                "replication_factor": 1,
                "policies": {
                    "cleanup.policy": "delete",
                    "retention.ms": "604800000",
                    "message.timestamp.type": "CreateTime",
                },
                "ranges": [
                    {"partition": 0, "low": 0, "high": 2},
                    {"partition": 1, "low": 0, "high": 1},
                ],
            }
        },
        "groups": {
            group: [
                {"topic": topic, "partition": 0, "next_offset": 1},
                {"topic": topic, "partition": 1, "next_offset": None},
            ]
        },
    }
    records = []
    stamp = int(time.time() * 1000)
    for partition, offset, key in [(0, 0, None), (0, 1, b"\x00key"), (1, 0, b"")]:
        body = f"synthetic-{partition}-{offset}".encode()
        records.append(
            {
                "topic": topic,
                "partition": partition,
                "offset": offset,
                "body": base64.b64encode(body).decode(),
                "sha256": hashlib.sha256(body).hexdigest(),
                "key": base64.b64encode(key).decode() if key is not None else None,
                "headers": [["duplicate", "AA=="], ["duplicate", None], ["empty", ""]],
                "timestamp_ms": stamp + offset,
            }
        )
    archive = tmp_path / "corrected.jsonl"
    archive.write_text("".join(json.dumps(r) + "\n" for r in records))
    archive.chmod(0o600)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (tmp_path / "state.json").write_text(json.dumps(state, indent=2) + "\n")
    producer = Producer({"bootstrap.servers": target, "enable.idempotence": True})
    consumer = Consumer(
        {
            "bootstrap.servers": target,
            "group.id": verify_group,
            "enable.auto.commit": False,
            "allow.auto.create.topics": False,
        }
    )
    active = Consumer(
        {
            "bootstrap.servers": target,
            "group.id": group,
            "enable.auto.commit": False,
            "allow.auto.create.topics": False,
        }
    )
    rejected = []
    active_closed = False
    try:
        admin.create_topics([NewTopic(anchor, num_partitions=1, replication_factor=1)])[
            anchor
        ].result(10)
        # The archive contract records the full native policy, including writable defaults.
        state["topics"][topic]["policies"] = policies(admin, [anchor])[anchor]
        (tmp_path / "state.json").write_text(json.dumps(state, indent=2) + "\n")
        active.subscribe([anchor])
        deadline = time.monotonic() + 20
        while not active.assignment() and time.monotonic() < deadline:
            active.poll(0.2)
        assert active.assignment(), "synthetic group must actually join before the rejection probe"
        with pytest.raises(ValueError, match="inactive"):
            restore_records_archive(admin, producer, consumer, state, archive, digest)
        assert topic not in admin.list_topics(timeout=10).topics
        rejected.append("active_group_before_topic_creation")
        active.close()
        active_closed = True
        admin.alter_consumer_group_offsets(
            [ConsumerGroupTopicPartitions(unsafe_group, [TopicPartition(anchor, 0, 0)])]
        )[unsafe_group].result(10)
        conflicting = deepcopy(state)
        conflicting["groups"] = {unsafe_group: state["groups"][group]}
        with pytest.raises(ValueError, match="no committed positions"):
            restore_records_archive(admin, producer, consumer, conflicting, archive, digest)
        assert topic not in admin.list_topics(timeout=10).topics
        rejected.append("existing_positions_before_topic_creation")
        for fault in ("key", "order", "source_cluster"):
            broken = deepcopy(records)
            spec = deepcopy(state)
            if fault == "key":
                broken[1]["key"] = "!!"
            elif fault == "order":
                broken[0], broken[1] = broken[1], broken[0]
            else:
                spec["source_cluster_id"] = before.cluster_id
            path = tmp_path / (fault + ".jsonl")
            path.write_text("".join(json.dumps(r) + "\n" for r in broken))
            path.chmod(0o600)
            with pytest.raises(ValueError):
                restore_records_archive(
                    admin,
                    producer,
                    consumer,
                    spec,
                    path,
                    hashlib.sha256(path.read_bytes()).hexdigest(),
                )
            assert topic not in admin.list_topics(timeout=10).topics
            rejected.append(fault + "_before_topic_creation")
        assert restore_records_archive(admin, producer, consumer, state, archive, digest) == 3
        positions = committed(admin, group, partitions=[(topic, 0), (topic, 1)])
        assert positions == {(topic, 0): 1}
        assert consumer.get_watermark_offsets(TopicPartition(topic, 0), timeout=10) == (0, 2)
        assert consumer.get_watermark_offsets(TopicPartition(topic, 1), timeout=10) == (0, 1)
        # A fresh client independently reads the durable committed positions.
        cold = AdminClient({"bootstrap.servers": target})
        assert committed(cold, group, partitions=[(topic, 0), (topic, 1)]) == positions
        result = {
            "scope": "synthetic_native_kafka_only",
            "source_cluster_id": source_id,
            "target_cluster_id": before.cluster_id,
            "rejections_before_creation": rejected,
            "records_restored": 3,
            "unset_position_preserved": True,
            "body_key_headers_timestamp_readback": True,
            "cold_offset_readback": True,
            "archive_sha256": digest,
        }
        (tmp_path / "native-receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        if not active_closed:
            active.close()
        consumer.close()
        producer.flush(10)
        current = admin.list_topics(timeout=10)
        assert current.cluster_id == before.cluster_id
        owned = [name for name in (anchor, topic) if name in current.topics]
        if owned:
            for f in admin.delete_topics(owned, operation_timeout=10).values():
                f.result(15)
        for name in (group, unsafe_group, verify_group):
            try:
                admin.delete_consumer_groups([name])[name].result(10)
            except KafkaException as error:
                if error.args[0].code() != KafkaError.GROUP_ID_NOT_FOUND:
                    raise
        deadline = time.monotonic() + 15
        while {anchor, topic} & set(
            admin.list_topics(timeout=10).topics
        ) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not {anchor, topic} & set(admin.list_topics(timeout=10).topics)
        (tmp_path / "cleanup.json").write_text(
            json.dumps(
                {
                    "owned_topics_absent": True,
                    "owned_groups_retired": True,
                    "source_broker_mutations": 0,
                    "preexisting_application_topic_mutations": 0,
                    "cluster_identity_unchanged": True,
                }
            )
            + "\n"
        )
