from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from pydantic import SecretStr

from fyralis.app.discord_ingestion_capability import discord_v3_ingestion_capability
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordMessageRecordV1,
    DiscordNativeAuthorityV1,
    DiscordNativeLimitsV1,
    DiscordRawNormalizerV1,
    DiscordReadOnlyClientV1,
    build_discord_native_connector_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    NormalizationDeliveryReceiptV1,
    NormalizationOutputKindV1,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deserialize_raw_capture_message_v3,
    raw_broker_message_bytes_v3,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, SourceInstanceId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    TrustedDiscordAuthorityV1,
    TrustedDiscordChannelAccessV1,
    TrustedSourceAuthorityV1,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_TOKEN_VARIABLE = "FYRALIS_DISCORD_BOT_TOKEN"
_SCOPE_VARIABLE = "FYRALIS_DISCORD_SCOPE"
_CLUSTER_ID = "discord-native-live-coordinator-v1"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Discord through native raw custody and the durable Evidence coordinator"
    )
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--tenant-id", default="native-ingestion-live-discord-coordinator-v1")
    parser.add_argument("--database-url-env", default="FYRALIS_DATABASE_URL")
    parser.add_argument("--s3-endpoint", default="http://127.0.0.1:9000")
    parser.add_argument("--s3-bucket", default="fyralis-v1-raw")
    parser.add_argument("--kafka-bootstrap", default="127.0.0.1:9092")
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _digest(values: list[str]) -> str:
    return hashlib.sha256(_canonical_bytes(sorted(values))).hexdigest()


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Discord qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Discord qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Discord qualification output permissions are too broad")
    return resolved


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Discord qualification artifact contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _database_url(variable: str) -> str:
    value = os.environ.get(variable)
    if value is None or not value.strip():
        raise ValueError("Discord qualification database credential is unavailable")
    return value


def _kafka(args: argparse.Namespace, suffix: str) -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig(
        bootstrap_servers=args.kafka_bootstrap,
        client_id=f"fyralis-discord-{suffix}",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        publish_timeout_seconds=30,
        flush_timeout_seconds=30,
        poll_timeout_seconds=0.5,
        admin_timeout_seconds=30,
    )


def _objects(args: argparse.Namespace) -> S3RawObjectStore:
    return S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=args.s3_bucket,
            endpoint_url=args.s3_endpoint,
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="native-live-qualification",
        )
    )


class _ConfirmedRawConsumer:
    def __init__(self, receipts: list[RawCustodyReceiptV3]) -> None:
        self._deliveries = [
            RawDeliveryV1(
                stream_name=receipt.broker_receipt.stream_name,
                partition=receipt.broker_receipt.partition,
                offset=receipt.broker_receipt.offset,
                message=raw_broker_message_bytes_v3(receipt),
            )
            for receipt in receipts
        ]
        self.commits: list[NormalizationDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        return self._deliveries.pop(0) if self._deliveries else None

    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


def _descriptor(authority: DiscordNativeAuthorityV1) -> SourceDescriptor:
    return SourceDescriptor(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_type="discord",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        descriptor_version=1,
        semantic_role="attributed Discord guild message",
        authority_notes="authoritative only for observed bot-visible guild channels",
        freshness_notes="bounded current accessible REST history at qualification time",
    )


def _trusted(
    authority: DiscordNativeAuthorityV1, channel_ids: tuple[str, ...]
) -> TrustedDiscordAuthorityV1:
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="discord",
    )
    return TrustedDiscordAuthorityV1(
        installation=installation,
        application_id=authority.application_id,
        guild_id=authority.guild_id,
        allowed_channel_ids=channel_ids,
        accepted_channel_access=tuple(
            TrustedDiscordChannelAccessV1(
                channel_id=channel_id,
                access=AccessLabel(
                    tenant_id=authority.tenant_id,
                    required_compartments=frozenset(
                        {f"discord:guild:{authority.guild_id}:channel:{channel_id}"}
                    ),
                ),
            )
            for channel_id in channel_ids
        ),
    )


