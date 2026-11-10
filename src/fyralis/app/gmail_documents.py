from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors import (
    DocumentNormalizationPolicy,
    GmailActorReferenceV1,
    GmailMessageDocumentV1,
    normalize_document,
)
from fyralis.evidence import DocumentIngestReceipt, EvidenceLedger
from fyralis.foundation import Contract, ObjectId, PrincipalContext
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)

_GMAIL_MESSAGE_POLICY_V1 = DocumentNormalizationPolicy(
    policy_id="gmail-message-sections-v1",
    target_characters=8_000,
    hard_max_characters=100_000,
    stable_native_boundaries=True,
    max_native_blocks_per_section=1,
)


class GmailMessageProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    message_object_id: ObjectId
    message_object_kind: Literal[ObjectKind.DOCUMENT]
    thread_object_id: ObjectId
    thread_object_kind: Literal[ObjectKind.OTHER]
    message_binding_ids: tuple[str, ...]
    thread_binding_ids: tuple[str, ...]
    actor_references: tuple[GmailActorReferenceV1, ...]
    content_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GmailMessageProjectionService:
    """Persist a message pending access and ground its exact occurrence and thread."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: GmailMessageDocumentV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> GmailMessageProjectionReceiptV1:
        if type(adaptation) is not GmailMessageDocumentV1:
            raise TypeError("Gmail projection requires an exact adaptation contract")
        if not command_id.strip():
            raise ValueError("Gmail projection command ID cannot be blank")
        value = GmailMessageDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        if (
            principal.tenant_id != occurrence.tenant_id
            or str(principal.principal_id) != value.grounding_principal_id
        ):
            raise ValueError("Gmail projection principal lacks exact grounding authority")

        message_reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=value.primary_object_claim.reference_namespace,
            value=value.primary_object_claim.reference_value,
        )
        thread_reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=value.thread_reference_namespace,
            value=value.thread_reference_value,
        )
        attributes = dict(occurrence.attributes)
        message_id = attributes["gmail_message_id"]
        thread_id = attributes["gmail_thread_id"]
        message = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.DOCUMENT,
                canonical_name=f"Gmail message {message_id}",
                source_reference=message_reference,
            ),
            _command(
                "gmail-register-message",
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                message_reference.value,
            ),
        )
        thread = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.OTHER,
                canonical_name=f"Gmail thread {thread_id}",
                source_reference=thread_reference,
            ),
            _command(
                "gmail-register-thread",
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                thread_reference.value,
            ),
        )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        document = self._evidence.append_document_revision(
            normalize_document(
                occurrence,
                prior_sections=prior,
                policy=_GMAIL_MESSAGE_POLICY_V1,
            ),
            command_id,
        )
        message_bindings: list[str] = []
        thread_bindings: list[str] = []
        thread_mention_text = f"Gmail thread: {thread_id}"
        for item in document.inserted_evidence:
            start = item.candidate.content.find(occurrence.title)
            if start < 0:
                raise RuntimeError("Gmail message title is absent from a new section")
            message_mention = Mention(
                text=occurrence.title,
                start=start,
                end=start + len(occurrence.title),
            )
            thread_start = item.candidate.content.find(thread_mention_text)
            if thread_start < 0:
                raise RuntimeError("Gmail thread identity is absent from a new section")
            thread_mention = Mention(
                text=thread_mention_text,
                start=thread_start,
                end=thread_start + len(thread_mention_text),
            )
            message_binding = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=occurrence.tenant_id,
                    evidence_id=item.evidence_id,
                    mention=message_mention,
                    resolver_version="gmail-message-source-reference-v1",
                    principal=principal,
                    source_reference=message_reference,
                ),
                _command(
                    "gmail-bind-message",
                    str(occurrence.tenant_id),
                    str(item.evidence_id),
                    message_reference.value,
                ),
            )
            thread_binding = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=occurrence.tenant_id,
                    evidence_id=item.evidence_id,
                    mention=thread_mention,
                    resolver_version="gmail-thread-source-reference-v1",
                    principal=principal,
                    source_reference=thread_reference,
                ),
                _command(
                    "gmail-bind-thread",
                    str(occurrence.tenant_id),
                    str(item.evidence_id),
                    thread_reference.value,
                ),
            )
            if (
                message_binding.binding.resolution_kind is not ResolutionKind.RESOLVED
                or message_binding.binding.object_ids != (message.object.object_id,)
                or thread_binding.binding.resolution_kind is not ResolutionKind.RESOLVED
                or thread_binding.binding.object_ids != (thread.object.object_id,)
            ):
                raise RuntimeError("Gmail source references did not ground exactly")
            message_bindings.append(message_binding.binding.binding_id)
            thread_bindings.append(thread_binding.binding.binding_id)
        return GmailMessageProjectionReceiptV1(
            document=document,
            message_object_id=message.object.object_id,
            message_object_kind=ObjectKind.DOCUMENT,
            thread_object_id=thread.object.object_id,
            thread_object_kind=ObjectKind.OTHER,
            message_binding_ids=tuple(message_bindings),
            thread_binding_ids=tuple(thread_bindings),
            actor_references=value.actor_references,
            content_revision_sha256=value.content_revision_sha256,
            authority_digest=value.authority_digest,
        )


def _command(kind: str, *parts: str) -> str:
    body = json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":")).encode()
    return f"{kind}:{hashlib.sha256(body).hexdigest()}"
