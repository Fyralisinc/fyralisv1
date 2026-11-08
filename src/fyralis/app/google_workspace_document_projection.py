"""Canonical document projection capabilities for Google Workspace sources."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime

from fyralis.app.document_ingestion_composition import DocumentIngestionSourceCapabilityV1
from fyralis.app.document_projection_worker import (
    DocumentProjectionCompleteV1,
    DocumentProjectionRegistrationV1,
)
from fyralis.app.gmail_documents import GmailMessageProjectionService
from fyralis.app.google_calendar_documents import GoogleCalendarEventProjectionService
from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.app.google_workspace_ingestion_capability import (
    gmail_raw_normalizer_registration_v1,
    google_calendar_raw_normalizer_registration_v1,
    google_drive_raw_normalizer_registration_v1,
)
from fyralis.connectors.document_projection import decode_document_projection_v1
from fyralis.connectors.gmail import GmailInstallationConfigV1
from fyralis.connectors.gmail_documents import GmailMessageDocumentV1
from fyralis.connectors.google_calendar import GoogleCalendarInstallationConfigV1
from fyralis.connectors.google_calendar_documents import GoogleCalendarEventDocumentV1
from fyralis.connectors.google_drive import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMixedContentAdaptationV1,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import PrincipalContext, PrincipalId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    DocumentProjectionEnvelopeV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    serialize_normalized_envelope_v1,
)
from fyralis.objects import ObjectRegistry

LoadGmail = Callable[[], GmailInstallationConfigV1 | None]
LoadCalendar = Callable[[], GoogleCalendarInstallationConfigV1 | None]
LoadDrive = Callable[[], GoogleDriveProviderFreeConfigV1 | None]


type _InstallationAuthority = (
    GmailInstallationConfigV1
    | GoogleCalendarInstallationConfigV1
    | GoogleDriveInstallationAuthorityV1
)


def gmail_document_ingestion_capability_v1(
    *,
    configuration: GmailInstallationConfigV1,
    current_configuration: LoadGmail,
    producer_versions: ProducerVersionsV1,
    evidence: EvidenceLedger,
    objects: ObjectRegistry,
) -> DocumentIngestionSourceCapabilityV1:
    service = GmailMessageProjectionService(evidence, objects)

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(adaptation, GmailMessageDocumentV1):
            raise TypeError("Gmail projector received a non-Gmail document")
        _register_source(evidence, configuration, "gmail", "company email message")
        receipt = service.project(
            adaptation,
            principal=PrincipalContext(
                tenant_id=adaptation.occurrence.tenant_id,
                principal_id=PrincipalId(adaptation.grounding_principal_id),
                policy_version=1,
            ),
            command_id=envelope.command_id_assertion,
        )
        return _complete(envelope, receipt.document.section_count)

    return DocumentIngestionSourceCapabilityV1(
        source="gmail",
        raw_normalizer=gmail_raw_normalizer_registration_v1(
            load_configuration=current_configuration,
            producer_versions=producer_versions,
            legacy_normalized_at=lambda: _unreachable_time(),
        ),
        document_projection=DocumentProjectionRegistrationV1(
            source="gmail",
            accepted_normalizer_version=producer_versions.normalizer_version,
            projection_contracts=frozenset({"gmail.message.document.v1"}),
            authority_check=lambda assertion: _assert_authority(
                assertion, configuration, current_configuration(), "gmail"
            ),
            projector=project,
        ),
    )


def google_calendar_document_ingestion_capability_v1(
    *,
    configuration: GoogleCalendarInstallationConfigV1,
    current_configuration: LoadCalendar,
    producer_versions: ProducerVersionsV1,
    evidence: EvidenceLedger,
    objects: ObjectRegistry,
) -> DocumentIngestionSourceCapabilityV1:
    service = GoogleCalendarEventProjectionService(evidence, objects)

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(adaptation, GoogleCalendarEventDocumentV1):
            raise TypeError("Calendar projector received a non-Calendar document")
        _register_source(
            evidence, configuration, "google_calendar", "company calendar event"
        )
        receipt = service.project(
            adaptation,
            principal=PrincipalContext(
                tenant_id=adaptation.occurrence.tenant_id,
                principal_id=PrincipalId(adaptation.grounding_principal_id),
                policy_version=1,
            ),
            command_id=envelope.command_id_assertion,
        )
        return _complete(envelope, receipt.document.section_count)

    return DocumentIngestionSourceCapabilityV1(
        source="google_calendar",
        raw_normalizer=google_calendar_raw_normalizer_registration_v1(
            load_configuration=current_configuration,
            producer_versions=producer_versions,
            legacy_normalized_at=lambda: _unreachable_time(),
        ),
        document_projection=DocumentProjectionRegistrationV1(
            source="google_calendar",
            accepted_normalizer_version=producer_versions.normalizer_version,
            projection_contracts=frozenset({"google_calendar.event.document.v1"}),
            authority_check=lambda assertion: _assert_authority(
                assertion, configuration, current_configuration(), "google_calendar"
            ),
            projector=project,
        ),
    )


def google_drive_document_ingestion_capability_v1(
    *,
    configuration: GoogleDriveProviderFreeConfigV1,
    current_configuration: LoadDrive,
    producer_versions: ProducerVersionsV1,
    evidence: EvidenceLedger,
) -> DocumentIngestionSourceCapabilityV1:
    service = GoogleDriveDocumentProjectionService(evidence)
    authority = configuration.authority

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(
            adaptation,
            (GoogleDriveDocumentAdaptationV1, GoogleDriveMixedContentAdaptationV1),
        ):
            raise TypeError("Drive projector received a non-Drive document")
        _register_source(evidence, authority, "google_drive", "company knowledge document")
        entitlement = adaptation.occurrence.entitlement
        if entitlement.capability.value == "unavailable":
            raise ValueError("Drive document permission mapping is unresolved")
        principal_id = (
            entitlement.allowed_principal_ids[0]
            if entitlement.allowed_principal_ids
            else "fyralis-drive-projection"
        )
        receipt = service.project(
            adaptation,
            principal=PrincipalContext(
                tenant_id=adaptation.occurrence.tenant_id,
                principal_id=PrincipalId(principal_id),
                compartments=frozenset(
                    set(adaptation.occurrence.access.required_compartments)
                    | set(entitlement.allowed_group_ids)
                ),
                policy_version=1,
            ),
            command_id=envelope.command_id_assertion,
        )
        return _complete(envelope, receipt.document.section_count)

    return DocumentIngestionSourceCapabilityV1(
        source="google_drive",
        raw_normalizer=google_drive_raw_normalizer_registration_v1(
            load_configuration=current_configuration,
            producer_versions=producer_versions,
            legacy_normalized_at=lambda: _unreachable_time(),
        ),
        document_projection=DocumentProjectionRegistrationV1(
            source="google_drive",
            accepted_normalizer_version=producer_versions.normalizer_version,
            projection_contracts=frozenset(
                {"google_drive.document.v1", "google_drive.mixed_content.v1"}
            ),
            authority_check=lambda assertion: _assert_authority(
                assertion, authority, _drive_authority(current_configuration()), "google_drive"
            ),
            projector=project,
        ),
    )


def _assert_authority(
    assertion: AuthorityAssertionV1,
    expected: _InstallationAuthority,
    current: _InstallationAuthority | None,
    source: str,
) -> None:
    if current != expected:
        raise ValueError(f"{source} document authority is no longer current")
    if (
        assertion.tenant_id != expected.tenant_id
        or assertion.source_instance_id != expected.source_instance_id
        or assertion.connector_installation_id
        != expected.connector_installation_id
        or assertion.installation_generation
        != expected.installation_generation
        or assertion.source_type != source
    ):
        raise ValueError(f"{source} document authority assertion mismatch")


def _register_source(
    evidence: EvidenceLedger,
    authority: _InstallationAuthority,
    source_type: str,
    semantic_role: str,
) -> None:
    evidence.register_source(
        SourceDescriptor(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            descriptor_version=1,
            source_type=source_type,
            semantic_role=semantic_role,
            authority_notes="administrator-reviewed native source authority",
            freshness_notes="durable provider custody with current generation checks",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )


def _drive_authority(
    configuration: GoogleDriveProviderFreeConfigV1 | None,
) -> GoogleDriveInstallationAuthorityV1 | None:
    return None if configuration is None else configuration.authority


def _complete(
    envelope: DocumentProjectionEnvelopeV1, evidence_count: int
) -> DocumentProjectionCompleteV1:
    wire = serialize_normalized_envelope_v1(NormalizedEnvelopeV1(envelope))
    return DocumentProjectionCompleteV1(
        tenant_id=envelope.authority_assertion.tenant_id,
        command_id=envelope.command_id_assertion,
        projection_digest=envelope.payload.projection_digest,
        normalized_wire_digest=hashlib.sha256(wire).hexdigest(),
        evidence_count=evidence_count,
        retrieval_ready=True,
    )


def _unreachable_time() -> datetime:
    raise RuntimeError("raw normalization is unavailable in document projection role")


__all__ = [
    "gmail_document_ingestion_capability_v1",
    "google_calendar_document_ingestion_capability_v1",
    "google_drive_document_ingestion_capability_v1",
]
