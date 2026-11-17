from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg
from psycopg import Connection
from pydantic import Field

from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.document_ingestion_composition import (
    StaticDocumentIngestionCapabilitiesV1,
    compose_document_projection_role_process,
)
from fyralis.app.evidence_coordinator import ControlHandler
from fyralis.app.ingestion_composition import (
    RawNormalizerCapabilitiesV1,
    StaticIngestionCapabilitiesV1,
    compose_evidence_coordinator_role_process,
    compose_raw_normalizer_role_process,
)
from fyralis.app.notion_aggregate_composition import (
    build_persisted_notion_aggregate_capability,
)
from fyralis.app.notion_aggregate_worker import (
    PostgresNotionAcquisitionInstallationLoader,
    compose_notion_aggregate_role_process,
)
from fyralis.app.notion_coverage_state import PostgresNotionCoverageStoreV1
from fyralis.app.settings import load_role_settings
from fyralis.app.worker import RoleProcess
from fyralis.connectors import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaNormalizationBroker,
    KafkaRuntimeConfig,
    RawObjectReader,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    ingestion_topic_v1,
)
from fyralis.foundation import Clock, Contract, TenantId

SecretValueLoader = Callable[[], str | None]
DatabaseUrlLoader = Callable[[], str]
_RUNTIME_ID = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


class RawNormalizerRuntimeConfigV1(Contract):
    raw_consumer_kafka: KafkaRuntimeConfig
    normalized_publisher_kafka: KafkaRuntimeConfig
    raw_objects: S3RawObjectStoreConfig
    consumer_group_id: str = Field(pattern=_RUNTIME_ID)


class EvidenceCoordinatorRuntimeConfigV1(Contract):
    normalized_consumer_kafka: KafkaRuntimeConfig
    consumer_group_id: str = Field(pattern=_RUNTIME_ID)
    cluster_id: str = Field(pattern=_RUNTIME_ID)
    database_connect_timeout_seconds: int = Field(default=10, ge=1, le=300)


class NotionAggregateRuntimeConfigV1(Contract):
    tenant_id: str = Field(min_length=1)
    raw_consumer_kafka: KafkaRuntimeConfig
    raw_objects: S3RawObjectStoreConfig
    consumer_group_id: str = Field(pattern=_RUNTIME_ID)
    database_connect_timeout_seconds: int = Field(default=10, ge=1, le=300)


class DocumentProjectionRuntimeConfigV1(Contract):
    normalized_consumer_kafka: KafkaRuntimeConfig
    consumer_group_id: str = Field(pattern=_RUNTIME_ID)


@dataclass(frozen=True)
class PostgresConnectionFactoryV1:
    database_url: DatabaseUrlLoader
    connect_timeout_seconds: int
    tenant_id: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.connect_timeout_seconds <= 300:
            raise ValueError("PostgreSQL connect timeout is outside the allowed range")

    def __call__(self) -> Connection[Any]:
        database_url = self.database_url()
        if not database_url.strip():
            raise RuntimeError("PostgreSQL credential is unavailable")
        connection = psycopg.connect(database_url, connect_timeout=self.connect_timeout_seconds)
        if self.tenant_id is not None:
            try:
                bind_tenant_session(connection, self.tenant_id)
            except Exception:
                connection.close()
                raise
        return connection

    def check_ready(self) -> None:
        with self() as connection:
            if connection.execute("SELECT 1").fetchone() != (1,):
                raise RuntimeError("PostgreSQL readiness check failed")


@dataclass
class _StartupDependencyReadinessV1:
    checks: tuple[Callable[[], None], ...]
    ready: bool = False

    def __call__(self) -> bool:
        if self.ready:
            return True
        try:
            for check in self.checks:
                check()
        except Exception:
            return False
        self.ready = True
        return True


def _combined_readiness(
    operational_readiness: Callable[[], bool],
    dependencies: _StartupDependencyReadinessV1,
) -> Callable[[], bool]:
    return lambda: operational_readiness() and dependencies()


def compose_concrete_raw_normalizer_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: RawNormalizerCapabilitiesV1,
    configuration: RawNormalizerRuntimeConfigV1,
    raw_transport_password: SecretValueLoader,
    normalized_transport_password: SecretValueLoader,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    bind_raw_object_reader: Callable[[RawObjectReader], None] | None = None,
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    resources = ExitStack()
    try:
        consumer = KafkaManualConsumer(
            configuration.raw_consumer_kafka,
            topics=tuple(ingestion_topic_v1("raw", source) for source in capabilities.sources),
            group_id=configuration.consumer_group_id,
            sasl_password=_kafka_password(
                configuration.raw_consumer_kafka,
                raw_transport_password,
            ),
        )
        resources.callback(consumer.close)
        objects = S3RawObjectStore(configuration.raw_objects)
        resources.callback(objects.close)
        if bind_raw_object_reader is not None:
            bind_raw_object_reader(objects)
        publisher = KafkaConfirmedPublisher(
            configuration.normalized_publisher_kafka,
            sasl_password=_kafka_password(
                configuration.normalized_publisher_kafka,
                normalized_transport_password,
            ),
        )
        resources.callback(publisher.close)
        output_topics = tuple(
            ingestion_topic_v1(stage, source)
            for source in capabilities.sources
            for stage in ("normalized", "control", "dlq")
        )
        dependencies = _StartupDependencyReadinessV1(
            (
                consumer.check_ready,
                objects.check_ready,
                lambda: publisher.check_ready(topics=output_topics),
            )
        )
        return compose_raw_normalizer_role_process(
            environment,
            capabilities=capabilities,
            consumer=consumer,
            objects=objects,
            broker=KafkaNormalizationBroker(publisher),
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=_combined_readiness(readiness, dependencies),
            close=resources.close,
        )
    except BaseException:
        resources.close()
        raise


