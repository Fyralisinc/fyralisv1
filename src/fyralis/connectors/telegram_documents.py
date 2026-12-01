from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal, cast
from urllib.parse import quote

from pydantic import Field, model_validator

from fyralis.connectors.telegram.types import (
    TelegramInstallationConfigV1,
    TelegramMediaDescriptorV1,
    TelegramMessagePageDossierV1,
    TelegramNormalizedMessageV1,
    telegram_authority_digest_v1,
)
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

_DIALOG_NAMESPACE: Literal["telegram.dialog.identity.v1"] = "telegram.dialog.identity.v1"
_TOPIC_NAMESPACE: Literal["telegram.topic.identity.v1"] = "telegram.topic.identity.v1"
_ActorKind = Literal["user", "chat"]
_ActorRole = Literal[
    "author", "forward_origin", "reaction_actor", "service_subject", "text_mention"
]


class TelegramActorReferenceV1(Contract):
    reference_namespace: Literal["telegram.actor.user_id", "telegram.actor.chat_id"]
    reference_value: Annotated[str, Field(min_length=1, max_length=64)]
    kind: Literal["user", "chat"]
    provider_id: int
    roles: tuple[_ActorRole, ...]
    is_bot: bool | None = None
    display_name: Annotated[str, Field(max_length=4096)] | None = None
    username: Annotated[str, Field(max_length=4096)] | None = None

    @model_validator(mode="after")
    def reference_matches_actor(self) -> TelegramActorReferenceV1:
        expected_namespace = f"telegram.actor.{self.kind}_id"
        if (
            self.reference_namespace != expected_namespace
            or self.reference_value != str(self.provider_id)
            or self.provider_id == 0
            or (self.kind == "user" and self.provider_id < 0)
            or not self.roles
            or self.roles != tuple(sorted(set(self.roles)))
            or (self.kind == "chat" and self.is_bot)
        ):
            raise ValueError("Telegram guarded actor assertion is inconsistent")
        return self


