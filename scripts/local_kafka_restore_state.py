"""Quiesced local Kafka recovery metadata. Never changes the source cluster."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from confluent_kafka import (
    ConsumerGroupState,
    ConsumerGroupTopicPartitions,
    KafkaError,
    KafkaException,
    TopicPartition,
)
from confluent_kafka.admin import (  # type: ignore[attr-defined]
    ConfigResource,
    NewTopic,
    ResourceType,
)


def assert_inactive(admin: Any, group: str, *, allow_missing: bool = False) -> None:
    try:
        description = admin.describe_consumer_groups([group], request_timeout=15)[group].result(15)
    except KafkaException as error:
        if allow_missing and error.args and error.args[0].code() == KafkaError.GROUP_ID_NOT_FOUND:
            return
        raise
    if description.members or description.state not in {
        ConsumerGroupState.EMPTY,
        ConsumerGroupState.DEAD,
    }:
        raise ValueError("consumer group must be inactive before snapshot or restore")


def committed(
    admin: Any, group: str, *, partitions: list[tuple[str, int]], allow_missing: bool = False
) -> dict[tuple[str, int], int]:
    if not partitions:
        return {}
    try:
        result = admin.list_consumer_group_offsets(
            [ConsumerGroupTopicPartitions(group, [TopicPartition(t, p) for t, p in partitions])],
            request_timeout=15,
        )[group].result(15)
    except KafkaException as error:
        if allow_missing and error.args and error.args[0].code() == KafkaError.GROUP_ID_NOT_FOUND:
            return {}
        raise
    positions = {}
    for part in result.topic_partitions:
        if part.error is not None:
            raise ValueError("partition offset lookup failed")
        if part.offset >= 0:
            positions[(part.topic, part.partition)] = part.offset
    return positions


def policies(admin: Any, topics: list[str]) -> dict[str, dict[str, str]]:
    resources = [ConfigResource(ResourceType.TOPIC, topic) for topic in topics]
    futures = admin.describe_configs(resources, request_timeout=15)
    result = {}
    for item in resources:
        entries = futures[item].result(15)
        values = {}
        for key, entry in entries.items():
            if entry.is_sensitive or entry.value is None:
                raise ValueError("topic configuration cannot be backed up completely")
            if not entry.is_read_only:
                values[key] = entry.value
        if not values:
            raise ValueError("topic policy is empty")
        result[item.name] = values
    return result


def capture_state(
    admin: Any, consumer: Any, topics: list[str], groups: dict[str, list[str]]
) -> dict[str, Any]:
    metadata = admin.list_topics(timeout=15)
    if not metadata.cluster_id:
        raise ValueError("source cluster identity is unavailable")
    topic_state: dict[str, Any] = {}
    effective = policies(admin, topics)
    for topic in topics:
        parts = metadata.topics[topic].partitions
        if effective[topic].get("message.timestamp.type") != "CreateTime":
            raise ValueError("local restore cannot preserve broker-assigned LogAppendTime")
        if metadata.topics[topic].error is not None:
            raise ValueError("source topic is unavailable")
        replicas = {len(part.replicas) for part in parts.values()}
        if len(replicas) != 1:
            raise ValueError("mixed replication factors require an explicit recovery topology")
        ranges = []
        for partition in sorted(parts):
            low, high = consumer.get_watermark_offsets(TopicPartition(topic, partition), timeout=15)
            if low != 0:
                raise ValueError("local offset-preserving export requires untruncated logs")
            ranges.append({"partition": partition, "low": low, "high": high})
        topic_state[topic] = {
            "replication_factor": replicas.pop(),
            "policies": effective[topic],
            "ranges": ranges,
        }
    group_state = {}
    all_partitions = [
        (t, p)
        for t, info in metadata.topics.items()
        if not t.startswith("__")
        for p in info.partitions
    ]
    for group, subscriptions in groups.items():
        assert_inactive(admin, group)
        offsets = committed(admin, group, partitions=all_partitions)
        expected = {
            (topic, part["partition"])
            for topic in subscriptions
            for part in topic_state[topic]["ranges"]
        }
        if set(offsets) - expected:
            raise ValueError("group includes partitions outside the reviewed recovery scope")
        group_state[group] = [
            {"topic": topic, "partition": partition, "next_offset": offsets.get((topic, partition))}
            for topic, partition in sorted(expected)
        ]
    state = {
        "schema_version": "local-kafka-recovery-state-v1",
        "source_cluster_id": metadata.cluster_id,
        "topics": topic_state,
        "groups": group_state,
    }
    validate_positions(
        state,
        {
            (topic, part["partition"]): (part["low"], part["high"])
            for topic, spec in topic_state.items()
            for part in spec["ranges"]
        },
    )
    return state


def validate_positions(
    state: dict[str, Any], ranges: dict[tuple[str, int], tuple[int, int]]
) -> None:
    for entries in state["groups"].values():
        seen = set()
        for entry in entries:
            key = (entry["topic"], entry["partition"])
            if key in seen or key not in ranges:
                raise ValueError("restored group partition is duplicated or unavailable")
            seen.add(key)
            offset = entry["next_offset"]
            low, high = ranges[key]
            if offset is not None and (type(offset) is not int or not low <= offset <= high):
                raise ValueError("committed next offset lies outside the restored log")


def create_topics(admin: Any, state: dict[str, Any]) -> None:
    metadata = admin.list_topics(timeout=15)
    if metadata.cluster_id == state["source_cluster_id"]:
        raise ValueError("local recovery must use a different cluster from the source")
    if any(topic in metadata.topics for topic in state["topics"]):
        raise ValueError("local recovery requires fresh target topics")
    futures = admin.create_topics(
        [
            NewTopic(
                topic,
                num_partitions=len(spec["ranges"]),
                replication_factor=spec["replication_factor"],
                config=spec["policies"],
            )
            for topic, spec in state["topics"].items()
        ],
        request_timeout=30,
    )
    for future in futures.values():
        future.result(30)
    verify_policies(admin, state)


def verify_policies(admin: Any, state: dict[str, Any]) -> None:
    actual = policies(admin, list(state["topics"]))
    metadata = admin.list_topics(timeout=15)
    for topic, spec in state["topics"].items():
        if actual[topic] != spec["policies"]:
            raise ValueError("restored effective topic policy differs")
        parts = metadata.topics[topic].partitions
        if set(parts) != {p["partition"] for p in spec["ranges"]} or {
            len(p.replicas) for p in parts.values()
        } != {spec["replication_factor"]}:
            raise ValueError("restored partition or replication topology differs")


def restore_positions(admin: Any, consumer: Any, state: dict[str, Any]) -> None:
    metadata = admin.list_topics(timeout=15)
    if metadata.cluster_id == state["source_cluster_id"]:
        raise ValueError("consumer offsets must never be restored into the source cluster")
    verify_policies(admin, state)
    ranges = {}
    for topic, spec in state["topics"].items():
        for entry in spec["ranges"]:
            partition = entry["partition"]
            ranges[(topic, partition)] = consumer.get_watermark_offsets(
                TopicPartition(topic, partition), timeout=15
            )
    validate_positions(state, ranges)
    all_partitions = [
        (t, p)
        for t, info in metadata.topics.items()
        if not t.startswith("__")
        for p in info.partitions
    ]
    # Preflight every group before mutating any. Existing identical state permits interrupted
    # restore to resume; differing positions must not be silently reset.
    for group, entries in state["groups"].items():
        assert_inactive(admin, group, allow_missing=True)
        current = committed(admin, group, partitions=all_partitions, allow_missing=True)
        expected = {
            (e["topic"], e["partition"]): e["next_offset"]
            for e in entries
            if e["next_offset"] is not None
        }
        if current and current != expected:
            raise ValueError("target group already has different committed positions")
    for group, entries in state["groups"].items():
        parts = [
            TopicPartition(e["topic"], e["partition"], e["next_offset"])
            for e in entries
            if e["next_offset"] is not None
        ]
        if parts:
            admin.alter_consumer_group_offsets(
                [ConsumerGroupTopicPartitions(group, parts)], request_timeout=15
            )[group].result(15)
        expected = {
            (e["topic"], e["partition"]): e["next_offset"]
            for e in entries
            if e["next_offset"] is not None
        }
        if committed(admin, group, partitions=all_partitions) != expected:
            raise ValueError("restored group offsets differ after readback")


def restore_records_archive(
    admin: Any,
    producer: Any,
    consumer: Any,
    state: dict[str, Any],
    archive: Path,
    expected_digest: str,
) -> int:
    """Restore a sealed bounded archive into empty reviewed topics, then restore group positions."""
    content = archive.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected_digest:
        raise ValueError("broker archive digest differs")
    records = [json.loads(line) for line in content.splitlines()]
    expected_count = sum(
        p["high"] - p["low"] for spec in state["topics"].values() for p in spec["ranges"]
    )
    if not 0 <= expected_count <= 5000 or len(records) != expected_count:
        raise ValueError("archive exceeds or differs from the reviewed record bound")
    expected = {
        (t, p["partition"], offset)
        for t, spec in state["topics"].items()
        for p in spec["ranges"]
        for offset in range(p["low"], p["high"])
    }
    if (
        len(records) > 5000
        or len(records) != len(expected)
        or {(r["topic"], r["partition"], r["offset"]) for r in records} != expected
    ):
        raise ValueError("archive does not cover the exact reviewed log")
    for record in records:
        if hashlib.sha256(base64.b64decode(record["body"])).hexdigest() != record["sha256"]:
            raise ValueError("record payload digest differs")
    create_topics(admin, state)
    failures = []
    acknowledged = []
    for record in records:

        def callback(error: Any, message: Any, original: dict[str, Any] = record) -> None:
            if error is not None or (message.topic(), message.partition(), message.offset()) != (
                original["topic"],
                original["partition"],
                original["offset"],
            ):
                failures.append("record acknowledgement differs")
            else:
                acknowledged.append(original["offset"])

        producer.produce(
            record["topic"],
            partition=record["partition"],
            key=base64.b64decode(record["key"]) if record["key"] is not None else None,
            value=base64.b64decode(record["body"]),
            timestamp=record["timestamp_ms"],
            headers=[
                (n, base64.b64decode(v) if v is not None else None) for n, v in record["headers"]
            ],
            on_delivery=callback,
        )
    if producer.flush(30) or failures or len(acknowledged) != len(records):
        raise ValueError("broker archive publication incomplete")
    for topic, spec in state["topics"].items():
        for part in spec["ranges"]:
            if part["high"] == part["low"]:
                continue
            consumer.assign([TopicPartition(topic, part["partition"], part["low"])])
            for record in (
                r for r in records if r["topic"] == topic and r["partition"] == part["partition"]
            ):
                message = consumer.poll(15)
                if (
                    message is None
                    or message.error() is not None
                    or message.offset() != record["offset"]
                ):
                    raise ValueError("restored archive record unavailable")
                value = message.value()
                if value is None or hashlib.sha256(value).hexdigest() != record["sha256"]:
                    raise ValueError("restored archive payload differs")
                key = base64.b64decode(record["key"]) if record["key"] is not None else None
                headers = [
                    (n, base64.b64decode(v) if v is not None else None)
                    for n, v in record["headers"]
                ]
                if (
                    message.key() != key
                    or (message.headers() or []) != headers
                    or message.timestamp()[1] != record["timestamp_ms"]
                ):
                    raise ValueError("restored record key, headers or timestamp differ")
    restore_positions(admin, consumer, state)
    return len(records)
