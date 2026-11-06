from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Consumer, TopicPartition
from pydantic import SecretStr

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.slack_ingestion_capability import slack_v3_ingestion_capability
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    slack_authority_digest_v1,
)
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    NormalizationDeliveryReceiptV1,
    PostgresAcquisitionState,
    RawDeliveryV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    ingestion_topic_v1,
)
from fyralis.connectors.slack import (
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
    SlackGovernedAcquisitionWorker,
    SlackInstallationAuthorityV1,
    SlackProviderFreeAcquisitionConfigV1,
    SlackResourceClientV1,
    SlackRuntimeCredentialV1,
    SlackTrustedChannelV1,
    slack_acquisition_installation_v1,
    slack_initial_public_resources_v1,
    slack_restricted_resources_v1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, SourceInstanceId, SystemClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1, IngestionCoordinator

TOKEN_NAME = "FYRALIS_COMPANY_SLACK_USER_TOKEN"
OFFICIAL_SLACK_ORIGIN = "https://slack.com"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Guarded native Slack live qualification")
    parser.add_argument("--credentials", type=Path)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--tenant-id", default="native-slack-live-20261106")
    parser.add_argument("--history-start", default="1970-01-01T00:00:01+00:00")
    parser.add_argument("--max-captures", type=int, default=100_000)
    parser.add_argument("--replay-only", action="store_true")
    return parser.parse_args()


def _load_token(path: Path) -> SecretStr:
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise ValueError("credential file must not be accessible to group or other users")
    token: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        if name.strip() == TOKEN_NAME:
            token = value.strip().strip("'\"")
            break
    if token is None or not token.startswith("xoxp-"):
        raise ValueError("Slack user credential is unavailable or has the wrong token class")
    return SecretStr(token)


def authority_from_discovery(
    discovery: SlackDiscoveryResultV1,
    *,
    tenant_id: str,
    history_start: datetime,
) -> SlackInstallationAuthorityV1:
    accessible = tuple(item for item in discovery.conversations if item.is_member)
    if not accessible:
        raise ValueError("Slack discovery returned no accessible conversations")

    def channel(item: Any) -> SlackTrustedChannelV1:
        compartments = (
            frozenset()
            if item.kind == "public_channel"
            else frozenset({f"slack.conversation:{item.conversation_id}"})
        )
        return SlackTrustedChannelV1(
            channel_id=item.conversation_id,
            display_name=item.display_name,
            conversation_kind=item.kind,
            access=AccessLabel(
                tenant_id=TenantId(tenant_id),
                required_compartments=compartments,
            ),
        )

    public = tuple(channel(item) for item in accessible if item.kind == "public_channel")
    restricted = tuple(channel(item) for item in accessible if item.kind != "public_channel")
    return SlackInstallationAuthorityV1(
        enabled=True,
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(f"slack:{discovery.workspace_id}"),
        connector_installation_id="native-slack-live",
        installation_generation=1,
        workspace_id=discovery.workspace_id,
        authorized_user_id=discovery.authorizing_user_id if restricted else None,
        approved_history_start=history_start,
        public_channels=public,
        restricted_conversations=restricted,
    )


def _required_environment(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"required local runtime setting {name} is unavailable")
    return value


def _connect_factory(database_url: str) -> Callable[[], Any]:
    return lambda: psycopg.connect(database_url, connect_timeout=10)


def _load_persisted_authority(
    connect: Callable[[], Any], *, tenant_id: str
) -> SlackInstallationAuthorityV1:
    with connect() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, false)", (tenant_id,))
        rows = connection.execute(
            """
            SELECT source_instance_id, connector_installation_id, installation_generation
            FROM connector_runtime.ingestion_installations
            WHERE tenant_id = %s AND source_type = 'slack'
              AND connector_installation_id = 'native-slack-live'
            """,
            (tenant_id,),
        ).fetchall()
    if len(rows) != 1:
        raise RuntimeError("provider-off replay requires one persisted Slack installation")
    source_instance_id, connector_installation_id, installation_generation = rows[0]
    return PostgresSlackInstallationAuthorityStore(connect).load(
        AuthorityAssertionV1(
            tenant_id=TenantId(tenant_id),
            source_instance_id=SourceInstanceId(str(source_instance_id)),
            connector_installation_id=str(connector_installation_id),
            installation_generation=int(installation_generation),
            source_type="slack",
        )
    )


