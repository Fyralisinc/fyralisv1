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
from fyralis.app.google_calendar_current_authority import calendar_scope_id_v1
from fyralis.app.google_calendar_documents import GoogleCalendarEventProjectionService
from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.app.google_drive_native_current_authority import (
    CurrentGoogleDriveApprovalV1,
    assert_drive_current_selection_v1,
)
from fyralis.app.google_workspace_ingestion_capability import (
    gmail_raw_normalizer_registration_v1,
    google_calendar_raw_normalizer_registration_v1,
    google_drive_raw_normalizer_registration_v1,
)
from fyralis.connectors.document_projection import decode_document_projection_v1
from fyralis.connectors.gmail import GmailInstallationConfigV1, gmail_authority_digest_v1
from fyralis.connectors.gmail_documents import GmailMessageDocumentV1
from fyralis.connectors.google_calendar import (
    GoogleCalendarInstallationConfigV1,
    google_calendar_authority_digest_v1,
)
from fyralis.connectors.google_calendar_documents import (
    GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE,
    GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2,
    GoogleCalendarEventDocumentV1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMixedContentAdaptationV1,
    GoogleDriveOnboardingTemplateV1,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.foundation import PrincipalContext, PrincipalId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    DocumentProjectionEnvelopeV1,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    serialize_normalized_envelope_v1,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)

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
    native_authority_reference: Callable[[GmailInstallationConfigV1], str] | None = None,
    validate_message: Callable[[GmailInstallationConfigV1, GmailMessageDocumentV1, str], None]
    | None = None,
    retired_configuration: Callable[[AuthorityAssertionV1], GmailInstallationConfigV1 | None]
    | None = None,
    retire_deleted_delivery: Callable[
        [
            RawDeliveryV1,
            DocumentProjectionEnvelopeV1,
            GmailInstallationConfigV1,
            GmailMessageDocumentV1,
        ],
        bool,
    ]
    | None = None,
    record_retired_delivery: Callable[[RawDeliveryV1, DocumentProjectionEnvelopeV1], None]
    | None = None,
) -> DocumentIngestionSourceCapabilityV1:
    service = GmailMessageProjectionService(evidence, objects)

    def current_gmail(assertion: AuthorityAssertionV1) -> GmailInstallationConfigV1:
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
            raise ValueError("Gmail current native authority is unavailable")
        _assert_authority(assertion, current, current, "gmail")
        return current

    def assert_current_gmail(assertion: AuthorityAssertionV1) -> None:
        current_gmail(assertion)

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(adaptation, GmailMessageDocumentV1):
            raise TypeError("Gmail projector received a non-Gmail document")
        current = current_gmail(envelope.authority_assertion)
        _assert_gmail_projection_payload(adaptation, current)
        if validate_message is not None:
            validate_message(current, adaptation, envelope.raw_lineage.raw_content_digest)
        if native_authority_reference is not None:
            native_reference = native_authority_reference(current)
            attributes = dict(adaptation.occurrence.attributes)
            supplied_reference = attributes.get("gmail_native_authority_reference")
            if supplied_reference is not None:
                raise ValueError("Gmail native authority is canonical-owner metadata")
            attributes["gmail_native_authority_reference"] = native_reference
            adaptation = adaptation.model_copy(
                update={
                    "occurrence": adaptation.occurrence.model_copy(
                        update={"attributes": tuple(sorted(attributes.items()))}
                    )
                }
            )
        _register_source(evidence, current, "gmail", "company email message")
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

    def retire_delivery(delivery: RawDeliveryV1, envelope: DocumentProjectionEnvelopeV1) -> bool:
        retired = (
            None
            if retired_configuration is None
            else retired_configuration(envelope.authority_assertion)
        )
        if retired is None and retire_deleted_delivery is None:
            return False
        current = retired if retired is not None else current_gmail(envelope.authority_assertion)
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(adaptation, GmailMessageDocumentV1):
            raise TypeError("Retired Gmail delivery has wrong source contract")
        _assert_gmail_projection_payload(adaptation, current)
        if "gmail_native_authority_reference" in dict(adaptation.occurrence.attributes):
            raise ValueError("Gmail native authority is canonical-owner metadata")
        if retired is not None:
            assert record_retired_delivery is not None
            record_retired_delivery(delivery, envelope)
            return True
        assert retire_deleted_delivery is not None
        return retire_deleted_delivery(delivery, envelope, current, adaptation)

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
            authority_check=assert_current_gmail,
            projector=project,
            retire_delivery=retire_delivery
            if (retired_configuration is not None and record_retired_delivery is not None)
            or retire_deleted_delivery is not None
            else None,
        ),
    )


