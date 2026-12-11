import base64
import hashlib
import json
from concurrent.futures import Future
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from confluent_kafka import ConsumerGroupState

from scripts.local_kafka_restore_state import (
    capture_state,
    committed,
    policies,
    restore_positions,
    restore_records_archive,
    validate_positions,
)

TOPIC = "fyralis.v1.raw.github"


def future(value: Any) -> Future[Any]:
    result: Future[Any] = Future()
    result.set_result(value)
    return result


def snapshot() -> dict[str, Any]:
    return {
        "schema_version": "local-kafka-recovery-state-v1",
        "source_cluster_id": "source",
        "topics": {
            TOPIC: {
                "replication_factor": 1,
                "policies": {
                    "cleanup.policy": "delete",
                    "retention.ms": "604800000",
                    "message.timestamp.type": "CreateTime",
                },
                "ranges": [
                    {"partition": 0, "low": 0, "high": 10},
                    {"partition": 1, "low": 0, "high": 0},
                ],
            }
        },
        "groups": {
            "raw": [
                {"topic": TOPIC, "partition": 0, "next_offset": 5},
                {"topic": TOPIC, "partition": 1, "next_offset": None},
            ]
        },
    }


class Admin:
    def __init__(self) -> None:
        self.cluster_id = "target"
        self.active: set[str] = set()
        self.offsets: dict[str, dict[tuple[str, int], int]] = {}
        self.config = snapshot()["topics"][TOPIC]["policies"]
        self.altered: list[str] = []

    def list_topics(self, **_kwargs: Any) -> Any:
        return SimpleNamespace(
            cluster_id=self.cluster_id,
            topics={
                TOPIC: SimpleNamespace(
                    error=None,
                    partitions={0: SimpleNamespace(replicas=[1]), 1: SimpleNamespace(replicas=[1])},
                )
            },
        )

    def describe_consumer_groups(self, groups: list[str], **_kwargs: Any) -> Any:
        return {
            g: future(
                SimpleNamespace(
                    members=[object()] if g in self.active else [],
                    state=ConsumerGroupState.STABLE
                    if g in self.active
                    else ConsumerGroupState.EMPTY,
                )
            )
            for g in groups
        }

    def list_consumer_group_offsets(self, requests: list[Any], **_kwargs: Any) -> Any:
        return {
            r.group_id: future(
                SimpleNamespace(
                    topic_partitions=[
                        SimpleNamespace(topic=t, partition=p, offset=o, error=None)
                        for (t, p), o in self.offsets.get(r.group_id, {}).items()
                    ]
                )
            )
            for r in requests
        }

    def alter_consumer_group_offsets(self, requests: list[Any], **_kwargs: Any) -> Any:
        for r in requests:
            self.altered.append(r.group_id)
            self.offsets[r.group_id] = {
                (p.topic, p.partition): p.offset for p in r.topic_partitions
            }
        return {r.group_id: future(None) for r in requests}

    def describe_configs(self, resources: list[Any], **_kwargs: Any) -> Any:
        return {
            r: future(
                {
                    k: SimpleNamespace(value=v, is_read_only=False, is_sensitive=False)
                    for k, v in self.config.items()
                }
            )
            for r in resources
        }


class Watermarks:
    def get_watermark_offsets(self, part: Any, **_kwargs: Any) -> tuple[int, int]:
        return (0, 10) if part.partition == 0 else (0, 0)


@pytest.mark.parametrize(
    "offset,valid",
    [(0, True), (5, True), (10, True), (None, True), (-1, False), (11, False), (True, False)],
)
def test_next_offsets_accept_end_and_unset_but_reject_outside_log(offset: Any, valid: bool) -> None:
    state = snapshot()
    state["groups"]["raw"][0]["next_offset"] = offset
    if valid:
        validate_positions(state, {(TOPIC, 0): (0, 10), (TOPIC, 1): (0, 0)})
    else:
        with pytest.raises(ValueError, match="outside"):
            validate_positions(state, {(TOPIC, 0): (0, 10), (TOPIC, 1): (0, 0)})


def test_restore_preserves_unset_and_can_resume_identical_partial_restore() -> None:
    admin = Admin()
    restore_positions(admin, Watermarks(), snapshot())
    assert admin.offsets == {"raw": {(TOPIC, 0): 5}}
    restore_positions(admin, Watermarks(), snapshot())
    assert admin.offsets["raw"].get((TOPIC, 1)) is None


@pytest.mark.parametrize(
    "failure", ["active", "different_offsets", "policy_drift", "source_cluster", "topology_drift"]
)
def test_preflight_never_mutates_offsets_on_unsafe_target(failure: str) -> None:
    admin = Admin()
    state = snapshot()
    state["groups"]["second"] = deepcopy(state["groups"]["raw"])
    if failure == "active":
        admin.active.add("second")
    elif failure == "different_offsets":
        admin.offsets["second"] = {(TOPIC, 0): 7}
    elif failure == "policy_drift":
        admin.config["retention.ms"] = "3600000"
    elif failure == "topology_drift":
        metadata = admin.list_topics()
        metadata.topics[TOPIC].partitions.pop(1)
        admin.list_topics = lambda **_: metadata  # type: ignore[method-assign]
    else:
        admin.cluster_id = "source"
    with pytest.raises(ValueError):
        restore_positions(admin, Watermarks(), state)
    assert admin.altered == []


