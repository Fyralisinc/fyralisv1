from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors import (
    DocumentNormalizationPolicy,
    FirefliesActorReferenceV1,
    FirefliesMeetingDocumentV1,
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

_FIREFLIES_TRANSCRIPT_POLICY_V1 = DocumentNormalizationPolicy(
    policy_id="fireflies-transcript-sections-v1",
    target_characters=8_000,
    hard_max_characters=100_000,
    stable_native_boundaries=True,
    max_native_blocks_per_section=1,
)


class FirefliesMeetingProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    meeting_object_id: ObjectId
    document_object_kind: Literal[ObjectKind.MEETING]
    meeting_binding_ids: tuple[str, ...]
    actor_references: tuple[FirefliesActorReferenceV1, ...]
    transcript_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FirefliesMeetingProjectionService:
    """Persist a meeting transcript pending access and ground it to its exact Meeting Object."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: FirefliesMeetingDocumentV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> FirefliesMeetingProjectionReceiptV1:
        if type(adaptation) is not FirefliesMeetingDocumentV1:
            raise TypeError("Fireflies projection requires an exact adaptation contract")
        if not command_id.strip():
            raise ValueError("Fireflies projection command ID cannot be blank")
        value = FirefliesMeetingDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        if (
            principal.tenant_id != occurrence.tenant_id
            or str(principal.principal_id) != value.grounding_principal_id
        ):
            raise ValueError("Fireflies projection principal lacks exact grounding authority")

        claim = value.primary_object_claim
        reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=claim.reference_namespace,
            value=claim.reference_value,
        )
        registered = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.MEETING,
                canonical_name=occurrence.title,
                source_reference=reference,
            ),
            _command(
                "fireflies-register-meeting",
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                claim.reference_value,
            ),
        )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        normalized = normalize_document(
            occurrence,
            prior_sections=prior,
            policy=_FIREFLIES_TRANSCRIPT_POLICY_V1,
        )
        document = self._evidence.append_document_revision(normalized, command_id)
        binding_ids: list[str] = []
        for item in document.inserted_evidence:
            start = item.candidate.content.find(occurrence.title)
            if start < 0:
                raise RuntimeError("Fireflies meeting title is absent from a new section")
            bound = self._objects.bind(
                BindEvidenceRequest(
                    tenant_id=occurrence.tenant_id,
                    evidence_id=item.evidence_id,
                    mention=Mention(
                        text=occurrence.title,
                        start=start,
                        end=start + len(occurrence.title),
                    ),
                    resolver_version="fireflies-meeting-source-reference-v1",
                    principal=principal,
                    source_reference=reference,
                ),
                _command(
                    "fireflies-bind-meeting",
                    str(occurrence.tenant_id),
                    str(item.evidence_id),
                    claim.reference_value,
                ),
            )
            if (
                bound.binding.resolution_kind is not ResolutionKind.RESOLVED
                or bound.binding.object_ids != (registered.object.object_id,)
            ):
                raise RuntimeError("Fireflies transcript source reference did not ground exactly")
            binding_ids.append(bound.binding.binding_id)
        return FirefliesMeetingProjectionReceiptV1(
            document=document,
            meeting_object_id=registered.object.object_id,
            document_object_kind=ObjectKind.MEETING,
            meeting_binding_ids=tuple(binding_ids),
            actor_references=value.actor_references,
            transcript_revision_digest=value.transcript_revision_digest,
            authority_digest=value.authority_digest,
        )


def _command(kind: str, *parts: str) -> str:
    body = json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":")).encode()
    return f"{kind}:{hashlib.sha256(body).hexdigest()}"