def _assert_gmail_projection_payload(
    adaptation: GmailMessageDocumentV1, current: GmailInstallationConfigV1
) -> None:
    digest = gmail_authority_digest_v1(current)
    occurrence = adaptation.occurrence
    attributes = dict(occurrence.attributes)
    grounding_principal = "gmail-grounding:" + digest
    entitlement = occurrence.entitlement
    if (
        adaptation.authority_digest != digest
        or occurrence.tenant_id != current.tenant_id
        or occurrence.source_instance_id != current.source_instance_id
        or attributes.get("gmail_connector_installation_id") != current.connector_installation_id
        or attributes.get("gmail_installation_generation") != str(current.installation_generation)
        or attributes.get("gmail_mailbox_address")
        not in {m.email_address for m in current.selected_mailboxes}
        or adaptation.grounding_principal_id != grounding_principal
        or entitlement.allowed_principal_ids != (grounding_principal,)
        or entitlement.allowed_group_ids
        or entitlement.tenant_visible
        or entitlement.source_acl_version != "gmail-grounding-only-v1:" + digest
    ):
        raise ValueError("Gmail projection payload differs from current reviewed authority")


def google_calendar_document_ingestion_capability_v1(
    *,
    configuration: GoogleCalendarInstallationConfigV1,
    current_configuration: LoadCalendar,
    producer_versions: ProducerVersionsV1,
    evidence: EvidenceLedger,
    objects: ObjectRegistry,
    native_authority_reference: Callable[[GoogleCalendarInstallationConfigV1], str] | None = None,
    retired_configuration: Callable[
        [AuthorityAssertionV1], GoogleCalendarInstallationConfigV1 | None
    ]
    | None = None,
    retire_superseded_delivery: Callable[
        [
            RawDeliveryV1,
            DocumentProjectionEnvelopeV1,
            GoogleCalendarInstallationConfigV1,
            GoogleCalendarEventDocumentV1,
        ],
        bool,
    ]
    | None = None,
    record_retired_delivery: Callable[[RawDeliveryV1, DocumentProjectionEnvelopeV1], None]
    | None = None,
) -> DocumentIngestionSourceCapabilityV1:
    service = GoogleCalendarEventProjectionService(evidence, objects)

    def current_calendar(assertion: AuthorityAssertionV1) -> GoogleCalendarInstallationConfigV1:
        current = current_configuration()
        if (
            current is None
            or not current.enabled
            or current.tenant_id != configuration.tenant_id
            or current.source_instance_id != configuration.source_instance_id
            or current.connector_installation_id != configuration.connector_installation_id
            or current.installation_generation < configuration.installation_generation
        ):
            raise ValueError("Calendar current native authority is unavailable")
        _assert_authority(assertion, current, current, "google_calendar")
        return current

    def assert_current_calendar(assertion: AuthorityAssertionV1) -> None:
        current_calendar(assertion)

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(adaptation, GoogleCalendarEventDocumentV1):
            raise TypeError("Calendar projector received a non-Calendar document")
        current = current_calendar(envelope.authority_assertion)
        _assert_calendar_projection_payload(adaptation, current)
        if native_authority_reference is not None:
            attributes = dict(adaptation.occurrence.attributes)
            if (
                attributes.get(GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE)
                != GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2
            ):
                raise ValueError("Managed Calendar projection requires provider observation v2")
            attributes["google_calendar_native_authority_reference"] = native_authority_reference(
                current
            )
            attributes["google_calendar_native_scope_id"] = calendar_scope_id_v1(
                attributes["google_calendar_credential_subject"],
                attributes["google_calendar_calendar_id"],
            )
            adaptation = adaptation.model_copy(
                update={
                    "occurrence": adaptation.occurrence.model_copy(
                        update={"attributes": tuple(sorted(attributes.items()))}
                    )
                }
            )
        _register_source(evidence, current, "google_calendar", "company calendar event")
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

    def retire_delivery(delivery: RawDeliveryV1, envelope: DocumentProjectionEnvelopeV1) -> bool:
        retired = (
            None
            if retired_configuration is None
            else retired_configuration(envelope.authority_assertion)
        )
        if retired is None and retire_superseded_delivery is None:
            return False
        current = retired if retired is not None else current_calendar(envelope.authority_assertion)
        _assert_authority(envelope.authority_assertion, current, current, "google_calendar")
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(adaptation, GoogleCalendarEventDocumentV1):
            raise TypeError("Calendar retired delivery is not an event-copy projection")
        _assert_calendar_projection_payload(adaptation, current)
        if retired is not None:
            assert record_retired_delivery is not None
            record_retired_delivery(delivery, envelope)
            return True
        if (
            dict(adaptation.occurrence.attributes).get(
                GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE
            )
            != GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2
        ):
            raise ValueError("Managed Calendar delivery requires provider observation v2")
        assert retire_superseded_delivery is not None
        return retire_superseded_delivery(delivery, envelope, current, adaptation)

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
            authority_check=assert_current_calendar,
            projector=project,
            retire_delivery=retire_delivery
            if (retired_configuration is not None and record_retired_delivery is not None)
            or retire_superseded_delivery is not None
            else None,
        ),
    )


