"""Proven terminal retirement of withdrawn Telegram V2 normalized Evidence only."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from psycopg import Connection

from fyralis.app.managed_native_chat_authority import current_managed_chat_authority_v2
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.telegram_current import (
    load_current_telegram_configuration_v2,
    load_current_telegram_native_chat_authority_v2,
    telegram_runtime_generation_v1,
)
from fyralis.app.telegram_native_authority import telegram_native_chat_authority_v2
from fyralis.app.telegram_onboarding import read_telegram_installation_v1
from fyralis.app.telegram_onboarding_runtime import _load_authority
from fyralis.connectors.runtime import (
    NormalizationOutputV1,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectReader,
    deserialize_raw_capture_message,
)
from fyralis.connectors.runtime.types import raw_broker_message_bytes_v3
from fyralis.connectors.telegram import TelegramInstallationConfigV1
from fyralis.connectors.telegram.managed import (
    TelegramManagedControlV2,
    TelegramManagedRawNormalizerV2,
)
from fyralis.connectors.telegram.types import TelegramNormalizationLimitsV1
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import (
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    RejectedNormalizedEnvelopeV1,
    TrustedNativeChatAuthorityV1,
    adapt_native_chat_snapshot_v1,
    serialize_normalized_envelope_v1,
)

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_telegram_runtime import (
        TelegramSourceOnboardingRuntimeConfigV1,
    )

ConnectionFactory = Callable[[], Connection[Any]]
TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2 = ProducerVersionsV1(
    connector_version="telegram-native-v1",
    parser_version="telegram-parser-v1",
    normalizer_version="telegram-native-v2",
)
_REASON = "retired_native_evidence_generation"


def _read(path: Path) -> TelegramInstallationConfigV1:
    if (
        not path.is_absolute()
        or path.is_symlink()
        or not path.is_file()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 1_048_576
    ):
        raise PermissionError("Retired Telegram installation is unavailable or unprotected")
    return read_telegram_installation_v1(path)


def _original_configuration(
    configuration: TelegramSourceOnboardingRuntimeConfigV1, generation: int, tenant_id: str
) -> TelegramInstallationConfigV1:
    floor = _load_authority(configuration.authority_path)
    selected = telegram_runtime_generation_v1(configuration, generation)
    authority = _load_authority(selected.authority_path)
    old, prepared = (
        _read(selected.active_installation_path),
        _read(selected.prepared_installation_path),
    )
    if (
        authority != floor.model_copy(update={"installation_generation": generation})
        or prepared.enabled
        or not old.enabled
        or prepared.model_copy(update={"enabled": True}) != old
        or old.tenant_id != tenant_id
        or old.tenant_id != floor.tenant_id
        or old.source_instance_id != floor.source_instance_id
        or old.connector_installation_id != floor.connector_installation_id
        or old.installation_generation != generation
        or old.account_owner_principal_id != floor.account_owner_principal_id
        or old.api_id_reference != floor.api_id_reference
        or old.api_hash_reference != floor.api_hash_reference
        or old.session_encryption_key_reference != floor.session_encryption_key_reference
        or old.limits != floor.limits
    ):
        raise PermissionError("Retired Telegram configuration differs from exact protected review")
    return old


def _original_outputs(
    envelope: NormalizedEnvelopeV1 | TelegramManagedControlV2,
    old: TelegramInstallationConfigV1,
    connect: ConnectionFactory,
    reader: RawObjectReader,
) -> tuple[NormalizationOutputV1, ...]:
    lineage = envelope.raw_lineage
    with connect() as c:
        rows = c.execute(
            "SELECT command_payload,receipt_payload,command_digest "
            "FROM connector_runtime.raw_capture_attempts "
            "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s "
            "AND installation_generation=%s AND status='complete' "
            "AND receipt_payload->'object_receipt'->>'object_key'=%s LIMIT 2",
            (
                old.tenant_id,
                old.source_instance_id,
                old.connector_installation_id,
                old.installation_generation,
                lineage.raw_object_key,
            ),
        ).fetchall()
    if len(rows) != 1:
        raise PermissionError("Retired Telegram Evidence lacks unique complete original custody")
    command = RawCaptureCommandV3.model_validate_json(json.dumps(rows[0][0]), strict=True)
    receipt = RawCustodyReceiptV3.model_validate_json(json.dumps(rows[0][1]), strict=True)
    expected = RawCaptureCommandV3.model_validate(
        receipt.model_dump(mode="python", include=set(RawCaptureCommandV3.model_fields)),
        strict=True,
    )
    digest = hashlib.sha256(
        json.dumps(
            command.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    if (
        command != expected
        or digest != rows[0][2]
        or receipt.tenant_id != old.tenant_id
        or receipt.source_instance_id != old.source_instance_id
        or receipt.connector_installation_id != old.connector_installation_id
        or receipt.installation_generation != old.installation_generation
        or receipt.page_digest != lineage.raw_content_digest
        or receipt.stream_name != lineage.raw_topic
        or receipt.ingress_kind != "telegram_process"
        or lineage.ingress_kind != "telegram_process"
        or lineage.delivery_id != f"{lineage.raw_topic}:{lineage.partition}:{lineage.offset}"
    ):
        raise PermissionError("Retired Telegram original command, receipt or lineage differs")
    raw = reader.read(lineage.raw_object_key)
    if (
        len(raw) > TelegramNormalizationLimitsV1().max_raw_bundle_bytes
        or len(raw) != receipt.object_receipt.content_length
        or hashlib.sha256(raw).hexdigest() != receipt.page_digest
    ):
        raise PermissionError("Retired Telegram original bytes exceed or differ from custody")
    wire = raw_broker_message_bytes_v3(receipt)
    outputs = TelegramManagedRawNormalizerV2(old, producer_versions=envelope.producer_versions)(
        deserialize_raw_capture_message(wire),
        raw,
        RawDeliveryV1(
            stream_name=lineage.raw_topic,
            partition=lineage.partition,
            offset=lineage.offset,
            message=wire,
        ),
    )
    return outputs


def _retirement_context(
    configuration: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    floor: Any,
    tenant_id: str,
    store: PostgresSourceConnectionStoreV1,
    authority_connect: ConnectionFactory,
    asserted: AuthorityAssertionV1,
) -> tuple[TelegramInstallationConfigV1, TrustedNativeChatAuthorityV1, Callable[[], None]] | None:
    def current_chat() -> TrustedNativeChatAuthorityV1 | None:
        return load_current_telegram_native_chat_authority_v2(
            configuration, store=store, tenant_id=tenant_id
        )

    if (
        asserted.tenant_id != tenant_id
        or asserted.source_type != "telegram"
        or asserted.source_instance_id != floor.source_instance_id
        or asserted.connector_installation_id != floor.connector_installation_id
        or asserted.installation_generation < floor.installation_generation
    ):
        raise PermissionError("Retired Telegram Evidence differs from the configured source")
    latest = store.latest_generation(
        connector_installation_id=floor.connector_installation_id,
        minimum_generation=floor.installation_generation,
    )
    if asserted.installation_generation >= latest:
        return None
    predecessor = store.load(
        connector_installation_id=floor.connector_installation_id,
        installation_generation=asserted.installation_generation,
    )
    successor = store.load(
        connector_installation_id=floor.connector_installation_id,
        installation_generation=latest,
    )
    if (
        predecessor is None
        or predecessor.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
        or successor is None
        or successor.snapshot.state
        not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
    ):
        return None
    if not any(r.to_state is SourceConnectionStateV1.ACTIVE for r in predecessor.receipts):
        raise PermissionError("Retired Telegram predecessor was never explicitly activated")
    old = _original_configuration(configuration, asserted.installation_generation, tenant_id)
    current = load_current_telegram_configuration_v2(
        configuration, store=store, tenant_id=tenant_id
    )
    trusted_current = current_managed_chat_authority_v2(authority_connect, current_chat)
    if (
        current is None
        or trusted_current is None
        or predecessor.snapshot.authority_reference != successor.snapshot.authority_reference
    ):
        return None
    if (
        old.expected_account_user_id != current.expected_account_user_id
        or old.account_owner_principal_id != current.account_owner_principal_id
    ):
        raise PermissionError("Retired Telegram account/owner differs from the approved successor")
    # Historical adapter input only: prior ACTIVE receipt + immutable reviewed fields
    # justify reconstructing that former state. Never persist or serve this copied state.
    historical = predecessor.snapshot.model_copy(update={"state": SourceConnectionStateV1.ACTIVE})
    trusted_old = telegram_native_chat_authority_v2(
        old, historical, session_reference=configuration.session_secret_reference.secret_id
    )

    def recheck() -> None:
        fresh = store.load(
            connector_installation_id=floor.connector_installation_id,
            installation_generation=latest,
        )
        if (
            fresh is None
            or fresh.snapshot != successor.snapshot
            or store.latest_generation(
                connector_installation_id=floor.connector_installation_id,
                minimum_generation=floor.installation_generation,
            )
            != latest
            or load_current_telegram_configuration_v2(
                configuration, store=store, tenant_id=tenant_id
            )
            != current
            or current_managed_chat_authority_v2(authority_connect, current_chat) != trusted_current
        ):
            raise PermissionError("Telegram successor changed during retired Evidence validation")

    return old, trusted_old, recheck


def build_retired_telegram_evidence_callback(
    configuration: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader | None,
    cluster_id: str,
) -> Callable[[RawDeliveryV1, NormalizedEnvelopeV1], bool]:
    """Use the existing terminal journal; never reactivate a source or apply old content."""
    if not cluster_id or cluster_id != cluster_id.strip():
        raise ValueError("Telegram Evidence retirement requires exact cluster identity")
    floor = _load_authority(configuration.authority_path)
    if floor.tenant_id != tenant_id:
        raise PermissionError("Telegram retirement tenant differs from its configured authority")
    store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=tenant_id)

    def retire(delivery: RawDeliveryV1, envelope: NormalizedEnvelopeV1) -> bool:
        asserted = envelope.authority_assertion
        context = _retirement_context(
            configuration,
            floor=floor,
            tenant_id=tenant_id,
            store=store,
            authority_connect=authority_connect,
            asserted=asserted,
        )
        if context is None:
            return False
        old, trusted_old, recheck = context
        if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
            raise PermissionError(
                "Telegram Evidence retirement does not accept controls or transitions"
            )
        if serialize_normalized_envelope_v1(envelope) != delivery.message:
            raise PermissionError(
                "Retired Telegram wire differs from the canonical original envelope"
            )
        digest = hashlib.sha256(delivery.message).hexdigest()
        with connect() as c:
            known = c.execute(
                "SELECT 1 FROM ingestion.normalized_delivery_receipts "
                "WHERE normalized_wire_digest=%s "
                "AND validated_authority @> %s::jsonb "
                "AND outcome='EVIDENCE_STORED_PENDING_GROUNDING' LIMIT 1",
                (digest, json.dumps(asserted.model_dump(mode="json"))),
            ).fetchone()
            terminal = c.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts WHERE cluster_id=%s "
                "AND stream_name=%s AND partition_id=%s AND offset_id=%s AND payload_digest=%s "
                "AND outcome='QUARANTINED' AND reason=%s",
                (
                    cluster_id,
                    delivery.stream_name,
                    delivery.partition,
                    delivery.offset,
                    digest,
                    _REASON,
                ),
            ).fetchone()
        if known is None and terminal is None:
            if envelope.producer_versions != TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2:
                raise PermissionError(
                    "Pending retired Telegram producer versions differ from managed V2"
                )
            if reader is None:
                raise PermissionError("Pending retired Telegram Evidence requires original custody")
            if delivery.message not in tuple(
                output.payload
                for output in _original_outputs(envelope, old, connect, reader)
                if output.kind.value == "normalized_envelope"
            ):
                raise PermissionError(
                    "Retired Telegram full normalized wire differs from original custody"
                )
        descriptor = SourceDescriptor(
            tenant_id=old.tenant_id,
            source_instance_id=old.source_instance_id,
            source_type="telegram",
            descriptor_version=1,
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            semantic_role="retired selected Telegram Evidence validation",
            authority_notes="exact former review",
            freshness_notes="no current authority or semantic application",
        )
        if isinstance(
            adapt_native_chat_snapshot_v1(
                envelope, authority=trusted_old, active_descriptor=descriptor
            ),
            RejectedNormalizedEnvelopeV1,
        ):
            raise PermissionError(
                "Retired Telegram Evidence fails its original typed source contract"
            )
        recheck()
        return True

    return retire


def build_retired_telegram_control_callback(
    configuration: TelegramSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    reader: RawObjectReader,
) -> Callable[[bytes], bool]:
    """Prove an unknown withdrawn control's full wire; the handler owns its terminal no-op."""
    floor = _load_authority(configuration.authority_path)
    if floor.tenant_id != tenant_id:
        raise PermissionError(
            "Telegram control retirement tenant differs from configured authority"
        )
    store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=tenant_id)

    def retire(payload: bytes) -> bool:
        control = TelegramManagedControlV2.model_validate_json(payload, strict=True)
        context = _retirement_context(
            configuration,
            floor=floor,
            tenant_id=tenant_id,
            store=store,
            authority_connect=authority_connect,
            asserted=control.authority_assertion,
        )
        if context is None:
            return False
        old, trusted_old, recheck = context
        if (
            control.producer_versions != TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2
            or control.authority_digest != trusted_old.authority_digest
            or control.model_dump_json().encode() != payload
        ):
            raise PermissionError("Retired Telegram control differs from its original typed wire")
        selected = {
            tuple(json.loads(item.reference_value))
            for item in trusted_old.accepted_references
            if item.reference_namespace == "telegram.dialog.identity.v2"
        }
        if any((m.account_user_id, m.chat_id) not in selected for m in control.mutations):
            raise PermissionError("Retired Telegram control is outside its original reviewed scope")
        if payload not in tuple(
            output.payload
            for output in _original_outputs(control, old, connect, reader)
            if output.kind.value == "control"
        ):
            raise PermissionError(
                "Retired Telegram full control wire differs from original custody"
            )
        recheck()
        return True

    return retire
