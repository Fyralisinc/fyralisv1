"""Bind configured native Evidence sources to the existing canonical coordinator."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import psycopg

from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import AuthorityLoader
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.ingestion_runtime import (
    EvidenceCoordinatorRuntimeConfigV1,
    compose_concrete_evidence_coordinator_role_process,
)
from fyralis.app.jira_ingestion_capability import jira_v3_ingestion_capability
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_ingestion_capability import slack_v3_ingestion_capability
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import _kafka_configuration
from fyralis.app.worker import RoleProcess, compose_role_process
from fyralis.evidence import (
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
    SourceDescriptorNotFound,
)
from fyralis.foundation import Clock
from fyralis.ingestion import AuthorityAssertionV1, IngestionCoordinator, ProducerVersionsV1


def compose_environment_native_evidence_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled or not environment.get("FYRALIS_SOURCE_ONBOARDING_CONFIG"):
        return compose_role_process(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    runtime = load_source_onboarding_runtime_config_v1(
        Path(environment["FYRALIS_SOURCE_ONBOARDING_CONFIG"])
    )

    if (
        any((runtime.github, runtime.jira, runtime.slack_notion))
        and not environment.get("FYRALIS_AUTHORITY_DATABASE_URL", "").strip()
    ):
        raise ValueError(
            "FYRALIS_AUTHORITY_DATABASE_URL is required for native authority projection"
        )

    def tenant_connect(variable: str) -> Any:
        connection = psycopg.connect(environment[variable], connect_timeout=10)
        try:
            bind_tenant_session(connection, runtime.tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    def connect() -> Any:
        return tenant_connect("FYRALIS_DATABASE_URL")

    def authority_connect() -> Any:
        return tenant_connect("FYRALIS_AUTHORITY_DATABASE_URL")

    ledger = EvidenceLedger(connect, clock=clock)
    descriptor_ledger = EvidenceLedger(authority_connect, clock=clock)

    def descriptor(authority: Any) -> SourceDescriptor:
        source = authority.installation
        try:
            existing = descriptor_ledger.descriptor(source.tenant_id, source.source_instance_id, 1)
        except SourceDescriptorNotFound:
            return descriptor_ledger.register_source(
                SourceDescriptor(
                    tenant_id=source.tenant_id,
                    source_instance_id=source.source_instance_id,
                    source_type=source.source_type,
                    descriptor_version=1,
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                    semantic_role=f"attributed {source.source_type} work record",
                    authority_notes="administrator-selected provider resources",
                    freshness_notes="native provider acquisition",
                )
            )
        if existing.source_type != source.source_type:
            raise PermissionError("source descriptor type differs from native authority")
        return existing

    capabilities = []
    for source, configured, factory, store, version in (
        (
            "github",
            runtime.github,
            github_v3_ingestion_capability,
            PostgresGitHubInstallationAuthorityStore,
            "github-normalizer-v1",
        ),
        (
            "jira",
            runtime.jira,
            jira_v3_ingestion_capability,
            PostgresJiraInstallationAuthorityStore,
            "jira-normalizer-v1",
        ),
        (
            "slack",
            runtime.slack_notion,
            slack_v3_ingestion_capability,
            PostgresSlackInstallationAuthorityStore,
            "slack-governed-v1",
        ),
    ):
        if configured is None:
            continue
        arguments: dict[str, Any] = dict(
            authority_store=store(authority_connect),
            descriptor_loader=descriptor,
            coordinator=IngestionCoordinator(
                connect, ledger, clock=clock.now, accepted_normalizer_version=version
            ),
        )
        if source in {"jira", "slack"}:
            arguments["authority_connect"] = authority_connect
        if source != "slack":
            arguments["producer_versions"] = ProducerVersionsV1(
                connector_version=f"{source}-native-v1",
                parser_version=f"{source}-parser-v1",
                normalizer_version=version,
            )
        capability = factory(**arguments)

        def tenant_loader(
            assertion: AuthorityAssertionV1,
            loader: AuthorityLoader = capability.evidence_capability.authority_loader,
        ) -> Any:
            if assertion.tenant_id != runtime.tenant_id:
                raise PermissionError("native authority belongs to another tenant")
            return loader(assertion)

        capabilities.append(
            replace(
                capability,
                evidence_capability=replace(
                    capability.evidence_capability, authority_loader=tenant_loader
                ),
            )
        )
    if not capabilities:
        return compose_role_process(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    return compose_concrete_evidence_coordinator_role_process(
        environment,
        capabilities=StaticIngestionCapabilitiesV1(tuple(capabilities)),
        configuration=EvidenceCoordinatorRuntimeConfigV1(
            normalized_consumer_kafka=_kafka_configuration(environment),
            consumer_group_id=environment.get(
                "FYRALIS_EVIDENCE_CONSUMER_GROUP", "fyralis-native-evidence-v1"
            ),
            cluster_id=environment.get("FYRALIS_KAFKA_CLUSTER_ID", "fyralis-native"),
        ),
        normalized_transport_password=lambda: environment.get(
            "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
            environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        ),
        database_url=lambda: environment["FYRALIS_DATABASE_URL"],
        clock=clock.now,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
    )
