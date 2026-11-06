from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from pydantic import SecretStr

from fyralis.connectors.miro import (
    MiroCheckpointV1,
    MiroInstallationV1,
    MiroRawNormalizerV1,
    MiroReadOnlyClientV1,
    authority_digest,
    capture_next,
    read_miro_token_context_v1,
    trusted_miro_authority_v1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    deliver_raw_message_v1,
    deserialize_raw_capture_message,
    raw_broker_message_bytes_v3,
)
from fyralis.connectors.runtime.types import (
    NormalizationDeliveryReceiptV1,
    NormalizationOutputKindV1,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import SourceInstanceId, SystemClock, TenantId
from fyralis.ingestion import IngestionCoordinator, NormalizedDeliveryV1


class Checkpoints:
    def __init__(self, current: MiroCheckpointV1) -> None:
        self.current = current

    def advance(self, previous: MiroCheckpointV1, successor: MiroCheckpointV1) -> None:
        if previous != self.current:
            raise RuntimeError("Miro checkpoint compare-and-swap failed")
        self.current = successor


class OffsetReceipts:
    def __init__(self) -> None:
        self.receipts: list[NormalizationDeliveryReceiptV1] = []

    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        self.receipts.append(receipt)


def _load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _configuration(
    *,
    context: Any,
    tenant_id: str,
    generation: int,
    board_ids: tuple[str, ...],
) -> MiroInstallationV1:
    return MiroInstallationV1(
        tenant_id=TenantId(tenant_id),
        source_instance_id=SourceInstanceId(f"miro:{tenant_id}"),
        connector_installation_id="miro-native-live-qualification",
        installation_generation=generation,
        team_id=context.team_id,
        user_id=context.user_id,
        credential_reference="secret-ref:miro/native-live-qualification",
        scopes=context.scopes,
        selected_board_ids=board_ids,
        required_compartments=frozenset({"miro-native-live-private"}),
        enabled=True,
        page_size=50,
        maximum_pages=100,
        maximum_items=50_000,
    )


def _capture_run(
    authority: MiroInstallationV1,
    *,
    token: SecretStr,
    run_id: str,
    captured_at: datetime,
    objects: S3RawObjectStore,
    publisher: KafkaConfirmedPublisher,
    coordinator: IngestionCoordinator | None = None,
    descriptor: SourceDescriptor | None = None,
) -> dict[str, Any]:
    checkpoint = MiroCheckpointV1(
        authority_digest=authority_digest(authority),
        run_id=run_id,
        captured_at=captured_at,
    )
    checkpoints = Checkpoints(checkpoint)
    client = MiroReadOnlyClientV1(authority, token)
    offsets = OffsetReceipts()
    normalization_broker = KafkaNormalizationBroker(publisher)
    discovered: set[str] = set()
    raw_digests: list[str] = []
    raw_object_keys: list[str] = []
    evidence_ids: list[str] = []
    normalized_count = 0
    control_count = 0
    outcomes: list[str] = []

    while checkpoints.current.kind != "done":
        before = checkpoints.current
        step = capture_next(
            authority,
            before,
            client=client,
            objects=objects,
            reader=objects,
            broker=publisher,
            checkpoints=checkpoints,
            current_authority=lambda: authority,
        )
        raw_digests.append(step.custody.page_digest)
        raw_object_keys.append(step.custody.object_receipt.object_key)
        if before.kind == "discovery":
            discovered.update(step.control.resource_ids)
        raw_message = raw_broker_message_bytes_v3(step.custody)
        raw_delivery = RawDeliveryV1(
            stream_name=step.custody.broker_receipt.stream_name,
            partition=step.custody.broker_receipt.partition,
            offset=step.custody.broker_receipt.offset,
            message=raw_message,
        )
        normalizer = MiroRawNormalizerV1(authority, before)
        message_outputs = normalizer(
            deserialize_raw_capture_message(raw_message),
            objects.read(step.custody.object_receipt.object_key),
            raw_delivery,
        )
        # The runtime validates and repeats the deterministic normalization before publishing.
        receipt = deliver_raw_message_v1(
            raw_delivery,
            objects=objects,
            broker=normalization_broker,
            offsets=offsets,
            normalizer=normalizer,
        )
        if len(message_outputs) != len(receipt.publish_receipts):
            raise RuntimeError("Miro normalization output accounting mismatch")
        for output, publication in zip(message_outputs, receipt.publish_receipts, strict=True):
            if output.kind is NormalizationOutputKindV1.CONTROL:
                control_count += 1
                continue
            if output.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
                raise RuntimeError("Miro live qualification produced a DLQ outcome")
            normalized_count += 1
            if coordinator is None or descriptor is None:
                raise RuntimeError("Miro discovery unexpectedly produced canonical output")
            outcome = coordinator.coordinate_bounded_source_v1(
                NormalizedDeliveryV1(
                    cluster_id="miro-native-live-qualification",
                    stream_name=publication.stream_name,
                    partition=publication.partition,
                    offset=publication.offset,
                    envelope_bytes=output.payload,
                ),
                authority=trusted_miro_authority_v1(authority),
                active_descriptor=descriptor,
            )
            outcomes.append(outcome.outcome)
            if outcome.outcome == "QUARANTINED":
                raise RuntimeError("Miro canonical delivery was quarantined")
            evidence_ids.append(str(outcome.evidence_id))

    return {
        "control_count": control_count,
        "discovered_board_ids": tuple(sorted(discovered)),
        "evidence_ids": tuple(evidence_ids),
        "normalized_count": normalized_count,
        "outcomes": tuple(outcomes),
        "raw_digests": tuple(raw_digests),
        "raw_object_keys": tuple(raw_object_keys),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--credentials", type=Path, required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--database-url-env", default="FYRALIS_MIRO_DATABASE_URL")
    args = parser.parse_args()

    credential_env = _load_env(args.credentials)
    token = SecretStr(credential_env["FYRALIS_MIRO_ACCESS_TOKEN"])
    context = read_miro_token_context_v1(token)
    started_at = datetime.now(UTC).replace(microsecond=0)
    run_stamp = started_at.strftime("%Y%m%dT%H%M%SZ").lower()
    tenant_id = f"tenant-miro-live-{run_stamp}"
    database_url = os.environ[args.database_url_env]
    kafka = KafkaRuntimeConfig(
        bootstrap_servers=os.environ.get("FYRALIS_MIRO_KAFKA_BOOTSTRAP", "localhost:9092"),
        client_id=f"miro-live-{run_stamp}",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        publish_timeout_seconds=10,
        flush_timeout_seconds=10,
        poll_timeout_seconds=5,
        admin_timeout_seconds=10,
    )
    objects = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket=os.environ.get("FYRALIS_MIRO_S3_BUCKET", "fyralis-v1-raw"),
            endpoint_url=os.environ.get("FYRALIS_MIRO_S3_ENDPOINT", "http://localhost:9000"),
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
        )
    )
    publisher = KafkaConfirmedPublisher(kafka)

    def connect() -> Any:
        return psycopg.connect(database_url)

    try:
        objects.check_ready()
        publisher.check_ready(
            topics=("fyralis.v1.raw.miro", "fyralis.v1.normalized.miro", "fyralis.v1.control.miro")
        )
        discovery_authority = _configuration(
            context=context, tenant_id=tenant_id, generation=1, board_ids=()
        )
        discovery = _capture_run(
            discovery_authority,
            token=token,
            run_id=f"miro-discovery-{run_stamp}",
            captured_at=started_at,
            objects=objects,
            publisher=publisher,
        )
        board_ids = discovery["discovered_board_ids"]
        if not board_ids:
            raise RuntimeError("Miro automatic discovery found no visible boards")
        authority = _configuration(
            context=context, tenant_id=tenant_id, generation=2, board_ids=board_ids
        )
        descriptor = SourceDescriptor(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            descriptor_version=1,
            source_type="miro",
            semantic_role=(
                "automatically discovered visible Miro board and supported item snapshots"
            ),
            authority_notes="credential-owned team; boards:read required; write capability unused",
            freshness_notes="bounded native live qualification snapshot",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
        ledger = EvidenceLedger(connect, clock=SystemClock())
        ledger.register_source(descriptor)
        coordinator = IngestionCoordinator(
            connect,
            ledger,
            clock=lambda: datetime.now(UTC),
            source_grounding_policy_version="miro-board-v1",
            accepted_normalizer_version="miro-evidence-v1",
        )
        acquisition = _capture_run(
            authority,
            token=token,
            run_id=f"miro-acquisition-{run_stamp}",
            captured_at=started_at,
            objects=objects,
            publisher=publisher,
            coordinator=coordinator,
            descriptor=descriptor,
        )
        with connect() as connection:
            rows = connection.execute(
                """
                SELECT evidence_id, source_item_key, stable_payload_digest
                FROM evidence.items
                WHERE tenant_id = %s AND source_instance_id = %s
                ORDER BY evidence_sequence
                """,
                (str(authority.tenant_id), str(authority.source_instance_id)),
            ).fetchall()
            delivery_count = connection.execute(
                """
                SELECT count(*) FROM ingestion.normalized_delivery_receipts
                WHERE tenant_id = %s AND cluster_id = 'miro-native-live-qualification'
                """,
                (str(authority.tenant_id),),
            ).fetchone()[0]
        proof = {
            "schema_version": "miro-native-live-qualification-v1",
            "started_at": started_at.isoformat().replace("+00:00", "Z"),
            "tenant_id": tenant_id,
            "team_id_digest": _digest(context.team_id),
            "user_id_digest": _digest(context.user_id),
            "granted_scopes": list(context.scopes),
            "transport_methods": ["GET"],
            "automatic_discovery": {
                "board_count": len(board_ids),
                "board_id_digests": [_digest(board_id) for board_id in board_ids],
                "raw_page_count": len(discovery["raw_digests"]),
                "raw_page_digests": list(discovery["raw_digests"]),
                "control_count": discovery["control_count"],
            },
            "acquisition": {
                "raw_page_count": len(acquisition["raw_digests"]),
                "raw_page_digests": list(acquisition["raw_digests"]),
                "raw_object_key_digests": [_digest(key) for key in acquisition["raw_object_keys"]],
                "normalized_count": acquisition["normalized_count"],
                "control_count": acquisition["control_count"],
                "canonical_outcomes": list(acquisition["outcomes"]),
            },
            "database": {
                "source_descriptor_count": 1,
                "evidence_count": len(rows),
                "normalized_delivery_receipt_count": delivery_count,
                "evidence_id_digests": [_digest(str(row[0])) for row in rows],
                "source_item_key_digests": [_digest(str(row[1])) for row in rows],
                "stable_payload_digests": [str(row[2]) for row in rows],
            },
            "claims": {
                "provider_live": True,
                "raw_custody_s3": True,
                "durable_kafka_publication": True,
                "canonical_evidence_postgres": True,
                "production_qualified": False,
                "complete_team_inventory": False,
                "deletion_lifecycle_complete": False,
            },
        }
        args.artifact.parent.mkdir(parents=True, exist_ok=True)
        args.artifact.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")
        print(json.dumps(proof, sort_keys=True))
    finally:
        publisher.close()
        objects.close()


if __name__ == "__main__":
    main()