def compose_concrete_document_projection_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: StaticDocumentIngestionCapabilitiesV1,
    configuration: DocumentProjectionRuntimeConfigV1,
    normalized_transport_password: SecretValueLoader,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    resources = ExitStack()
    try:
        consumer = KafkaManualConsumer(
            configuration.normalized_consumer_kafka,
            topics=tuple(
                ingestion_topic_v1("normalized", source) for source in capabilities.sources
            ),
            group_id=configuration.consumer_group_id,
            accepted_stages=("normalized",),
            sasl_password=_kafka_password(
                configuration.normalized_consumer_kafka,
                normalized_transport_password,
            ),
        )
        resources.callback(consumer.close)
        dependencies = _StartupDependencyReadinessV1((consumer.check_ready,))
        return compose_document_projection_role_process(
            environment,
            capabilities=capabilities,
            consumer=consumer,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=_combined_readiness(readiness, dependencies),
            close=resources.close,
        )
    except BaseException:
        resources.close()
        raise


def compose_concrete_evidence_coordinator_role_process(
    environment: Mapping[str, str],
    *,
    capabilities: StaticIngestionCapabilitiesV1,
    configuration: EvidenceCoordinatorRuntimeConfigV1,
    normalized_transport_password: SecretValueLoader,
    database_url: DatabaseUrlLoader,
    clock: Callable[[], datetime],
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    control_handlers: Mapping[str, ControlHandler] | None = None,
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    topics = tuple(
        ingestion_topic_v1(stage, source)
        for source in capabilities.sources
        for stage in ("normalized", "control")
    )
    resources = ExitStack()
    try:
        consumer = KafkaManualConsumer(
            configuration.normalized_consumer_kafka,
            topics=topics,
            group_id=configuration.consumer_group_id,
            accepted_stages=("normalized", "control"),
            sasl_password=_kafka_password(
                configuration.normalized_consumer_kafka,
                normalized_transport_password,
            ),
        )
        resources.callback(consumer.close)
        connect = PostgresConnectionFactoryV1(
            database_url,
            connect_timeout_seconds=configuration.database_connect_timeout_seconds,
        )
        dependencies = _StartupDependencyReadinessV1((consumer.check_ready, connect.check_ready))
        return compose_evidence_coordinator_role_process(
            environment,
            capabilities=capabilities,
            consumer=consumer,
            connect=connect,
            clock=clock,
            cluster_id=configuration.cluster_id,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=_combined_readiness(readiness, dependencies),
            close=resources.close,
            control_handlers=control_handlers,
        )
    except BaseException:
        resources.close()
        raise


def compose_concrete_notion_aggregate_role_process(
    environment: Mapping[str, str],
    *,
    configuration: NotionAggregateRuntimeConfigV1,
    raw_transport_password: SecretValueLoader,
    database_url: DatabaseUrlLoader,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Bind the provider-free aggregate worker without activating a deployment entry point."""

    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    resources = ExitStack()
    try:
        consumer = KafkaManualConsumer(
            configuration.raw_consumer_kafka,
            topics=(ingestion_topic_v1("raw", "notion"),),
            group_id=configuration.consumer_group_id,
            sasl_password=_kafka_password(
                configuration.raw_consumer_kafka,
                raw_transport_password,
            ),
        )
        resources.callback(consumer.close)
        objects = S3RawObjectStore(configuration.raw_objects)
        resources.callback(objects.close)
        connect = PostgresConnectionFactoryV1(
            database_url,
            connect_timeout_seconds=configuration.database_connect_timeout_seconds,
            tenant_id=configuration.tenant_id,
        )
        capability = build_persisted_notion_aggregate_capability(
            connect,
            objects=objects,
            clock=clock,
            record_coverage=PostgresNotionCoverageStoreV1(
                connect, tenant_id=TenantId(configuration.tenant_id)
            ).record,
        )
        dependencies = _StartupDependencyReadinessV1(
            (consumer.check_ready, objects.check_ready, connect.check_ready)
        )
        loader = PostgresNotionAcquisitionInstallationLoader(
            connect, expected_tenant_id=TenantId(configuration.tenant_id), objects=objects
        )
        return compose_notion_aggregate_role_process(
            environment,
            consumer=consumer,
            installation_loader=loader,
            visibility_observer=capability.visibility_observer,
            expected_tenant_id=TenantId(configuration.tenant_id),
            validate_fenced_delivery=loader.validate_fenced_delivery,
            capability=capability,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=_combined_readiness(readiness, dependencies),
            close=resources.close,
        )
    except BaseException:
        resources.close()
        raise


def _kafka_password(
    configuration: KafkaRuntimeConfig,
    load: SecretValueLoader,
) -> str | None:
    if not configuration.security_protocol.startswith("SASL"):
        return None
    password = load()
    if password is None or not password.strip():
        raise RuntimeError("Kafka SASL credential is unavailable")
    return password