def test_duplicate_or_missing_partition_cannot_receive_a_resume_offset() -> None:
    for partition in (0, 9):
        state = snapshot()
        state["groups"]["raw"].append({"topic": TOPIC, "partition": partition, "next_offset": 0})
        with pytest.raises(ValueError, match="duplicated or unavailable"):
            validate_positions(state, {(TOPIC, 0): (0, 10), (TOPIC, 1): (0, 0)})


def test_source_capture_requires_no_members_and_records_absent_offset() -> None:
    admin = Admin()
    admin.cluster_id = "source"
    admin.offsets["raw"] = {(TOPIC, 0): 5}
    state = capture_state(admin, Watermarks(), [TOPIC], {"raw": [TOPIC]})
    assert state["groups"]["raw"][1]["next_offset"] is None
    admin.active.add("raw")
    with pytest.raises(ValueError, match="inactive"):
        capture_state(admin, Watermarks(), [TOPIC], {"raw": [TOPIC]})
    assert admin.altered == []


def test_sensitive_policy_cannot_be_silently_omitted() -> None:
    admin = Admin()
    admin.describe_configs = lambda resources, **_: {
        r: future({"secret": SimpleNamespace(is_sensitive=True, value=None, is_read_only=False)})
        for r in resources
    }  # type: ignore[method-assign]
    with pytest.raises(ValueError, match="completely"):
        policies(admin, [TOPIC])


def test_empty_group_lookup_always_supplies_explicit_partitions() -> None:
    admin = Admin()
    requests = []
    original = admin.list_consumer_group_offsets

    def lookup(values: list[Any], **kwargs: Any) -> Any:
        requests.extend(values)
        assert all(r.topic_partitions for r in values)
        return original(values, **kwargs)

    admin.list_consumer_group_offsets = lookup  # type: ignore[method-assign]
    assert committed(admin, "fresh", partitions=[(TOPIC, 0)]) == {}
    assert requests[0].topic_partitions[0].topic == TOPIC
    requests.clear()
    assert committed(admin, "fresh", partitions=[]) == {} and not requests


def test_corrupt_archive_or_excessive_range_fails_before_restoration(tmp_path: Path) -> None:
    path = tmp_path / "broker.jsonl"
    path.write_bytes(b"")
    admin = Admin()
    with pytest.raises(ValueError, match="digest"):
        restore_records_archive(admin, None, None, snapshot(), path, "0" * 64)
    state = snapshot()
    state["topics"][TOPIC]["ranges"][0]["high"] = 5001
    with pytest.raises(ValueError, match="bound"):
        restore_records_archive(admin, None, None, state, path, hashlib.sha256(b"").hexdigest())
    assert admin.altered == []


@pytest.mark.parametrize(
    "fault",
    ["active", "positions", "key", "headers", "timestamp", "order", "offset", "low", "partitions"],
)
def test_full_archive_admission_rejects_before_any_target_mutation(tmp_path, monkeypatch, fault):
    import scripts.local_kafka_restore_state as recovery

    state = snapshot()
    state["topics"][TOPIC]["ranges"][0]["high"] = 2
    state["groups"]["raw"][0]["next_offset"] = 1
    records = [
        {
            "topic": TOPIC,
            "partition": 0,
            "offset": i,
            "body": base64.b64encode(f"synthetic-{i}".encode()).decode(),
            "sha256": hashlib.sha256(f"synthetic-{i}".encode()).hexdigest(),
            "key": None,
            "headers": [["duplicate", None], ["duplicate", ""]],
            "timestamp_ms": 1700000000000 + i,
        }
        for i in range(2)
    ]
    admin = Admin()
    if fault == "active":
        admin.active.add("raw")
    elif fault == "positions":
        admin.offsets["raw"] = {(TOPIC, 0): 1}
    elif fault == "key":
        records[1]["key"] = "!!"
    elif fault == "headers":
        records[1]["headers"] = [["bad"]]
    elif fault == "timestamp":
        records[1]["timestamp_ms"] = "bad"
    elif fault == "order":
        records.reverse()
    elif fault == "low":
        state["topics"][TOPIC]["ranges"][0].update(low=1, high=3)
        for record in records:
            record["offset"] += 1
    elif fault == "partitions":
        state["topics"][TOPIC]["ranges"][0]["partition"] = 2
        state["groups"]["raw"][0]["partition"] = 2
        for record in records:
            record["partition"] = 2
    else:
        state["groups"]["raw"][0]["next_offset"] = 3
    path = tmp_path / "archive.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    mutations = []
    monkeypatch.setattr(recovery, "create_topics", lambda *args: mutations.append("create"))
    with pytest.raises(ValueError):
        restore_records_archive(
            admin, None, None, state, path, hashlib.sha256(path.read_bytes()).hexdigest()
        )
    assert mutations == [] and admin.altered == []
