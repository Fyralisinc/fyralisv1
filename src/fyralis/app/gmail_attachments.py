from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors import (
    DocumentNormalizationPolicy,
    GmailAttachmentDocumentV1,
    GmailAttachmentStatusV1,
    GmailInstallationConfigV1,
    GmailMessageDocumentV1,
    gmail_authority_digest_v1,
    normalize_document,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentEntitlementReceipt,
    DocumentIngestReceipt,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.foundation import Contract, ObjectId, PrincipalContext, PrincipalId
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)

_POLICY = DocumentNormalizationPolicy(
    policy_id="gmail-attachment-sections-v1",
    target_characters=8_000,
    hard_max_characters=100_000,
    stable_native_boundaries=True,
    max_native_blocks_per_section=1,
)


class GmailAttachmentProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    attachment_object_id: ObjectId
    attachment_object_kind: Literal[ObjectKind.DOCUMENT]
    attachment_binding_ids: tuple[str, ...]
    parent_document_key: str
    thread_reference_value: str
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GmailAttachmentAccessReceiptV1(Contract):
    entitlement: DocumentEntitlementReceipt
    document_key: str
    access_state: Literal["allowed", "revoked"]
    allowed_principal_ids: tuple[PrincipalId, ...]


class GmailAttachmentContextV1(Contract):
    parent_document_key: str
    attachment_document_keys: tuple[str, ...]
    thread_reference_value: str


