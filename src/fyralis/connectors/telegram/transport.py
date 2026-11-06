"""Strict transport wrapper for existing TDLib semantic and lifecycle replay."""

import hashlib
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawDeliveryV1,
)
from fyralis.connectors.telegram_documents import adapt_telegram_message_v1
from fyralis.evidence import EvidenceKind, RevisionCapability
from fyralis.foundation import Contract
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

from .errors import TelegramAcquisitionError
from .lifecycle import TelegramLifecycleMutationV1, normalize_telegram_lifecycle_updates_v1
from .normalization import (
    _BUNDLE_FIELDS,
    _closed_json,
    _decode,
    _exact,
    _replay_telegram_raw_bundle_v1,
    normalize_telegram_raw_page_v1,
)
from .types import (
    TelegramDialogPageResponseV1,
    TelegramInstallationConfigV1,
    telegram_authority_digest_v1,
)


class TelegramNativeControlV1(Contract):
    schema_version: Literal["telegram-native-control-v1"] = "telegram-native-control-v1"
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    mutations: tuple[TelegramLifecycleMutationV1, ...] = ()
    canonical_eligible: Literal[False] = False


class TelegramRawNormalizerV1:
    def __init__(
        self,
        configuration: TelegramInstallationConfigV1,
        *,
        producer_versions: ProducerVersionsV1,
        normalized_at: datetime,
        collection_version: int,
    ) -> None:
        if normalized_at.tzinfo is None or collection_version < 0:
            raise ValueError(
                "Telegram transport needs aware time and nonnegative collection version"
            )
        self.configuration = configuration
        self.producer_versions = producer_versions
        self.normalized_at = normalized_at
        self.collection_version = collection_version

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        config = self.configuration
        digest = hashlib.sha256(raw_page).hexdigest()
        if not isinstance(message, RawCaptureMessageV2) or not config.enabled:
            raise ValueError("Telegram normalization requires enabled V2 custody")
        if (
            any(
                getattr(message, name) != getattr(config, name)
                for name in (
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                )
            )
            or message.stream_name != "fyralis.v1.raw.telegram"
            or delivery.stream_name != message.stream_name
            or message.ingress_kind != "telegram_process"
            or message.object_content_digest != digest
            or message.object_content_length != len(raw_page)
        ):
            raise ValueError("Telegram raw custody authority mismatch")
        if message.resource_kind == "telegram_dialog_inventory_page":
            _validate_inventory(raw_page, config, message.resource_id)
            payload = (
                TelegramNativeControlV1(
                    authority_digest=telegram_authority_digest_v1(config), raw_digest=digest
                )
                .model_dump_json()
                .encode()
            )
            return (
                NormalizationOutputV1(
                    stream_name="fyralis.v1.control.telegram",
                    kind=NormalizationOutputKindV1.CONTROL,
                    message_key=hashlib.sha256(payload).hexdigest(),
                    payload=payload,
                ),
            )
        try:
            _, process, provider_raw, _, _, custody_kind, _ = _replay_telegram_raw_bundle_v1(
                raw_page, config
            )
            expected_kind = (
                "telegram_history_page" if custody_kind == "history" else "telegram_update_batch"
            )
            expected_resource = (
                f"account:{config.expected_account_user_id}:chat:{process.chat_id}:history"
                if custody_kind == "history"
                else f"account:{config.expected_account_user_id}:updates"
            )
            if message.resource_kind != expected_kind or message.resource_id != expected_resource:
                raise ValueError("Telegram raw resource binding mismatch")
            provider_schema = _closed_json(provider_raw, label="provider payload").get(
                "schema_version"
            )
            dossier = (
                None
                if provider_schema == "telegram-selected-lifecycle-page-v1"
                else normalize_telegram_raw_page_v1(raw_page, config)
            )
            mutations = (
                normalize_telegram_lifecycle_updates_v1(
                    raw_page, config, collection_version=self.collection_version
                )
                if message.resource_kind == "telegram_update_batch"
                and provider_schema
                in {"telegram-selected-native-page-v2", "telegram-selected-lifecycle-page-v1"}
                else ()
            )
        except TelegramAcquisitionError as error:
            raise ValueError("Telegram raw replay rejected") from error
        outputs: list[NormalizationOutputV1] = []
        trusted = TrustedSourceAuthorityV1(
            active=True,
            tenant_id=config.tenant_id,
            source_instance_id=config.source_instance_id,
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
            source_type="telegram",
        )
        for item in () if dossier is None else dossier.messages:
            assert dossier is not None
            adapted = adapt_telegram_message_v1(
                dossier,
                item.message_id,
                config,
                revision_order=self.collection_version,
                chat_id=item.chat_id,
            )
            occurrence = adapted.occurrence
            command = derive_evidence_append_command_assertion_v1(
                trusted,
                source_item_key=occurrence.document_key,
                revision_key=occurrence.revision_key,
            )
            envelope = NormalizedEnvelopeV1(
                EvidenceSnapshotEnvelopeV1(
                    schema_version=1,
                    record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
                    authority_assertion=AuthorityAssertionV1(
                        **trusted.model_dump(exclude={"active"})
                    ),
                    raw_lineage=RawLineageV1(
                        raw_object_key=message.object_key,
                        raw_content_digest_algorithm="sha256",
                        raw_content_digest=digest,
                        raw_topic=delivery.stream_name,
                        partition=delivery.partition,
                        offset=delivery.offset,
                        ingress_kind=message.ingress_kind,
                        delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
                    ),
                    producer_versions=self.producer_versions,
                    command_domain=APPEND_COMMAND_DOMAIN_V1,
                    command_id_assertion=str(command.command_id),
                    normalized_at=self.normalized_at,
                    payload=EvidenceSnapshotPayloadV1(
                        operation="upsert_snapshot",
                        source_item_key=occurrence.document_key,
                        revision_key=occurrence.revision_key,
                        predecessor_revision_key=None,
                        revision_order=self.collection_version,
                        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                        kind=EvidenceKind.MESSAGE,
                        content="\n\n".join(block.text for block in occurrence.blocks),
                        source_created_at=occurrence.source_created_at,
                        source_updated_at=occurrence.source_updated_at,
                        author_locator=occurrence.author_locator,
                        source_locator=occurrence.source_locator,
                        access_assertion=AccessAssertionV1(
                            tenant_id=config.tenant_id,
                            required_compartments=frozenset(
                                {f"telegram:grounding:{adapted.authority_digest}"}
                            ),
                        ),
                        attributes=occurrence.attributes,
                        primary_object_claim=adapted.primary_object_claim,
                    ),
                )
            )
            outputs.append(
                NormalizationOutputV1(
                    stream_name="fyralis.v1.normalized.telegram",
                    kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                    message_key=command.command_basis_digest,
                    payload=serialize_normalized_envelope_v1(envelope),
                )
            )
        # Lifecycle facts are exact typed controls consumed by the existing lifecycle runtime.
        # Keep them even when the same batch also supplies semantic snapshots.
        if mutations or not outputs:
            payload = (
                TelegramNativeControlV1(
                    authority_digest=telegram_authority_digest_v1(config),
                    raw_digest=digest,
                    mutations=mutations,
                )
                .model_dump_json()
                .encode()
            )
            outputs.append(
                NormalizationOutputV1(
                    stream_name="fyralis.v1.control.telegram",
                    kind=NormalizationOutputKindV1.CONTROL,
                    message_key=hashlib.sha256(payload).hexdigest(),
                    payload=payload,
                )
            )
        return tuple(outputs)