def _assert_calendar_projection_payload(
    adaptation: GoogleCalendarEventDocumentV1,
    current: GoogleCalendarInstallationConfigV1,
) -> None:
    digest = google_calendar_authority_digest_v1(current)
    occurrence = adaptation.occurrence
    attributes = dict(occurrence.attributes)
    principal = "google-calendar-grounding:" + digest
    allowed = {
        (s.email_address, c.calendar_id)
        for s in current.selected_subjects
        for c in s.selected_calendars
    }
    entitlement = occurrence.entitlement
    if (
        adaptation.authority_digest != digest
        or occurrence.tenant_id != current.tenant_id
        or occurrence.source_instance_id != current.source_instance_id
        or attributes.get("google_calendar_connector_installation_id")
        != current.connector_installation_id
        or attributes.get("google_calendar_installation_generation")
        != str(current.installation_generation)
        or (
            attributes.get("google_calendar_credential_subject"),
            attributes.get("google_calendar_calendar_id"),
        )
        not in allowed
        or adaptation.grounding_principal_id != principal
        or entitlement.allowed_principal_ids != (principal,)
        or entitlement.allowed_group_ids
        or entitlement.tenant_visible
        or entitlement.source_acl_version != "google-calendar-grounding-only-v1:" + digest
        or any(key.startswith("google_calendar_native_") for key in attributes)
    ):
        raise ValueError("Calendar projection payload differs from current reviewed authority")


