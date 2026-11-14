"""Bounded synthetic GitHub qualification on isolated real PostgreSQL/S3/Kafka.

No provider authorization or customer content is used. Faults affect only this run's endpoints.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import resource
import select
import socket
import socketserver
import subprocess
import threading
import time
import uuid
from collections import deque
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import boto3  # type: ignore[import-untyped]
import psycopg
from confluent_kafka import Consumer, TopicPartition
from psycopg import sql

from fyralis.app.commands import RuntimeRole
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
)
from fyralis.app.ingestion_composition import (
    StaticIngestionCapabilitiesV1,
    compose_evidence_coordinator_role_process,
    compose_raw_normalizer_role_process,
)
from fyralis.connectors.github import (
    GitHubCollectionV1,
    GitHubGovernedAcquisitionWorker,
    GitHubResourceClientV1,
    github_acquisition_installation_v1,
    github_collection_resource_v1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    KafkaShutdownError,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    capture_raw_page_v3,
    provision_ingestion_topics_v1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock
from fyralis.ingestion import IngestionCoordinator, ProducerVersionsV1
from scripts.migrate import apply_migrations
from tests.app.test_github_v3_ingestion_capability import CAPTURED_AT, FIXTURE, _environment
from tests.connectors.test_github_acquisition_runtime import config, credential, mock_github

ADMIN = "postgresql://postgres@127.0.0.1:55439/postgres"
KAFKA_CONTAINER = "fyralis-github-recovery-kafka"
ROOT = Path("/home/sarthak/.local/share/fyralis-qualification/recovery-20261114")


class FaultProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, upstream: tuple[str, int]) -> None:
        self.upstream = upstream
        self.enabled = threading.Event()
        self.enabled.set()
        super().__init__(("127.0.0.1", 0), Forward)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)
        self.thread.start()


class Forward(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: Any = self.server
        if not server.enabled.is_set():
            return
        with socket.create_connection(server.upstream, timeout=3) as upstream:
            while server.enabled.is_set():
                ready, _, _ = select.select([self.request, upstream], [], [], 0.1)
                for source in ready:
                    data = source.recv(65536)
                    if not data:
                        return
                    (upstream if source is self.request else self.request).sendall(data)


class Batch:
    def __init__(self, deliveries: list[Any]) -> None:
        self.pending = deque(deliveries)
        self.commits: list[Any] = []

    def poll(self) -> Any:
        return self.pending.popleft() if self.pending else None

    def commit(self, receipt: Any) -> None:
        self.commits.append(receipt)

    def commit_durable(self, receipt: Any) -> None:
        self.commit(receipt)


class Published:
    def __init__(self, publisher: KafkaConfirmedPublisher) -> None:
        self.broker = KafkaNormalizationBroker(publisher)
        self.receipts: list[Any] = []

    def publish_confirmed(self, output: Any) -> Any:
        receipt = self.broker.publish_confirmed(output)
        self.receipts.append(receipt)
        return receipt


def read_receipts(receipts: list[Any]) -> list[RawDeliveryV1]:
    """Read contiguous broker batches; never accept publisher echoes as custody proof."""
    wanted = {(r.stream_name, r.partition, r.offset) for r in receipts}
    assert wanted and len({(t, p) for t, p, _ in wanted}) == 1
    topic, partition, _ = next(iter(wanted))
    consumer = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:29092",
            "group.id": "recovery-audit-" + uuid.uuid4().hex,
            "enable.auto.commit": False,
        }
    )
    found: dict[tuple[str, int, int], RawDeliveryV1] = {}
    try:
        consumer.assign([TopicPartition(topic, partition, min(o for _, _, o in wanted))])
        deadline = time.monotonic() + 45
        while set(found) != wanted:
            assert time.monotonic() < deadline
            message = consumer.poll(1)
            if message is None:
                continue
            assert message.error() is None
            topic_name, partition_id, offset = (
                message.topic(),
                message.partition(),
                message.offset(),
            )
            assert topic_name is not None and partition_id is not None and offset is not None
            key = (topic_name, partition_id, offset)
            body = message.value()
            assert body is not None
            if key in wanted:
                found[key] = RawDeliveryV1(
                    stream_name=key[0], partition=key[1], offset=key[2], message=body
                )
        return [found[(r.stream_name, r.partition, r.offset)] for r in receipts]
    finally:
        consumer.close()


def main() -> None:
    os.umask(0o077)
    started = time.monotonic()
    suffix = uuid.uuid4().hex[:12]
    database = "fyralis_github_load_" + suffix
    bucket = "fyralis-github-recovery-" + suffix
    raw_secret = subprocess.check_output(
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
    env = {k: base64.b64decode(v).decode() for k, v in json.loads(raw_secret)["data"].items()}
    for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        if key in env:
            os.environ[key] = env[key]
    client = boto3.client("s3", endpoint_url="http://127.0.0.1:9000", region_name="us-east-1")
    client.create_bucket(Bucket=bucket)
    client.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    dsn = ADMIN.rsplit("/", 1)[0] + "/" + database
    with psycopg.connect(dsn) as connection:
        apply_migrations(connection)
    db_proxy = FaultProxy(("127.0.0.1", 55439))
    s3_proxy = FaultProxy(("127.0.0.1", 9000))
    proxy_dsn = dsn.replace(":55439/", f":{db_proxy.server_address[1]}/")

    def connect() -> Any:
        return psycopg.connect(proxy_dsn, connect_timeout=2)

    kafka = KafkaRuntimeConfig(
        bootstrap_servers="127.0.0.1:29092",
        client_id="github-isolated-recovery",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        topic_partitions=1,
        publish_timeout_seconds=3,
        flush_timeout_seconds=3,
    )
    provision_ingestion_topics_v1(kafka)
    publisher = KafkaConfirmedPublisher(kafka)
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=bucket,
            endpoint_url=f"http://127.0.0.1:{s3_proxy.server_address[1]}",
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
            connect_timeout_seconds=1,
            read_timeout_seconds=1,
            max_attempts=1,
        )
    )
    faults: dict[str, Any] = {}
    try:
        with mock_github([(200, {}, FIXTURE)] * 8) as (base_url, server):
            cfg = config(base_url)
            authority = cfg.authority
            installation = github_acquisition_installation_v1(
                authority,
                authority_digest=github_authority_digest_v1(authority),
                credential_reference="secret://synthetic/github/installation-token",
            )
            state = PostgresAcquisitionState(connect)
            state.register_installation(installation, now=CAPTURED_AT)
            resources = [
                github_collection_resource_v1(
                    installation,
                    authority=authority,
                    repository_id=repo,
                    collection=GitHubCollectionV1.WORK_ITEMS,
                )
                for repo in (501, 902)
            ]
            for item in resources:
                state.register_resource(item, now=CAPTURED_AT)

            def worker() -> GitHubGovernedAcquisitionWorker:
                return GitHubGovernedAcquisitionWorker(
                    state=state,
                    installation=installation,
                    client=GitHubResourceClientV1(
                        cfg, credential(), current_authority=lambda: authority
                    ),
                    objects=objects,
                    broker=publisher,
                    owner_id="isolated-recovery",
                )

            s3_proxy.enabled.clear()
            try:
                worker().process_one(now=CAPTURED_AT)
            except Exception as error:
                faults["s3_failure"] = type(error).__name__
            else:
                raise AssertionError("S3 outage was not observed")
            assert all(state.cursor(installation, r).cursor_version == 0 for r in resources)
            s3_proxy.enabled.set()
            first = worker().process_one(now=CAPTURED_AT + timedelta(seconds=1))
            assert first is not None and first.cursor.cursor_version == 1
            faults["s3_recovery_without_cursor_loss"] = True
            subprocess.run(
                ["docker", "stop", "--timeout", "1", KAFKA_CONTAINER],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            try:
                worker().process_one(now=CAPTURED_AT + timedelta(seconds=2))
            except Exception as error:
                faults["kafka_failure"] = type(error).__name__
            else:
                raise AssertionError("Kafka outage was not observed")
            assert state.cursor(installation, resources[1]).cursor_version == 0
            try:
                publisher.close()
            except KafkaShutdownError:
                faults["failed_publisher_close_reported_unconfirmed_message"] = True
            subprocess.run(
                ["docker", "start", KAFKA_CONTAINER], check=True, stdout=subprocess.DEVNULL
            )
            publisher = KafkaConfirmedPublisher(
                kafka.model_copy(
                    update={"publish_timeout_seconds": 30, "flush_timeout_seconds": 30}
                )
            )
            second = worker().process_one(now=CAPTURED_AT + timedelta(seconds=3))
            assert second is not None and second.cursor.cursor_version == 1
            faults["kafka_recovery_without_cursor_loss"] = True
            provider_reads = len(server.requests)
            db_proxy.enabled.clear()
            try:
                worker().process_one(now=CAPTURED_AT + timedelta(seconds=4))
            except psycopg.OperationalError:
                faults["postgres_failure_before_provider_read"] = True
            else:
                raise AssertionError("database outage was not observed")
            assert len(server.requests) == provider_reads
            db_proxy.enabled.set()
            assert all(state.cursor(installation, r).cursor_version == 1 for r in resources)
            faults["postgres_recovery_preserves_checkpoints"] = True

        PostgresGitHubInstallationAuthorityStore(connect).record(authority, recorded_at=CAPTURED_AT)
        descriptor = SourceDescriptor(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            descriptor_version=1,
            source_type="github",
            semantic_role="synthetic recovery work",
            authority_notes="synthetic local load only",
            freshness_notes="provider-free",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
        ledger = EvidenceLedger(connect, clock=FrozenClock(CAPTURED_AT))
        ledger.register_source(descriptor)
        capability = github_v3_ingestion_capability(
            authority_store=PostgresGitHubInstallationAuthorityStore(connect),
            producer_versions=ProducerVersionsV1(
                connector_version="github-governed-v3",
                parser_version="github-work-v1",
                normalizer_version="github-normalizer-v1",
            ),
            descriptor_loader=lambda _: descriptor,
            coordinator=IngestionCoordinator(
                connect,
                ledger,
                clock=lambda: CAPTURED_AT,
                accepted_normalizer_version="github-normalizer-v1",
            ),
        )
        capabilities = StaticIngestionCapabilitiesV1((capability,))
        published = Published(publisher)
        receipts = []
        total_bytes = 0
        load_started = time.monotonic()
        template = json.loads(FIXTURE)
        for page in range(10):
            values = []
            for index in range(page * 20, page * 20 + 20):
                value = copy.deepcopy(template[index % 2])
                value.update(
                    id=200000 + index,
                    number=1000 + index,
                    title=f"SYNTHETIC-RECOVERY-LOAD-{index}",
                    body=("Unicode café 合成 content " * (2000 if index % 20 == 0 else 20)),
                )
                values.append(value)
            raw = json.dumps(values).encode()
            total_bytes += len(raw)
            receipt = capture_raw_page_v3(
                RawCaptureCommandV3(
                    tenant_id=authority.tenant_id,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=7,
                    capture_id=hashlib.sha256(f"load-{page}".encode()).hexdigest()[:32],
                    captured_at=CAPTURED_AT,
                    ingress_kind="github_poll",
                    resource_kind="github_work_items",
                    resource_id="repository/501/work_items/none",
                    stream_name="fyralis.v1.raw.github",
                ),
                SimpleNamespace(
                    installation_generation=7,
                    raw_response=raw,
                    raw_digest=hashlib.sha256(raw).hexdigest(),
                ),
                objects=objects,
                broker=publisher,
            )
            assert objects.read(receipt.object_receipt.object_key) == raw
            receipts.append(receipt.broker_receipt)
        raw_deliveries = read_receipts(receipts)
        raw_consumer = Batch(raw_deliveries + list(reversed(raw_deliveries[:2])))
        compose_raw_normalizer_role_process(
            _environment(RuntimeRole.RAW_NORMALIZER, database_connections=1),
            capabilities=capabilities,
            consumer=raw_consumer,
            objects=objects,
            broker=published,
            shutdown_requested=lambda: not raw_consumer.pending,
            idle_wait=lambda: None,
            readiness=lambda: True,
            close=lambda: None,
        ).run()
        assert len(raw_consumer.commits) == 12
        normalized = read_receipts(published.receipts)
        for delivery, receipt in zip(normalized, published.receipts, strict=True):
            assert hashlib.sha256(delivery.message).hexdigest() == receipt.message_digest
        evidence_consumer = Batch(normalized)

        def deliver(batch: Batch) -> None:
            compose_evidence_coordinator_role_process(
                _environment(RuntimeRole.EVIDENCE_COORDINATOR, database_connections=1),
                capabilities=capabilities,
                consumer=batch,
                connect=connect,
                clock=lambda: CAPTURED_AT,
                cluster_id="isolated-recovery",
                shutdown_requested=lambda: not batch.pending,
                idle_wait=lambda: None,
                readiness=lambda: True,
                close=lambda: None,
            ).run()

        deliver(evidence_consumer)
        assert all(
            r.outcome == "EVIDENCE_STORED_PENDING_GROUNDING" for r in evidence_consumer.commits
        )
        with connect() as connection:
            count = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
            assert count >= 200
        replay = Batch(list(reversed(normalized)))
        deliver(replay)
        with connect() as connection:
            assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == count
            assert (
                connection.execute("SELECT count(*) FROM evidence.append_receipts").fetchone()[0]
                == count
            )
        report = {
            "scope": "synthetic_bounded_local_real_transport_not_provider_or_company_load",
            "database": database,
            "bucket": bucket,
            "faults": faults,
            "input_items": 200,
            "pages": 10,
            "raw_bytes": total_bytes,
            "raw_duplicate_out_of_order_pages": 2,
            "normalized_deliveries": len(normalized),
            "canonical_evidence_items": count,
            "reverse_replay_preserves_item_and_append_counts": True,
            "load_elapsed_seconds": round(time.monotonic() - load_started, 3),
            "total_elapsed_seconds": round(time.monotonic() - started, 3),
            "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "consumer_group_rebalance_qualified": False,
            "design_partner_slo_qualified": False,
            "think_enabled": False,
        }
        (ROOT / ("load-" + suffix + ".json")).write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))
    finally:
        db_proxy.enabled.set()
        s3_proxy.enabled.set()
        subprocess.run(["docker", "start", KAFKA_CONTAINER], check=True, stdout=subprocess.DEVNULL)
        objects.close()
        publisher.close()
        for proxy in (db_proxy, s3_proxy):
            proxy.shutdown()
            proxy.server_close()
        client.close()


if __name__ == "__main__":
    main()
