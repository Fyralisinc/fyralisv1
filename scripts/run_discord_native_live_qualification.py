from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from pydantic import SecretStr

from fyralis.connectors.discord import (
    DISCORD_NATIVE_INTENTS,
    DiscordMessageRecordV1,
    DiscordNativeAuthorityV1,
    DiscordNativeLimitsV1,
    DiscordReadOnlyClientV1,
    build_discord_native_connector_v1,
    discord_evidence_candidate_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    RawCustodyReceiptV3,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceLedger,
    RevisionCapability,
    RouteReadinessPolicy,
    SourceDescriptor,
    canonical_evidence_candidate_bytes,
)
from fyralis.foundation import AccessLabel, SourceInstanceId

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_TOKEN_VARIABLE = "FYRALIS_DISCORD_BOT_TOKEN"
_SCOPE_VARIABLE = "FYRALIS_DISCORD_SCOPE"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded read-only Discord native live qualification"
    )
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--tenant-id", default="native-ingestion-live-discord")
    parser.add_argument("--database-url-env", default="FYRALIS_DATABASE_URL")
    parser.add_argument("--s3-endpoint", default="http://127.0.0.1:9000")
    parser.add_argument("--s3-bucket", default="fyralis-v1-raw")
    parser.add_argument("--kafka-bootstrap", default="127.0.0.1:9092")
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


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


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _digest_values(values: list[str]) -> str:
    return hashlib.sha256(_canonical_bytes(sorted(values))).hexdigest()


def _database_url(variable: str) -> str:
    value = os.environ.get(variable)
    if value is None or not value.strip():
        raise ValueError("Discord qualification database credential is unavailable")
    return value


def _replay(args: argparse.Namespace, output: Path) -> dict[str, object]:
    normalized_path = output / "private" / "normalized-candidates.json"
    if normalized_path.is_symlink() or not normalized_path.is_file():
        raise ValueError("Discord normalized replay artifact is unavailable")
    raw = normalized_path.read_bytes()
    values = json.loads(raw)
    if type(values) is not list:
        raise ValueError("Discord normalized replay artifact is malformed")
    candidates = [
        EvidenceCandidate.model_validate_json(_canonical_bytes(item), strict=True)
        for item in values
    ]
    database_url = _database_url(args.database_url_env)

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=10)

    ledger = EvidenceLedger(connect)
    evidence_ids: list[str] = []
    dispositions: list[str] = []
    for candidate in candidates:
        command_id = (
            "discord-live:"
            + hashlib.sha256(canonical_evidence_candidate_bytes(candidate)).hexdigest()
        )
        result = ledger.append(
            candidate,
            command_id,
            route_readiness_policy=RouteReadinessPolicy.SOURCE_INGESTION_V1,
        )
        evidence_ids.append(str(result.evidence.evidence_id))
        dispositions.append(result.disposition.value)
    receipt = {
        "schema_version": "discord-native-live-replay-v2",
        "candidate_count": len(candidates),
        "candidate_digest": _digest_values(
            [
                hashlib.sha256(canonical_evidence_candidate_bytes(candidate)).hexdigest()
                for candidate in candidates
            ]
        ),
        "evidence_identity_digest": _digest_values(evidence_ids),
        "replayed_command_count": len(evidence_ids),
        "stored_disposition_digest": _digest_values(dispositions),
        "credential_present": _TOKEN_VARIABLE in os.environ,
        "provider_calls": 0,
        "model_or_think_runs": 0,
    }
    _write_once(output / "replay-receipt-v2.json", _canonical_bytes(receipt))
    return receipt