def google_drive_document_ingestion_capability_v1(
    *,
    configuration: GoogleDriveProviderFreeConfigV1 | GoogleDriveOnboardingTemplateV1,
    current_configuration: LoadDrive,
    producer_versions: ProducerVersionsV1,
    evidence: EvidenceLedger,
    current_approval: Callable[[], CurrentGoogleDriveApprovalV1 | None] | None = None,
    connect: ConnectionFactory | None = None,
    objects: ObjectRegistry | None = None,
    retire_delivery: Callable[[RawDeliveryV1, DocumentProjectionEnvelopeV1], bool] | None = None,
) -> DocumentIngestionSourceCapabilityV1:
    service = GoogleDriveDocumentProjectionService(evidence)
    authority = (
        configuration.authority
        if isinstance(configuration, GoogleDriveProviderFreeConfigV1)
        else configuration
    )
    if current_approval is not None and (connect is None or objects is None):
        raise ValueError("Managed Drive requires its current selection and structural owner")
    if isinstance(configuration, GoogleDriveOnboardingTemplateV1) and current_approval is None:
        raise ValueError("Drive template requires current native managed approval")

    def current_drive(assertion: AuthorityAssertionV1) -> GoogleDriveProviderFreeConfigV1:
        current = current_configuration()
        if current is None or (
            not current.authority.enabled
            or current.authority.tenant_id != authority.tenant_id
            or current.authority.source_instance_id != authority.source_instance_id
            or current.authority.connector_installation_id != authority.connector_installation_id
            or current.authority.installation_generation < authority.installation_generation
        ):
            raise ValueError("Drive current native authority is unavailable")
        if current_approval is None:
            assert isinstance(configuration, GoogleDriveProviderFreeConfigV1)
            _assert_authority(assertion, configuration.authority, current.authority, "google_drive")
        else:
            _assert_authority(assertion, current.authority, current.authority, "google_drive")
        return current

    def assert_current_drive(assertion: AuthorityAssertionV1) -> None:
        current_drive(assertion)

    def project(envelope: DocumentProjectionEnvelopeV1) -> DocumentProjectionCompleteV1:
        adaptation = decode_document_projection_v1(envelope)
        if not isinstance(
            adaptation, (GoogleDriveDocumentAdaptationV1, GoogleDriveMixedContentAdaptationV1)
        ):
            raise TypeError("Drive projector received a non-Drive document")
        current = current_drive(envelope.authority_assertion)
        approval = None
        if current_approval is not None:
            approval = current_approval()
            if approval is None or approval.configuration != current or connect is None:
                raise PermissionError("Drive current reviewed approval is unavailable")
            attrs = dict(adaptation.occurrence.attributes)
            if any(key.startswith("google_drive_native_") for key in attrs):
                raise ValueError("Drive producer cannot assert managed native publication facts")
            selection_digest = assert_drive_current_selection_v1(connect, approval, adaptation)
            attrs["google_drive_native_authority_reference"] = approval.native_issuer_reference
            attrs["google_drive_native_selection_digest"] = selection_digest
            adaptation = adaptation.model_copy(
                update={
                    "occurrence": adaptation.occurrence.model_copy(
                        update={"attributes": tuple(sorted(attrs.items()))}
                    )
                }
            )
        _register_source(evidence, current.authority, "google_drive", "company knowledge document")
        entitlement = adaptation.occurrence.entitlement
        if entitlement.capability.value == "unavailable":
            raise ValueError("Drive document permission mapping is unresolved")
        principal_id = (
            entitlement.allowed_principal_ids[0]
            if entitlement.allowed_principal_ids
            else "fyralis-drive-projection"
        )
        principal = PrincipalContext(
            tenant_id=adaptation.occurrence.tenant_id,
            principal_id=PrincipalId(principal_id),
            compartments=frozenset(
                set(adaptation.occurrence.access.required_compartments)
                | set(entitlement.allowed_group_ids)
            ),
            policy_version=1,
        )
        if approval is None:
            receipt = service.project(
                adaptation, principal=principal, command_id=envelope.command_id_assertion
            )
        else:
            assert connect is not None
            receipt = service.project_managed_current(
                adaptation,
                principal=principal,
                command_id=envelope.command_id_assertion,
                approval=approval,
                connect=connect,
            )
        if approval is not None:
            assert objects is not None and connect is not None
            claim = adaptation.primary_object_claim
            reference = SourceReferenceInput(
                source_instance_id=current.authority.source_instance_id,
                namespace=claim.reference_namespace,
                value=claim.reference_value,
            )
            target = objects.register(
                RegisterObjectRequest(
                    tenant_id=current.authority.tenant_id,
                    kind=ObjectKind.DOCUMENT,
                    canonical_name="Drive file " + reference.value,
                    source_reference=reference,
                ),
                "drive-native-object:"
                + hashlib.sha256(
                    (
                        str(current.authority.tenant_id)
                        + ":"
                        + str(reference.source_instance_id)
                        + ":"
                        + reference.value
                    ).encode()
                ).hexdigest(),
            )
            for item in receipt.document.inserted_evidence:
                text = item.candidate.content
                binding = objects.bind(
                    BindEvidenceRequest(
                        tenant_id=principal.tenant_id,
                        evidence_id=item.evidence_id,
                        mention=Mention(text=text, start=0, end=len(text)),
                        resolver_version="google-drive-native-source-reference-v1",
                        principal=principal,
                        source_reference=reference,
                    ),
                    "drive-native-bind:"
                    + hashlib.sha256(
                        (str(item.evidence_id) + ":" + reference.value).encode()
                    ).hexdigest(),
                )
                if (
                    binding.binding.resolution_kind is not ResolutionKind.RESOLVED
                    or binding.binding.object_ids != (target.object.object_id,)
                ):
                    raise RuntimeError("Drive file source reference did not ground exactly")
            if current_approval is None or current_approval() != approval:
                raise PermissionError("Drive approval changed during projection")
            assert_drive_current_selection_v1(connect, approval, adaptation)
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
            authority_check=assert_current_drive,
            projector=project,
            retire_delivery=retire_delivery,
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
        or assertion.connector_installation_id != expected.connector_installation_id
        or assertion.installation_generation != expected.installation_generation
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