class GmailAttachmentProjectionService:
    """Persist one selected untrusted child pending the existing grounding/access gates."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: GmailAttachmentDocumentV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> GmailAttachmentProjectionReceiptV1:
        if type(adaptation) is not GmailAttachmentDocumentV1:
            raise TypeError("Gmail attachment projection requires an exact adaptation")
        if not command_id.strip():
            raise ValueError("Gmail attachment projection command ID cannot be blank")
        value = GmailAttachmentDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        if value.status is not GmailAttachmentStatusV1.SELECTED:
            raise ValueError("parked Gmail attachments cannot be projected")
        assert value.occurrence is not None and value.primary_object_claim is not None
        occurrence = value.occurrence
        if (
            principal.tenant_id != occurrence.tenant_id
            or str(principal.principal_id) != value.grounding_principal_id
        ):
            raise ValueError("Gmail attachment projection principal lacks grounding authority")
        reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=value.primary_object_claim.reference_namespace,
            value=value.primary_object_claim.reference_value,
        )
        registered = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.DOCUMENT,
                canonical_name=f"Gmail attachment {value.part_id}",
                source_reference=reference,
            ),
            _command("gmail-register-attachment", str(occurrence.tenant_id), reference.value),
        )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        document = self._evidence.append_document_revision(
            normalize_document(occurrence, prior_sections=prior, policy=_POLICY), command_id
        )
        bindings: list[str] = []
        for item in document.inserted_evidence:
            start = item.candidate.content.find(occurrence.title)
            if start < 0:
                raise RuntimeError("Gmail attachment title is absent from a new section")
            receipt = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=occurrence.tenant_id,
                    evidence_id=item.evidence_id,
                    mention=Mention(
                        text=occurrence.title,
                        start=start,
                        end=start + len(occurrence.title),
                    ),
                    resolver_version="gmail-attachment-source-reference-v1",
                    principal=principal,
                    source_reference=reference,
                ),
                _command("gmail-bind-attachment", str(item.evidence_id), reference.value),
            )
            if (
                receipt.binding.resolution_kind is not ResolutionKind.RESOLVED
                or receipt.binding.object_ids != (registered.object.object_id,)
            ):
                raise RuntimeError("Gmail attachment source reference did not ground exactly")
            bindings.append(receipt.binding.binding_id)
        return GmailAttachmentProjectionReceiptV1(
            document=document,
            attachment_object_id=registered.object.object_id,
            attachment_object_kind=ObjectKind.DOCUMENT,
            attachment_binding_ids=tuple(bindings),
            parent_document_key=value.parent_document_key,
            thread_reference_value=value.thread_reference_value,
            content_digest=value.content_digest,
        )


class GmailAttachmentAccessService:
    """Apply the same current mailbox-owner ceiling to one selected child document."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def apply_current(
        self,
        adaptation: GmailAttachmentDocumentV1,
        configuration: GmailInstallationConfigV1,
        *,
        observed_at: datetime,
        command_id: str,
    ) -> GmailAttachmentAccessReceiptV1:
        if type(adaptation) is not GmailAttachmentDocumentV1:
            raise TypeError("Gmail attachment access requires an exact adaptation")
        if type(configuration) is not GmailInstallationConfigV1:
            raise TypeError("Gmail attachment access requires an exact installation")
        if not command_id.strip():
            raise ValueError("Gmail attachment access command ID cannot be blank")
        value = GmailAttachmentDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        authority = GmailInstallationConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        if value.status is not GmailAttachmentStatusV1.SELECTED or value.occurrence is None:
            raise ValueError("parked Gmail attachments cannot receive access")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Gmail attachment access clock must be timezone-aware")
        occurrence = value.occurrence
        attributes = dict(occurrence.attributes)
        if (
            authority.tenant_id != occurrence.tenant_id
            or authority.source_instance_id != occurrence.source_instance_id
        ):
            raise ValueError("Gmail attachment authority differs from stored source")
        owners = {
            item.email_address: item.owner_principal_id for item in authority.selected_mailboxes
        }
        mailbox = attributes["gmail_mailbox_address"]
        allowed = (
            authority.enabled
            and authority.connector_installation_id == attributes["gmail_connector_installation_id"]
            and str(authority.installation_generation)
            == attributes["gmail_installation_generation"]
            and gmail_authority_digest_v1(authority) == attributes["gmail_authority_digest"]
            and mailbox in owners
        )
        principals = (owners[mailbox],) if allowed else ()
        digest = hashlib.sha256(
            json.dumps(
                [
                    occurrence.document_key,
                    allowed,
                    principals,
                    gmail_authority_digest_v1(authority),
                ],
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        receipt = self._evidence.append_document_entitlement(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            DocumentEntitlement(
                capability=(
                    EntitlementCapability.FINE_GRAINED
                    if allowed
                    else EntitlementCapability.UNAVAILABLE
                ),
                allowed_principal_ids=principals,
                source_acl_version=f"gmail-attachment-access-v1:{digest}",
                observed_at=observed_at,
            ),
            command_id,
        )
        return GmailAttachmentAccessReceiptV1(
            entitlement=receipt,
            document_key=occurrence.document_key,
            access_state="allowed" if allowed else "revoked",
            allowed_principal_ids=principals,
        )


class GmailAttachmentContextService:
    """Return parent/child context only when every returned document is currently visible."""

    def __init__(self, evidence: EvidenceLedger) -> None:
        self._evidence = evidence

    def select_visible(
        self,
        parent: GmailMessageDocumentV1,
        attachments: tuple[GmailAttachmentDocumentV1, ...],
        *,
        principal: PrincipalContext,
    ) -> GmailAttachmentContextV1 | None:
        if type(parent) is not GmailMessageDocumentV1:
            raise TypeError("Gmail attachment context requires an exact parent")
        parent = GmailMessageDocumentV1.model_validate(
            parent.model_dump(mode="python"), strict=True
        )
        if (
            self._evidence.document_manifest(
                parent.occurrence.tenant_id,
                parent.occurrence.source_instance_id,
                parent.occurrence.document_key,
                principal,
            )
            is None
        ):
            return None
        visible: list[str] = []
        thread = parent.thread_reference_value
        for item in attachments:
            value = GmailAttachmentDocumentV1.model_validate(
                item.model_dump(mode="python"), strict=True
            )
            if value.status is not GmailAttachmentStatusV1.SELECTED or value.occurrence is None:
                continue
            if (
                value.parent_document_key != parent.occurrence.document_key
                or value.thread_reference_value != thread
            ):
                raise ValueError("Gmail attachment context differs from parent")
            if (
                self._evidence.document_manifest(
                    value.occurrence.tenant_id,
                    value.occurrence.source_instance_id,
                    value.occurrence.document_key,
                    principal,
                )
                is not None
            ):
                visible.append(value.occurrence.document_key)
        return GmailAttachmentContextV1(
            parent_document_key=parent.occurrence.document_key,
            attachment_document_keys=tuple(sorted(visible)),
            thread_reference_value=thread,
        )


def _command(kind: str, *parts: str) -> str:
    encoded = json.dumps([kind, *parts], separators=(",", ":")).encode()
    return f"{kind}:{hashlib.sha256(encoded).hexdigest()}"
