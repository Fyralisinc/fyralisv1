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
from fyralis.evidence import EvidenceLedger
from fyralis.evidence.postgres import ConnectionFactory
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
        *,
        evidence: EvidenceLedger | None = None,
        current_configuration: Callable[[], FirefliesInstallationConfigV1 | None] | None = None,
        connect: ConnectionFactory | None = None,
    ) -> None:
        self._meeting = meeting
        self._analysis = analysis
        self._evidence = evidence
        self._current = current_configuration
        self._connect = connect

    def __call__(self, envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(
            adaptation, (FirefliesMeetingDocumentV1, FirefliesMeetingAnalysisDocumentV1)
        ):
            raise TypeError("Fireflies projector received a non-Fireflies document")
        entitlement = None
        if self._current is not None:
            current = self._current()
            if current is None:
                raise PermissionError("Fireflies current approval is unavailable")
            from fyralis.connectors.fireflies.types import fireflies_authority_digest_v1

            attrs = dict(adaptation.occurrence.attributes)
            if (
                adaptation.authority_digest != fireflies_authority_digest_v1(current)
                or adaptation.occurrence.tenant_id != current.tenant_id
                or adaptation.occurrence.source_instance_id != current.source_instance_id
                or attrs.get("fireflies_connector_installation_id")
                != current.connector_installation_id
                or attrs.get("fireflies_installation_generation")
                != str(current.installation_generation)
                or attrs.get("fireflies_expected_user_id") != current.expected_user_id
            ):
                raise PermissionError("Fireflies document differs from current native approval")
            if self._evidence is None:
                raise ValueError("Fireflies managed projection requires canonical lineage")
            occurrence = adaptation.occurrence
            lineage = self._evidence.current_document_lineage(
                occurrence.tenant_id, occurrence.source_instance_id, occurrence.document_key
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
            order = int(envelope.normalized_at.timestamp() * 1_000_000)
            if self._connect is None:
                raise ValueError("Fireflies managed projection requires native custody")
            from fyralis.app.fireflies_current_authority import assert_fireflies_custody_v1

            assert_fireflies_custody_v1(self._connect, current, envelope, adaptation)
            if lineage is not None and lineage.current_revision_key == occurrence.revision_key:
                with self._connect() as connection:
                    row = connection.execute(
                        "SELECT revision_order FROM evidence.document_revisions "
                        "WHERE tenant_id=%s AND source_instance_id=%s AND document_key=%s AND "
                        "revision_key=%s",
                        (
                            occurrence.tenant_id,
                            occurrence.source_instance_id,
                            occurrence.document_key,
                            occurrence.revision_key,
                        ),
                    ).fetchone()
                if row is None:
                    raise RuntimeError("Fireflies current canonical lineage disappeared")
                order = row[0]
            entitlement = occurrence.entitlement.model_copy(
                update={
                    "source_acl_version": "fireflies-managed-v1:"
                    + adaptation.authority_digest
                    + ":"
                    + envelope.raw_lineage.raw_content_digest,
                    "observed_at": envelope.normalized_at,
                }
            )
            adaptation = adaptation.model_copy(
                update={
                    "occurrence": occurrence.model_copy(
                        update={"predecessor_revision_key": predecessor, "revision_order": order}
                    )
                }
            )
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
                reattest_entitlement=entitlement,
            )
            evidence_count = analysis_receipt.document.section_count
        else:
            meeting_receipt = self._meeting.project(
                adaptation,
                principal=principal,
                command_id=envelope.command_id_assertion,
                reattest_entitlement=entitlement,
            )
            evidence_count = meeting_receipt.document.section_count
        if self._current is not None and self._current() != current:
            raise PermissionError("Fireflies approval changed during projection")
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
    configuration: FirefliesInstallationConfigV1 | AuthorityAssertionV1,
    producer_versions: ProducerVersionsV1,
    legacy_normalized_at: Callable[[], datetime],
    projector: DocumentProjectionCall,
    current_configuration: Callable[[], FirefliesInstallationConfigV1 | None],
    retire_delivery: Callable[[RawDeliveryV1, DocumentProjectionEnvelopeV1], bool] | None = None,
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
        active = current_configuration()
        if active is None:
            raise ValueError("Fireflies raw authority is no longer current")
        return replay_fireflies_documents_v1(
            message,
            raw_page,
            configuration=active,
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
        if (
            current is None
            or not current.enabled
            or (
                current.tenant_id != configuration.tenant_id
                or current.source_instance_id != configuration.source_instance_id
                or current.connector_installation_id != configuration.connector_installation_id
                or current.installation_generation < configuration.installation_generation
            )
        ):
            raise ValueError("Fireflies document authority is no longer current")
        if (
            assertion.tenant_id != current.tenant_id
            or assertion.source_instance_id != current.source_instance_id
            or assertion.connector_installation_id != current.connector_installation_id
            or assertion.installation_generation != current.installation_generation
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
            retire_delivery=retire_delivery,
        ),
    )


__all__ = [
    "FirefliesDocumentProjectorV1",
    "fireflies_document_ingestion_capability_v1",
]
