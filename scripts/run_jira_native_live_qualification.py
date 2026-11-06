#!/usr/bin/env python3
"""Qualify Jira Cloud through native discovery, custody, Kafka, and Evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psycopg
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.jira_ingestion_capability import jira_v3_ingestion_capability
from fyralis.app.jira_installation_authority import (
    PostgresJiraInstallationAuthorityStore,
    jira_authority_digest_v1,
)
from fyralis.app.migrations import apply_migrations as apply_migration_bundle
from fyralis.app.migrations import load_migration_bundle
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.connectors import (
    JiraCloudDiscoveryClientV1,
    JiraCloudDiscoveryConfigV1,
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    ingestion_topic_v1,
)
from fyralis.connectors.jira import (
    JiraAcquisitionLimitsV1,
    JiraAuthModeV1,
    JiraGovernedAcquisitionWorker,
    JiraInstallationConfigV1,
    JiraResourceClientV1,
    JiraRuntimeCredentialV1,
    JiraSecretReferenceV1,
    jira_acquisition_installation_v1,
    jira_project_resource_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, SourceInstanceId, SystemClock, TenantId
from fyralis.ingestion import (
    IngestionCoordinator,
    ProducerVersionsV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
)

ROOT = Path(__file__).resolve().parents[1]


def _required(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"required environment variable is unavailable: {name}")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--acknowledge-live-provider-read", action="store_true")
    parser.add_argument("--max-captures", type=int, default=100_000)
    parser.add_argument("--drain-timeout-seconds", type=int, default=300)
    parser.add_argument(
        "--apply-migrations",
        action="store_true",
        help="apply the current manifest before qualification; omit for a persistent prepared DB",
    )
    return parser


def _kafka(client_id: str) -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig(
        bootstrap_servers=os.environ.get("FYRALIS_KAFKA_BOOTSTRAP", "127.0.0.1:9092"),
        client_id=client_id,
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=0.25,
    )


def _s3() -> S3RawObjectStoreConfig:
    return S3RawObjectStoreConfig(
        bucket=os.environ.get("FYRALIS_S3_BUCKET", "fyralis-v1-raw"),
        endpoint_url=os.environ.get("FYRALIS_S3_ENDPOINT_URL", "http://127.0.0.1:9000"),
        allow_insecure_http=True,
        region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        retention_class="native-live-qualification",
    )


def _digest_values(values: list[str]) -> str:
    return hashlib.sha256(json.dumps(sorted(values), separators=(",", ":")).encode()).hexdigest()


def _drain(worker, expected: int, timeout: int) -> list[object]:  # type: ignore[no-untyped-def]
    outcomes: list[object] = []
    deadline = time.monotonic() + timeout
    while len(outcomes) < expected:
        outcome = worker.process_one()
        if outcome is not None:
            outcomes.append(outcome)
            continue
        if time.monotonic() >= deadline:
            raise RuntimeError("durable ingestion drain timed out")
    return outcomes


def _latest_consumer(
    configuration: KafkaRuntimeConfig,
    *,
    topics: tuple[str, ...],
    group_id: str,
    accepted_stages: tuple[str, ...] = ("raw",),
) -> KafkaManualConsumer:
    from confluent_kafka import Consumer

    consumer = Consumer(
        {
            "bootstrap.servers": configuration.bootstrap_servers,
            "client.id": configuration.client_id,
            "security.protocol": configuration.security_protocol,
            "allow.auto.create.topics": False,
            "group.id": group_id,
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "auto.offset.reset": "latest",
            "partition.assignment.strategy": "cooperative-sticky",
        }
    )
    wrapped = KafkaManualConsumer(
        configuration,
        topics=topics,
        group_id=group_id,
        accepted_stages=accepted_stages,  # type: ignore[arg-type]
        consumer=consumer,
    )
    deadline = time.monotonic() + 10
    while wrapped.metrics().assignment_events == 0:
        if wrapped.poll() is not None:
            wrapped.close()
            raise RuntimeError("latest-only Jira consumer observed an earlier delivery")
        if time.monotonic() >= deadline:
            wrapped.close()
            raise RuntimeError("Jira consumer assignment timed out")
    return wrapped


def main() -> int:
    args = _parser().parse_args()
    if not args.acknowledge_live_provider_read:
        raise RuntimeError("live Jira provider read was not acknowledged")
    if args.max_captures < 1 or args.drain_timeout_seconds < 1:
        raise ValueError("qualification bounds must be positive")
    if not args.output.is_absolute() or args.output.is_symlink():
        raise ValueError("qualification output must be an absolute non-symlink path")

    site_url = _required("FYRALIS_JIRA_SITE_URL")
    account_email = _required("FYRALIS_JIRA_ACCOUNT_EMAIL")
    token = SecretStr(_required("FYRALIS_COMPANY_JIRA_API_TOKEN"))
    database_url = _required("FYRALIS_DATABASE_URL")
    now = datetime.now(UTC)

    discovery = JiraCloudDiscoveryClientV1(
        JiraCloudDiscoveryConfigV1(
            base_url=site_url,
            site_url=site_url,
            account_email=account_email,
            http_limits=SourceHttpLimitsV1(),
        ),
        SourceRuntimeCredentialV1(secret=token),
    ).discover()
    project_ids = [project.project_id for project in discovery.projects]
    if not project_ids:
        raise RuntimeError("Jira discovery returned no visible projects")

    tenant = TenantId(args.tenant_id)
    host = urlsplit(site_url).hostname
    if host is None:
        raise RuntimeError("Jira site origin is invalid")
    instance = SourceInstanceId(f"jira:{host}")
    installation_id = (
        "jira-native-" + hashlib.sha256(f"{host}:{discovery.account_id}".encode()).hexdigest()[:20]
    )
    run_id = hashlib.sha256(f"{tenant}:{installation_id}".encode()).hexdigest()[:16]
    trusted_installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=tenant,
        source_instance_id=instance,
        connector_installation_id=installation_id,
        installation_generation=1,
        source_type="jira",
    )
    authority = TrustedJiraAuthorityV1(
        installation=trusted_installation,
        allowed_project_ids=frozenset(project_ids),
        accepted_project_access=tuple(
            TrustedJiraProjectAccessV1(
                project_id=project_id,
                access=AccessLabel(
                    tenant_id=tenant,
                    required_compartments=frozenset({f"jira.project:{project_id}"}),
                ),
            )
            for project_id in sorted(project_ids)
        ),
        native_signal_type=None,
    )
    configuration = JiraInstallationConfigV1(
        tenant_id=tenant,
        source_instance_id=instance,
        connector_installation_id=installation_id,
        installation_generation=1,
        enabled=True,
        base_url=site_url,
        account_email=account_email,
        expected_account_id=discovery.account_id,
        auth_mode=JiraAuthModeV1.BASIC_API_TOKEN,
        credential_reference=JiraSecretReferenceV1(
            secret_name="native-ingestion-testing", secret_key="jira-api-token"
        ),
        allowed_project_ids=frozenset(project_ids),
        limits=JiraAcquisitionLimitsV1(page_size=100, max_pages=100, max_issues=5000),
    )
    installation = jira_acquisition_installation_v1(
        configuration, authority_digest=jira_authority_digest_v1(authority)
    )

    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    if args.apply_migrations:
        with connect() as connection:
            apply_migration_bundle(connection, load_migration_bundle(ROOT / "migrations"))
    state = PostgresAcquisitionState(connect)
    state.register_installation(installation, now=now)
    authority_store = PostgresJiraInstallationAuthorityStore(connect)
    authority_store.record(authority, recorded_at=now)
    for project_id in project_ids:
        state.register_resource(
            jira_project_resource_v1(installation, project_id=project_id), now=now
        )

    descriptor = SourceDescriptor(
        source_instance_id=instance,
        tenant_id=tenant,
        descriptor_version=1,
        source_type="jira",
        semantic_role="Jira issue and unrestricted comment snapshots",
        authority_notes="All projects visible to the discovered read-only Jira principal",
        freshness_notes="Bounded live snapshot captured during native qualification",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    clock = SystemClock()
    ledger = EvidenceLedger(connect, clock=clock)
    ledger.register_source(descriptor)
    coordinator = IngestionCoordinator(connect, ledger, clock=clock.now)
    capability = jira_v3_ingestion_capability(
        authority_store=authority_store,
        producer_versions=ProducerVersionsV1(
            connector_version="jira-governed-v3",
            parser_version="jira-adf-v1",
            normalizer_version="jira-normalizer-v1",
        ),
        descriptor_loader=lambda _authority: descriptor,
        coordinator=coordinator,
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))

    kafka_config = _kafka(f"jira-live-{installation_id}")
    s3_config = _s3()
    raw_consumer = _latest_consumer(
        _kafka(f"jira-normalizer-{run_id}"),
        topics=(ingestion_topic_v1("raw", "jira"),),
        group_id=f"jira-normalizer-{run_id}",
    )
    raw_publisher = KafkaConfirmedPublisher(kafka_config)
    try:
        with S3RawObjectStore(s3_config) as objects:
            objects.check_ready()
            raw_publisher.check_ready(topics=(ingestion_topic_v1("raw", "jira"),))
            acquisition = JiraGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=JiraResourceClientV1(configuration, JiraRuntimeCredentialV1(secret=token)),
                objects=objects,
                broker=raw_publisher,
                owner_id=f"jira-native-live-{os.getpid()}",
                live_poll_interval=timedelta(hours=1),
            )
            captures = []
            for index in range(args.max_captures):
                result = acquisition.process_one(now=now + timedelta(microseconds=index))
                if result is None:
                    break
                captures.append(result)
            else:
                raise RuntimeError("Jira acquisition capture bound exceeded")
    finally:
        raw_publisher.close()

    evidence_consumer = _latest_consumer(
        _kafka(f"jira-evidence-{run_id}"),
        topics=(
            ingestion_topic_v1("normalized", "jira"),
            ingestion_topic_v1("control", "jira"),
        ),
        group_id=f"jira-evidence-{run_id}",
        accepted_stages=("normalized", "control"),
    )
    normalized_publisher = KafkaConfirmedPublisher(_kafka(f"jira-normalized-{installation_id}"))
    normalizer_objects = S3RawObjectStore(s3_config)
    try:
        normalizer = RawNormalizerWorker(
            consumer=raw_consumer,
            objects=normalizer_objects,
            broker=KafkaNormalizationBroker(normalized_publisher),
            registry=capabilities.raw_normalizers(),
        )
        normalization_receipts = _drain(normalizer, len(captures), args.drain_timeout_seconds)
    finally:
        raw_consumer.close()
        normalized_publisher.close()
        normalizer_objects.close()

    publish_receipts = [
        publish
        for receipt in normalization_receipts
        for publish in receipt.publish_receipts  # type: ignore[attr-defined]
    ]
    if any(publish.kind.value == "dlq" for publish in publish_receipts):
        raise RuntimeError("Jira normalization emitted a DLQ record")
    durable_expected = sum(
        publish.kind.value in {"normalized_envelope", "control"} for publish in publish_receipts
    )
    if durable_expected < 1:
        raise RuntimeError("Jira normalization emitted no durable canonical candidates")

    try:
        evidence_worker = EvidenceCoordinatorWorker(
            consumer=evidence_consumer,
            registry=capabilities.evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(connect, clock=clock.now),
            cluster_id=f"jira-native-live-{installation_id}",
        )
        durable_outcomes = _drain(evidence_worker, durable_expected, args.drain_timeout_seconds)
    finally:
        evidence_consumer.close()

    with connect() as connection:
        evidence_row = connection.execute(
            """
            SELECT count(*) FROM evidence.items
            WHERE tenant_id = %s AND source_instance_id = %s
            """,
            (str(tenant), str(instance)),
        ).fetchone()
        source_item_row = connection.execute(
            """
            SELECT count(*) FROM evidence.source_items
            WHERE tenant_id = %s AND source_instance_id = %s
            """,
            (str(tenant), str(instance)),
        ).fetchone()
        raw_attempt_row = connection.execute(
            """
            SELECT count(*) FROM connector_runtime.raw_capture_attempts
            WHERE tenant_id = %s AND source_instance_id = %s
            """,
            (str(tenant), str(instance)),
        ).fetchone()
    assert evidence_row is not None
    assert source_item_row is not None
    assert raw_attempt_row is not None
    evidence_count = evidence_row[0]
    source_item_count = source_item_row[0]
    raw_attempt_count = raw_attempt_row[0]

    outcomes: dict[str, int] = {}
    for outcome in durable_outcomes:
        value = outcome.outcome  # type: ignore[attr-defined]
        outcomes[value] = outcomes.get(value, 0) + 1
    if outcomes.get("QUARANTINED", 0):
        raise RuntimeError("Jira durable delivery quarantined normalized records")
    if evidence_count != outcomes.get("EVIDENCE_STORED_PENDING_GROUNDING", 0):
        raise RuntimeError("Jira Evidence balance did not match durable outcomes")
    receipt = {
        "schema_version": "jira-native-live-qualification-v1",
        "completed_at": datetime.now(UTC).isoformat(),
        "tenant_id": str(tenant),
        "source_instance_digest": hashlib.sha256(str(instance).encode()).hexdigest(),
        "discovered_project_count": len(project_ids),
        "discovered_project_ids_digest": _digest_values(project_ids),
        "capture_count": len(captures),
        "raw_attempt_count": raw_attempt_count,
        "normalization_delivery_count": len(normalization_receipts),
        "normalization_publish_count": len(publish_receipts),
        "durable_outcome_count": len(durable_outcomes),
        "durable_outcomes": dict(sorted(outcomes.items())),
        "evidence_count": evidence_count,
        "source_item_count": source_item_count,
        "receipt_contains_credentials": False,
        "receipt_contains_provider_bodies": False,
        "think_or_model_run": False,
    }
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    args.output.chmod(0o600)
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
