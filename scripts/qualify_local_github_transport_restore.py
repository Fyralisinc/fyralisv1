"""Export bounded live qualification broker/object bytes and verify isolated restoration.

Requires a fresh local restore broker at 39092. Never resets the live broker or consumer groups.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any, cast

import boto3  # type: ignore[import-untyped]
from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic  # type: ignore[attr-defined]

from fyralis.connectors.runtime import RawCaptureMessageV3, S3RawObjectStore, S3RawObjectStoreConfig

ROOT = Path("/home/sarthak/.local/share/fyralis-qualification/recovery-20261114")


def main() -> None:
    os.umask(0o077)
    run = ROOT / ("transports-" + uuid.uuid4().hex[:12])
    run.mkdir(mode=0o700)
    secret = subprocess.check_output(
        [
            "/home/sarthak/.local/share/fyralis-qualification/bin/kubectl",
            "--kubeconfig",
            "/home/sarthak/.local/share/fyralis-qualification/kubeconfig",
            "-n",
            "fyralis-github",
            "get",
            "secret",
            "transport-runtime",
            "-o",
            "json",
        ]
    )
    env = {k: base64.b64decode(v).decode() for k, v in json.loads(secret)["data"].items()}
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        if key in env:
            os.environ[key] = env[key]
    config = S3RawObjectStoreConfig(
        bucket=env["FYRALIS_RAW_S3_BUCKET"],
        endpoint_url="http://127.0.0.1:9000",
        allow_insecure_http=True,
        region="us-east-1",
        retention_class="raw-30d",
    )
    bucket = "fyralis-github-restored-" + run.name.split("-")[-1]
    client = boto3.client("s3", endpoint_url=config.endpoint_url, region_name="us-east-1")
    client.create_bucket(Bucket=bucket)
    client.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    source_objects = S3RawObjectStore(config)
    restored_objects = S3RawObjectStore(config.model_copy(update={"bucket": bucket}))
    source = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:19092",
            "group.id": "export-" + run.name,
            "enable.auto.commit": False,
        }
    )
    target = Producer({"bootstrap.servers": "127.0.0.1:39092", "enable.idempotence": True})
    verify = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:39092",
            "group.id": "verify-" + run.name,
            "enable.auto.commit": False,
        }
    )
    topics = [
        "fyralis.v1." + stage + ".github" for stage in ("raw", "normalized", "control", "dlq")
    ]
    metadata = source.list_topics(timeout=15)
    partitions = {t: len(metadata.topics[t].partitions) for t in topics}
    target_admin = AdminClient({"bootstrap.servers": "127.0.0.1:39092"})
    futures = target_admin.create_topics(
        [NewTopic(t, num_partitions=partitions[t], replication_factor=1) for t in topics]
    )
    for future in futures.values():
        future.result(30)
    ranges = []
    for topic in topics:
        for partition in range(partitions[topic]):
            low, high = source.get_watermark_offsets(TopicPartition(topic, partition), timeout=15)
            assert low == 0, "cannot preserve offsets after source retention truncation"
            ranges.append((topic, partition, low, high))
    assert sum(high - low for _, _, low, high in ranges) <= 5000
    objects: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    errors = []
    acknowledged = []

    def delivered(expected: int, error: Any, message: Any) -> None:
        if error is not None or message.offset() != expected:
            errors.append(str(error) if error else "restored offset differs")
        else:
            acknowledged.append(expected)

    try:
        with (run / "broker.jsonl").open("x") as output:
            for topic, partition, low, high in ranges:
                if high == low:
                    continue
                source.assign([TopicPartition(topic, partition, low)])
                deadline = time.monotonic() + 45
                for expected in range(low, high):
                    message = source.poll(15)
                    assert time.monotonic() < deadline and message is not None
                    assert message.error() is None and message.offset() == expected
                    body, message_key = message.value(), message.key()
                    assert body is not None
                    headers = cast(list[tuple[str, str | bytes | None]], message.headers() or [])
                    record: dict[str, Any] = {
                        "topic": topic,
                        "partition": partition,
                        "offset": expected,
                        "body": base64.b64encode(body).decode(),
                        "key": base64.b64encode(message_key).decode()
                        if message_key is not None
                        else None,
                        "headers": [
                            (
                                n,
                                base64.b64encode(v.encode() if isinstance(v, str) else v).decode()
                                if v is not None
                                else None,
                            )
                            for n, v in headers
                        ],
                        "sha256": hashlib.sha256(body).hexdigest(),
                    }
                    output.write(json.dumps(record) + "\n")
                    records.append(record)
                    if topic == "fyralis.v1.raw.github":
                        capture_message = RawCaptureMessageV3.model_validate_json(body, strict=True)
                        objects[capture_message.object_key] = capture_message.object_content_digest

                    def callback(error: Any, result: Any, offset: int = expected) -> None:
                        delivered(offset, error, result)

                    target.produce(
                        topic,
                        partition=partition,
                        key=message_key,
                        value=body,
                        headers=headers,
                        on_delivery=callback,
                    )
        assert target.flush(30) == 0 and not errors and len(acknowledged) == len(records)
        object_directory = run / "objects"
        object_directory.mkdir(mode=0o700)
        total_bytes = 0
        for key, digest in objects.items():
            raw = source_objects.read_verified(key, expected_digest=digest)
            path = object_directory / key.rsplit("/", 1)[-1]
            path.write_bytes(raw)
            restored_objects.put_if_absent(key, path.read_bytes(), digest)
            assert restored_objects.read_verified(key, expected_digest=digest) == raw
            total_bytes += len(raw)
        for topic, partition, low, high in ranges:
            if low == high:
                continue
            verify.assign([TopicPartition(topic, partition, low)])
            expected_records = [
                r for r in records if r["topic"] == topic and r["partition"] == partition
            ]
            for record in expected_records:
                message = verify.poll(15)
                assert message is not None and message.error() is None
                assert message.offset() == record["offset"]
                restored_body = message.value()
                assert restored_body is not None
                assert hashlib.sha256(restored_body).hexdigest() == record["sha256"]
                expected_key = (
                    base64.b64decode(record["key"]) if record["key"] is not None else None
                )
                assert message.key() == expected_key
        report = {
            "scope": "bounded_local_live_transport_bytes_restore_not_managed_cluster_dr",
            "backup_directory": str(run),
            "restored_bucket": bucket,
            "records_exported_and_restored_at_original_offsets": len(records),
            "objects_exported_restored_and_digest_verified": len(objects),
            "raw_object_bytes": total_bytes,
            "source_retention_low_offsets_all_zero": True,
            "consumer_group_offsets_restored": False,
            "topic_configuration_restored": False,
            "original_object_version_ids_preserved": False,
            "records_archive_sha256": hashlib.sha256(
                (run / "broker.jsonl").read_bytes()
            ).hexdigest(),
        }
        (run / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))
    finally:
        source.close()
        verify.close()
        source_objects.close()
        restored_objects.close()
        client.close()


if __name__ == "__main__":
    main()