def _signature(stream_name: str, kind: str, key: str, digest: str) -> str:
    return f"{stream_name}:{kind}:{key}:{digest}"


def _replay(args: argparse.Namespace, output: Path) -> dict[str, object]:
    manifest_path = output / "private" / "capture-manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Discord coordinator replay manifest is unavailable")
    manifest = json.loads(manifest_path.read_bytes())
    authorities = {
        str(authority.source_instance_id): authority
        for authority in (
            DiscordNativeAuthorityV1.model_validate_json(_canonical_bytes(value), strict=True)
            for value in manifest["authorities"]
        )
    }
    receipts = [
        RawCustodyReceiptV3.model_validate_json(_canonical_bytes(value), strict=True)
        for value in manifest["raw_receipts"]
    ]
    objects = _objects(args)
    signatures: list[str] = []
    try:
        for raw_receipt in receipts:
            delivery = RawDeliveryV1(
                stream_name=raw_receipt.stream_name,
                partition=raw_receipt.broker_receipt.partition,
                offset=raw_receipt.broker_receipt.offset,
                message=raw_broker_message_bytes_v3(raw_receipt),
            )
            message = deserialize_raw_capture_message_v3(delivery.message)
            authority = authorities[str(message.source_instance_id)]
            outputs = DiscordRawNormalizerV1(authority, current_authority=authority.model_copy)(
                message, objects.read(message.object_key), delivery
            )
            signatures.extend(
                _signature(
                    item.stream_name,
                    item.kind.value,
                    item.message_key,
                    hashlib.sha256(item.payload).hexdigest(),
                )
                for item in outputs
            )
    finally:
        objects.close()
    actual = _digest(signatures)
    if actual != manifest["normalization_signature_digest"]:
        raise ValueError("Discord provider-off normalization replay changed bytes")
    replay_receipt = {
        "schema_version": "discord-native-coordinator-replay-v1",
        "credential_present": _TOKEN_VARIABLE in os.environ,
        "provider_calls": 0,
        "raw_page_count": len(receipts),
        "normalization_output_count": len(signatures),
        "normalization_signature_digest": actual,
        "evidence_writes": 0,
        "model_or_think_runs": 0,
    }
    _write_once(output / "replay-receipt.json", _canonical_bytes(replay_receipt))
    return replay_receipt


