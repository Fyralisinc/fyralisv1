"""Opt-in synthetic joint recovery; existing application stores are never targets."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import time
import uuid
from pathlib import Path

import psycopg
import pytest
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

from fyralis.app.database_access import apply_database_access_policy
from fyralis.app.migrations import apply_migrations
from fyralis.connectors.jira import normalize_jira_raw_page_v1
from fyralis.connectors.runtime import (
    RawObjectMissing,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message_v1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.ingestion import (
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    IngestionCoordinatorError,
    NormalizedDeliveryV1,
)
from scripts.local_kafka_restore_state import capture_state, committed, restore_records_archive
from scripts.rehearse_deployment_recovery import (
    PostgresConnectionSettings,
    capture_database_snapshot,
    run_restore,
    run_snapshot_backup,
    verified_tool,
)
from tests.connectors.test_jira_normalization_delivery import (
    NOW,
    _authority,
    _captured,
    _versions,
)
from tests.deployment.test_upgrade_recovery_postgres import _recovery_databases
from tests.ingestion.test_coordinator_postgres import _descriptor


def _read(consumer: Consumer, topic: str):
    consumer.assign([TopicPartition(topic, 0, 0)])
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        message = consumer.poll(0.2)
        if message is not None:
            assert message.error() is None
            assert message.topic() == topic and message.partition() == message.offset() == 0
            return message
    pytest.fail("owned recovery record was not readable within its bound")


@pytest.mark.postgres
def test_joint_database_object_log_restore_replays_canonical_receipt(tmp_path: Path) -> None:
    if os.environ.get("FYRALIS_JOINT_RECOVERY_INTEGRATION") != "1":
        pytest.skip("explicitly configure native local joint recovery of fictional data")
    import boto3

    endpoint = os.environ["FYRALIS_TEST_OBJECT_ENDPOINT"]
    brokers = [
        os.environ[key]
        for key in ("FYRALIS_TEST_KAFKA_RESTORE_SOURCE", "FYRALIS_TEST_KAFKA_RESTORE_TARGET")
    ]
    assert endpoint.startswith("http://127.0.0.1:")
    assert all(value.startswith("127.0.0.1:") for value in brokers)
    admins = [AdminClient({"bootstrap.servers": broker}) for broker in brokers]
    inventories = [admin.list_topics(timeout=10) for admin in admins]
    source_id, target_id = [item.cluster_id for item in inventories]
    assert source_id and target_id and source_id != target_id
    nonce = uuid.uuid4().hex
    topic, group = "fyralis-joint-proof-" + nonce, "fyralis-joint-proof-" + nonce
    buckets = ["fyralis-joint-" + nonce + suffix for suffix in ("-source", "-target")]
    assert all(topic not in inventory.topics for inventory in inventories)
    sdk = boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1")
    before_buckets = {b["Name"] for b in sdk.list_buckets()["Buckets"]}
    assert not before_buckets.intersection(buckets)
    consumers = [
        Consumer(
            {
                "bootstrap.servers": broker,
                "group.id": group + "-audit",
                "enable.auto.commit": False,
                "allow.auto.create.topics": False,
            }
        )
        for broker in brokers
    ]
    producers = [
        Producer({"bootstrap.servers": broker, "enable.idempotence": True}) for broker in brokers
    ]
    owned_buckets = []
    ownership = {
        "topic": topic,
        "groups": [group, group + "-audit"],
        "buckets": buckets,
        "source_cluster_id": source_id,
        "target_cluster_id": target_id,
    }
    (tmp_path / "ownership.json").write_text(json.dumps(ownership, indent=2) + "\n")
    try:
        for bucket in buckets:
            sdk.create_bucket(Bucket=bucket)
            owned_buckets.append(bucket)
            sdk.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
        stores = [
            S3RawObjectStore(
                S3RawObjectStoreConfig(
                    bucket=bucket,
                    endpoint_url=endpoint,
                    allow_insecure_http=True,
                    region="us-east-1",
                    retention_class="raw-30d",
                ),
                client=sdk,
            )
            for bucket in buckets
        ]
        # Existing provider-free acquisition fixture, actual native normalizer, real S3 bytes.
        memory, raw_delivery = _captured()
        raw = deserialize_raw_capture_message_v1(raw_delivery.message)
        body = memory.read(raw.object_key)
        object_receipt = stores[0].put_if_absent(raw.object_key, body, raw.object_content_digest)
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
        acknowledgments = []
        producers[0].produce(
            topic,
            partition=0,
            value=output.payload,
            key=output.message_key.encode(),
            headers=[("joint-recovery", b"synthetic")],
            timestamp=int(time.time() * 1000),
            on_delivery=lambda error, message: acknowledgments.append((error, message.offset())),
        )
        assert producers[0].flush(10) == 0 and acknowledgments == [(None, 0)]
        original_message = _read(consumers[0], topic)
        assert original_message.value() == output.payload
        state = capture_state(admins[0], consumers[0], [topic], {group: [topic]})
        assert state["groups"][group][0]["next_offset"] is None
        record = {
            "topic": topic,
            "partition": 0,
            "offset": 0,
            "body": base64.b64encode(original_message.value()).decode(),
            "key": base64.b64encode(original_message.key()).decode(),
            "headers": [
                [key, base64.b64encode(value).decode() if value is not None else None]
                for key, value in original_message.headers()
            ],
            "timestamp_ms": original_message.timestamp()[1],
            "sha256": hashlib.sha256(original_message.value()).hexdigest(),
        }
        archive = tmp_path / "broker.jsonl"
        archive.write_text(json.dumps(record) + "\n")
        archive.chmod(0o600)
        (tmp_path / "state.json").write_text(json.dumps(state, indent=2) + "\n")
        with _recovery_databases() as (source_url, target_url, roles, passwords, host, port):

            def settings(url, role):
                return PostgresConnectionSettings(
                    host=host,
                    port=port,
                    database=url.rsplit("/", 1)[1],
                    user=roles[role],
                    password=passwords[role],
                )

            migrator_source, migrator_target = [
                settings(url, "migrator") for url in (source_url, target_url)
            ]
            with psycopg.connect(**migrator_source.connect_keywords(), autocommit=True) as c:
                apply_migrations(c)

            def coordinator(settings):
                def connect():
                    return psycopg.connect(**settings.connect_keywords())

                ledger = EvidenceLedger(connect, clock=FrozenClock(NOW))
                ledger.register_source(_descriptor())
                return IngestionCoordinator(connect, ledger, clock=lambda: NOW)

            delivery = NormalizedDeliveryV1(
                cluster_id=source_id,
                stream_name=topic,
                partition=0,
                offset=0,
                envelope_bytes=original_message.value(),
            )
            first = coordinator(migrator_source).coordinate_jira_v1(
                delivery, authority=_authority(), active_descriptor=_descriptor()
            )
            assert isinstance(first, EvidenceStoredPendingGroundingV1)
            with psycopg.connect(source_url, autocommit=True) as c:
                apply_database_access_policy(c, roles)
            pg_dump, _, _ = verified_tool(
                Path(shutil.which("pg_dump") or "/missing/pg_dump"), expected_name="pg_dump"
            )
            pg_restore, _, _ = verified_tool(
                Path(shutil.which("pg_restore") or "/missing/pg_restore"),
                expected_name="pg_restore",
            )
            dump = tmp_path / "canonical.dump"
            snapshot, inventory, digest = run_snapshot_backup(
                pg_dump=pg_dump, dump=dump, source=settings(source_url, "backup")
            )
            run_restore(
                pg_restore=pg_restore,
                dump=dump,
                expected_archive_digest=digest,
                target=migrator_target,
                expected_vector_version=snapshot.vector_version,
            )
            with psycopg.connect(target_url, autocommit=True) as c:
                apply_database_access_policy(c, roles)
            with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (snapshot, inventory)
            # SQL and Kafka restoration cannot stand in for the missing raw-object dependency.
            with pytest.raises(RawObjectMissing):
                stores[1].read_verified(raw.object_key, expected_digest=raw.object_content_digest)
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
            restored_message = _read(consumers[1], topic)
            assert (
                restored_message.value(),
                restored_message.key(),
                restored_message.headers(),
                restored_message.timestamp(),
            ) == (
                original_message.value(),
                original_message.key(),
                original_message.headers(),
                original_message.timestamp(),
            )
            assert committed(admins[1], group, partitions=[(topic, 0)]) == {}
            assert (
                stores[1].put_if_absent(
                    raw.object_key,
                    stores[0].read_verified(
                        raw.object_key, expected_digest=raw.object_content_digest
                    ),
                    raw.object_content_digest,
                )
                == object_receipt
            )
            # Fresh SDK clients and coordinator reconstruct the restored operation; no cache echo.
            cold_sdk = boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1")
            try:
                cold = S3RawObjectStore(
                    S3RawObjectStoreConfig(
                        bucket=buckets[1],
                        endpoint_url=endpoint,
                        allow_insecure_http=True,
                        region="us-east-1",
                        retention_class="raw-30d",
                    ),
                    client=cold_sdk,
                )
                (recovered_output,) = normalize_jira_raw_page_v1(
                    raw,
                    raw_page=cold.read_verified(
                        raw.object_key, expected_digest=raw.object_content_digest
                    ),
                    delivery=raw_delivery,
                    authority=_authority(),
                    producer_versions=_versions(),
                    normalized_at=NOW,
                )
                assert recovered_output.payload == restored_message.value()
            finally:
                cold_sdk.close()
            restored_delivery = delivery.model_copy(
                update={"envelope_bytes": restored_message.value()}
            )
            for _ in range(2):
                assert (
                    coordinator(migrator_target).coordinate_jira_v1(
                        restored_delivery, authority=_authority(), active_descriptor=_descriptor()
                    )
                    == first
                )
            # Commit the next offset only after successful durable canonical replay.
            ack = Consumer(
                {"bootstrap.servers": brokers[1], "group.id": group, "enable.auto.commit": False}
            )
            try:
                result = ack.commit(offsets=[TopicPartition(topic, 0, 1)], asynchronous=False)
                assert len(result) == 1 and result[0].offset == 1 and result[0].error is None
            finally:
                ack.close()
            assert committed(
                AdminClient({"bootstrap.servers": brokers[1]}), group, partitions=[(topic, 0)]
            ) == {(topic, 0): 1}
            assert capture_state(admins[0], consumers[0], [topic], {group: [topic]}) == state
            assert (
                stores[0].read_verified(raw.object_key, expected_digest=raw.object_content_digest)
                == body
            )
            with psycopg.connect(**settings(source_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (snapshot, inventory)
            changed = restored_delivery.model_copy(
                update={"envelope_bytes": restored_message.value().replace(b"Caf", b"Xaf")}
            )
            assert changed.envelope_bytes != restored_delivery.envelope_bytes
            with pytest.raises(IngestionCoordinatorError, match=r"delivery position.*different"):
                coordinator(migrator_target).coordinate_jira_v1(
                    changed, authority=_authority(), active_descriptor=_descriptor()
                )
            with psycopg.connect(**settings(target_url, "backup").connect_keywords()) as c:
                assert capture_database_snapshot(c) == (snapshot, inventory)
            (tmp_path / "native-receipt.json").write_text(
                json.dumps(
                    {
                        "scope": "synthetic_joint_storage_recovery_not_managed_provider_or_rpo_rto",
                        "sql_snapshot_and_inventory_equal": True,
                        "raw_object_receipt_preserved": True,
                        "missing_raw_denied_then_corrected": True,
                        "native_normalized_bytes_equal": True,
                        "kafka_record_fields_and_unset_offset_preserved": True,
                        "cold_canonical_outcome_equal": first.model_dump(mode="json"),
                        "same_position_changed_bytes_denied": True,
                        "snapshot_unchanged_after_two_replays": True,
                        "native_ack_next_offset_after_canonical_success": 1,
                        "source_sql_objects_log_unchanged": True,
                        "source_cluster_logical_receipt_identity_preserved": True,
                        "physical_target_cluster_differs": True,
                    },
                    indent=2,
                )
                + "\n"
            )
    finally:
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
        after = {b["Name"] for b in sdk.list_buckets()["Buckets"]}
        assert not set(buckets).intersection(after) and before_buckets <= after
        sdk.close()
        (tmp_path / "cleanup.json").write_text(
            json.dumps(
                {
                    "owned_topics_groups_buckets_retired": True,
                    "preexisting_buckets_preserved": True,
                    "database_cleanup_owner": "exact-OID/zero-client _recovery_databases",
                },
                indent=2,
            )
            + "\n"
        )
