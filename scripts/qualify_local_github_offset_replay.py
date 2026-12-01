"""Exercise restored real consumer groups and commit-boundary replay on isolated local stores."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient

from fyralis.app.commands import RuntimeRole
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.ingestion_composition import (
    StaticIngestionCapabilitiesV1,
    compose_evidence_coordinator_role_process,
    compose_raw_normalizer_role_process,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    RawCaptureMessageV3,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import SystemClock
from fyralis.ingestion import IngestionCoordinator, ProducerVersionsV1
from scripts.local_kafka_restore_state import committed, verify_policies
from tests.app.test_github_v3_ingestion_capability import _environment

RAW = "fyralis.v1.raw.github"
NORMALIZED = "fyralis.v1.normalized.github"
CONTROL = "fyralis.v1.control.github"
BROKER = "127.0.0.1:49092"
CONTAINER = "fyralis-github-offset-restore-kafka"


class CommitBoundaryExit(RuntimeError):
    pass


def sticky_completion(check: Callable[[], bool]) -> Callable[[], bool]:
    """Keep shutdown requested when the runtime checks it more than once per iteration."""
    complete = False

    def requested() -> bool:
        nonlocal complete
        complete = complete or check()
        return complete

    return requested


class ObservedConsumer:
    def __init__(self, base: KafkaManualConsumer, *, fail_topic: str | None = None) -> None:
        self.base = base
        self.fail_topic = fail_topic
        self.reads: list[tuple[str, int, int]] = []
        self.commits = 0

    def poll(self) -> Any:
        delivery = self.base.poll()
        if delivery is not None:
            self.reads.append((delivery.stream_name, delivery.partition, delivery.offset))
        return delivery

    def commit(self, receipt: Any) -> None:
        if self.fail_topic == receipt.raw_stream_name:
            raise CommitBoundaryExit("exit after normalized publication before raw offset commit")
        self.base.commit(receipt)
        self.commits += 1

    def commit_durable(self, receipt: Any) -> None:
        if self.fail_topic == receipt.stream_name:
            raise CommitBoundaryExit("exit after database receipt before normalized offset commit")
        self.base.commit_durable(receipt)
        self.commits += 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--transport-receipt", type=Path, required=True)
    parser.add_argument("--backup-receipt", type=Path, required=True)
    parser.add_argument("--broker", default=BROKER)
    parser.add_argument("--broker-container", default=CONTAINER)
    args = parser.parse_args()
    broker, container = args.broker, args.broker_container
    assert re.fullmatch(r"127\.0\.0\.1:[0-9]+", broker)
    assert re.fullmatch(r"fyralis-github-offset-[a-z0-9-]+", container)
    details = json.loads(subprocess.check_output(["docker", "inspect", container]))[0]
    assert any(
        item["HostIp"] == "127.0.0.1" and item["HostPort"] == broker.rsplit(":", 1)[1]
        for bindings in details["HostConfig"]["PortBindings"].values()
        for item in (bindings or [])
    ), "restart container must own the reviewed loopback broker endpoint"
    os.umask(0o077)
    transport = json.loads(args.transport_receipt.read_text())
    backup = json.loads(args.backup_receipt.read_text())
    assert re.fullmatch(r"fyralis_github_restore_[0-9a-f]{12}", backup["restore_database"])
    run = args.transport_receipt.parent
    state_bytes = (run / "kafka-state.json").read_bytes()
    assert hashlib.sha256(state_bytes).hexdigest() == transport["kafka_state_sha256"]
    state = json.loads(state_bytes)
    admin = AdminClient({"bootstrap.servers": broker})
    metadata = admin.list_topics(timeout=15)
    assert metadata.cluster_id != state["source_cluster_id"]
    verify_policies(admin, state)
    partitions = [
        (t, p["partition"]) for t, spec in state["topics"].items() for p in spec["ranges"]
    ]
    raw_group = next(
        g for g, entries in state["groups"].items() if {e["topic"] for e in entries} == {RAW}
    )
    canonical_group = next(g for g in state["groups"] if g != raw_group)
    for group, entries in state["groups"].items():
        expected = {
            (e["topic"], e["partition"]): e["next_offset"]
            for e in entries
            if e["next_offset"] is not None
        }
        assert committed(admin, group, partitions=partitions) == expected
        assert all(
            (e["next_offset"] or 0)
            == next(
                p["high"]
                for p in state["topics"][e["topic"]]["ranges"]
                if p["partition"] == e["partition"]
            )
            for e in entries
        )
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
    dsn = "postgresql://postgres@127.0.0.1:55439/" + backup["restore_database"]

    def connect() -> Any:
        return psycopg.connect(dsn)

    def counts() -> dict[str, int]:
        with connect() as db:
            return {
                "items": db.execute("SELECT count(*) FROM evidence.items").fetchone()[0],
                "appends": db.execute("SELECT count(*) FROM evidence.append_receipts").fetchone()[
                    0
                ],
                "receipts": db.execute(
                    "SELECT count(*) FROM ingestion.normalized_delivery_receipts"
                ).fetchone()[0],
                "quarantined": db.execute(
                    "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                    "WHERE outcome='QUARANTINED'"
                ).fetchone()[0],
            }

    baseline = counts()
    clock = SystemClock()
    ledger = EvidenceLedger(connect, clock=clock)

    def descriptor(authority: Any) -> SourceDescriptor:
        installation = authority.installation
        result = SourceDescriptor(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            descriptor_version=1,
            source_type="github",
            semantic_role="attributed GitHub work record",
            authority_notes="administrator-selected local qualification repository",
            freshness_notes="native GitHub acquisition",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
        ledger.register_source(result)
        return result

    capability = github_v3_ingestion_capability(
        authority_store=PostgresGitHubInstallationAuthorityStore(connect),
        producer_versions=ProducerVersionsV1(
            connector_version="github-native-v1",
            parser_version="github-parser-v1",
            normalizer_version="github-normalizer-v1",
        ),
        descriptor_loader=descriptor,
        coordinator=IngestionCoordinator(
            connect, ledger, clock=clock.now, accepted_normalizer_version="github-normalizer-v1"
        ),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))
    config = KafkaRuntimeConfig(
        bootstrap_servers=broker,
        client_id="offset-replay-qualification",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=0.1,
    )
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=transport["restored_bucket"],
            endpoint_url="http://127.0.0.1:9000",
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
        )
    )
    publisher = KafkaConfirmedPublisher(config)

    def consume(mode: str, *, fail: bool = False) -> ObservedConsumer:
        raw = mode == "raw"
        group = raw_group if raw else canonical_group
        topics = (RAW,) if raw else (NORMALIZED, CONTROL)
        base = KafkaManualConsumer(
            config,
            topics=topics,
            group_id=group,
            accepted_stages=("raw",) if raw else ("normalized", "control"),
        )
        observed = ObservedConsumer(base, fail_topic=(RAW if raw else NORMALIZED) if fail else None)
        base.check_ready()
        end_offsets = {
            (topic, partition): base._consumer.get_watermark_offsets(
                TopicPartition(topic, partition), timeout=5
            )[1]
            for topic, partition in partitions
            if topic in topics
        }
        deadline = time.monotonic() + 60
        next_check = [0.0]

        @sticky_completion
        def stop() -> bool:
            assert time.monotonic() < deadline, "consumer did not drain within qualification bound"
            if not base.metrics().assignment_events or fail:
                return False
            if time.monotonic() < next_check[0]:
                return False
            positions = committed(admin, group, partitions=partitions)
            next_check[0] = time.monotonic() + 1
            return all(positions.get(key, 0) == high for key, high in end_offsets.items())

        if raw:
            process = compose_raw_normalizer_role_process(
                _environment(RuntimeRole.RAW_NORMALIZER, database_connections=1),
                capabilities=capabilities,
                consumer=observed,
                objects=objects,
                broker=KafkaNormalizationBroker(publisher),
                shutdown_requested=stop,
                idle_wait=lambda: time.sleep(0.02),
                readiness=lambda: True,
                close=base.close,
            )
        else:
            process = compose_evidence_coordinator_role_process(
                _environment(RuntimeRole.EVIDENCE_COORDINATOR, database_connections=1),
                capabilities=capabilities,
                consumer=observed,
                connect=connect,
                clock=clock.now,
                cluster_id="github-local",
                shutdown_requested=stop,
                idle_wait=lambda: time.sleep(0.02),
                readiness=lambda: True,
                close=base.close,
            )
        if fail:
            try:
                process.run()
            except CommitBoundaryExit:
                return observed
            raise AssertionError("commit boundary was not reached")
        process.run()
        return observed

    try:
        initial_raw, initial_evidence = consume("raw"), consume("evidence")
        assert not initial_raw.reads and not initial_evidence.reads and counts() == baseline
        records = [json.loads(line) for line in (run / "broker.jsonl").read_text().splitlines()]
        selected = []
        for record in reversed(records):
            if record["topic"] != RAW:
                continue
            message = RawCaptureMessageV3.model_validate_json(
                base64.b64decode(record["body"]), strict=True
            )
            if (
                message.installation_generation == 2
                and message.ingress_kind == "github_poll"
                and message.resource_kind.endswith("work_items")
            ):
                page = json.loads(
                    objects.read_verified(
                        message.object_key, expected_digest=message.object_content_digest
                    )
                )
                if not isinstance(page, list) or not page:
                    continue
                selected.append(record)
                if len(selected) == 2:
                    break
        assert len(selected) == 2
        producer = Producer({"bootstrap.servers": broker, "enable.idempotence": True})
        appended = []

        def delivered(error: Any, message: Any) -> None:
            assert error is None
            appended.append((message.topic(), message.partition(), message.offset()))

        for index in (1, 0, 1, 0, 1):
            record = selected[index]
            producer.produce(
                RAW,
                partition=record["partition"],
                key=base64.b64decode(record["key"]),
                value=base64.b64decode(record["body"]),
                timestamp=record["timestamp_ms"],
                on_delivery=delivered,
            )
        assert producer.flush(30) == 0 and len(appended) == 5
        old_raw_positions = committed(admin, raw_group, partitions=partitions)
        failed_raw = consume("raw", fail=True)
        assert committed(admin, raw_group, partitions=partitions) == old_raw_positions
        assert set(failed_raw.reads) <= set(appended) and len(failed_raw.reads) == 1
        # Exercise a genuinely unset group partition: the first control record must be read
        # from offset zero, rather than silently starting at its new end.
        unset = next(e for e in state["groups"][canonical_group] if e["next_offset"] is None)
        assert unset["topic"] == CONTROL
        control = next(r for r in reversed(records) if r["topic"] == CONTROL)
        producer.produce(
            CONTROL,
            partition=unset["partition"],
            key=base64.b64decode(control["key"]),
            value=base64.b64decode(control["body"]),
            timestamp=control["timestamp_ms"],
        )
        assert producer.flush(30) == 0
        old_canonical = committed(admin, canonical_group, partitions=partitions)
        failed_evidence = consume("evidence", fail=True)
        after_failure = committed(admin, canonical_group, partitions=partitions)
        assert {k: v for k, v in after_failure.items() if k[0] == NORMALIZED} == {
            k: v for k, v in old_canonical.items() if k[0] == NORMALIZED
        }
        assert counts()["receipts"] > baseline["receipts"]
        subprocess.run(
            ["docker", "stop", "--timeout", "10", container], check=True, stdout=subprocess.DEVNULL
        )
        subprocess.run(["docker", "start", container], check=True, stdout=subprocess.DEVNULL)
        deadline = time.monotonic() + 45
        while True:
            try:
                verify_policies(admin, state)
                committed(admin, raw_group, partitions=partitions)
                break
            except Exception:
                assert time.monotonic() < deadline
                time.sleep(0.2)
        assert committed(admin, raw_group, partitions=partitions) == old_raw_positions
        assert committed(admin, canonical_group, partitions=partitions) == after_failure
        restarted_raw = consume("raw")
        assert set(appended) <= set(restarted_raw.reads)
        restarted_evidence = consume("evidence")
        final = counts()
        assert final["items"] == baseline["items"] and final["appends"] == baseline["appends"]
        assert (
            final["quarantined"] == baseline["quarantined"]
            and final["receipts"] > baseline["receipts"]
        )
        final_positions = committed(admin, canonical_group, partitions=partitions)
        assert final_positions[(CONTROL, unset["partition"])] == 1
        dlq = "fyralis.v1.dlq.github"
        audit = Consumer(
            {"bootstrap.servers": broker, "group.id": "dlq-end-audit", "enable.auto.commit": False}
        )
        try:
            assert all(
                audit.get_watermark_offsets(TopicPartition(dlq, p["partition"]), timeout=5)[1]
                == p["high"]
                for p in state["topics"][dlq]["ranges"]
            )
        finally:
            audit.close()
        with connect() as db:
            assert db.execute(
                "SELECT outcome FROM ingestion.pipeline_delivery_receipts "
                "WHERE stream_name=%s AND partition_id=%s AND offset_id=0 AND stage='control'",
                (CONTROL, unset["partition"]),
            ).fetchone() == ("CONTROL_COMPLETE",)
        report = {
            "scope": "isolated_restore_of_live_data_with_actual_consumer_groups",
            "initial_resume_read_no_old_records": True,
            "restored_group_positions_survived_broker_restart": True,
            "topic_policies_survived_restart": True,
            "raw_replay_records": len(appended),
            "raw_commit_boundary_read_then_replayed": failed_raw.reads,
            "raw_restart_deliveries": len(restarted_raw.reads),
            "evidence_restart_deliveries": len(restarted_evidence.reads),
            "canonical_commit_boundary_reads": len(failed_evidence.reads),
            "baseline": baseline,
            "final": final,
            "unset_control_partition_first_record_completed": True,
            "no_new_dlq_records": True,
            "restored_database": backup["restore_database"],
            "restored_bucket": transport["restored_bucket"],
            "active_member_assignments_observed": True,
            "exactly_once_broker_publication_claimed": False,
            "production_ha_qualified": False,
            "think_enabled": False,
        }
        (run / "offset-replay-receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))
    finally:
        objects.close()
        publisher.close()


if __name__ == "__main__":
    main()