def _run(args: argparse.Namespace) -> dict[str, object]:
    output = _external_directory(args.output_root)
    if args.replay_only:
        return _replay(args, output)
    if not args.acknowledge_live_read:
        raise ValueError("Discord live qualification requires --acknowledge-live-read")
    scope = os.environ.get(_SCOPE_VARIABLE)
    token = os.environ.get(_TOKEN_VARIABLE)
    if scope is None or not scope.strip() or token is None or not token:
        raise ValueError("Discord live qualification authority is unavailable")

    observed_at = datetime.now(UTC)
    run_id = observed_at.strftime("%Y%m%d%H%M%S")
    credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
    discovery = DiscordReadOnlyClientV1(credential)
    application_id, bot_user_id = discovery.discover_application_and_bot()
    guild_ids = discovery.discover_guild_ids()
    if not guild_ids:
        raise ValueError("Discord bot has no accessible guild")

    kafka = _kafka(args, run_id)
    objects = _objects(args)
    publisher = KafkaConfirmedPublisher(kafka)
    evidence_consumer = KafkaManualConsumer(
        kafka,
        topics=("fyralis.v1.normalized.discord", "fyralis.v1.control.discord"),
        group_id=f"discord-live-coordinator-{run_id}",
        accepted_stages=("normalized", "control"),
    )
    database_url = _database_url(args.database_url_env)

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=10)

    ledger = EvidenceLedger(connect)
    authorities: list[DiscordNativeAuthorityV1] = []
    raw_receipts: list[RawCustodyReceiptV3] = []
    trusted_by_source: dict[str, TrustedDiscordAuthorityV1] = {}
    descriptors: dict[str, SourceDescriptor] = {}
    coverage: Counter[str] = Counter()
    message_channels: set[str] = set()
    try:
        objects.check_ready()
        publisher.check_ready(
            topics=(
                "fyralis.v1.raw.discord",
                "fyralis.v1.normalized.discord",
                "fyralis.v1.control.discord",
                "fyralis.v1.dlq.discord",
            )
        )
        evidence_consumer.check_ready()
        for guild_id in guild_ids:
            guild_digest = hashlib.sha256(guild_id.encode()).hexdigest()
            authority = DiscordNativeAuthorityV1(
                enabled=True,
                tenant_id=args.tenant_id,
                source_instance_id=SourceInstanceId(f"discord:guild:{guild_id}:coordinator-v1"),
                connector_installation_id=f"discord-coordinator-{guild_digest[:20]}",
                installation_generation=1,
                application_id=application_id,
                bot_user_id=bot_user_id,
                guild_id=guild_id,
                bot_token_reference=EnvironmentSecretReferenceV1(variable_name=_TOKEN_VARIABLE),
                granted_intents=DISCORD_NATIVE_INTENTS,
                include_audit_log=True,
                limits=DiscordNativeLimitsV1(),
            )
            native_run = build_discord_native_connector_v1(
                authority,
                lambda: DiscordReadOnlyClientV1(credential),
                current_authority=authority.model_copy,
                objects=objects,
                broker=publisher,
            ).snapshot_guild(observed_at=observed_at)
            authorities.append(authority)
            raw_receipts.extend(native_run.custody)
            coverage.update(item.disposition.value for item in native_run.coverage.items)
            channel_ids = tuple(
                sorted(
                    {
                        record.channel_id
                        for record in native_run.records
                        if isinstance(record, DiscordMessageRecordV1)
                    }
                )
            )
            message_channels.update(channel_ids)
            if channel_ids:
                trusted = _trusted(authority, channel_ids)
                descriptor = _descriptor(authority)
                trusted_by_source[str(authority.source_instance_id)] = trusted
                descriptors[str(authority.source_instance_id)] = descriptor
                ledger.register_source(descriptor)

        if not trusted_by_source:
            raise ValueError("Discord live qualification found no message-bearing channel")

        normalizers = {
            str(authority.source_instance_id): DiscordRawNormalizerV1(
                authority, current_authority=authority.model_copy
            )
            for authority in authorities
        }

        def normalize(message: Any, raw_page: bytes, delivery: RawDeliveryV1) -> Any:
            return normalizers[str(message.source_instance_id)](message, raw_page, delivery)

        def load_authority(assertion: AuthorityAssertionV1) -> TrustedDiscordAuthorityV1:
            return trusted_by_source[str(assertion.source_instance_id)]

        def load_descriptor(authority: TrustedDiscordAuthorityV1) -> SourceDescriptor:
            return descriptors[str(authority.installation.source_instance_id)]

        coordinator = IngestionCoordinator(
            connect,
            ledger,
            clock=lambda: observed_at,
            source_grounding_policy_version="discord-channel-v1",
            accepted_normalizer_version="discord-native-evidence-v1",
        )
        capability = discord_v3_ingestion_capability(
            normalizer=normalize,
            authority_loader=load_authority,
            descriptor_loader=load_descriptor,
            coordinator=coordinator,
        )
        capabilities = StaticIngestionCapabilitiesV1((capability,))
        raw_consumer = _ConfirmedRawConsumer(raw_receipts)
        raw_worker = RawNormalizerWorker(
            consumer=raw_consumer,
            objects=objects,
            broker=KafkaNormalizationBroker(publisher),
            registry=capabilities.raw_normalizers(),
        )
        normalization_receipts = raw_worker.run_bounded(max_messages=len(raw_receipts))
        if len(normalization_receipts) != len(raw_receipts):
            raise ValueError("Discord raw normalization did not account for every raw page")
        output_receipts = [
            item for receipt in normalization_receipts for item in receipt.publish_receipts
        ]
        expected_deliveries = len(output_receipts)
        evidence_worker = EvidenceCoordinatorWorker(
            consumer=evidence_consumer,
            registry=capabilities.evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(connect, clock=lambda: observed_at),
            cluster_id=_CLUSTER_ID,
        )
        outcomes: list[Any] = []
        deadline = time.monotonic() + 300
        while len(outcomes) < expected_deliveries and time.monotonic() < deadline:
            outcome = evidence_worker.process_one()
            if outcome is not None:
                outcomes.append(outcome)
        if len(outcomes) != expected_deliveries:
            raise ValueError("Discord coordinator did not consume every normalized delivery")
        outcome_counts = Counter(item.outcome for item in outcomes)
        if outcome_counts.get("QUARANTINED", 0):
            raise ValueError("Discord coordinator quarantined a live normalized delivery")

        signatures = [
            _signature(
                item.stream_name,
                item.kind.value,
                item.message_key,
                item.message_digest,
            )
            for item in output_receipts
        ]
        manifest = {
            "authorities": [item.model_dump(mode="json") for item in authorities],
            "raw_receipts": [item.model_dump(mode="json") for item in raw_receipts],
            "normalization_signature_digest": _digest(signatures),
        }
        _write_once(output / "private" / "capture-manifest.json", _canonical_bytes(manifest))
    finally:
        evidence_consumer.close()
        publisher.close()
        objects.close()

    normalized_count = sum(
        item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in output_receipts
    )
    control_count = sum(item.kind is NormalizationOutputKindV1.CONTROL for item in output_receipts)
    evidence_ids = [
        str(item.evidence_id)
        for item in outcomes
        if item.outcome in {"EVIDENCE_STORED_PENDING_GROUNDING", "NO_ROUTE_COMPLETE"}
    ]
    receipt = {
        "schema_version": "discord-native-coordinator-live-qualification-v1",
        "observed_at": observed_at.isoformat(),
        "provider": {
            "application_id_digest": hashlib.sha256(application_id.encode()).hexdigest(),
            "bot_user_id_digest": hashlib.sha256(bot_user_id.encode()).hexdigest(),
            "declared_scope_digest": hashlib.sha256(scope.encode()).hexdigest(),
            "guild_count": len(guild_ids),
            "guild_identity_digest": _digest(
                [hashlib.sha256(item.encode()).hexdigest() for item in guild_ids]
            ),
        },
        "raw_custody": {
            "confirmed_pages": len(raw_receipts),
            "page_digest": _digest([item.page_digest for item in raw_receipts]),
            "raw_kafka_position_digest": _digest(
                [
                    f"{item.broker_receipt.stream_name}:{item.broker_receipt.partition}:"
                    f"{item.broker_receipt.offset}"
                    for item in raw_receipts
                ]
            ),
        },
        "normalization_delivery": {
            "raw_delivery_receipts": len(normalization_receipts),
            "normalized_envelopes": normalized_count,
            "controls": control_count,
            "dlq": sum(item.kind is NormalizationOutputKindV1.DLQ for item in output_receipts),
            "output_signature_digest": _digest(signatures),
        },
        "coverage": dict(sorted(coverage.items())),
        "trusted_channel_access_count": len(message_channels),
        "coordinator": {
            "cluster_id": _CLUSTER_ID,
            "outcomes": dict(sorted(outcome_counts.items())),
            "durable_delivery_count": len(outcomes),
            "canonical_evidence_count": len(evidence_ids),
            "evidence_identity_digest": _digest(evidence_ids),
        },
        "shared_coordinator_delivery": True,
        "model_or_think_runs": 0,
        "limitations": [
            "current bot-visible REST history is not complete provider history",
            "absence is not deletion evidence",
            "Gateway lifecycle and durable Gateway cursor recovery were not exercised",
            "attachment bytes and voice media were not read",
            "production supervision and sustained rate behavior were not qualified",
        ],
    }
    _write_once(output / "receipt.json", _canonical_bytes(receipt))
    return receipt


def main() -> int:
    args = _parser().parse_args()
    try:
        receipt = _run(args)
    except Exception as error:
        print(f"Discord coordinator live qualification failed: {type(error).__name__}")
        return 1
    print(_canonical_bytes(receipt).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