class TelegramMessageDocumentV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    topic_reference_namespace: Literal["telegram.topic.identity.v1"] | None = None
    topic_reference_value: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    message_id: Annotated[int, Field(ge=1)]
    sent_at: datetime
    reply_target_message_id: Annotated[int, Field(ge=1)] | None = None
    album_id: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    has_protected_content: bool
    media_descriptors: tuple[TelegramMediaDescriptorV1, ...]
    actor_references: tuple[TelegramActorReferenceV1, ...]
    grounding_principal_id: Annotated[str, Field(min_length=1, max_length=4096)]
    duplicate_fusion_key: Annotated[str, Field(pattern=r"^telegram-fusion-v1:[a-f0-9]{64}$")]
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def occurrence_matches_exact_source_claims(self) -> TelegramMessageDocumentV1:
        claim = self.primary_object_claim
        dialog = _parse_identity(claim.reference_value, length=3)
        attributes = dict(self.occurrence.attributes)
        expected_document_key = (
            "telegram:message:v1:"
            + hashlib.sha256(
                json.dumps(
                    [*dialog, int(attributes.get("telegram_message_id", "0"))],
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
        )
        if (
            claim.relationship != "message_belongs_to_telegram_dialog"
            or claim.object_kind != "other"
            or claim.reference_namespace != _DIALOG_NAMESPACE
            or self.occurrence.document_key != expected_document_key
            or self.occurrence.revision_key
            != f"telegram-message-v1:{self.semantic_revision_sha256}"
            or self.occurrence.raw_content_digest != self.semantic_revision_sha256
            or self.occurrence.entitlement.capability is not EntitlementCapability.FINE_GRAINED
            or self.occurrence.entitlement.tenant_visible
            or self.occurrence.entitlement.allowed_principal_ids != (self.grounding_principal_id,)
            or attributes.get("telegram_authority_digest") != self.authority_digest
            or attributes.get("telegram_duplicate_fusion_key") != self.duplicate_fusion_key
            or attributes.get("telegram_installation_generation") != str(dialog[0])
            or attributes.get("telegram_account_user_id") != str(dialog[1])
            or attributes.get("telegram_chat_id") != str(dialog[2])
            or attributes.get("source_primary_reference_value") != claim.reference_value
            or attributes.get("source_primary_reference_namespace") != claim.reference_namespace
            or attributes.get("source_primary_relationship") != claim.relationship
            or attributes.get("source_primary_claim_kind") != claim.claim_kind
            or attributes.get("source_primary_object_kind") != claim.object_kind
            or attributes.get("telegram_topic_reference_namespace")
            != (self.topic_reference_namespace or "none")
            or attributes.get("telegram_topic_reference_value")
            != (self.topic_reference_value or "none")
            or attributes.get("telegram_reply_target_message_id")
            != (str(self.reply_target_message_id) if self.reply_target_message_id else "none")
            or attributes.get("telegram_album_id") != (self.album_id or "none")
            or attributes.get("telegram_has_protected_content")
            != ("true" if self.has_protected_content else "false")
            or attributes.get("telegram_media_descriptor_digest")
            != _media_descriptor_digest(self.media_descriptors)
            or int(attributes.get("telegram_message_id", "0")) != self.message_id
            or self.occurrence.source_created_at != self.sent_at
        ):
            raise ValueError("Telegram occurrence and exact source claims do not match")
        if (self.topic_reference_namespace is None) != (self.topic_reference_value is None):
            raise ValueError("Telegram topic reference is incomplete")
        if self.topic_reference_value is not None:
            topic = _parse_identity(self.topic_reference_value, length=4)
            if topic[:3] != dialog:
                raise ValueError("Telegram topic and dialog identities do not match")
        if self.sent_at.tzinfo is None or self.sent_at.utcoffset() is None:
            raise ValueError("Telegram sent time must be timezone-aware")
        ordinals = tuple(item.ordinal for item in self.media_descriptors)
        if ordinals != tuple(range(len(self.media_descriptors))):
            raise ValueError("Telegram media descriptors must have contiguous ordinals")
        keys = tuple((item.kind, item.provider_id) for item in self.actor_references)
        if keys != tuple(sorted(set(keys))):
            raise ValueError("Telegram actor assertions must be unique and sorted")
        return self


def adapt_telegram_message_v1(
    dossier: TelegramMessagePageDossierV1,
    message_id: int,
    configuration: TelegramInstallationConfigV1,
    *,
    revision_order: int,
    predecessor_revision_key: str | None = None,
    chat_id: int | None = None,
) -> TelegramMessageDocumentV1:
    trusted = TelegramMessagePageDossierV1.model_validate(
        dossier.model_dump(mode="python"), strict=True
    )
    authority = TelegramInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    authority_digest = telegram_authority_digest_v1(authority)
    if (
        not authority.enabled
        or trusted.installation_generation != authority.installation_generation
        or trusted.account_user_id != authority.expected_account_user_id
        or trusted.authority_digest != authority_digest
    ):
        raise ValueError("Telegram dossier differs from current authority")
    if type(revision_order) is not int or revision_order < 0:
        raise ValueError("Telegram revision order must be nonnegative")
    matches = tuple(
        item
        for item in trusted.messages
        if item.message_id == message_id and (chat_id is None or item.chat_id == chat_id)
    )
    if len(matches) != 1:
        raise ValueError("Telegram message is absent from normalized dossier")
    message = matches[0]
    if message.chat_id not in {item.chat_id for item in authority.selected_dialogs}:
        raise ValueError("Telegram message dialog differs from current authority")

    dialog_reference = _identity(
        message.installation_generation, message.account_user_id, message.chat_id
    )
    topic_reference = (
        None
        if message.topic_root_message_id is None
        else _identity(
            message.installation_generation,
            message.account_user_id,
            message.chat_id,
            message.topic_root_message_id,
        )
    )
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="message_belongs_to_telegram_dialog",
        object_kind="other",
        reference_namespace=_DIALOG_NAMESPACE,
        reference_value=dialog_reference,
    )
    locator = (
        f"telegram://{message.account_user_id}/{message.chat_id}/messages/{message.message_id}"
    )
    blocks = _blocks(message, locator)
    grounding_principal = f"telegram-grounding:{authority_digest}"
    duplicate_fusion_key = _fusion_key(message)
    attributes = {
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
        "telegram_account_user_id": str(message.account_user_id),
        "telegram_authority_digest": authority_digest,
        "telegram_chat_id": str(message.chat_id),
        "telegram_connector_installation_id": authority.connector_installation_id,
        "telegram_duplicate_fusion_key": duplicate_fusion_key,
        "telegram_installation_generation": str(message.installation_generation),
        "telegram_message_id": str(message.message_id),
        "telegram_reply_target_message_id": (
            "none" if message.reply is None else str(message.reply.target_message_id)
        ),
        "telegram_album_id": message.album_id or "none",
        "telegram_has_protected_content": ("true" if message.has_protected_content else "false"),
        "telegram_media_descriptor_digest": _media_descriptor_digest(message.media),
        "telegram_topic_reference_namespace": _TOPIC_NAMESPACE if topic_reference else "none",
        "telegram_topic_reference_value": topic_reference or "none",
    }
    observed = _instant(message.edited_at or message.sent_at)
    occurrence = DocumentOccurrence(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        document_key=(
            "telegram:message:v1:"
            + hashlib.sha256(
                _identity(
                    message.installation_generation,
                    message.account_user_id,
                    message.chat_id,
                    message.message_id,
                ).encode()
            ).hexdigest()
        ),
        revision_key=f"telegram-message-v1:{message.semantic_revision_sha256}",
        predecessor_revision_key=predecessor_revision_key,
        revision_order=revision_order,
        title=_title(message),
        source_locator=locator,
        mime_type="application/vnd.fyralis.telegram-message+json",
        source_created_at=_instant(message.sent_at),
        source_updated_at=observed,
        author_locator=f"{locator}#sender={quote(str(message.sender.provider_id), safe='')}",
        access=AccessLabel(tenant_id=authority.tenant_id),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(grounding_principal,),
            source_acl_version=f"telegram-grounding-only-v1:{authority_digest}",
            observed_at=observed,
        ),
        raw_content_digest=message.semantic_revision_sha256,
        blocks=blocks,
        attributes=tuple(sorted(attributes.items())),
    )
    return TelegramMessageDocumentV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        topic_reference_namespace=_TOPIC_NAMESPACE if topic_reference else None,
        topic_reference_value=topic_reference,
        message_id=message.message_id,
        sent_at=_instant(message.sent_at),
        reply_target_message_id=(
            None if message.reply is None else message.reply.target_message_id
        ),
        album_id=message.album_id,
        has_protected_content=message.has_protected_content,
        media_descriptors=message.media,
        actor_references=_actors(message),
        grounding_principal_id=grounding_principal,
        duplicate_fusion_key=duplicate_fusion_key,
        semantic_revision_sha256=message.semantic_revision_sha256,
        authority_digest=authority_digest,
    )