def _validate_inventory(
    raw_page: bytes, config: TelegramInstallationConfigV1, resource_id: str
) -> None:
    try:
        bundle = _exact(
            _closed_json(raw_page, label="inventory bundle"),
            _BUNDLE_FIELDS,
            label="inventory bundle",
        )
        process_raw = _decode(
            bundle["process_response_base64"], label="inventory process", maximum=16_777_216
        )
        response = TelegramDialogPageResponseV1.model_validate_json(process_raw, strict=True)
    except TelegramAcquisitionError as error:
        raise ValueError("Telegram inventory replay rejected") from error
    if (
        bundle["schema_version"] != "telegram-raw-page-v1"
        or bundle["custody_kind"] != "dialog_inventory"
        or bundle["authority_digest"] != telegram_authority_digest_v1(config)
        or bundle["installation_generation"] != config.installation_generation
        or bundle["account_user_id"] != config.expected_account_user_id
        or response.account_user_id != config.expected_account_user_id
        or bundle["chat_id"] is not None
        or bundle["complete"] != response.complete
        or bundle["request_cursor"] != response.request_cursor
        or bundle["next_cursor"] != response.next_cursor
        or bundle["process_response_sha256"] != hashlib.sha256(process_raw).hexdigest()
        or resource_id != f"account:{config.expected_account_user_id}:dialogs"
    ):
        raise ValueError("Telegram inventory custody mismatch")
