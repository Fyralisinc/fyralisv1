from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from email.utils import getaddresses
from typing import Annotated, Literal
from urllib.parse import quote

from pydantic import Field, model_validator

from fyralis.connectors.gmail.types import (
    GmailActorReferenceV1,
    GmailBodyRoleV1,
    GmailInstallationConfigV1,
    GmailMessageDossierV1,
    gmail_authority_digest_v1,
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

_MESSAGE_NAMESPACE: Literal["gmail.mailbox_message.identity.v1"] = (
    "gmail.mailbox_message.identity.v1"
)
_THREAD_NAMESPACE: Literal["gmail.mailbox_thread.identity.v1"] = "gmail.mailbox_thread.identity.v1"


class GmailMessageDocumentV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    thread_reference_namespace: Literal["gmail.mailbox_thread.identity.v1"]
    thread_reference_value: Annotated[str, Field(min_length=1, max_length=4_096)]
    actor_references: tuple[GmailActorReferenceV1, ...]
    grounding_principal_id: Annotated[str, Field(min_length=1, max_length=4_096)]
    content_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    portable_content_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    duplicate_fusion_key: Annotated[str, Field(pattern=r"^gmail-fusion-v1:[a-f0-9]{64}$")] | None
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def occurrence_matches_trusted_source_contract(self) -> GmailMessageDocumentV1:
        claim = self.primary_object_claim
        attributes = dict(self.occurrence.attributes)
        message_identity = _parse_source_identity(claim.reference_value)
        thread_identity = _parse_source_identity(self.thread_reference_value)
        expected = {
            "gmail_authority_digest": self.authority_digest,
            "gmail_content_revision_sha256": self.content_revision_sha256,
            "gmail_portable_content_sha256": self.portable_content_sha256,
            "gmail_thread_reference_namespace": self.thread_reference_namespace,
            "gmail_thread_reference_value": self.thread_reference_value,
            "source_primary_claim_kind": claim.claim_kind,
            "source_primary_object_kind": claim.object_kind,
            "source_primary_reference_namespace": claim.reference_namespace,
            "source_primary_reference_value": claim.reference_value,
            "source_primary_relationship": claim.relationship,
        }
        if (
            message_identity[:2] != thread_identity[:2]
            or attributes.get("gmail_installation_generation") != str(message_identity[0])
            or attributes.get("gmail_mailbox_address") != message_identity[1]
            or attributes.get("gmail_message_id") != message_identity[2]
            or attributes.get("gmail_thread_id") != thread_identity[2]
            or self.occurrence.document_key
            != f"gmail:message:v1:{hashlib.sha256(claim.reference_value.encode()).hexdigest()}"
            or self.occurrence.revision_key
            != f"gmail-message-content-v1:{self.content_revision_sha256}"
            or claim.relationship != "document_is_gmail_message_occurrence"
            or claim.object_kind != "document"
            or claim.reference_namespace != _MESSAGE_NAMESPACE
            or self.thread_reference_namespace != _THREAD_NAMESPACE
            or self.occurrence.raw_content_digest != self.content_revision_sha256
            or attributes.get("gmail_duplicate_fusion_key") != (self.duplicate_fusion_key or "none")
            or self.occurrence.entitlement.capability is not EntitlementCapability.FINE_GRAINED
            or self.occurrence.entitlement.tenant_visible
            or self.occurrence.entitlement.allowed_principal_ids != (self.grounding_principal_id,)
            or any(attributes.get(key) != value for key, value in expected.items())
        ):
            raise ValueError("Gmail occurrence and exact source claims do not match")
        identities = [item.reference_value for item in self.actor_references]
        if identities != sorted(set(identities)):
            raise ValueError("Gmail actor references must be unique and sorted")
        return self


def adapt_gmail_message_v1(
    dossier: GmailMessageDossierV1,
    configuration: GmailInstallationConfigV1,
    *,
    revision_order: int,
    predecessor_revision_key: str | None = None,
) -> GmailMessageDocumentV1:
    """Build one internal-only canonical message occurrence pending access qualification."""

    if type(dossier) is not GmailMessageDossierV1:
        raise TypeError("Gmail adapter requires an exact message dossier")
    if type(configuration) is not GmailInstallationConfigV1:
        raise TypeError("Gmail adapter requires an exact installation contract")
    trusted = GmailMessageDossierV1.model_validate(dossier.model_dump(mode="python"), strict=True)
    authority = GmailInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    selected = {item.email_address for item in authority.selected_mailboxes}
    if (
        not authority.enabled
        or trusted.installation_generation != authority.installation_generation
        or trusted.mailbox_address not in selected
    ):
        raise ValueError("Gmail dossier differs from current installation authority")
    if type(revision_order) is not int or revision_order < 0:
        raise ValueError("Gmail revision order must be a nonnegative integer")

    authority_digest = gmail_authority_digest_v1(authority)
    portable_content_digest = _portable_content_digest(trusted)
    message_id_header = _single_message_id_header(trusted)
    duplicate_fusion_key = (
        "gmail-fusion-v1:"
        + hashlib.sha256(
            json.dumps(
                [message_id_header, portable_content_digest],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        if message_id_header is not None
        else None
    )
    message_reference = _source_identity(
        trusted.installation_generation, trusted.mailbox_address, trusted.message_id
    )
    thread_reference = _source_identity(
        trusted.installation_generation, trusted.mailbox_address, trusted.thread_id
    )
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_gmail_message_occurrence",
        object_kind="document",
        reference_namespace=_MESSAGE_NAMESPACE,
        reference_value=message_reference,
    )
    title = _subject(trusted)
    locator = (
        f"gmail://{quote(trusted.mailbox_address, safe='')}/messages/"
        f"{quote(trusted.message_id, safe='')}"
    )
    blocks: list[DocumentBlock] = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id="gmail-message-title-v1",
            heading_level=1,
            source_locator=locator,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=f"Gmail thread: {trusted.thread_id}",
            native_block_id="gmail-thread-identity-v1",
            heading_level=2,
            source_locator=f"{locator}#thread={quote(trusted.thread_id, safe='')}",
            attributes=(("content_authority", "trusted_source_identity"),),
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text=_header_text(trusted),
            native_block_id="gmail-message-headers-v1",
            source_locator=f"{locator}#headers",
            attributes=(("content_authority", "sender_asserted_headers"),),
        ),
    ]
    for attachment in trusted.attachments:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=(
                    f"Attachment: {attachment.filename or '(unnamed)'}\n"
                    f"MIME type: {attachment.mime_type}\n"
                    f"Size: {attachment.decoded_size} bytes\n"
                    f"Content SHA-256: {attachment.decoded_content_sha256}"
                ),
                native_block_id=f"gmail-attachment-{attachment.part_id}",
                source_locator=f"{locator}#part={quote(attachment.part_id, safe='')}",
                attributes=(("content_authority", "attachment_metadata"),),
            )
        )
    for block in trusted.body_blocks:
        blocks.append(
            DocumentBlock(
                kind=(
                    DocumentBlockKind.QUOTE
                    if block.role is GmailBodyRoleV1.QUOTED
                    else DocumentBlockKind.PARAGRAPH
                ),
                text=block.content,
                native_block_id=f"gmail-body-{block.ordinal}-{block.part_id}",
                source_locator=(
                    f"{locator}#part={quote(block.part_id, safe='')}"
                    f"&lines={block.first_line}-{block.last_line}"
                ),
                attributes=(("body_role", block.role.value), ("mime_type", block.mime_type)),
            )
        )
    grounding_principal = f"gmail-grounding:{authority_digest}"
    attributes = {
        "gmail_authority_digest": authority_digest,
        "gmail_connector_installation_id": authority.connector_installation_id,
        "gmail_content_revision_sha256": trusted.content_revision_sha256,
        "gmail_duplicate_fusion_key": duplicate_fusion_key or "none",
        "gmail_installation_generation": str(trusted.installation_generation),
        "gmail_mailbox_address": trusted.mailbox_address,
        "gmail_message_id": trusted.message_id,
        "gmail_portable_content_sha256": portable_content_digest,
        "gmail_thread_id": trusted.thread_id,
        "gmail_thread_reference_namespace": _THREAD_NAMESPACE,
        "gmail_thread_reference_value": thread_reference,
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
    }
    instant = datetime.fromtimestamp(trusted.internal_date_milliseconds / 1_000, tz=UTC)
    document_identity = hashlib.sha256(message_reference.encode()).hexdigest()
    occurrence = DocumentOccurrence(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        document_key=f"gmail:message:v1:{document_identity}",
        revision_key=f"gmail-message-content-v1:{trusted.content_revision_sha256}",
        predecessor_revision_key=predecessor_revision_key,
        revision_order=revision_order,
        title=title,
        source_locator=locator,
        mime_type="message/rfc822",
        source_created_at=instant,
        source_updated_at=instant,
        access=AccessLabel(tenant_id=authority.tenant_id),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(grounding_principal,),
            source_acl_version=f"gmail-grounding-only-v1:{authority_digest}",
            observed_at=instant,
        ),
        raw_content_digest=trusted.content_revision_sha256,
        blocks=tuple(blocks),
        attributes=tuple(sorted(attributes.items())),
    )
    return GmailMessageDocumentV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        thread_reference_namespace=_THREAD_NAMESPACE,
        thread_reference_value=thread_reference,
        actor_references=_actor_references(trusted),
        grounding_principal_id=grounding_principal,
        content_revision_sha256=trusted.content_revision_sha256,
        portable_content_sha256=portable_content_digest,
        duplicate_fusion_key=duplicate_fusion_key,
        authority_digest=authority_digest,
    )


