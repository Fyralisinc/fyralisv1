from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors import (
    DocumentNormalizationPolicy,
    TelegramActorReferenceV1,
    TelegramMediaDocumentV1,
    TelegramMediaStatusV1,
    TelegramMessageDocumentV1,
    normalize_document,
)
from fyralis.evidence import DocumentIngestReceipt, EvidenceLedger
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext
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
    policy_id="telegram-message-sections-v1",
    target_characters=8_000,
    hard_max_characters=100_000,
    stable_native_boundaries=True,
    max_native_blocks_per_section=1,
)

_MEDIA_POLICY = DocumentNormalizationPolicy(
    policy_id="telegram-media-sections-v1",
    target_characters=8_000,
    hard_max_characters=100_000,
    stable_native_boundaries=True,
    max_native_blocks_per_section=1,
)


class TelegramMessageProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    dialog_object_id: ObjectId
    dialog_object_kind: Literal[ObjectKind.OTHER]
    topic_object_id: ObjectId | None = None
    topic_object_kind: Literal[ObjectKind.OTHER] | None = None
    dialog_binding_ids: tuple[str, ...]
    topic_binding_ids: tuple[str, ...]
    actor_references: tuple[TelegramActorReferenceV1, ...]
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class TelegramMediaProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    media_object_id: ObjectId
    media_object_kind: Literal[ObjectKind.DOCUMENT]
    media_binding_ids: tuple[str, ...]
    parent_document_key: str
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class TelegramMessageProjectionService:
    """Persist one Telegram occurrence and ground exact dialog/topic identities only."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: TelegramMessageDocumentV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> TelegramMessageProjectionReceiptV1:
        value = TelegramMessageDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        if not command_id.strip():
            raise ValueError("Telegram projection command ID cannot be blank")
        if (
            principal.tenant_id != occurrence.tenant_id
            or str(principal.principal_id) != value.grounding_principal_id
        ):
            raise ValueError("Telegram projection principal lacks exact grounding authority")
        dialog_id = json.loads(value.primary_object_claim.reference_value)[2]
        dialog_reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=value.primary_object_claim.reference_namespace,
            value=value.primary_object_claim.reference_value,
        )
        dialog_object = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.OTHER,
                canonical_name=f"Telegram dialog {dialog_id}",
                source_reference=dialog_reference,
            ),
            _command("telegram-register-dialog", str(occurrence.tenant_id), dialog_reference.value),
        )
        topic_reference = None
        topic_object = None
        topic_id = None
        if value.topic_reference_value is not None:
            assert value.topic_reference_namespace is not None
            topic_id = json.loads(value.topic_reference_value)[3]
            topic_reference = SourceReferenceInput(
                source_instance_id=occurrence.source_instance_id,
                namespace=value.topic_reference_namespace,
                value=value.topic_reference_value,
            )
            topic_object = self._objects.register(
                RegisterObjectRequest(
                    tenant_id=occurrence.tenant_id,
                    kind=ObjectKind.OTHER,
                    canonical_name=f"Telegram topic {dialog_id}/{topic_id}",
                    source_reference=topic_reference,
                ),
                _command(
                    "telegram-register-topic", str(occurrence.tenant_id), topic_reference.value
                ),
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
        dialog_bindings = []
        topic_bindings = []
        for inserted in document.inserted_evidence:
            dialog_bindings.append(
                self._bind(
                    inserted.candidate.content,
                    f"Telegram dialog: {dialog_id}",
                    inserted.evidence_id,
                    dialog_reference,
                    dialog_object.object.object_id,
                    "telegram-dialog-source-reference-v1",
                    principal,
                )
            )
            if topic_reference is not None and topic_object is not None and topic_id is not None:
                topic_bindings.append(
                    self._bind(
                        inserted.candidate.content,
                        f"Telegram topic root: {topic_id}",
                        inserted.evidence_id,
                        topic_reference,
                        topic_object.object.object_id,
                        "telegram-topic-source-reference-v1",
                        principal,
                    )
                )
        return TelegramMessageProjectionReceiptV1(
            document=document,
            dialog_object_id=dialog_object.object.object_id,
            dialog_object_kind=ObjectKind.OTHER,
            topic_object_id=None if topic_object is None else topic_object.object.object_id,
            topic_object_kind=None if topic_object is None else ObjectKind.OTHER,
            dialog_binding_ids=tuple(dialog_bindings),
            topic_binding_ids=tuple(topic_bindings),
            actor_references=value.actor_references,
            semantic_revision_sha256=value.semantic_revision_sha256,
            authority_digest=value.authority_digest,
        )

    def _bind(
        self,
        content: str,
        text: str,
        evidence_id: EvidenceId,
        reference: SourceReferenceInput,
        object_id: ObjectId,
        resolver_version: str,
        principal: PrincipalContext,
    ) -> str:
        start = content.find(text)
        if start < 0:
            raise RuntimeError("Telegram trusted identity is absent from a new section")
        bound = self._objects.bind(
            BindEvidenceRequest(
                tenant_id=principal.tenant_id,
                evidence_id=evidence_id,
                mention=Mention(text=text, start=start, end=start + len(text)),
                resolver_version=resolver_version,
                principal=principal,
                source_reference=reference,
            ),
            _command(
                "telegram-bind",
                str(principal.tenant_id),
                str(evidence_id),
                reference.namespace,
                reference.value,
            ),
        )
        if (
            bound.binding.resolution_kind is not ResolutionKind.RESOLVED
            or bound.binding.object_ids != (object_id,)
        ):
            raise RuntimeError("Telegram source reference did not ground exactly")
        return bound.binding.binding_id


class TelegramMediaProjectionService:
    """Persist one selected media child pending the same explicit access gate as its parent."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: TelegramMediaDocumentV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> TelegramMediaProjectionReceiptV1:
        if type(adaptation) is not TelegramMediaDocumentV1:
            raise TypeError("Telegram media projection requires an exact adaptation")
        if not command_id.strip():
            raise ValueError("Telegram media projection command ID cannot be blank")
        value = TelegramMediaDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        if value.status is not TelegramMediaStatusV1.SELECTED:
            raise ValueError("parked Telegram media cannot be projected")
        assert value.occurrence is not None and value.primary_object_claim is not None
        occurrence = value.occurrence
        if (
            principal.tenant_id != occurrence.tenant_id
            or str(principal.principal_id) != value.grounding_principal_id
        ):
            raise ValueError("Telegram media projection principal lacks grounding authority")
        reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=value.primary_object_claim.reference_namespace,
            value=value.primary_object_claim.reference_value,
        )
        registered = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.DOCUMENT,
                canonical_name=f"Telegram media {value.parent_message_id}/{value.media_ordinal}",
                source_reference=reference,
            ),
            _command("telegram-register-media", str(occurrence.tenant_id), reference.value),
        )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        document = self._evidence.append_document_revision(
            normalize_document(occurrence, prior_sections=prior, policy=_MEDIA_POLICY), command_id
        )
        bindings = []
        expected = occurrence.title
        for inserted in document.inserted_evidence:
            start = inserted.candidate.content.find(expected)
            if start < 0:
                raise RuntimeError("Telegram media title is absent from a new section")
            bound = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=occurrence.tenant_id,
                    evidence_id=inserted.evidence_id,
                    mention=Mention(text=expected, start=start, end=start + len(expected)),
                    resolver_version="telegram-media-source-reference-v1",
                    principal=principal,
                    source_reference=reference,
                ),
                _command("telegram-bind-media", str(inserted.evidence_id), reference.value),
            )
            if (
                bound.binding.resolution_kind is not ResolutionKind.RESOLVED
                or bound.binding.object_ids != (registered.object.object_id,)
            ):
                raise RuntimeError("Telegram media source reference did not ground exactly")
            bindings.append(bound.binding.binding_id)
        return TelegramMediaProjectionReceiptV1(
            document=document,
            media_object_id=registered.object.object_id,
            media_object_kind=ObjectKind.DOCUMENT,
            media_binding_ids=tuple(bindings),
            parent_document_key=value.parent_document_key,
            content_digest=value.content_digest,
        )


def _command(kind: str, *parts: str) -> str:
    body = json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":")).encode()
    return f"{kind}:{hashlib.sha256(body).hexdigest()}"