def _blocks(message: TelegramNormalizedMessageV1, locator: str) -> tuple[DocumentBlock, ...]:
    blocks = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=_title(message),
            native_block_id="telegram-message-title-v1",
            heading_level=1,
            source_locator=locator,
            attributes=(("content_authority", "trusted_source_identity"),),
        )
    ]
    blocks.append(
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=f"Telegram dialog: {message.chat_id}",
            native_block_id="telegram-dialog-identity-v1",
            heading_level=2,
            source_locator=f"{locator}#dialog={message.chat_id}",
            attributes=(("content_authority", "trusted_source_identity"),),
        )
    )
    if message.topic_root_message_id is not None:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text=f"Telegram topic root: {message.topic_root_message_id}",
                native_block_id="telegram-topic-identity-v1",
                heading_level=3,
                source_locator=f"{locator}#topic={message.topic_root_message_id}",
                attributes=(("content_authority", "trusted_source_identity"),),
            )
        )
    if message.service is not None:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=f"Telegram service event: {message.service.kind}",
                native_block_id="telegram-service-event-v1",
                source_locator=f"{locator}#service",
                attributes=(("content_authority", "provider_asserted_service_event"),),
            )
        )
    elif message.text:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=message.text,
                native_block_id="telegram-message-text-v1",
                source_locator=f"{locator}#text",
                attributes=(("content_authority", "untrusted_human_message"),),
            )
        )
    relationship_lines = []
    if message.reply is not None:
        relationship_lines.append(f"Reply target: {message.reply.target_message_id}")
    if message.topic_root_message_id is not None:
        relationship_lines.append(f"Topic root: {message.topic_root_message_id}")
    if message.forward is not None:
        forward_source = message.forward.source_id or message.forward.source_name
        relationship_lines.append(f"Forward origin: {message.forward.kind}:{forward_source}")
    if relationship_lines:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="\n".join(relationship_lines),
                native_block_id="telegram-message-relationships-v1",
                source_locator=f"{locator}#relationships",
                attributes=(("content_authority", "provider_asserted_relationships"),),
            )
        )
    return tuple(blocks)