def _source_identity(generation: int, mailbox: str, provider_id: str) -> str:
    return json.dumps([generation, mailbox, provider_id], ensure_ascii=False, separators=(",", ":"))


def _parse_source_identity(value: str) -> tuple[int, str, str]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError("Gmail source identity is malformed") from error
    if (
        type(parsed) is not list
        or len(parsed) != 3
        or type(parsed[0]) is not int
        or parsed[0] < 1
        or type(parsed[1]) is not str
        or not parsed[1]
        or type(parsed[2]) is not str
        or not parsed[2]
        or value != _source_identity(parsed[0], parsed[1], parsed[2])
    ):
        raise ValueError("Gmail source identity is malformed")
    return parsed[0], parsed[1], parsed[2]


def _subject(dossier: GmailMessageDossierV1) -> str:
    for header in dossier.headers:
        if header.name.casefold() == "subject" and header.value.strip():
            return unicodedata.normalize("NFC", header.value).strip()
    return "(no subject)"


def _single_message_id_header(dossier: GmailMessageDossierV1) -> str | None:
    values = [
        unicodedata.normalize("NFC", item.value).strip()
        for item in dossier.headers
        if item.name.casefold() == "message-id" and item.value.strip()
    ]
    if len(values) != 1 or len(values[0]) > 4_096:
        return None
    return values[0]