def _kafka_configuration(client_id: str) -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig(
        bootstrap_servers=_required_environment("FYRALIS_KAFKA_BOOTSTRAP"),
        client_id=client_id,
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=1,
    )


def _latest_consumer(
    configuration: KafkaRuntimeConfig,
    *,
    topics: tuple[str, ...],
    group_id: str,
    accepted_stages: tuple[str, ...],
) -> KafkaManualConsumer:
    consumer = Consumer(
        {
            "bootstrap.servers": configuration.bootstrap_servers,
            "client.id": configuration.client_id,
            "group.id": group_id,
            "security.protocol": configuration.security_protocol,
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "auto.offset.reset": "latest",
            "allow.auto.create.topics": False,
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
    deadline = time.monotonic() + 15
    while wrapped.metrics().assignment_events == 0:
        if time.monotonic() >= deadline:
            raise RuntimeError("Kafka consumer assignment timed out")
        if wrapped.poll() is not None:
            raise RuntimeError("fresh qualification consumer did not start at the topic end")
    return wrapped


class _ExactRawReplayConsumer:
    """Replay only PostgreSQL-confirmed custody positions from a shared persistent topic."""

    def __init__(
        self,
        configuration: KafkaRuntimeConfig,
        *,
        positions: tuple[tuple[int, int, str], ...],
        group_id: str,
    ) -> None:
        if not positions:
            raise ValueError("raw replay requires at least one confirmed custody position")
        self._expected = {(partition, offset): digest for partition, offset, digest in positions}
        self._pending: tuple[int, int, str] | None = None
        self._consumer = Consumer(
            {
                "bootstrap.servers": configuration.bootstrap_servers,
                "client.id": configuration.client_id,
                "group.id": group_id,
                "security.protocol": configuration.security_protocol,
                "enable.auto.commit": False,
                "enable.auto.offset.store": False,
                "allow.auto.create.topics": False,
            }
        )
        starts: dict[int, int] = {}
        for partition, offset, _digest in positions:
            starts[partition] = min(offset, starts.get(partition, offset))
        self._consumer.assign(
            [
                TopicPartition(ingestion_topic_v1("raw", "slack"), partition, offset)
                for partition, offset in sorted(starts.items())
            ]
        )

    def poll(self) -> RawDeliveryV1 | None:
        if self._pending is not None:
            raise RuntimeError("raw replay delivery must be completed before the next poll")
        while self._expected:
            message = self._consumer.poll(1)
            if message is None:
                return None
            if message.error() is not None:
                raise RuntimeError("Kafka raw replay received a broker error")
            partition = message.partition()
            offset = message.offset()
            if not isinstance(partition, int) or not isinstance(offset, int):
                raise RuntimeError("Kafka raw replay position is malformed")
            key = (partition, offset)
            expected_digest = self._expected.get(key)
            if expected_digest is None:
                continue
            payload = message.value()
            if (
                not isinstance(payload, bytes)
                or hashlib.sha256(payload).hexdigest() != expected_digest
            ):
                raise RuntimeError("Kafka raw replay position does not match PostgreSQL custody")
            self._pending = (key[0], key[1], expected_digest)
            return RawDeliveryV1(
                stream_name=ingestion_topic_v1("raw", "slack"),
                partition=key[0],
                offset=key[1],
                message=payload,
            )
        return None

    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        if self._pending is None:
            raise RuntimeError("raw replay has no pending delivery")
        partition, offset, digest = self._pending
        if (
            receipt.raw_stream_name != ingestion_topic_v1("raw", "slack")
            or receipt.raw_partition != partition
            or receipt.raw_offset != offset
            or receipt.raw_message_digest != digest
        ):
            raise RuntimeError("raw replay completion does not match its confirmed position")
        del self._expected[(partition, offset)]
        self._pending = None

    def close(self) -> None:
        self._consumer.close()


def _drain_exact(worker: Any, *, expected: int, label: str) -> int:
    completed = 0
    idle_polls = 0
    while completed < expected:
        outcome = worker.process_one()
        if outcome is None:
            idle_polls += 1
            if idle_polls >= 15:
                raise RuntimeError(f"{label} stopped before every confirmed delivery completed")
            continue
        idle_polls = 0
        completed += 1
    return completed


def _content_safe_digest(values: tuple[str, ...]) -> str:
    return hashlib.sha256("\n".join(sorted(values)).encode()).hexdigest()


def _existing_capture_end(
    connect: Callable[[], Any], authority: SlackInstallationAuthorityV1
) -> datetime | None:
    with connect() as connection:
        connection.execute(
            "SELECT set_config('fyralis.tenant_id', %s, false)", (authority.tenant_id,)
        )
        row = connection.execute(
            """
            SELECT max(range_end)
            FROM connector_runtime.ingestion_resources
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
            """,
            (
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
            ),
        ).fetchone()
    if row is None or row[0] is None:
        return None
    value = row[0]
    if not isinstance(value, datetime):
        raise RuntimeError("stored Slack capture boundary is malformed")
    return value


def _confirmed_raw_positions(
    connect: Callable[[], Any], authority: SlackInstallationAuthorityV1
) -> tuple[tuple[int, int, str], ...]:
    with connect() as connection:
        connection.execute(
            "SELECT set_config('fyralis.tenant_id', %s, false)", (authority.tenant_id,)
        )
        rows = connection.execute(
            """
            SELECT (receipt_payload #>> '{broker_receipt,partition}')::bigint,
                   (receipt_payload #>> '{broker_receipt,offset}')::bigint,
                   receipt_payload #>> '{broker_receipt,message_digest}'
            FROM connector_runtime.raw_capture_attempts
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND status = 'complete' AND receipt_payload IS NOT NULL
            ORDER BY 1, 2
            """,
            (
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
            ),
        ).fetchall()
    return tuple((int(row[0]), int(row[1]), str(row[2])) for row in rows)


def main() -> int:
    args = _parse_args()
    if args.max_captures < 1:
        raise ValueError("capture bound must be positive")
    database_url = _required_environment("FYRALIS_DATABASE_URL")
    connect = _connect_factory(database_url)
    history_start = datetime.fromisoformat(args.history_start).astimezone(UTC)
    http_limits = SourceHttpLimitsV1(
        request_timeout_seconds=30,
        max_attempts=5,
        max_retry_after_seconds=300,
        max_response_bytes=67_108_864,
        minimum_request_interval_milliseconds=1_250,
    )
    token: SecretStr | None = None
    discovery: SlackDiscoveryResultV1 | None = None
    if args.replay_only:
        if args.credentials is not None:
            raise ValueError("provider-off replay must not receive a credential file")
        if os.environ.get(TOKEN_NAME):
            raise ValueError("provider-off replay requires the Slack credential to be absent")
        authority = _load_persisted_authority(connect, tenant_id=args.tenant_id)
    else:
        if args.credentials is None:
            raise ValueError("live Slack acquisition requires a credential file")
        token = _load_token(args.credentials)
        discovery = SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=OFFICIAL_SLACK_ORIGIN,
                include_private_channels=True,
                include_direct_messages=True,
                http_limits=http_limits,
                max_inventory_pages=10_000,
                page_size=200,
            ),
            SourceRuntimeCredentialV1(secret=token),
        ).discover()
        authority = authority_from_discovery(
            discovery, tenant_id=args.tenant_id, history_start=history_start
        )
    now = datetime.now(UTC)
    authority_digest = slack_authority_digest_v1(authority)
    installation = slack_acquisition_installation_v1(
        authority,
        authority_digest=authority_digest,
        credential_reference=f"secret://environment/{TOKEN_NAME}",
    )
    authority_store = PostgresSlackInstallationAuthorityStore(connect)
    state: PostgresAcquisitionState | None = None
    if not args.replay_only:
        state = PostgresAcquisitionState(connect)
        state.register_installation(installation, now=now)
        authority_store.record(authority, recorded_at=now)

    descriptor = SourceDescriptor(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_type="slack",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="attributed Slack message or bounded text file",
        authority_notes="authoritative only for conversations visible to the consenting user",
        freshness_notes="bounded native live qualification capture",
    )
    ledger = EvidenceLedger(connect, clock=SystemClock())
    ledger.register_source(descriptor)
    capability = slack_v3_ingestion_capability(
        authority_store=authority_store,
        descriptor_loader=lambda _authority: descriptor,
        coordinator=IngestionCoordinator(
            connect,
            ledger,
            clock=lambda: datetime.now(UTC),
            accepted_normalizer_version="slack-governed-v1",
        ),
    )
    capabilities = StaticIngestionCapabilitiesV1((capability,))

    if not args.replay_only:
        assert state is not None
        as_of = _existing_capture_end(connect, authority) or datetime.now(UTC)
        resources = list(
            slack_initial_public_resources_v1(installation, authority=authority, as_of=as_of)
        )
        if authority.restricted_conversations:
            resources.extend(
                slack_restricted_resources_v1(
                    installation,
                    authority=authority,
                    range_start=history_start,
                    range_end=as_of,
                )
            )
        for resource in resources:
            state.register_resource(resource, now=datetime.now(UTC))

    run_id = uuid.uuid4().hex[:12]
    cluster_id = f"slack-live-{run_id}"
    kafka = _kafka_configuration(f"fyralis-slack-live-{run_id}")
    evidence_consumer = _latest_consumer(
        kafka,
        topics=(
            ingestion_topic_v1("normalized", "slack"),
            ingestion_topic_v1("control", "slack"),
        ),
        group_id=f"fyralis-slack-live-evidence-{run_id}",
        accepted_stages=("normalized", "control"),
    )
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=_required_environment("FYRALIS_S3_BUCKET"),
            endpoint_url=_required_environment("FYRALIS_S3_ENDPOINT"),
            allow_insecure_http=True,
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            retention_class="native-slack-live",
        )
    )
    raw_publisher = None if args.replay_only else KafkaConfirmedPublisher(kafka)
    normalized_publisher = KafkaConfirmedPublisher(kafka)
    raw_consumer: _ExactRawReplayConsumer | None = None
    try:
        captures = 0
        if not args.replay_only:
            assert state is not None and raw_publisher is not None and token is not None
            client = SlackResourceClientV1(
                SlackProviderFreeAcquisitionConfigV1(
                    authority=authority,
                    base_url=OFFICIAL_SLACK_ORIGIN,
                    http_limits=http_limits,
                    page_size=200,
                    max_pages=100_000,
                    max_messages_per_page=200,
                ),
                SlackRuntimeCredentialV1(secret=token),
                current_authority=lambda: authority,
            )
            acquisition = SlackGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=client,
                objects=objects,
                broker=raw_publisher,
                owner_id=f"slack-live-{run_id}",
            )
            while captures < args.max_captures:
                result = acquisition.process_one(now=datetime.now(UTC))
                if result is None:
                    break
                captures += 1
            else:
                raise RuntimeError("Slack capture bound was exhausted")

        raw_positions = _confirmed_raw_positions(connect, authority)
        raw_consumer = _ExactRawReplayConsumer(
            kafka,
            positions=raw_positions,
            group_id=f"fyralis-slack-live-raw-replay-{run_id}",
        )

        raw_worker = RawNormalizerWorker(
            consumer=raw_consumer,
            objects=objects,
            broker=KafkaNormalizationBroker(normalized_publisher),
            registry=capabilities.raw_normalizers(),
        )
        normalized_pages = _drain_exact(
            raw_worker, expected=len(raw_positions), label="normalization"
        )
        published_outputs = normalized_publisher.metrics().confirmed_deliveries
        evidence_worker = EvidenceCoordinatorWorker(
            consumer=evidence_consumer,
            registry=capabilities.evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(
                connect, clock=lambda: datetime.now(UTC)
            ),
            cluster_id=cluster_id,
        )
        durable_outputs = _drain_exact(
            evidence_worker, expected=published_outputs, label="Evidence coordination"
        )
    finally:
        if raw_consumer is not None:
            raw_consumer.close()
        evidence_consumer.close()
        if raw_publisher is not None:
            raw_publisher.close()
        normalized_publisher.close()
        objects.close()

    with connect() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, false)", (args.tenant_id,))
        evidence_count = int(
            connection.execute(
                """
                SELECT count(*) FROM evidence.items
                WHERE tenant_id = %s AND source_instance_id = %s
                """,
                (args.tenant_id, authority.source_instance_id),
            ).fetchone()[0]
        )
        source_item_count = int(
            connection.execute(
                """
                SELECT count(*) FROM evidence.source_items
                WHERE tenant_id = %s AND source_instance_id = %s
                """,
                (args.tenant_id, authority.source_instance_id),
            ).fetchone()[0]
        )
        completed_attempts = int(
            connection.execute(
                """
                SELECT count(*) FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s AND status = 'complete'
                """,
                (args.tenant_id, authority.source_instance_id),
            ).fetchone()[0]
        )
        current_control_complete = int(
            connection.execute(
                """
                SELECT count(*) FROM ingestion.pipeline_delivery_receipts
                WHERE cluster_id = %s AND outcome = 'CONTROL_COMPLETE'
                """,
                (cluster_id,),
            ).fetchone()[0]
        )
        current_invalid_controls = int(
            connection.execute(
                """
                SELECT count(*) FROM ingestion.pipeline_delivery_receipts
                WHERE cluster_id = %s AND outcome = 'QUARANTINED'
                  AND reason = 'invalid_control_record'
                """,
                (cluster_id,),
            ).fetchone()[0]
        )
        current_evidence_complete = int(
            connection.execute(
                """
                SELECT count(*) FROM ingestion.normalized_delivery_receipts
                WHERE tenant_id = %s AND cluster_id = %s
                  AND outcome = 'EVIDENCE_STORED_PENDING_GROUNDING'
                """,
                (args.tenant_id, cluster_id),
            ).fetchone()[0]
        )
        preserved_invalid_controls = int(
            connection.execute(
                """
                SELECT count(*) FROM ingestion.pipeline_delivery_receipts
                WHERE cluster_id LIKE 'slack-live-%%' AND cluster_id <> %s
                  AND outcome = 'QUARANTINED' AND reason = 'invalid_control_record'
                """,
                (cluster_id,),
            ).fetchone()[0]
        )
        current_duplicate_evidence = int(
            connection.execute(
                """
                SELECT count(*) FROM ingestion.normalized_delivery_receipts
                WHERE tenant_id = %s AND cluster_id = %s AND outcome = 'QUARANTINED'
                  AND quarantine_reason = 'evidence_command_identity_conflict'
                """,
                (args.tenant_id, cluster_id),
            ).fetchone()[0]
        )
    conversation_ids = tuple(
        item.channel_id
        for item in (*authority.public_channels, *authority.restricted_conversations)
    )
    receipt = {
        "schema_version": "slack-native-live-qualification-v1",
        "completed_at": datetime.now(UTC).isoformat(),
        "provider": (
            "slack-native-provider-off-replay" if args.replay_only else "slack-native-web-api"
        ),
        "provider_calls": 0 if args.replay_only else None,
        "workspace_digest": hashlib.sha256(authority.workspace_id.encode()).hexdigest(),
        "conversation_inventory_digest": _content_safe_digest(conversation_ids),
        "discovered_conversations": (None if discovery is None else len(discovery.conversations)),
        "persisted_admitted_conversations": len(conversation_ids),
        "accessible_conversations": len(conversation_ids),
        "public_conversations": len(authority.public_channels),
        "restricted_conversations": len(authority.restricted_conversations),
        "raw_captures_in_invocation": captures,
        "completed_raw_attempts": completed_attempts,
        "normalized_raw_deliveries": normalized_pages,
        "durable_normalized_or_control_deliveries": durable_outputs,
        "evidence_items": evidence_count,
        "source_items": source_item_count,
        "control_complete_in_correction_run": current_control_complete,
        "evidence_complete_in_correction_run": current_evidence_complete,
        "invalid_controls_in_correction_run": current_invalid_controls,
        "preserved_prior_invalid_control_receipts": preserved_invalid_controls,
        "duplicate_evidence_quarantines_in_correction_run": current_duplicate_evidence,
        "cluster_id": cluster_id,
        "think_or_model_runs": 0,
    }
    args.artifact.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    args.artifact.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    args.artifact.chmod(0o600)
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
