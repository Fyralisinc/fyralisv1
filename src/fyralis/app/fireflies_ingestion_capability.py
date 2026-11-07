from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime

from fyralis.app.document_ingestion_composition import DocumentIngestionSourceCapabilityV1
from fyralis.app.document_projection_worker import (
    DocumentProjectionCall,
    DocumentProjectionCompleteV1,
    DocumentProjectionRegistrationV1,
)
from fyralis.app.fireflies_documents import (
    FirefliesMeetingAnalysisProjectionService,
    FirefliesMeetingProjectionService,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.document_projection import (
    DocumentRawNormalizerV1,
    decode_document_projection_v1,
)
from fyralis.connectors.fireflies.replay import replay_fireflies_documents_v1
from fyralis.connectors.fireflies.types import FirefliesInstallationConfigV1
from fyralis.connectors.fireflies_documents import (
    FirefliesMeetingAnalysisDocumentV1,
    FirefliesMeetingDocumentV1,
)
from fyralis.connectors.runtime import (
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.foundation import Contract, PrincipalContext, PrincipalId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    DocumentProjectionEnvelopeV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    serialize_normalized_envelope_v1,
)


class FirefliesDocumentProjectorV1:
    """Project one sealed Fireflies document into the existing canonical stores."""

    def __init__(
        self,
        meeting: FirefliesMeetingProjectionService,
        analysis: FirefliesMeetingAnalysisProjectionService,
    ) -> None:
        self._meeting = meeting
        self._analysis = analysis

    def __call__(
        self, envelope: DocumentProjectionEnvelopeV1
    ) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(
            adaptation, (FirefliesMeetingDocumentV1, FirefliesMeetingAnalysisDocumentV1)
        ):
            raise TypeError("Fireflies projector received a non-Fireflies document")
        principal = PrincipalContext(
            tenant_id=adaptation.occurrence.tenant_id,
            principal_id=PrincipalId(adaptation.grounding_principal_id),
            policy_version=1,
        )
        if isinstance(adaptation, FirefliesMeetingAnalysisDocumentV1):
            analysis_receipt = self._analysis.project(
                adaptation,
                principal=principal,
                command_id=envelope.command_id_assertion,
            )
            evidence_count = analysis_receipt.document.section_count
        else:
            meeting_receipt = self._meeting.project(
                adaptation,
                principal=principal,
                command_id=envelope.command_id_assertion,
            )
            evidence_count = meeting_receipt.document.section_count
        wire = serialize_normalized_envelope_v1(NormalizedEnvelopeV1(envelope))
        return DocumentProjectionCompleteV1(
            tenant_id=envelope.authority_assertion.tenant_id,
            command_id=envelope.command_id_assertion,
            projection_digest=envelope.payload.projection_digest,
            normalized_wire_digest=hashlib.sha256(wire).hexdigest(),
            evidence_count=evidence_count,
            retrieval_ready=True,
        )


def fireflies_document_ingestion_capability_v1(
    *,
    configuration: FirefliesInstallationConfigV1,
    producer_versions: ProducerVersionsV1,
    legacy_normalized_at: Callable[[], datetime],
    projector: DocumentProjectionCall,
    current_configuration: Callable[[], FirefliesInstallationConfigV1],
) -> DocumentIngestionSourceCapabilityV1:
    """Compose Fireflies raw custody through its canonical document projector."""

    def replay(
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[Contract, ...]:
        if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
            raise ValueError("Fireflies document replay requires resource-bound custody")
        if message.resource_kind != "fireflies_transcript":
            return ()
        return replay_fireflies_documents_v1(
            message,
            raw_page,
            configuration=configuration,
            revision_order=delivery.offset,
        )

    normalizer = DocumentRawNormalizerV1(
        source="fireflies",
        replay=replay,
        projection_contract=lambda _adaptation: "fireflies.transcript.document.v1",
        producer_versions=producer_versions,
        normalized_at=legacy_normalized_at,
    )

    def authority_check(assertion: AuthorityAssertionV1) -> None:
        current = current_configuration()
        if current != configuration or not current.enabled:
            raise ValueError("Fireflies document authority is no longer current")
        if (
            assertion.tenant_id != configuration.tenant_id
            or assertion.source_instance_id != configuration.source_instance_id
            or assertion.connector_installation_id
            != configuration.connector_installation_id
            or assertion.installation_generation
            != configuration.installation_generation
            or assertion.source_type != "fireflies"
        ):
            raise ValueError("Fireflies document authority assertion mismatch")

    return DocumentIngestionSourceCapabilityV1(
        source="fireflies",
        raw_normalizer=RawNormalizerRegistrationV1(
            source="fireflies",
            ingress_kinds=frozenset({"fireflies_poll", "fireflies_webhook"}),
            normalizer=normalizer,
        ),
        document_projection=DocumentProjectionRegistrationV1(
            source="fireflies",
            accepted_normalizer_version=producer_versions.normalizer_version,
            projection_contracts=frozenset({"fireflies.transcript.document.v1"}),
            authority_check=authority_check,
            projector=projector,
        ),
    )


__all__ = [
    "FirefliesDocumentProjectorV1",
    "fireflies_document_ingestion_capability_v1",
]