def _portable_content_digest(dossier: GmailMessageDossierV1) -> str:
    semantic_headers = {
        "cc",
        "date",
        "from",
        "in-reply-to",
        "message-id",
        "references",
        "reply-to",
        "sender",
        "subject",
        "to",
    }
    basis = {
        "attachments": [
            {
                "decoded_content_sha256": item.decoded_content_sha256,
                "decoded_size": item.decoded_size,
                "filename": item.filename,
                "mime_type": item.mime_type,
                "part_id": item.part_id,
            }
            for item in dossier.attachments
        ],
        "body_blocks": [
            {
                "content": item.content,
                "first_line": item.first_line,
                "last_line": item.last_line,
                "mime_type": item.mime_type,
                "part_id": item.part_id,
                "role": item.role,
            }
            for item in dossier.body_blocks
        ],
        "headers": [
            {"name": item.name.casefold(), "value": item.value}
            for item in dossier.headers
            if item.name.casefold() in semantic_headers
        ],
    }
    return hashlib.sha256(
        json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _header_text(dossier: GmailMessageDossierV1) -> str:
    observed = datetime.fromtimestamp(dossier.internal_date_milliseconds / 1_000, tz=UTC)
    lines = [
        f"Mailbox occurrence: {dossier.mailbox_address}",
        f"Internal date: {observed.isoformat()}",
    ]
    lines.extend(f"{item.name}: {item.value}" for item in dossier.headers)
    return "\n".join(lines)


def _actor_references(dossier: GmailMessageDossierV1) -> tuple[GmailActorReferenceV1, ...]:
    collected: dict[str, tuple[set[str], str | None]] = {}
    roles = {
        "from": "author",
        "sender": "author",
        "to": "recipient",
        "cc": "recipient",
        "reply-to": "reply_to",
    }
    for header in dossier.headers:
        role = roles.get(header.name.casefold())
        if role is None:
            continue
        for display_name, raw_address in getaddresses([header.value]):
            address = unicodedata.normalize("NFC", raw_address).casefold()
            if (
                len(address) > 320
                or address.count("@") != 1
                or address.startswith("@")
                or address.endswith("@")
                or any(character.isspace() or ord(character) < 32 for character in address)
            ):
                continue
            actor_roles, prior_name = collected.setdefault(address, (set(), None))
            actor_roles.add(role)
            if prior_name is None and display_name.strip():
                collected[address] = (
                    actor_roles,
                    unicodedata.normalize("NFC", display_name).strip(),
                )
    return tuple(
        GmailActorReferenceV1(
            reference_value=address,
            roles=tuple(sorted(actor_roles)),  # type: ignore[arg-type]
            display_name=display_name,
        )
        for address, (actor_roles, display_name) in sorted(collected.items())
    )
