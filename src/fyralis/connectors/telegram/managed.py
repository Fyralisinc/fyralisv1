"""Managed V2 message semantics; public Telegram V1 document contracts stay intact."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import model_validator

from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion import (
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    RawLineageV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)

from .lifecycle import TelegramLifecycleMutationV1
from .normalization import normalize_telegram_raw_page_v1
from .transport import TelegramNativeControlV1, TelegramRawNormalizerV1
from .types import TelegramInstallationConfigV1

TELEGRAM_MANAGED_NORMALIZER_VERSION_V2 = "telegram-native-v2"
TELEGRAM_MANAGED_CUSTODY_ATTRIBUTES_V2 = frozenset(
    {
        "telegram_authority_digest",
        "telegram_installation_generation",
        "telegram_connector_installation_id",
    }
)


class TelegramManagedControlV2(Contract):
    schema_version: Literal["telegram-managed-native-control-v2"] = (
        "telegram-managed-native-control-v2"
    )
    authority_assertion: AuthorityAssertionV1
    authority_digest: str
    raw_digest: str
    raw_lineage: RawLineageV1
    captured_at: datetime
    producer_versions: ProducerVersionsV1
    mutations: tuple[TelegramLifecycleMutationV1, ...]
    canonical_eligible: Literal[False] = False

    @model_validator(mode="after")
    def exact_managed_control(self) -> TelegramManagedControlV2:
        if (
            self.authority_assertion.source_type != "telegram"
            or self.producer_versions.normalizer_version != TELEGRAM_MANAGED_NORMALIZER_VERSION_V2
            or self.captured_at.tzinfo is None
            or self.captured_at.utcoffset() is None
            or self.raw_digest != self.raw_lineage.raw_content_digest
            or any(
                len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
                for value in (self.authority_digest, self.raw_digest)
            )
        ):
            raise ValueError("Telegram managed control metadata differs from exact native custody")
        return self


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def telegram_managed_source_item_key_v2(account: int, chat: int, message: int) -> str:
    return "telegram:message:v2:" + _digest([account, chat, message])


def telegram_managed_custody_compartment_v2(
    configuration: TelegramInstallationConfigV1, chat_id: int
) -> str:
    return "telegram:service-custody:v2:" + _digest(
        [
            configuration.tenant_id,
            configuration.source_instance_id,
            configuration.expected_account_user_id,
            chat_id,
        ]
    )


def telegram_managed_revision_key_v2(payload: EvidenceSnapshotPayloadV1) -> str:
    semantic = payload.model_dump(
        mode="json",
        exclude={
            "revision_key",
            "predecessor_revision_key",
            "revision_order",
            "attributes",
        },
    )
    semantic["attributes"] = sorted(
        (key, value)
        for key, value in payload.attributes
        if key not in TELEGRAM_MANAGED_CUSTODY_ATTRIBUTES_V2
    )
    return "telegram-message-v2:" + _digest(semantic)


class TelegramManagedRawNormalizerV2:
    """Re-authorize exact V3 custody, then produce stable account/chat/message snapshots."""

    def __init__(
        self, configuration: TelegramInstallationConfigV1, *, producer_versions: ProducerVersionsV1
    ) -> None:
        if producer_versions.normalizer_version != TELEGRAM_MANAGED_NORMALIZER_VERSION_V2:
            raise ValueError("Telegram managed normalization requires its exact V2 version")
        self.configuration = configuration
        self._native = TelegramRawNormalizerV1(configuration, producer_versions=producer_versions)

    def __call__(
        self, message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        outputs = self._native(message, raw_page, delivery)
        assert isinstance(message, RawCaptureMessageV3)
        config = self.configuration
        has_semantic = any(
            item.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in outputs
        )
        dossier = normalize_telegram_raw_page_v1(raw_page, config) if has_semantic else None
        bodies = (
            {}
            if dossier is None
            else {(item.chat_id, item.message_id): item for item in dossier.messages}
        )
        managed: list[NormalizationOutputV1] = []
        for output in outputs:
            if output.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
                original_control = TelegramNativeControlV1.model_validate_json(
                    output.payload, strict=True
                )
                control = TelegramManagedControlV2(
                    authority_assertion=AuthorityAssertionV1(
                        tenant_id=config.tenant_id,
                        source_instance_id=config.source_instance_id,
                        connector_installation_id=config.connector_installation_id,
                        installation_generation=config.installation_generation,
                        source_type="telegram",
                    ),
                    authority_digest=original_control.authority_digest,
                    raw_digest=original_control.raw_digest,
                    captured_at=message.captured_at,
                    producer_versions=self._native.producer_versions,
                    raw_lineage=RawLineageV1(
                        raw_object_key=message.object_key,
                        raw_content_digest_algorithm="sha256",
                        raw_content_digest=message.object_content_digest,
                        raw_topic=delivery.stream_name,
                        partition=delivery.partition,
                        offset=delivery.offset,
                        ingress_kind=message.ingress_kind,
                        delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
                    ),
                    mutations=original_control.mutations,
                )
                wire = control.model_dump_json().encode()
                managed.append(
                    output.model_copy(
                        update={"payload": wire, "message_key": hashlib.sha256(wire).hexdigest()}
                    )
                )
                continue
            envelope = deserialize_normalized_envelope(output.payload)
            assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
            original = envelope.root
            payload = original.payload
            attributes = dict(payload.attributes)
            chat = int(attributes["telegram_chat_id"])
            message_id = int(attributes["telegram_message_id"])
            body = bodies[(chat, message_id)]
            semantic = body.model_dump(
                mode="json",
                exclude={
                    "installation_generation",
                    "raw_revision_sha256",
                    "content_revision_sha256",
                    "relationship_revision_sha256",
                    "interaction_revision_sha256",
                    "semantic_revision_sha256",
                },
            )
            attributes["telegram_managed_body_sha256"] = _digest(semantic)
            attributes["telegram_sender_kind"] = body.sender.kind
            attributes["telegram_sender_id"] = str(body.sender.provider_id)
            attributes["telegram_sender_is_bot"] = str(body.sender.is_bot).lower()
            claim = payload.primary_object_claim.model_copy(
                update={
                    "reference_namespace": "telegram.dialog.identity.v2",
                    "reference_value": json.dumps(
                        [body.account_user_id, chat], separators=(",", ":")
                    ),
                }
            )
            attributes["source_primary_reference_namespace"] = claim.reference_namespace
            attributes["source_primary_reference_value"] = claim.reference_value
            if body.topic_root_message_id is not None:
                attributes["telegram_topic_reference_namespace"] = "telegram.topic.identity.v2"
                attributes["telegram_topic_reference_value"] = json.dumps(
                    [body.account_user_id, chat, body.topic_root_message_id], separators=(",", ":")
                )
            access = AccessLabel(
                tenant_id=config.tenant_id,
                required_compartments=frozenset(
                    {telegram_managed_custody_compartment_v2(config, chat)}
                ),
            )
            payload = payload.model_copy(
                update={
                    "source_item_key": telegram_managed_source_item_key_v2(
                        body.account_user_id, chat, message_id
                    ),
                    "author_locator": (
                        f"telegram://{body.account_user_id}/{chat}/messages/{message_id}"
                        f"#sender={body.sender.kind}:{body.sender.provider_id}"
                        f"&is_bot={str(body.sender.is_bot).lower()}"
                    ),
                    "revision_order": int(message.captured_at.timestamp() * 1_000_000),
                    "primary_object_claim": claim,
                    "attributes": tuple(sorted(attributes.items())),
                    "access_assertion": AccessAssertionV1(**access.model_dump()),
                }
            )
            payload = payload.model_copy(
                update={"revision_key": telegram_managed_revision_key_v2(payload)}
            )
            authority = TrustedSourceAuthorityV1(
                active=True, **original.authority_assertion.model_dump()
            )
            command = derive_evidence_append_command_assertion_v1(
                authority,
                source_item_key=payload.source_item_key,
                revision_key=payload.revision_key,
            )
            transformed = NormalizedEnvelopeV1(
                original.model_copy(
                    update={
                        "payload": payload,
                        "command_id_assertion": str(command.command_id),
                    }
                )
            )
            managed.append(
                output.model_copy(
                    update={
                        "payload": serialize_normalized_envelope_v1(transformed),
                        "message_key": command.command_basis_digest,
                    }
                )
            )
        return tuple(managed)


__all__ = [
    "TELEGRAM_MANAGED_NORMALIZER_VERSION_V2",
    "TelegramManagedRawNormalizerV2",
    "telegram_managed_custody_compartment_v2",
    "telegram_managed_revision_key_v2",
    "telegram_managed_source_item_key_v2",
]
