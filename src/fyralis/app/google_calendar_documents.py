from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors import (
    DocumentNormalizationPolicy,
    GoogleCalendarActorReferenceV1,
    GoogleCalendarAttachmentReferenceAssertionV1,
    GoogleCalendarEventDocumentV1,
    normalize_document,
)
from fyralis.connectors.google_calendar_documents import (
    GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE,
    GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2,
)
from fyralis.evidence import DocumentIngestReceipt, EvidenceLedger
from fyralis.evidence.errors import DocumentHeadConflict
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

_CALENDAR_POLICY_V1 = DocumentNormalizationPolicy(
    policy_id="google-calendar-event-sections-v1",
    target_characters=8_000,
    hard_max_characters=100_000,
    stable_native_boundaries=True,
    max_native_blocks_per_section=1,
)


class GoogleCalendarEventProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    event_object_id: ObjectId
    event_object_kind: Literal[ObjectKind.OTHER]
    series_object_id: ObjectId | None = None
    series_object_kind: Literal[ObjectKind.OTHER] | None = None
    event_binding_ids: tuple[str, ...]
    series_binding_ids: tuple[str, ...]
    actor_references: tuple[GoogleCalendarActorReferenceV1, ...]
    attachment_references: tuple[GoogleCalendarAttachmentReferenceAssertionV1, ...]
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleCalendarEventProjectionService:
    """Persist one Calendar copy pending access and ground exact event/series identities."""

    def __init__(self, evidence: EvidenceLedger, objects: ObjectRegistry) -> None:
        self._evidence = evidence
        self._objects = objects

    def project(
        self,
        adaptation: GoogleCalendarEventDocumentV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> GoogleCalendarEventProjectionReceiptV1:
        if type(adaptation) is not GoogleCalendarEventDocumentV1:
            raise TypeError("Google Calendar projection requires an exact adaptation contract")
        if not command_id.strip():
            raise ValueError("Google Calendar projection command ID cannot be blank")
        value = GoogleCalendarEventDocumentV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
        occurrence = value.occurrence
        if (
            principal.tenant_id != occurrence.tenant_id
            or str(principal.principal_id) != value.grounding_principal_id
        ):
            raise ValueError("Google Calendar projection principal lacks exact grounding authority")

        if (
            dict(occurrence.attributes).get(GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE)
            == GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2
        ):
            lineage = self._evidence.current_document_lineage(
                occurrence.tenant_id,
                occurrence.source_instance_id,
                occurrence.document_key,
            )
            predecessor = (
                None
                if lineage is None
                else (
                    lineage.predecessor_revision_key
                    if lineage.current_revision_key == occurrence.revision_key
                    else lineage.current_revision_key
                )
            )
            if occurrence.predecessor_revision_key not in {None, predecessor}:
                raise DocumentHeadConflict(
                    "Calendar observation predecessor differs from current lineage"
                )
            occurrence = occurrence.model_copy(update={"predecessor_revision_key": predecessor})
        event_id = dict(occurrence.attributes)["google_calendar_event_id"]
        event_reference = SourceReferenceInput(
            source_instance_id=occurrence.source_instance_id,
            namespace=value.primary_object_claim.reference_namespace,
            value=value.primary_object_claim.reference_value,
        )
        event_object = self._objects.register(
            RegisterObjectRequest(
                tenant_id=occurrence.tenant_id,
                kind=ObjectKind.OTHER,
                canonical_name=f"Calendar event {event_id}",
                source_reference=event_reference,
            ),
            _command(
                "google-calendar-register-event",
                str(occurrence.tenant_id),
                str(occurrence.source_instance_id),
                event_reference.value,
            ),
        )
        series_reference = None
        series_object = None
        series_id = None
        if value.series_reference_value is not None:
            if value.series_reference_namespace is None:
                raise ValueError("Google Calendar series identity is incomplete")
            series_id = json.loads(value.series_reference_value)[3]
            series_reference = SourceReferenceInput(
                source_instance_id=occurrence.source_instance_id,
                namespace=value.series_reference_namespace,
                value=value.series_reference_value,
            )
            series_object = self._objects.register(
                RegisterObjectRequest(
                    tenant_id=occurrence.tenant_id,
                    kind=ObjectKind.OTHER,
                    canonical_name=f"Calendar series {series_id}",
                    source_reference=series_reference,
                ),
                _command(
                    "google-calendar-register-series",
                    str(occurrence.tenant_id),
                    str(occurrence.source_instance_id),
                    series_reference.value,
                ),
            )

        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        document = self._evidence.append_document_revision(
            normalize_document(occurrence, prior_sections=prior, policy=_CALENDAR_POLICY_V1),
            command_id,
        )
        event_bindings: list[str] = []
        series_bindings: list[str] = []
        event_text = f"Calendar event copy: {event_id}"
        series_text = None if series_id is None else f"Calendar recurring series: {series_id}"
        for item in document.inserted_evidence:
            event_binding = self._bind(
                item.candidate.content,
                event_text,
                item.evidence_id,
                event_reference,
                event_object.object.object_id,
                "google-calendar-event-source-reference-v1",
                principal,
            )
            event_bindings.append(event_binding)
            if (
                series_text is not None
                and series_reference is not None
                and series_object is not None
            ):
                series_bindings.append(
                    self._bind(
                        item.candidate.content,
                        series_text,
                        item.evidence_id,
                        series_reference,
                        series_object.object.object_id,
                        "google-calendar-series-source-reference-v1",
                        principal,
                    )
                )
        return GoogleCalendarEventProjectionReceiptV1(
            document=document,
            event_object_id=event_object.object.object_id,
            event_object_kind=ObjectKind.OTHER,
            series_object_id=(None if series_object is None else series_object.object.object_id),
            series_object_kind=None if series_object is None else ObjectKind.OTHER,
            event_binding_ids=tuple(event_bindings),
            series_binding_ids=tuple(series_bindings),
            actor_references=value.actor_references,
            attachment_references=value.attachment_references,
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
            raise RuntimeError("Google Calendar trusted identity is absent from a new section")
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
                "google-calendar-bind",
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
            raise RuntimeError("Google Calendar source reference did not ground exactly")
        return bound.binding.binding_id


def _command(kind: str, *parts: str) -> str:
    body = json.dumps([kind, *parts], ensure_ascii=False, separators=(",", ":")).encode()
    return f"{kind}:{hashlib.sha256(body).hexdigest()}"