def _media_descriptor_digest(values: tuple[TelegramMediaDescriptorV1, ...]) -> str:
    return hashlib.sha256(
        json.dumps(
            [item.model_dump(mode="json") for item in values],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _actors(message: TelegramNormalizedMessageV1) -> tuple[TelegramActorReferenceV1, ...]:
    roles: dict[tuple[_ActorKind, int], set[_ActorRole]] = {}
    metadata: dict[tuple[_ActorKind, int], tuple[bool | None, str | None, str | None]] = {}
    sender_key = (message.sender.kind, message.sender.provider_id)
    roles.setdefault(sender_key, set()).add("author")
    metadata[sender_key] = (
        message.sender.is_bot,
        message.sender.display_name,
        message.sender.username,
    )
    if (
        message.forward is not None
        and message.forward.source_id is not None
        and message.forward.kind in {"user", "chat"}
    ):
        key = (cast(_ActorKind, message.forward.kind), message.forward.source_id)
        roles.setdefault(key, set()).add("forward_origin")
        metadata.setdefault(key, (None, message.forward.source_name, None))
    for reaction in message.reactions:
        for actor in reaction.actor_senders:
            key = (actor.kind, actor.provider_id)
            roles.setdefault(key, set()).add("reaction_actor")
            metadata.setdefault(key, (None, None, None))
    for entity in message.entities:
        if entity.user_id is not None:
            key = ("user", entity.user_id)
            roles.setdefault(key, set()).add("text_mention")
            metadata.setdefault(key, (None, None, None))
    if message.service is not None:
        for user_id in message.service.subject_user_ids:
            key = ("user", user_id)
            roles.setdefault(key, set()).add("service_subject")
            metadata.setdefault(key, (None, None, None))
    return tuple(
        TelegramActorReferenceV1(
            reference_namespace=cast(
                Literal["telegram.actor.user_id", "telegram.actor.chat_id"],
                f"telegram.actor.{kind}_id",
            ),
            reference_value=str(provider_id),
            kind=kind,
            provider_id=provider_id,
            roles=tuple(sorted(values)),
            is_bot=metadata[(kind, provider_id)][0],
            display_name=metadata[(kind, provider_id)][1],
            username=metadata[(kind, provider_id)][2],
        )
        for (kind, provider_id), values in sorted(roles.items())
    )


def _identity(*values: int) -> str:
    return json.dumps(list(values), separators=(",", ":"))


def _fusion_key(message: TelegramNormalizedMessageV1) -> str:
    portable = message.model_dump(
        mode="json",
        exclude={
            "account_user_id",
            "installation_generation",
            "raw_revision_sha256",
            "content_revision_sha256",
            "relationship_revision_sha256",
            "interaction_revision_sha256",
            "semantic_revision_sha256",
        },
    )
    encoded = json.dumps(
        portable, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return f"telegram-fusion-v1:{hashlib.sha256(encoded).hexdigest()}"


def _parse_identity(value: str, *, length: int) -> tuple[int, ...]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError("Telegram source identity is malformed") from error
    if (
        type(parsed) is not list
        or len(parsed) != length
        or any(type(item) is not int for item in parsed)
        or parsed[0] < 1
        or parsed[1] < 1
        or parsed[2] == 0
        or (length == 4 and parsed[3] < 1)
        or value != json.dumps(parsed, separators=(",", ":"))
    ):
        raise ValueError("Telegram source identity is malformed")
    return tuple(parsed)


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)


def _title(message: TelegramNormalizedMessageV1) -> str:
    if message.service is not None:
        return f"Telegram service event {message.service.kind}"
    compact = " ".join(message.text.split())
    return compact[:160] or f"Telegram message {message.message_id}"
