from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from fyralis.evidence import EvidenceCandidate, SourceDescriptor, stable_payload_digest
from fyralis.foundation import AccessLabel
from fyralis.ingestion.api import AdapterRejectionReasonV1, RejectedNormalizedEnvelopeV1
from fyralis.ingestion.commands import (
    CommandAssertionVerificationV1,
    derive_evidence_append_command_v1,
    verify_evidence_append_command_assertion_v1,
)
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedNativeChatAuthorityV1,
)

_DIGEST_ATTRIBUTE = {
    "telegram": "telegram_authority_digest",
    "discord": "discord_authority_digest",
    "signal": "signal_authority_digest",
}


def adapt_native_chat_snapshot_v1(
    envelope: NormalizedEnvelopeV1,
    *,
    authority: TrustedNativeChatAuthorityV1,
    active_descriptor: SourceDescriptor,
) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1:
    """Re-authorize a chat snapshot against selected, trusted conversation access."""

    normalized = NormalizedEnvelopeV1.model_validate(
        envelope.model_dump(mode="python"), strict=True
    )
    trusted = TrustedNativeChatAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    descriptor = SourceDescriptor.model_validate(
        active_descriptor.model_dump(mode="python"), strict=True
    )
    if not isinstance(normalized.root, EvidenceSnapshotEnvelopeV1):
        return _rejected(AdapterRejectionReasonV1.UNSUPPORTED_RECORD_KIND)
    snapshot = normalized.root
    payload = snapshot.payload
    installation = trusted.installation
    asserted = snapshot.authority_assertion
    if not installation.active:
        return _rejected(AdapterRejectionReasonV1.INACTIVE_INSTALLATION)
    if asserted.installation_generation != installation.installation_generation:
        return _rejected(AdapterRejectionReasonV1.STALE_INSTALLATION_GENERATION)
    if (
        asserted.tenant_id != installation.tenant_id
        or asserted.source_instance_id != installation.source_instance_id
        or asserted.connector_installation_id != installation.connector_installation_id
        or asserted.source_type != installation.source_type
    ):
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    if (
        descriptor.tenant_id != installation.tenant_id
        or descriptor.source_instance_id != installation.source_instance_id
        or descriptor.source_type != installation.source_type
        or descriptor.revision_capability != payload.revision_capability
    ):
        return _rejected(AdapterRejectionReasonV1.SOURCE_DESCRIPTOR_MISMATCH)

    claim = payload.primary_object_claim
    accepted: dict[tuple[str, str], AccessLabel] = {
        (item.reference_namespace, item.reference_value): item.access
        for item in trusted.accepted_references
    }
    expected_access = accepted.get((claim.reference_namespace, claim.reference_value))
    if expected_access is None:
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if (
        payload.access_assertion.tenant_id != expected_access.tenant_id
        or payload.access_assertion.required_compartments != expected_access.required_compartments
    ):
        return _rejected(AdapterRejectionReasonV1.ACCESS_ASSERTION_MISMATCH)

    attributes = dict(payload.attributes)
    if len(attributes) != len(payload.attributes):
        return _rejected(AdapterRejectionReasonV1.RESERVED_ATTRIBUTE_NAMESPACE_COLLISION)
    digest_key = _DIGEST_ATTRIBUTE[installation.source_type]
    if attributes.get(digest_key) != trusted.authority_digest:
        return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
    primary_attributes = {
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
    }
    for key, value in primary_attributes.items():
        if key in attributes and attributes[key] != value:
            return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
        attributes[key] = value

    telegram_v2 = (
        installation.source_type == "telegram"
        and snapshot.producer_versions.normalizer_version == "telegram-native-v2"
    )
    if installation.source_type == "telegram" and (
        telegram_v2 != (claim.reference_namespace == "telegram.dialog.identity.v2")
    ):
        return _rejected(AdapterRejectionReasonV1.PRIMARY_OBJECT_CLAIM_MISMATCH)
    if telegram_v2:
        from fyralis.connectors.telegram.managed import (
            TELEGRAM_MANAGED_CUSTODY_ATTRIBUTES_V2,
            telegram_managed_revision_key_v2,
            telegram_managed_source_item_key_v2,
        )

        try:
            account = int(attributes["telegram_account_user_id"])
            chat = int(attributes["telegram_chat_id"])
            message = int(attributes["telegram_message_id"])
            sender = int(attributes["telegram_sender_id"])
            sender_kind = attributes["telegram_sender_kind"]
            sender_bot = attributes["telegram_sender_is_bot"]
            reference = json.dumps([account, chat], separators=(",", ":"))
            if (
                account <= 0
                or chat == 0
                or message <= 0
                or attributes["telegram_account_user_id"] != str(account)
                or attributes["telegram_chat_id"] != str(chat)
                or attributes["telegram_message_id"] != str(message)
                or attributes["telegram_sender_id"] != str(sender)
                or sender_kind not in {"user", "chat"}
                or sender_bot not in {"true", "false"}
                or sender == 0
                or (sender_kind == "user" and sender < 0)
                or (sender_kind == "chat" and sender_bot != "false")
                or attributes.get("telegram_installation_generation")
                != str(installation.installation_generation)
                or attributes.get("telegram_connector_installation_id")
                != installation.connector_installation_id
                or claim.reference_value != reference
                or payload.source_item_key
                != telegram_managed_source_item_key_v2(account, chat, message)
                or payload.revision_key != telegram_managed_revision_key_v2(payload)
                or payload.source_locator != f"telegram://{account}/{chat}/messages/{message}"
                or payload.author_locator
                != (
                    f"telegram://{account}/{chat}/messages/{message}"
                    f"#sender={sender_kind}:{sender}&is_bot={sender_bot}"
                )
            ):
                return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
        except (KeyError, ValueError):
            return _rejected(AdapterRejectionReasonV1.AUTHORITY_ASSERTION_MISMATCH)
        attributes = {
            key: value
            for key, value in attributes.items()
            if key not in TELEGRAM_MANAGED_CUSTODY_ATTRIBUTES_V2
        }
    if (
        installation.source_type == "discord"
        and snapshot.producer_versions.normalizer_version == "discord-native-v2"
        and claim.reference_namespace == "discord.channel.identity.v1"
    ):
        attributes.pop("discord_authority_digest", None)

    candidate = EvidenceCandidate(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
        predecessor_revision_key=payload.predecessor_revision_key,
        revision_order=payload.revision_order,
        kind=payload.kind,
        content=payload.content,
        source_created_at=payload.source_created_at,
        source_updated_at=payload.source_updated_at,
        author_locator=payload.author_locator,
        source_locator=payload.source_locator,
        access=expected_access,
        attributes=tuple(sorted(attributes.items())),
    )
    command = derive_evidence_append_command_v1(installation, candidate)
    verification = verify_evidence_append_command_assertion_v1(
        command,
        authority=installation,
        candidate=candidate,
        asserted_domain=snapshot.command_domain,
        asserted_command_id=snapshot.command_id_assertion,
    )
    if verification is CommandAssertionVerificationV1.DOMAIN_MISMATCH:
        return _rejected(AdapterRejectionReasonV1.COMMAND_DOMAIN_MISMATCH)
    if verification is CommandAssertionVerificationV1.COMMAND_ID_MISMATCH:
        return _rejected(AdapterRejectionReasonV1.COMMAND_ASSERTION_MISMATCH)
    return AdaptedEvidenceCommandV1(
        candidate=candidate,
        candidate_digest=stable_payload_digest(candidate),
        primary_object_claim=claim,
        command_id=str(command.command_id),
        command_basis_digest=command.command_basis_digest,
        custody_fence_compartments=expected_access.required_compartments
        if telegram_v2
        else frozenset(),
    )


