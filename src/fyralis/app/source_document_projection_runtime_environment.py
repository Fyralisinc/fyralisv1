"""Production canonical projection for activated native document sources."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path

from fyralis.app.commands import RuntimeRole
from fyralis.app.document_ingestion_composition import (
    DocumentIngestionSourceCapabilityV1,
    StaticDocumentIngestionCapabilitiesV1,
)
from fyralis.app.document_projection_worker import DocumentProjectionCompleteV1
from fyralis.app.evidence_coordinator import PostgresPipelineDeliveryStore
from fyralis.app.fireflies_current_authority import (
    FirefliesStructuralEvidenceReaderV1,
    fireflies_normalized_delivery_retirable_v1,
    load_current_fireflies_configuration_v1,
    load_retired_fireflies_configuration_v1,
)
from fyralis.app.fireflies_documents import (
    FirefliesMeetingAnalysisProjectionService,
    FirefliesMeetingProjectionService,
)
from fyralis.app.fireflies_ingestion_capability import (
    FirefliesDocumentProjectorV1,
    fireflies_document_ingestion_capability_v1,
)
from fyralis.app.google_calendar_current_authority import (
    CalendarStructuralEvidenceReaderV1,
    calendar_document_native_reference_v1,
    calendar_observation_superseded_v2,
    calendar_provider_available_v1,
    load_current_calendar_configuration_v1,
    load_retired_calendar_configuration_v1,
)
from fyralis.app.google_drive_native_current_authority import (
    CurrentGoogleDriveApprovalV1,
    DriveStructuralEvidenceReaderV1,
    load_current_drive_approval_v1,
)
from fyralis.app.google_drive_normalized_retirement import (
    DRIVE_SUPERSEDED_TERMINAL_REASON_V1,
    retire_drive_document_delivery_v1,
)
from fyralis.app.google_gmail_current_authority import (
    GmailStructuralEvidenceReaderV1,
    assert_gmail_message_current_v1,
    gmail_deleted_message_has_known_custody_v1,
    gmail_document_native_reference_v1,
    load_current_gmail_configuration_v1,
    load_retired_gmail_configuration_v1,
)
from fyralis.app.google_workspace_document_projection import (
    gmail_document_ingestion_capability_v1,
    google_calendar_document_ingestion_capability_v1,
    google_drive_document_ingestion_capability_v1,
)
from fyralis.app.ingestion_runtime import (
    DocumentProjectionRuntimeConfigV1,
    PostgresConnectionFactoryV1,
    compose_concrete_document_projection_role_process,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    FirefliesSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import (
    _kafka_configuration,
    _required,
)
from fyralis.app.worker import RoleProcess
from fyralis.connectors import FirefliesInstallationConfigV1, GoogleDriveProviderFreeConfigV1
from fyralis.connectors.gmail import GmailInstallationConfigV1
from fyralis.connectors.gmail_documents import GmailMessageDocumentV1
from fyralis.connectors.google_calendar import GoogleCalendarInstallationConfigV1
from fyralis.connectors.google_calendar_documents import GoogleCalendarEventDocumentV1
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import Clock, SourceInstanceId, TenantId
from fyralis.ingestion import AuthorityAssertionV1, DocumentProjectionEnvelopeV1, ProducerVersionsV1
from fyralis.objects import ObjectRegistry

_GMAIL_TERMINAL_DELIVERY_REASON = "retired_managed_gmail_delivery"
_CALENDAR_TERMINAL_DELIVERY_REASON = "retired_managed_calendar_delivery"


def _versions(source: str, normalizer: str) -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version=f"{source}-native-v1",
        parser_version=f"{source}-parser-v1",
        normalizer_version=normalizer,
    )


def compose_environment_source_document_projection_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Project only sources with a currently enabled, administrator-approved artifact."""

    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    runtime = load_source_onboarding_runtime_config_v1(
        Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    )
    database_url = _required(environment, "FYRALIS_DATABASE_URL")
    connect_timeout = int(environment.get("FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS", "10"))
    if not 1 <= connect_timeout <= 120:
        raise ValueError("database connect timeout is outside its production bound")

    connect = PostgresConnectionFactoryV1(
        lambda: database_url,
        connect_timeout_seconds=connect_timeout,
        tenant_id=TenantId(runtime.tenant_id),
    )

    evidence = EvidenceLedger(connect, clock=clock)
    capabilities: list[DocumentIngestionSourceCapabilityV1] = []

    workspace = runtime.google_workspace
    if workspace is not None:
        source_store = PostgresSourceConnectionStoreV1(connect, tenant_id=runtime.tenant_id)

        def current_gmail() -> GmailInstallationConfigV1 | None:
            return load_current_gmail_configuration_v1(
                workspace.gmail, store=source_store, tenant_id=runtime.tenant_id
            )

        def gmail_native_reference(artifact: GmailInstallationConfigV1) -> str:
            if current_gmail() != artifact:
                raise PermissionError("Gmail current approval changed")
            return gmail_document_native_reference_v1(workspace.gmail, artifact, connect)

        normalized_cluster_id = _required(environment, "FYRALIS_KAFKA_CLUSTER_ID")
        terminal_store = PostgresPipelineDeliveryStore(connect, clock=clock.now)

        def retired_gmail(assertion: AuthorityAssertionV1) -> GmailInstallationConfigV1 | None:
            return load_retired_gmail_configuration_v1(
                workspace.gmail,
                store=source_store,
                tenant_id=runtime.tenant_id,
                assertion=assertion,
            )

        def record_retired_gmail(
            delivery: RawDeliveryV1, envelope: DocumentProjectionEnvelopeV1
        ) -> None:
            if retired_gmail(envelope.authority_assertion) is None:
                raise PermissionError("Gmail retired delivery authority changed")
            terminal_store.quarantine(
                delivery,
                cluster_id=normalized_cluster_id,
                reason=_GMAIL_TERMINAL_DELIVERY_REASON,
            )

        def validate_gmail_message(
            artifact: GmailInstallationConfigV1, adaptation: GmailMessageDocumentV1, raw_digest: str
        ) -> None:
            attributes = dict(adaptation.occurrence.attributes)
            assert_gmail_message_current_v1(
                artifact,
                mailbox_address=attributes["gmail_mailbox_address"],
                message_id=attributes["gmail_message_id"],
                thread_id=attributes["gmail_thread_id"],
                raw_content_digest=raw_digest,
                connect=connect,
            )

        def retire_deleted_gmail(
            delivery: RawDeliveryV1,
            envelope: DocumentProjectionEnvelopeV1,
            artifact: GmailInstallationConfigV1,
            adaptation: GmailMessageDocumentV1,
        ) -> bool:
            if current_gmail() != artifact:
                raise PermissionError("Gmail current delivery authority changed")
            attributes = dict(adaptation.occurrence.attributes)
            known_deleted = gmail_deleted_message_has_known_custody_v1(
                artifact,
                mailbox_address=attributes["gmail_mailbox_address"],
                message_id=attributes["gmail_message_id"],
                thread_id=attributes["gmail_thread_id"],
                raw_content_digest=envelope.raw_lineage.raw_content_digest,
                connect=connect,
            )
            if not known_deleted:
                return False
            if current_gmail() != artifact:
                raise PermissionError("Gmail deleted delivery authority changed")
            terminal_store.quarantine(
                delivery,
                cluster_id=normalized_cluster_id,
                reason=_GMAIL_TERMINAL_DELIVERY_REASON,
            )
            return True

        gmail_objects = ObjectRegistry(
            connect,
            GmailStructuralEvidenceReaderV1(
                connect, evidence, current_gmail, gmail_native_reference
            ),
            clock=clock,
        )
        capabilities.append(
            gmail_document_ingestion_capability_v1(
                configuration=workspace.gmail.gmail,
                current_configuration=current_gmail,
                producer_versions=_versions("gmail", "gmail-document-v1"),
                evidence=evidence,
                objects=gmail_objects,
                native_authority_reference=gmail_native_reference,
                validate_message=validate_gmail_message,
                retire_deleted_delivery=retire_deleted_gmail,
                retired_configuration=retired_gmail,
                record_retired_delivery=record_retired_gmail,
            )
        )

        def current_calendar() -> GoogleCalendarInstallationConfigV1 | None:
            return load_current_calendar_configuration_v1(
                workspace, store=source_store, tenant_id=runtime.tenant_id
            )

        def calendar_native_reference(artifact: GoogleCalendarInstallationConfigV1) -> str:
            if current_calendar() != artifact:
                raise PermissionError("Calendar current approval changed")
            return calendar_document_native_reference_v1(workspace, artifact, connect)

        def retired_calendar(
            assertion: AuthorityAssertionV1,
        ) -> GoogleCalendarInstallationConfigV1 | None:
            return load_retired_calendar_configuration_v1(
                workspace, store=source_store, tenant_id=runtime.tenant_id, assertion=assertion
            )

        def record_retired_calendar(
            delivery: RawDeliveryV1, envelope: DocumentProjectionEnvelopeV1
        ) -> None:
            if retired_calendar(envelope.authority_assertion) is None:
                raise PermissionError("Calendar retired delivery authority changed")
            terminal_store.quarantine(
                delivery,
                cluster_id=normalized_cluster_id,
                reason=_CALENDAR_TERMINAL_DELIVERY_REASON,
            )

        def retire_superseded_calendar(
            delivery: RawDeliveryV1,
            envelope: DocumentProjectionEnvelopeV1,
            artifact: GoogleCalendarInstallationConfigV1,
            adaptation: GoogleCalendarEventDocumentV1,
        ) -> bool:
            if current_calendar() != artifact:
                raise PermissionError("Calendar observation native authority changed")
            reference = calendar_native_reference(artifact)
            attributes = dict(adaptation.occurrence.attributes)
            if not calendar_provider_available_v1(
                connect,
                artifact,
                subject=attributes["google_calendar_credential_subject"],
                calendar_id=attributes["google_calendar_calendar_id"],
            ):
                raise PermissionError("Calendar current provider scope is unavailable")
            if not calendar_observation_superseded_v2(
                artifact,
                adaptation,
                native_reference=reference,
                connect=connect,
            ):
                return False
            if current_calendar() != artifact:
                raise PermissionError("Calendar observation native authority changed")
            terminal_store.quarantine(
                delivery,
                cluster_id=normalized_cluster_id,
                reason=_CALENDAR_TERMINAL_DELIVERY_REASON,
            )
            return True

        calendar_objects = ObjectRegistry(
            connect,
            CalendarStructuralEvidenceReaderV1(
                connect, evidence, current_calendar, calendar_native_reference
            ),
            clock=clock,
        )
        capabilities.append(
            google_calendar_document_ingestion_capability_v1(
                configuration=workspace.calendar,
                current_configuration=current_calendar,
                producer_versions=_versions("google_calendar", "google-calendar-document-v1"),
                evidence=evidence,
                objects=calendar_objects,
                native_authority_reference=calendar_native_reference,
                retire_superseded_delivery=retire_superseded_calendar,
                retired_configuration=retired_calendar,
                record_retired_delivery=record_retired_calendar,
            )
        )

        def current_drive_approval() -> CurrentGoogleDriveApprovalV1 | None:
            return load_current_drive_approval_v1(
                workspace, store=source_store, tenant_id=runtime.tenant_id
            )

        def current_drive() -> GoogleDriveProviderFreeConfigV1 | None:
            selected = current_drive_approval()
            return None if selected is None else selected.configuration

        if getattr(workspace, "drive", None) is not None:

            def record_drive_terminal(delivery: RawDeliveryV1) -> object:
                return terminal_store.quarantine(
                    delivery,
                    cluster_id=normalized_cluster_id,
                    reason=DRIVE_SUPERSEDED_TERMINAL_REASON_V1,
                )

            def retire_drive(
                delivery: RawDeliveryV1, envelope: DocumentProjectionEnvelopeV1
            ) -> bool:
                return retire_drive_document_delivery_v1(
                    delivery,
                    envelope,
                    configuration=workspace,
                    store=source_store,
                    tenant_id=runtime.tenant_id,
                    connect=connect,
                    record_terminal=record_drive_terminal,
                )

            drive_objects = ObjectRegistry(
                connect,
                DriveStructuralEvidenceReaderV1(connect, evidence, current_drive_approval),
                clock=clock,
            )
            capabilities.append(
                google_drive_document_ingestion_capability_v1(
                    configuration=workspace.drive,
                    current_configuration=current_drive,
                    producer_versions=_versions("google_drive", "google-drive-document-v1"),
                    evidence=evidence,
                    current_approval=current_drive_approval,
                    connect=connect,
                    objects=drive_objects,
                    retire_delivery=retire_drive,
                )
            )

    for machine in runtime.machine_sources:
        if not isinstance(machine, FirefliesSourceOnboardingRuntimeConfigV1):
            continue
        selected_fireflies: FirefliesSourceOnboardingRuntimeConfigV1 = machine
        fireflies_store = PostgresSourceConnectionStoreV1(connect, tenant_id=runtime.tenant_id)

        def current_fireflies(
            configuration: FirefliesSourceOnboardingRuntimeConfigV1 = selected_fireflies,
            lifecycle_store: PostgresSourceConnectionStoreV1 = fireflies_store,
        ) -> FirefliesInstallationConfigV1 | None:
            return load_current_fireflies_configuration_v1(
                configuration, store=lifecycle_store, tenant_id=runtime.tenant_id
            )

        fireflies_objects = ObjectRegistry(
            connect,
            FirefliesStructuralEvidenceReaderV1(connect, evidence, current_fireflies),
            clock=clock,
        )
        projector = FirefliesDocumentProjectorV1(
            FirefliesMeetingProjectionService(evidence, fireflies_objects),
            FirefliesMeetingAnalysisProjectionService(evidence, fireflies_objects),
            evidence=evidence,
            current_configuration=current_fireflies,
            connect=connect,
        )
        terminal_store = PostgresPipelineDeliveryStore(connect, clock=clock.now)
        normalized_cluster_id = _required(environment, "FYRALIS_KAFKA_CLUSTER_ID")

        def retire_fireflies(
            delivery: RawDeliveryV1,
            envelope: DocumentProjectionEnvelopeV1,
            configuration: FirefliesSourceOnboardingRuntimeConfigV1 = selected_fireflies,
            load_current: Callable[[], FirefliesInstallationConfigV1 | None] = current_fireflies,
            lifecycle_store: PostgresSourceConnectionStoreV1 = fireflies_store,
            journal: PostgresPipelineDeliveryStore = terminal_store,
            cluster_id: str = normalized_cluster_id,
        ) -> bool:
            if not fireflies_normalized_delivery_retirable_v1(
                connect,
                current_configuration=load_current,
                retired_configuration=lambda assertion: load_retired_fireflies_configuration_v1(
                    configuration,
                    store=lifecycle_store,
                    tenant_id=runtime.tenant_id,
                    assertion=assertion,
                ),
                envelope=envelope,
            ):
                return False
            journal.quarantine(
                delivery, cluster_id=cluster_id, reason="retired_managed_fireflies_delivery"
            )
            return True

        def project_fireflies(
            envelope: DocumentProjectionEnvelopeV1,
            delegate: FirefliesDocumentProjectorV1 = projector,
            load_current: Callable[[], FirefliesInstallationConfigV1 | None] = current_fireflies,
        ) -> DocumentProjectionCompleteV1:
            configuration = load_current()
            if configuration is None:
                raise PermissionError("Fireflies document authority is unavailable")
            evidence.register_source(
                SourceDescriptor(
                    tenant_id=configuration.tenant_id,
                    source_instance_id=configuration.source_instance_id,
                    descriptor_version=1,
                    source_type="fireflies",
                    semantic_role="company meeting transcript",
                    authority_notes="administrator-reviewed native source authority",
                    freshness_notes="durable provider custody with current generation checks",
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                )
            )
            return delegate(envelope)

        capabilities.append(
            fireflies_document_ingestion_capability_v1(
                configuration=AuthorityAssertionV1(
                    tenant_id=TenantId(runtime.tenant_id),
                    source_instance_id=SourceInstanceId(machine.source_instance_id),
                    connector_installation_id=machine.connector_installation_id,
                    installation_generation=machine.installation_generation,
                    source_type="fireflies",
                ),
                producer_versions=_versions("fireflies", "fireflies-document-v1"),
                legacy_normalized_at=lambda: _unreachable_time(),
                projector=project_fireflies,
                current_configuration=current_fireflies,
                retire_delivery=retire_fireflies,
            )
        )

    if not capabilities:
        raise ValueError("document projection requires an enabled supported native source")

    kafka = _kafka_configuration(environment).model_copy(
        update={"client_id": "fyralis-document-projector-v1"}
    )
    return compose_concrete_document_projection_role_process(
        environment,
        capabilities=StaticDocumentIngestionCapabilitiesV1(capabilities),
        configuration=DocumentProjectionRuntimeConfigV1(
            normalized_consumer_kafka=kafka,
            consumer_group_id=environment.get(
                "FYRALIS_DOCUMENT_PROJECTION_CONSUMER_GROUP",
                "fyralis-document-projector-v1",
            ),
        ),
        normalized_transport_password=lambda: environment.get(
            "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
            environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        ),
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
    )


def _unreachable_time() -> datetime:
    raise RuntimeError("raw normalization is unavailable in document projection role")


__all__ = ["compose_environment_source_document_projection_role_process"]
