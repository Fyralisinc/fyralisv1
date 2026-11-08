"""Production canonical projection for activated native document sources."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg

from fyralis.app.commands import RuntimeRole
from fyralis.app.document_ingestion_composition import (
    DocumentIngestionSourceCapabilityV1,
    StaticDocumentIngestionCapabilitiesV1,
)
from fyralis.app.document_projection_worker import DocumentProjectionCompleteV1
from fyralis.app.fireflies_documents import (
    FirefliesMeetingAnalysisProjectionService,
    FirefliesMeetingProjectionService,
)
from fyralis.app.fireflies_ingestion_capability import (
    FirefliesDocumentProjectorV1,
    fireflies_document_ingestion_capability_v1,
)
from fyralis.app.google_workspace_document_projection import (
    gmail_document_ingestion_capability_v1,
    google_calendar_document_ingestion_capability_v1,
    google_drive_document_ingestion_capability_v1,
)
from fyralis.app.ingestion_runtime import (
    DocumentProjectionRuntimeConfigV1,
    compose_concrete_document_projection_role_process,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.source_onboarding_machine_runtime import (
    FirefliesSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import (
    _kafka_configuration,
    _load_enabled_fireflies,
    _load_enabled_gmail,
    _load_enabled_google_calendar,
    _load_enabled_google_drive,
    _required,
)
from fyralis.app.worker import RoleProcess
from fyralis.connectors import FirefliesInstallationConfigV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import Clock
from fyralis.ingestion import DocumentProjectionEnvelopeV1, ProducerVersionsV1
from fyralis.objects import ObjectRegistry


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

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=connect_timeout)

    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, evidence, clock=clock)
    capabilities: list[DocumentIngestionSourceCapabilityV1] = []

    workspace = runtime.google_workspace
    if workspace is not None:
        gmail_path = workspace.gmail.activation_directory / "gmail-installation.json"
        gmail = _load_enabled_gmail(gmail_path)
        if gmail is not None and gmail.enabled:
            capabilities.append(
                gmail_document_ingestion_capability_v1(
                    configuration=gmail,
                    current_configuration=lambda: _load_enabled_gmail(gmail_path),
                    producer_versions=_versions("gmail", "gmail-document-v1"),
                    evidence=evidence,
                    objects=objects,
                )
            )

        calendar_path = (
            workspace.calendar_activation_directory / "google-calendar-installation.json"
        )
        calendar = _load_enabled_google_calendar(calendar_path)
        if calendar is not None and calendar.enabled:
            capabilities.append(
                google_calendar_document_ingestion_capability_v1(
                    configuration=calendar,
                    current_configuration=lambda: _load_enabled_google_calendar(
                        calendar_path
                    ),
                    producer_versions=_versions(
                        "google_calendar", "google-calendar-document-v1"
                    ),
                    evidence=evidence,
                    objects=objects,
                )
            )

        drive_path = workspace.drive_activation_directory / "google-drive-installation.json"
        drive = _load_enabled_google_drive(drive_path)
        if drive is not None and drive.authority.enabled:
            capabilities.append(
                google_drive_document_ingestion_capability_v1(
                    configuration=drive,
                    current_configuration=lambda: _load_enabled_google_drive(drive_path),
                    producer_versions=_versions(
                        "google_drive", "google-drive-document-v1"
                    ),
                    evidence=evidence,
                )
            )

    for machine in runtime.machine_sources:
        if not isinstance(machine, FirefliesSourceOnboardingRuntimeConfigV1):
            continue
        _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()
        fireflies = _load_enabled_fireflies(enabled_path)
        if fireflies is None or not fireflies.enabled:
            continue
        active_fireflies = fireflies

        def current_fireflies(
            path: Path = enabled_path,
        ) -> FirefliesInstallationConfigV1:
            current = _load_enabled_fireflies(path)
            if current is None:
                raise ValueError("Fireflies document authority is unavailable")
            return current

        projector = FirefliesDocumentProjectorV1(
            FirefliesMeetingProjectionService(evidence, objects),
            FirefliesMeetingAnalysisProjectionService(evidence, objects),
        )

        def project_fireflies(
            envelope: DocumentProjectionEnvelopeV1,
            configuration: FirefliesInstallationConfigV1 = active_fireflies,
            delegate: FirefliesDocumentProjectorV1 = projector,
        ) -> DocumentProjectionCompleteV1:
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
                configuration=active_fireflies,
                producer_versions=_versions("fireflies", "fireflies-document-v1"),
                legacy_normalized_at=lambda: _unreachable_time(),
                projector=project_fireflies,
                current_configuration=current_fireflies,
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