def _rejected(reason: AdapterRejectionReasonV1) -> RejectedNormalizedEnvelopeV1:
    return RejectedNormalizedEnvelopeV1(reason=reason)


def reconcile_telegram_managed_revision_v2(
    connect: Callable[[], Any], adapted: AdaptedEvidenceCommandV1
) -> AdaptedEvidenceCommandV1:
    """Reuse immutable observation order/provenance; link a genuinely new source revision."""
    candidate = adapted.candidate
    with connect() as connection:
        stored = connection.execute(
            "SELECT revision_order,predecessor_revision_key FROM evidence.items "
            "WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s "
            "AND revision_key=%s",
            (
                candidate.tenant_id,
                candidate.source_instance_id,
                candidate.source_item_key,
                candidate.revision_key,
            ),
        ).fetchone()
        head = connection.execute(
            "SELECT current_head_revision_key FROM evidence.source_items WHERE tenant_id=%s "
            "AND source_instance_id=%s AND source_item_key=%s",
            (candidate.tenant_id, candidate.source_instance_id, candidate.source_item_key),
        ).fetchone()
    candidate = candidate.model_copy(
        update={
            "revision_order": stored[0] if stored is not None else candidate.revision_order,
            "predecessor_revision_key": stored[1]
            if stored is not None
            else (None if head is None else head[0]),
        }
    )
    return adapted.model_copy(
        update={"candidate": candidate, "candidate_digest": stable_payload_digest(candidate)}
    )