def _run(args: argparse.Namespace) -> dict[str, object]:
    output = _external_directory(args.output_root)
    if args.replay_only:
        return _replay(args, output)
    if not args.acknowledge_live_read:
        raise ValueError("Discord live qualification requires --acknowledge-live-read")
    declared_scope = os.environ.get(_SCOPE_VARIABLE)
    if declared_scope is None or not declared_scope.strip():
        raise ValueError("Discord live qualification requires an explicit source scope")
    token = os.environ.get(_TOKEN_VARIABLE)
    if token is None or not token:
        raise ValueError("Discord bot credential is unavailable")
    observed_at = datetime.now(UTC)
    credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
    discovery = DiscordReadOnlyClientV1(credential)
    application_id, bot_user_id = discovery.discover_application_and_bot()
    guild_ids = discovery.discover_guild_ids()
    if not guild_ids:
        raise ValueError("Discord bot has no accessible guild")

    kafka = KafkaRuntimeConfig(
        bootstrap_servers=args.kafka_bootstrap,
        client_id=f"fyralis-discord-live-{observed_at.strftime('%Y%m%d%H%M%S')}",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        publish_timeout_seconds=30,
        flush_timeout_seconds=30,
        admin_timeout_seconds=30,
    )
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=args.s3_bucket,
            endpoint_url=args.s3_endpoint,
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="native-live-qualification",
        )
    )
    publisher = KafkaConfirmedPublisher(kafka)
    database_url = _database_url(args.database_url_env)

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=10)

    ledger = EvidenceLedger(connect)
    raw_receipts: list[RawCustodyReceiptV3] = []
    candidates: list[EvidenceCandidate] = []
    coverage_counts: Counter[str] = Counter()
    inserted = duplicate = 0
    nonsemantic_messages = 0
    evidence_ids: list[str] = []
    source_digests: list[str] = []
    try:
        objects.check_ready()
        publisher.check_ready(topics=("fyralis.v1.raw.discord",))
        for guild_id in guild_ids:
            source_digest = hashlib.sha256(guild_id.encode()).hexdigest()
            source_digests.append(source_digest)
            authority = DiscordNativeAuthorityV1(
                enabled=True,
                tenant_id=args.tenant_id,
                source_instance_id=SourceInstanceId(f"discord:guild:{guild_id}"),
                connector_installation_id=f"discord-native-{source_digest[:24]}",
                installation_generation=1,
                application_id=application_id,
                bot_user_id=bot_user_id,
                guild_id=guild_id,
                bot_token_reference=EnvironmentSecretReferenceV1(variable_name=_TOKEN_VARIABLE),
                granted_intents=DISCORD_NATIVE_INTENTS,
                include_audit_log=True,
                limits=DiscordNativeLimitsV1(),
            )
            run = build_discord_native_connector_v1(
                authority,
                lambda: DiscordReadOnlyClientV1(credential),
                current_authority=authority.model_copy,
                objects=objects,
                broker=publisher,
            ).snapshot_guild(observed_at=observed_at)
            raw_receipts.extend(run.custody)
            coverage_counts.update(item.disposition.value for item in run.coverage.items)
            ledger.register_source(
                SourceDescriptor(
                    source_instance_id=authority.source_instance_id,
                    tenant_id=authority.tenant_id,
                    descriptor_version=1,
                    source_type="discord",
                    semantic_role="guild channel message evidence",
                    authority_notes="bot-visible guild and channel scope with exact channel access",
                    freshness_notes="bounded current accessible REST history at qualification time",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
            for record in run.records:
                if not isinstance(record, DiscordMessageRecordV1):
                    continue
                if not record.content.strip() and not record.attachments:
                    nonsemantic_messages += 1
                    continue
                candidate = discord_evidence_candidate_v1(
                    authority,
                    record,
                    AccessLabel(
                        tenant_id=authority.tenant_id,
                        required_compartments=frozenset(
                            {f"discord:guild:{record.guild_id}:channel:{record.channel_id}"}
                        ),
                    ),
                )
                candidates.append(candidate)

        normalized_bytes = _canonical_bytes(
            [candidate.model_dump(mode="json") for candidate in candidates]
        )
        _write_once(output / "private" / "normalized-candidates.json", normalized_bytes)
        replayed = [
            EvidenceCandidate.model_validate_json(_canonical_bytes(item), strict=True)
            for item in json.loads(normalized_bytes)
        ]
        if [canonical_evidence_candidate_bytes(item) for item in replayed] != [
            canonical_evidence_candidate_bytes(item) for item in candidates
        ]:
            raise ValueError("Discord normalized candidate replay changed bytes")
        for candidate in replayed:
            command_id = (
                "discord-live:"
                + hashlib.sha256(canonical_evidence_candidate_bytes(candidate)).hexdigest()
            )
            result = ledger.append(
                candidate,
                command_id,
                route_readiness_policy=RouteReadinessPolicy.SOURCE_INGESTION_V1,
            )
            evidence_ids.append(str(result.evidence.evidence_id))
            if result.disposition.value == "duplicate":
                duplicate += 1
            else:
                inserted += 1
    finally:
        publisher.close()
        objects.close()

    raw_page_digests = [receipt.page_digest for receipt in raw_receipts]
    normalized_digests = [
        hashlib.sha256(canonical_evidence_candidate_bytes(candidate)).hexdigest()
        for candidate in candidates
    ]
    receipt = {
        "schema_version": "discord-native-live-qualification-v1",
        "observed_at": observed_at.isoformat(),
        "provider": {
            "application_id_digest": hashlib.sha256(application_id.encode()).hexdigest(),
            "bot_user_id_digest": hashlib.sha256(bot_user_id.encode()).hexdigest(),
            "guild_count": len(guild_ids),
            "guild_identity_digest": _digest_values(source_digests),
            "declared_scope_digest": hashlib.sha256(declared_scope.encode()).hexdigest(),
        },
        "raw_custody": {
            "confirmed_pages": len(raw_receipts),
            "page_digest": _digest_values(raw_page_digests),
            "object_keys_digest": _digest_values(
                [receipt.object_receipt.object_key for receipt in raw_receipts]
            ),
            "kafka_positions_digest": _digest_values(
                [
                    f"{receipt.broker_receipt.stream_name}:"
                    f"{receipt.broker_receipt.partition}:"
                    f"{receipt.broker_receipt.offset}"
                    for receipt in raw_receipts
                ]
            ),
        },
        "normalization": {
            "candidate_count": len(candidates),
            "nonsemantic_message_controls": nonsemantic_messages,
            "candidate_digest": _digest_values(normalized_digests),
            "provider_off_replay_equal": True,
        },
        "coverage": dict(sorted(coverage_counts.items())),
        "canonical_evidence": {
            "inserted": inserted,
            "duplicates": duplicate,
            "total": len(evidence_ids),
            "evidence_identity_digest": _digest_values(evidence_ids),
        },
        "limitations": [
            "current bot-visible REST history is not complete provider history",
            "absence is not deletion evidence",
            "Gateway lifecycle and durable Gateway cursor recovery were not exercised",
            "attachment metadata was normalized; attachment bytes and voice media were not read",
            "production supervision and sustained rate behavior were not qualified",
            "shared normalized Kafka topic and EvidenceCoordinator capability are not present "
            "on this branch",
        ],
        "shared_coordinator_delivery": False,
        "model_or_think_runs": 0,
    }
    _write_once(output / "receipt.json", _canonical_bytes(receipt))
    return receipt


def main() -> int:
    args = _parser().parse_args()
    try:
        receipt = _run(args)
    except Exception as error:
        print(f"Discord native live qualification failed: {type(error).__name__}", flush=True)
        return 1
    print(_canonical_bytes(receipt).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
