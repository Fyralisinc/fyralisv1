#!/usr/bin/env python3
"""Qualify one all-repositories GitHub App through durable native ingestion."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Consumer
from pydantic import SecretStr

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.connectors.github import (
    GitHubAllRepositoriesDiscoveryConfigV1,
    GitHubAppPrivateKeyV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubGovernedAcquisitionWorker,
    GitHubInstallationAuthorityV1,
    GitHubRepositorySelectionV1,
    GitHubResourceClientV1,
    GitHubSecretReferenceV1,
    discover_github_all_repositories_v1,
    github_acquisition_installation_v1,
    github_initial_work_resources_v1,
)
from fyralis.connectors.github.types import GitHubCapabilityV1
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    ingestion_topic_v1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import SourceInstanceId, SystemClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1, IngestionCoordinator, ProducerVersionsV1

_CAPABILITIES = (
    GitHubCapabilityV1.CONTENTS,
    GitHubCapabilityV1.ISSUES,
    GitHubCapabilityV1.METADATA,
    GitHubCapabilityV1.PULL_REQUESTS,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--history-days", type=int, default=3650)
    parser.add_argument("--max-captures", type=int, default=100_000)
    parser.add_argument("--drain-timeout-seconds", type=int, default=600)
    parser.add_argument("--acknowledge-live-provider-read", action="store_true")
    return parser


def _credential_values(path: Path) -> tuple[int, Path]:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("GitHub credential file must be an absolute regular file")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError("GitHub credential file permissions are too broad")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        if name in {"FYRALIS_GITHUB_APP_ID", "FYRALIS_GITHUB_APP_PRIVATE_KEY_PATH"}:
            values[name] = value.strip().strip("'\"")
    try:
        app_id = int(values["FYRALIS_GITHUB_APP_ID"])
        private_key_path = Path(values["FYRALIS_GITHUB_APP_PRIVATE_KEY_PATH"])
    except (KeyError, ValueError) as error:
        raise ValueError("GitHub App credential references are unavailable") from error
    if app_id < 1 or not private_key_path.is_absolute():
        raise ValueError("GitHub App credential references are invalid")
    return app_id, private_key_path


def _private_key(path: Path) -> GitHubAppPrivateKeyV1:
    if path.is_symlink() or not path.is_file() or stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError("GitHub App private key is unavailable or permissions are too broad")
    raw = path.read_bytes()
    if not raw or len(raw) > 64 * 1024:
        raise ValueError("GitHub App private key size is invalid")
    try:
        value = raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise ValueError("GitHub App private key is not ASCII PEM") from error
    return GitHubAppPrivateKeyV1(private_key=SecretStr(value))


def _required(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"required local runtime setting is unavailable: {name}")
    return value


def _kafka(client_id: str) -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig(
        bootstrap_servers=_required("FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"),
        client_id=client_id,
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=0.25,
    )


def _s3() -> S3RawObjectStoreConfig:
    return S3RawObjectStoreConfig(
        bucket=_required("FYRALIS_RAW_S3_BUCKET"),
        endpoint_url=_required("FYRALIS_RAW_S3_ENDPOINT_URL"),
        allow_insecure_http=True,
        region=os.environ.get("FYRALIS_RAW_S3_REGION", "us-east-1"),
        retention_class="native-github-live",
    )


def _latest_consumer(
    configuration: KafkaRuntimeConfig,
    *,
    topics: tuple[str, ...],
    group_id: str,
    accepted_stages: tuple[str, ...],
) -> KafkaManualConsumer:
    consumer = Consumer(_consumer_settings(configuration, group_id))
    wrapped = KafkaManualConsumer(
        configuration,
        topics=topics,
        group_id=group_id,
        accepted_stages=accepted_stages,  # type: ignore[arg-type]
        consumer=consumer,
    )
    deadline = time.monotonic() + 15
    while wrapped.metrics().assignment_events == 0:
        if time.monotonic() >= deadline:
            raise RuntimeError("Kafka consumer assignment timed out")
        if wrapped.poll() is not None:
            raise RuntimeError("fresh GitHub consumer did not start at the topic end")
    return wrapped


def _consumer_settings(configuration: KafkaRuntimeConfig, group_id: str) -> dict[str, object]:
    return {
        "bootstrap.servers": configuration.bootstrap_servers,
        "client.id": configuration.client_id,
        "group.id": group_id,
        "security.protocol": configuration.security_protocol,
        "enable.auto.commit": False,
        "enable.auto.offset.store": False,
        "auto.offset.reset": "latest",
        "allow.auto.create.topics": False,
        "partition.assignment.strategy": "cooperative-sticky",
        "max.poll.interval.ms": 3_600_000,
    }


def _drain(worker: Any, expected: int, timeout: int, label: str) -> list[Any]:
    outcomes: list[Any] = []
    deadline = time.monotonic() + timeout
    while len(outcomes) < expected:
        outcome = worker.process_one()
        if outcome is not None:
            outcomes.append(outcome)
        elif time.monotonic() >= deadline:
            raise RuntimeError(f"GitHub {label} drain timed out")
    return outcomes


def _digest_ints(values: tuple[int, ...]) -> str:
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def _durable_outcome_counts(values: list[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value.outcome] = counts.get(value.outcome, 0) + 1
    if counts.get("QUARANTINED", 0):
        raise RuntimeError("GitHub qualification produced quarantined durable deliveries")
    return dict(sorted(counts.items()))


def main() -> int:
    args = _parser().parse_args()
    if not args.acknowledge_live_provider_read:
        raise RuntimeError("live GitHub provider read was not acknowledged")
    if not 0 <= args.history_days <= 3650:
        raise ValueError("GitHub history bound is invalid")
    if args.max_captures < 1 or args.drain_timeout_seconds < 1:
        raise ValueError("GitHub qualification bounds must be positive")
    if not args.output.is_absolute() or args.output.is_symlink():
        raise ValueError("GitHub qualification output must be an absolute non-symlink path")

    app_id, private_key_path = _credential_values(args.credentials)
    private_key = _private_key(private_key_path)
    limits = SourceHttpLimitsV1(
        request_timeout_seconds=30,
        max_attempts=5,
        max_retry_after_seconds=300,
        max_response_bytes=67_108_864,
    )
    bootstrap = discover_github_all_repositories_v1(
        GitHubAllRepositoriesDiscoveryConfigV1(
            github_app_id=app_id,
            enabled_capabilities=_CAPABILITIES,
            http_limits=limits,
            max_pages=10_000,
        ),
        private_key,
    )
    repository_ids = tuple(item.repository_id for item in bootstrap.repositories)
    if not repository_ids:
        raise RuntimeError("GitHub App discovery returned no accessible repositories")

    tenant_id = TenantId(args.tenant_id)
    source_instance_id = SourceInstanceId(
        f"github:installation:{bootstrap.provider_installation_id}"
    )
    connector_installation_id = f"github-native-{bootstrap.provider_installation_id}"
    authority = GitHubInstallationAuthorityV1(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        connector_installation_id=connector_installation_id,
        installation_generation=1,
        enabled=True,
        github_app_id=app_id,
        provider_installation_id=bootstrap.provider_installation_id,
        provider_account_id=bootstrap.provider_account_id,
        provider_account_type=bootstrap.provider_account_type,
        repository_selection=GitHubRepositorySelectionV1.ALL,
        allowed_repository_ids=repository_ids,
        approved_closed_history_days=args.history_days,
        enabled_capabilities=_CAPABILITIES,
        credential_private_key_reference=GitHubSecretReferenceV1(
            secret_id="external-secret://native-ingestion-testing/github-app-private-key"
        ),
        webhook_secret_reference=GitHubSecretReferenceV1(
            secret_id="disabled://native-github-live-polling"
        ),
        github_api_version="2022-11-28",
        normalizer_policy_version="github-normalizer-v1",
        adapter_policy_version="github-adapter-v1",
        graph_policy_version="github-graph-v1",
    )

    database_url = _required("FYRALIS_DATABASE_URL")

    def connect() -> Any:
        return psycopg.connect(database_url, connect_timeout=10)

    with connect() as connection:
        required_relations = (
            "connector_runtime.ingestion_installations",
            "connector_runtime.github_installation_authorities",
            "connector_runtime.ingestion_resources",
            "connector_runtime.raw_capture_attempts",
            "evidence.items",
            "evidence.source_items",
            "evidence.source_descriptors",
        )
        missing = [
            name
            for name in required_relations
            if connection.execute("SELECT to_regclass(%s)", (name,)).fetchone()[0] is None
        ]
        if missing:
            raise RuntimeError("GitHub live database is missing required source relations")
    now = datetime.now(UTC)
    installation = github_acquisition_installation_v1(
        authority,
        authority_digest=github_authority_digest_v1(authority),
        credential_reference="secret://runtime/github-installation-token",
    )
    state = PostgresAcquisitionState(connect)
    state.register_installation(installation, now=now)
    authority_store = PostgresGitHubInstallationAuthorityStore(connect)
    authority_store.record(authority, recorded_at=now)
    assertion = AuthorityAssertionV1(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        connector_installation_id=connector_installation_id,
        installation_generation=1,
        source_type="github",
    )
    for resource in github_initial_work_resources_v1(installation, authority=authority, as_of=now):
        state.register_resource(resource, now=now)

    descriptor = SourceDescriptor(
        tenant_id=tenant_id,
        source_instance_id=source_instance_id,
        descriptor_version=1,
        source_type="github",
        semantic_role="attributed GitHub issue, pull request, comment, or review snapshot",
        authority_notes="all repositories visible to one read-only all-repositories installation",
        freshness_notes="bounded native live qualification capture",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    ledger = EvidenceLedger(connect, clock=SystemClock())
    ledger.register_source(descriptor)
    capability = github_v3_ingestion_capability(
        authority_store=authority_store,
        producer_versions=ProducerVersionsV1(
            connector_version="github-governed-v3",
            parser_version="github-work-v1",
            normalizer_version="github-normalizer-v1",
        ),
        descriptor_loader=lambda _authority: descriptor,
        coordinator=IngestionCoordinator(
            connect,
            ledger,
            clock=lambda: datetime.now(UTC),
            accepted_normalizer_version="github-normalizer-v1",
        ),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))

    run_id = uuid.uuid4().hex[:12]
    kafka = _kafka(f"github-native-live-{run_id}")
    raw_consumer = _latest_consumer(
        kafka,
        topics=(ingestion_topic_v1("raw", "github"),),
        group_id=f"github-native-raw-{run_id}",
        accepted_stages=("raw",),
    )
    evidence_consumer = _latest_consumer(
        kafka,
        topics=(
            ingestion_topic_v1("normalized", "github"),
            ingestion_topic_v1("control", "github"),
        ),
        group_id=f"github-native-evidence-{run_id}",
        accepted_stages=("normalized", "control"),
    )
    objects = S3RawObjectStore(_s3())
    raw_publisher = KafkaConfirmedPublisher(kafka)
    normalized_publisher = KafkaConfirmedPublisher(kafka)
    try:
        objects.check_ready()
        raw_publisher.check_ready(topics=(ingestion_topic_v1("raw", "github"),))

        def current_authority() -> GitHubInstallationAuthorityV1:
            return authority_store.load(assertion)

        configuration = GitHubCloudAcquisitionConfigV1(
            authority=authority,
            http_limits=limits,
            max_pages=10_000,
            max_resources=1_000_000,
            max_requests=1_000_000,
        )
        acquisition = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration,
                bootstrap.credential,
                current_authority=current_authority,
            ),
            objects=objects,
            broker=raw_publisher,
            owner_id=f"github-native-live-{run_id}",
            live_poll_interval=timedelta(hours=1),
        )
        captures = []
        for index in range(args.max_captures):
            result = acquisition.process_one(now=now + timedelta(microseconds=index))
            if result is None:
                break
            captures.append(result)
        else:
            raise RuntimeError("GitHub acquisition capture bound exceeded")
        if not captures:
            raise RuntimeError("GitHub acquisition produced no raw captures")

        normalizer = RawNormalizerWorker(
            consumer=raw_consumer,
            objects=objects,
            broker=KafkaNormalizationBroker(normalized_publisher),
            registry=capabilities.raw_normalizers(),
        )
        normalization_receipts = _drain(
            normalizer, len(captures), args.drain_timeout_seconds, "normalization"
        )
        publish_receipts = [
            publish for receipt in normalization_receipts for publish in receipt.publish_receipts
        ]
        if any(publish.kind.value == "dlq" for publish in publish_receipts):
            raise RuntimeError("GitHub normalization emitted a DLQ record")
        durable_expected = sum(
            publish.kind.value in {"normalized_envelope", "control"} for publish in publish_receipts
        )
        if durable_expected < 1:
            raise RuntimeError("GitHub normalization emitted no durable output")
        durable_outcomes = _drain(
            EvidenceCoordinatorWorker(
                consumer=evidence_consumer,
                registry=capabilities.evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(
                    connect, clock=lambda: datetime.now(UTC)
                ),
                cluster_id=f"github-native-live-{run_id}",
            ),
            durable_expected,
            args.drain_timeout_seconds,
            "Evidence coordination",
        )
    finally:
        raw_consumer.close()
        evidence_consumer.close()
        raw_publisher.close()
        normalized_publisher.close()
        objects.close()

    with connect() as connection:
        evidence_count = int(
            connection.execute(
                """
                SELECT count(*) FROM evidence.items
                WHERE tenant_id = %s AND source_instance_id = %s
                """,
                (tenant_id, source_instance_id),
            ).fetchone()[0]
        )
        source_item_count = int(
            connection.execute(
                """
                SELECT count(*) FROM evidence.source_items
                WHERE tenant_id = %s AND source_instance_id = %s
                """,
                (tenant_id, source_instance_id),
            ).fetchone()[0]
        )
        raw_attempt_count = int(
            connection.execute(
                """
                SELECT count(*) FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s AND status = 'complete'
                """,
                (tenant_id, source_instance_id),
            ).fetchone()[0]
        )
    if evidence_count < 1 or source_item_count < 1:
        raise RuntimeError("GitHub qualification produced no canonical Evidence")

    outcome_counts = _durable_outcome_counts(durable_outcomes)
    receipt = {
        "schema_version": "github-native-live-qualification-v1",
        "completed_at": datetime.now(UTC).isoformat(),
        "app_installation_count": 1,
        "repository_selection": "all",
        "repository_count": len(repository_ids),
        "repository_ids_digest": _digest_ints(repository_ids),
        "capture_count": len(captures),
        "raw_attempt_count": raw_attempt_count,
        "normalization_delivery_count": len(normalization_receipts),
        "normalization_publish_count": len(publish_receipts),
        "durable_outcome_count": len(durable_outcomes),
        "durable_outcomes": outcome_counts,
        "evidence_count": evidence_count,
        "source_item_count": source_item_count,
        "credentials_recorded": False,
        "provider_bodies_in_receipt": False,
        "raw_provider_bodies_custodied": True,
        "github_writes": False,
        "model_or_think_runs": False,
    }
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    args.output.chmod(0o600)
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
