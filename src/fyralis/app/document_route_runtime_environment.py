"""Bounded canonical-document handoff; no model or provider transports."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

import psycopg

from fyralis.app.commands import RuntimeRole
from fyralis.app.fireflies_current_authority import load_current_fireflies_configuration_v1
from fyralis.app.google_calendar_current_authority import load_current_calendar_configuration_v1
from fyralis.app.google_drive_native_current_authority import load_current_drive_approval_v1
from fyralis.app.google_gmail_current_authority import load_current_gmail_configuration_v1
from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_configuration import NotionInstallationConfiguration
from fyralis.app.settings import load_role_settings
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import load_current_notion_configuration_v1
from fyralis.app.worker import PollingRoleRuntime, RoleProcess
from fyralis.connectors import GoogleDriveInstallationAuthorityV1
from fyralis.connectors.fireflies import FirefliesInstallationConfigV1
from fyralis.connectors.gmail import GmailInstallationConfigV1
from fyralis.connectors.google_calendar import GoogleCalendarInstallationConfigV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock, TenantId
from fyralis.workflows import DocumentRouteCoordinator


def _required(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name)
    if value is None or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a non-empty canonical value")
    return value


def compose_environment_document_routes_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Use the existing document owner to admit at most ten changes per tick."""
    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    if settings.think_enabled or settings.route_release_enabled:
        raise ValueError("document routes qualification requires Think and route release disabled")
    configuration = load_source_onboarding_runtime_config_v1(
        Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    )
    tenant = TenantId(configuration.tenant_id)
    owner = _required(environment, "FYRALIS_DOCUMENT_ROUTES_OWNER_ID")
    connect = PostgresConnectionFactoryV1(
        lambda: _required(environment, "FYRALIS_DATABASE_URL"),
        connect_timeout_seconds=10,
        tenant_id=tenant,
    )
    coordinator = DocumentRouteCoordinator(EvidenceLedger(connect, clock=clock), clock=clock)
    store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)

    def tick() -> object | None:
        artifacts: list[
            NotionInstallationConfiguration
            | GmailInstallationConfigV1
            | GoogleCalendarInstallationConfigV1
            | GoogleDriveInstallationAuthorityV1
            | FirefliesInstallationConfigV1
        ] = []
        if configuration.slack_notion is not None:
            artifact = load_current_notion_configuration_v1(
                configuration.slack_notion, store=store, tenant_id=tenant
            )
            if artifact is not None:
                artifacts.append(artifact)
        workspace = getattr(configuration, "google_workspace", None)
        if workspace is not None:
            gmail = load_current_gmail_configuration_v1(
                workspace.gmail, store=store, tenant_id=tenant
            )
            if gmail is not None:
                artifacts.append(gmail)
            calendar = load_current_calendar_configuration_v1(
                workspace, store=store, tenant_id=tenant
            )
            if calendar is not None:
                artifacts.append(calendar)
            if getattr(workspace, "drive", None) is not None:
                drive = load_current_drive_approval_v1(workspace, store=store, tenant_id=tenant)
                if drive is not None:
                    artifacts.append(drive.configuration.authority)
        for machine in configuration.machine_sources:
            if machine.source_key == "fireflies":
                fireflies = load_current_fireflies_configuration_v1(
                    machine, store=store, tenant_id=tenant
                )
                if fireflies is not None:
                    artifacts.append(fireflies)
        results = []
        for current_artifact in artifacts:
            lifecycle = store.load(
                connector_installation_id=current_artifact.connector_installation_id,
                installation_generation=current_artifact.installation_generation,
            )
            if lifecycle is None or lifecycle.snapshot.state not in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
            }:
                continue
            result = coordinator.run_once(
                tenant, owner, limit=10, source_instance_id=current_artifact.source_instance_id
            )
            if result:
                results.append(result)
        return tuple(results) or None

    def ready() -> bool:
        try:
            connect.check_ready()
        except psycopg.Error:
            return False
        return readiness()

    return RoleProcess(
        settings=settings,
        runtime=PollingRoleRuntime(
            process_one=tick,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=ready,
        ),
    )


__all__ = ["compose_environment_document_routes_role_process"]
