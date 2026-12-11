"""Explicit real local Kafka/S3/SQL and abrupt owned-process recovery proof."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import psycopg
import pytest
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from fyralis.app.database_access import apply_database_access_policy, bind_tenant_session
from fyralis.app.migrations import apply_migrations
from fyralis.connectors.jira import normalize_jira_raw_page_v1
from fyralis.connectors.runtime import (
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from scripts.local_kafka_restore_state import capture_state, committed, restore_records_archive
from scripts.rehearse_deployment_recovery import (
    PostgresConnectionSettings,
    capture_database_snapshot,
    run_restore,
    run_snapshot_backup,
    verified_tool,
)
from tests.connectors.test_jira_normalization_delivery import NOW, _authority, _captured, _versions
from tests.deployment.test_coordinated_recovery_native import _read
from tests.deployment.test_upgrade_recovery_postgres import _recovery_databases
from tests.ingestion.test_coordinator_postgres import _descriptor


def _private_json(path, value, *, indent=2):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
        json.dump(value, output, indent=indent)
        output.write("\n")


@pytest.mark.postgres
def test_real_transports_restore_and_restart_after_canonical_commit_before_ack(
    tmp_path: Path,
) -> None:
    if os.environ.get("FYRALIS_REAL_TRANSPORT_RESTART") != "1":
        pytest.skip("explicitly configure existing local stores for an owned synthetic crash proof")
    import boto3

    endpoint = os.environ["FYRALIS_TEST_OBJECT_ENDPOINT"]
    brokers = [
        os.environ[key]
        for key in ("FYRALIS_TEST_KAFKA_RESTORE_SOURCE", "FYRALIS_TEST_KAFKA_RESTORE_TARGET")
    ]
    assert endpoint.startswith("http://127.0.0.1:") and all(
        b.startswith("127.0.0.1:") for b in brokers
    )
    admins = [AdminClient({"bootstrap.servers": b}) for b in brokers]
    inventories = [a.list_topics(timeout=10) for a in admins]
    source_id, target_id = [m.cluster_id for m in inventories]
    assert source_id and target_id and source_id != target_id
    nonce = uuid.uuid4().hex
    topic, group = "fyralis-process-proof-" + nonce, "fyralis-process-proof-" + nonce
    buckets = ["fyralis-process-" + nonce + suffix for suffix in ("-source", "-target")]
    assert all(topic not in m.topics for m in inventories)
    sdk = boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1")
    before_buckets = {b["Name"] for b in sdk.list_buckets()["Buckets"]}
    assert not before_buckets.intersection(buckets)
    consumers = [
        Consumer(
            {
                "bootstrap.servers": b,
                "group.id": group + "-audit",
                "enable.auto.commit": False,
                "allow.auto.create.topics": False,
            }
        )
        for b in brokers
    ]
    producers = [Producer({"bootstrap.servers": b, "enable.idempotence": True}) for b in brokers]
    owned_buckets, children = [], []
    _private_json(
        tmp_path / "ownership.json",
        {
            "topic": topic,
            "groups": [group, group + "-audit"],
            "buckets": buckets,
            "source_cluster_id": source_id,
            "target_cluster_id": target_id,
        },
    )
    work = tmp_path / "worker-private"
    work.mkdir(mode=0o700)
    try:
        for bucket in buckets:
            sdk.create_bucket(Bucket=bucket)
            owned_buckets.append(bucket)
            sdk.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
        configs = [
            S3RawObjectStoreConfig(
                bucket=b,
                endpoint_url=endpoint,
                allow_insecure_http=True,
                region="us-east-1",
                retention_class="raw-30d",
            )
            for b in buckets
        ]
        stores = [S3RawObjectStore(c, client=sdk) for c in configs]
        memory, raw_delivery = _captured()
        raw = deserialize_raw_capture_message_v1(raw_delivery.message)
        original = stores[0].put_if_absent(
            raw.object_key, memory.read(raw.object_key), raw.object_content_digest
        )
        (output,) = normalize_jira_raw_page_v1(
            raw,
            raw_page=stores[0].read_verified(
                raw.object_key, expected_digest=raw.object_content_digest
            ),
            delivery=raw_delivery,
            authority=_authority(),
            producer_versions=_versions(),
            normalized_at=NOW,
        )
        admins[0].create_topics([NewTopic(topic, num_partitions=1, replication_factor=1)])[
            topic
        ].result(10)
        acks = []
        producers[0].produce(
            topic,
            partition=0,
            value=output.payload,
            key=output.message_key.encode(),
            headers=[("restart-proof", b"synthetic")],
            timestamp=int(time.time() * 1000),
            on_delivery=lambda e, m: acks.append((e, m.offset())),
        )
        assert producers[0].flush(10) == 0 and acks == [(None, 0)]
        message = _read(consumers[0], topic)
        state = capture_state(admins[0], consumers[0], [topic], {group: [topic]})
        archive = tmp_path / "broker.jsonl"
        _private_json(
            archive,
            {
                "topic": topic,
                "partition": 0,
                "offset": 0,
                "body": base64.b64encode(message.value()).decode(),
                "sha256": hashlib.sha256(message.value()).hexdigest(),
                "key": base64.b64encode(message.key()).decode(),
                "headers": [
                    [k, base64.b64encode(v).decode() if v is not None else None]
                    for k, v in message.headers()
                ],
                "timestamp_ms": message.timestamp()[1],
            },
            indent=None,
        )
        _private_json(tmp_path / "state.json", state)
        with _recovery_databases() as (source_url, target_url, roles, passwords, host, port):

            def settings(url, role):
                return PostgresConnectionSettings(
                    host=host,
                    port=port,
                    database=url.rsplit("/", 1)[1],
                    user=roles[role],
                    password=passwords[role],
                )

            with psycopg.connect(
                **settings(source_url, "migrator").connect_keywords(), autocommit=True
            ) as c:
                apply_migrations(c)
            with psycopg.connect(source_url, autocommit=True) as c:
                apply_database_access_policy(c, roles)

            def identity_connect():
                c = psycopg.connect(
                    **settings(source_url, "identity-repair-redrive").connect_keywords()
                )
                bind_tenant_session(c, "tenant-synthetic")
                return c

            EvidenceLedger(identity_connect, clock=FrozenClock(NOW)).register_source(_descriptor())
            pg_dump, _, _ = verified_tool(
                Path(shutil.which("pg_dump") or "/missing/pg_dump"), expected_name="pg_dump"
            )
            pg_restore, _, _ = verified_tool(
                Path(shutil.which("pg_restore") or "/missing/pg_restore"),
                expected_name="pg_restore",
            )
            dump = tmp_path / "before-worker.dump"
            snapshot, inventory, digest = run_snapshot_backup(
                pg_dump=pg_dump, dump=dump, source=settings(source_url, "backup")
            )
            run_restore(
                pg_restore=pg_restore,
                dump=dump,
                expected_archive_digest=digest,
                target=settings(target_url, "migrator"),
                expected_vector_version=snapshot.vector_version,
            )
            with psycopg.connect(target_url, autocommit=True) as c:
                apply_database_access_policy(c, roles)
            with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (snapshot, inventory)
            assert (
                restore_records_archive(
                    admins[1],
                    producers[1],
                    consumers[1],
                    state,
                    archive,
                    hashlib.sha256(archive.read_bytes()).hexdigest(),
                )
                == 1
            )
            base = {
                "broker": brokers[1],
                "group": group,
                "topic": topic,
                "logical_cluster_id": source_id,
                "database": settings(target_url, "evidence-coordinator").connect_keywords(),
                "objects": configs[1].model_dump(mode="json"),
                "raw_delivery": raw_delivery.model_dump_json(),
                "normalized_digest": hashlib.sha256(output.payload).hexdigest(),
            }

            def command(mode, name):
                path = work / (name + ".json")
                _private_json(
                    path,
                    {**base, "mode": mode, "receipt": str(tmp_path / (name + "-receipt.json"))},
                )
                return [
                    sys.executable,
                    "-m",
                    "tests.deployment.native_transport_restart_worker",
                    str(path),
                ]

            rejected = subprocess.run(
                command("recover_and_ack", "missing"), capture_output=True, text=True, timeout=50
            )
            _private_json(
                tmp_path / "missing-process.json",
                {
                    "returncode": rejected.returncode,
                    "stdout": rejected.stdout,
                    "stderr": rejected.stderr,
                },
            )
            assert rejected.returncode == 3
            failure = json.loads((tmp_path / "missing-receipt.json").read_text())
            assert (
                failure["error"] == "RawObjectMissing"
                and "Restore the exact" in failure["correction"]
                and not failure["acknowledged"]
            )
            assert committed(admins[1], group, partitions=[(topic, 0)]) == {}
            with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (snapshot, inventory)
            assert (
                stores[1].put_if_absent(
                    raw.object_key,
                    stores[0].read_verified(
                        raw.object_key, expected_digest=raw.object_content_digest
                    ),
                    raw.object_content_digest,
                )
                == original
            )
            with (
                (tmp_path / "killed-process-stderr.log").open("x") as errors,
                subprocess.Popen(
                    command("hold_before_ack", "interrupted"),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=errors,
                    text=True,
                ) as child,
            ):
                children.append(child)
                deadline = time.monotonic() + 45
                marker = ""
                while time.monotonic() < deadline and child.poll() is None:
                    ready, _, _ = select.select(
                        [child.stdout], [], [], min(1, deadline - time.monotonic())
                    )
                    if ready:
                        marker = child.stdout.readline().strip()
                        if marker:
                            break
                assert marker == "CANONICAL_COMMITTED_BEFORE_ACK"
                with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                    counts = [
                        c.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                        for t in [
                            "evidence.items",
                            "evidence.route_outbox",
                            "ingestion.normalized_delivery_receipts",
                            "ingestion.command_receipts",
                        ]
                    ]
                    assert counts == [1, 1, 1, 1]
                    committed_snapshot, committed_inventory = capture_database_snapshot(c)
                assert committed(admins[1], group, partitions=[(topic, 0)]) == {}
                child.kill()
                assert child.wait(timeout=10) == -signal.SIGKILL
                child.stdin.close()
                child.stdout.close()
            recovered = subprocess.run(
                command("recover_and_ack", "recovered"), capture_output=True, text=True, timeout=50
            )
            _private_json(
                tmp_path / "recovered-process.json",
                {
                    "returncode": recovered.returncode,
                    "stdout": recovered.stdout,
                    "stderr": recovered.stderr,
                },
            )
            assert recovered.returncode == 0
            before = json.loads((tmp_path / "interrupted-receipt.json").read_text())
            after = json.loads((tmp_path / "recovered-receipt.json").read_text())
            assert (
                before["outcome"] == after["outcome"]
                and before["position"] == after["position"]
                and before["body_digest"] == after["body_digest"]
            )
            assert (
                not before["acknowledged"] and after["acknowledged"] and after["next_offset"] == 1
            )
            assert committed(
                AdminClient({"bootstrap.servers": brokers[1]}), group, partitions=[(topic, 0)]
            ) == {(topic, 0): 1}
            with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (committed_snapshot, committed_inventory)
            with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (snapshot, inventory)
            assert capture_state(admins[0], consumers[0], [topic], {group: [topic]}) == state
            assert stores[0].read_verified(
                raw.object_key, expected_digest=raw.object_content_digest
            ) == memory.read(raw.object_key)
            for bucket in buckets:
                versions = sdk.list_object_versions(Bucket=bucket)["Versions"]
                assert len(versions) == 1 and versions[0]["VersionId"] not in (None, "null", "")
            _private_json(
                tmp_path / "native-receipt.json",
                {
                    "scope": "fictional real local SDK transport and owned process crash/restart only",
                    "raw_missing_denied_then_corrected": True,
                    "owned_worker_sigkill_after_durable_sql_before_ack": True,
                    "cold_process_same_canonical_outcome_and_position": True,
                    "native_consumer_group_next_offset": 1,
                    "target_sql_snapshot_unchanged_by_replay": True,
                    "source_sql_raw_log_preserved": True,
                    "canonical_writer_role": "evidence-coordinator NOSUPERUSER NOBYPASSRLS NOINHERIT nonowner",
                    "actual_provider_or_model_calls": 0,
                    "shared_service_restarts": 0,
                    "canonical_state": "PENDING_GROUNDING",
                },
            )
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=10)
        for consumer in consumers:
            consumer.close()
        for producer in producers:
            producer.flush(10)
        for admin in admins:
            if topic in admin.list_topics(timeout=10).topics:
                admin.delete_topics([topic], operation_timeout=10)[topic].result(15)
            for name in (group, group + "-audit"):
                try:
                    admin.delete_consumer_groups([name])[name].result(10)
                except KafkaException as error:
                    if error.args[0].code() != KafkaError.GROUP_ID_NOT_FOUND:
                        raise
            assert topic not in admin.list_topics(timeout=10).topics
        for bucket in owned_buckets:
            listing = sdk.list_object_versions(Bucket=bucket)
            versions = [
                {"Key": v["Key"], "VersionId": v["VersionId"]}
                for kind in ("Versions", "DeleteMarkers")
                for v in listing.get(kind, [])
            ]
            if versions:
                assert not sdk.delete_objects(Bucket=bucket, Delete={"Objects": versions}).get(
                    "Errors"
                )
            sdk.delete_bucket(Bucket=bucket)
        after_buckets = {b["Name"] for b in sdk.list_buckets()["Buckets"]}
        assert not set(buckets).intersection(after_buckets) and before_buckets <= after_buckets
        sdk.close()
        _private_json(
            tmp_path / "fixture-custody.json",
            {
                "private_config_hashes": {
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in work.iterdir()
                },
                "children_exited": all(c.poll() is not None for c in children),
            },
        )
        shutil.rmtree(work)
        _private_json(
            tmp_path / "cleanup.json",
            {
                "owned_topics_groups_buckets_and_private_configs_retired": True,
                "owned_children_exited": True,
                "database_cleanup": "exact-OID zero-client _recovery_databases",
            },
        )
