from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.document_ingestion_composition import (
    DocumentIngestionSourceCapabilityV1,
    StaticDocumentIngestionCapabilitiesV1,
)
from fyralis.app.document_projection_worker import DocumentProjectionRegistrationV1
from fyralis.app.evidence_coordinator import EvidenceCapabilityRegistrationV1
from fyralis.app.ingestion_composition import (
    IngestionSourceCapabilityV1,
    StaticIngestionCapabilitiesV1,
)
from fyralis.app.ingestion_runtime import (
    DocumentProjectionRuntimeConfigV1,
    EvidenceCoordinatorRuntimeConfigV1,
    NotionAggregateRuntimeConfigV1,
    PostgresConnectionFactoryV1,
    RawNormalizerRuntimeConfigV1,
    compose_concrete_document_projection_role_process,
    compose_concrete_evidence_coordinator_role_process,
    compose_concrete_notion_aggregate_role_process,
    compose_concrete_raw_normalizer_role_process,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.app.worker import ProbeKind, RoleDisabledError
from fyralis.connectors.runtime import (
    KafkaRuntimeConfig,
    S3RawObjectStoreConfig,
    ingestion_topic_v1,
)
from fyralis.foundation import FrozenClock

RUNTIME_CLOCK = FrozenClock(datetime(2026, 11, 3, tzinfo=UTC))


def _environment(role: RuntimeRole, *, enabled: bool) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }


def _capabilities() -> StaticIngestionCapabilitiesV1:
    def unreachable(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("immediate-shutdown test must not process a delivery")

    return StaticIngestionCapabilitiesV1(
        (
            IngestionSourceCapabilityV1(
                source="jira",
                raw_normalizer=RawNormalizerRegistrationV1(
                    source="jira",
                    ingress_kinds=frozenset({"jira_poll"}),
                    normalizer=unreachable,
                ),
                evidence_capability=EvidenceCapabilityRegistrationV1(
                    source="jira",
                    accepted_normalizer_version="jira-normalizer-v1",
                    authority_loader=unreachable,
                    descriptor_loader=unreachable,
                    coordinator=unreachable,
                ),
            ),
        )
    )


def _kafka(client_id: str) -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig(
        bootstrap_servers="localhost:9092",
        client_id=client_id,
        security_protocol="SASL_SSL",
        sasl_username="synthetic-user",
    )


def _raw_configuration() -> RawNormalizerRuntimeConfigV1:
    return RawNormalizerRuntimeConfigV1(
        raw_consumer_kafka=_kafka("raw-consumer"),
        normalized_publisher_kafka=_kafka("normalized-publisher"),
        raw_objects=S3RawObjectStoreConfig(
            bucket="fyralis-v1-raw",
            region="us-east-1",
            retention_class="raw-30d",
        ),
        consumer_group_id="fyralis-raw-normalizer-v1",
    )


def _evidence_configuration() -> EvidenceCoordinatorRuntimeConfigV1:
    return EvidenceCoordinatorRuntimeConfigV1(
        normalized_consumer_kafka=_kafka("evidence-consumer"),
        consumer_group_id="fyralis-evidence-coordinator-v1",
        cluster_id="cluster-synthetic-v1",
        database_connect_timeout_seconds=7,
    )


def _notion_aggregate_configuration() -> NotionAggregateRuntimeConfigV1:
    return NotionAggregateRuntimeConfigV1(
        tenant_id="tenant-notion-runtime",
        raw_consumer_kafka=_kafka("notion-aggregate-consumer"),
        raw_objects=S3RawObjectStoreConfig(
            bucket="fyralis-v1-raw",
            region="us-east-1",
            retention_class="raw-30d",
        ),
        consumer_group_id="fyralis-notion-aggregate-v1",
        database_connect_timeout_seconds=7,
    )


def _document_capabilities() -> StaticDocumentIngestionCapabilitiesV1:
    def unreachable(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("immediate-shutdown test must not process a document")

    return StaticDocumentIngestionCapabilitiesV1(
        (
            DocumentIngestionSourceCapabilityV1(
                source="fireflies",
                raw_normalizer=RawNormalizerRegistrationV1(
                    source="fireflies",
                    ingress_kinds=frozenset({"fireflies_poll"}),
                    normalizer=unreachable,
                ),
                document_projection=DocumentProjectionRegistrationV1(
                    source="fireflies",
                    accepted_normalizer_version="fireflies-document-v1",
                    projection_contracts=frozenset({"fireflies.transcript.document.v1"}),
                    authority_check=unreachable,
                    projector=unreachable,
                ),
            ),
        )
    )


def test_document_projection_runtime_binds_normalized_topic_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []

    class Consumer:
        def __init__(
            self,
            configuration: KafkaRuntimeConfig,
            *,
            topics: tuple[str, ...],
            group_id: str,
            accepted_stages: tuple[str, ...],
            sasl_password: str | None,
        ) -> None:
            events.append(
                (
                    configuration.client_id,
                    topics,
                    group_id,
                    accepted_stages,
                    sasl_password,
                )
            )

        def poll(self) -> None:
            raise AssertionError("immediate shutdown must not poll")

        def check_ready(self) -> None:
            events.append("kafka-ready")

        def commit_durable(self, _receipt: object) -> None:
            raise AssertionError("no document was polled")

        def close(self) -> None:
            events.append("close-consumer")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    configuration = DocumentProjectionRuntimeConfigV1(
        normalized_consumer_kafka=_kafka("fireflies-document-consumer"),
        consumer_group_id="fyralis-fireflies-document-v1",
    )
    process = compose_concrete_document_projection_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
        capabilities=_document_capabilities(),
        configuration=configuration,
        normalized_transport_password=lambda: "normalized-secret",
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "ready"
    process.run()

    assert events == [
        (
            "fireflies-document-consumer",
            (ingestion_topic_v1("normalized", "fireflies"),),
            "fyralis-fireflies-document-v1",
            ("normalized",),
            "normalized-secret",
        ),
        "kafka-ready",
        "close-consumer",
    ]


def test_disabled_notion_aggregate_validates_without_constructing_or_reading_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("disabled Notion aggregate runtime used a dependency")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", forbidden)

    process = compose_concrete_notion_aggregate_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=False),
        configuration=_notion_aggregate_configuration(),
        raw_transport_password=forbidden,
        database_url=forbidden,
        clock=RUNTIME_CLOCK,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "disabled"
    with pytest.raises(RoleDisabledError):
        process.run()


def test_notion_aggregate_runtime_constructs_exact_raw_topic_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []

    class Consumer:
        def __init__(
            self,
            configuration: KafkaRuntimeConfig,
            *,
            topics: tuple[str, ...],
            group_id: str,
            sasl_password: str | None,
        ) -> None:
            events.append((configuration.client_id, topics, group_id, sasl_password))

        def poll(self) -> None:
            return None

        def check_ready(self) -> None:
            events.append("kafka-ready")

        def commit_durable(self, _receipt: object) -> None:
            raise AssertionError("no delivery was polled")

        def close(self) -> None:
            events.append("close-consumer")

    class Database:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def check_ready(self) -> None:
            events.append("database-ready")

        def __call__(self):
            raise AssertionError("immediate shutdown must not query PostgreSQL")

    class Objects:
        def __init__(self, configuration: S3RawObjectStoreConfig) -> None:
            events.append(("objects", configuration.bucket))

        def check_ready(self) -> None:
            events.append("objects-ready")

        def close(self) -> None:
            events.append("close-objects")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.PostgresConnectionFactoryV1", Database)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.build_persisted_notion_aggregate_capability",
        lambda connect, *, objects, clock: (
            events.append(
                ("capability", connect.__class__.__name__, objects.__class__.__name__, clock)
            )
            or SimpleNamespace(visibility_observer=None)
        ),
    )

    process = compose_concrete_notion_aggregate_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
        configuration=_notion_aggregate_configuration(),
        raw_transport_password=lambda: "raw-secret",
        database_url=lambda: "postgresql://synthetic@db/fyralis",
        clock=RUNTIME_CLOCK,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "ready"
    process.run()

    assert events == [
        (
            "notion-aggregate-consumer",
            (ingestion_topic_v1("raw", "notion"),),
            "fyralis-notion-aggregate-v1",
            "raw-secret",
        ),
        ("objects", "fyralis-v1-raw"),
        ("capability", "Database", "Objects", RUNTIME_CLOCK),
        "kafka-ready",
        "objects-ready",
        "database-ready",
        "close-objects",
        "close-consumer",
    ]


@pytest.mark.parametrize("password", (None, "", "   "))
def test_notion_aggregate_requires_raw_transport_secret_before_resource_construction(
    monkeypatch: pytest.MonkeyPatch,
    password: str | None,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("Notion aggregate resource constructed without a usable secret")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", forbidden)

    with pytest.raises(RuntimeError, match="Kafka SASL credential is unavailable"):
        compose_concrete_notion_aggregate_role_process(
            _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
            configuration=_notion_aggregate_configuration(),
            raw_transport_password=lambda: password,
            database_url=forbidden,
            clock=RUNTIME_CLOCK,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )


def test_notion_aggregate_rolls_back_consumer_when_database_factory_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class Consumer:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            events.append("consumer")

        def close(self) -> None:
            events.append("close-consumer")

    class Objects:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            events.append("objects")

        def close(self) -> None:
            events.append("close-objects")

    def fail_database(*_args: object, **_kwargs: object) -> Any:
        raise RuntimeError("database factory failed")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.PostgresConnectionFactoryV1", fail_database)

    with pytest.raises(RuntimeError, match="database factory failed"):
        compose_concrete_notion_aggregate_role_process(
            _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
            configuration=_notion_aggregate_configuration(),
            raw_transport_password=lambda: "raw-secret",
            database_url=lambda: "postgresql://synthetic@db/fyralis",
            clock=RUNTIME_CLOCK,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )

    assert events == ["consumer", "objects", "close-objects", "close-consumer"]


def test_disabled_role_validates_settings_without_constructing_or_reading_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("disabled role constructed a resource or read a secret")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", forbidden)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", forbidden)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaConfirmedPublisher", forbidden)

    process = compose_concrete_raw_normalizer_role_process(
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=False),
        capabilities=_capabilities(),
        configuration=_raw_configuration(),
        raw_transport_password=forbidden,
        normalized_transport_password=forbidden,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "disabled"
    with pytest.raises(RoleDisabledError):
        process.run()


def test_raw_runtime_constructs_exact_source_topics_and_closes_in_reverse_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []

    class Consumer:
        def __init__(
            self,
            configuration: KafkaRuntimeConfig,
            *,
            topics: tuple[str, ...],
            group_id: str,
            sasl_password: str | None,
        ) -> None:
            events.append(("consumer", configuration.client_id, topics, group_id, sasl_password))

        def poll(self) -> None:
            return None

        def check_ready(self) -> None:
            return None

        def commit(self, _receipt: object) -> None:
            raise AssertionError("no delivery was polled")

        def close(self) -> None:
            events.append("close-consumer")

    class Objects:
        def __init__(self, configuration: S3RawObjectStoreConfig) -> None:
            events.append(("objects", configuration.bucket))

        def read(self, _key: str) -> bytes:
            raise AssertionError("no delivery was polled")

        def check_ready(self) -> None:
            return None

        def close(self) -> None:
            events.append("close-objects")

    class Publisher:
        def __init__(
            self,
            configuration: KafkaRuntimeConfig,
            *,
            sasl_password: str | None,
        ) -> None:
            events.append(("publisher", configuration.client_id, sasl_password))

        def close(self) -> None:
            events.append("close-publisher")

        def check_ready(self, *, topics: tuple[str, ...]) -> None:
            assert topics

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaConfirmedPublisher", Publisher)
    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.KafkaNormalizationBroker", lambda publisher: publisher
    )

    process = compose_concrete_raw_normalizer_role_process(
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        capabilities=_capabilities(),
        configuration=_raw_configuration(),
        raw_transport_password=lambda: "raw-secret",
        normalized_transport_password=lambda: "normalized-secret",
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    process.run()

    assert events == [
        (
            "consumer",
            "raw-consumer",
            (ingestion_topic_v1("raw", "jira"),),
            "fyralis-raw-normalizer-v1",
            "raw-secret",
        ),
        ("objects", "fyralis-v1-raw"),
        ("publisher", "normalized-publisher", "normalized-secret"),
        "close-publisher",
        "close-objects",
        "close-consumer",
    ]


def test_raw_runtime_binds_related_object_reader_to_managed_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bound: list[object] = []

    class Consumer:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def close(self) -> None:
            pass

        def check_ready(self) -> None:
            pass

    class Objects:
        def __init__(self, _configuration: S3RawObjectStoreConfig) -> None:
            pass

        def close(self) -> None:
            pass

        def check_ready(self) -> None:
            pass

    class Publisher:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def close(self) -> None:
            pass

        def check_ready(self, *, topics: tuple[str, ...]) -> None:
            assert topics

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaConfirmedPublisher", Publisher)
    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.KafkaNormalizationBroker", lambda publisher: publisher
    )

    process = compose_concrete_raw_normalizer_role_process(
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        capabilities=_capabilities(),
        configuration=_raw_configuration(),
        raw_transport_password=lambda: "raw-secret",
        normalized_transport_password=lambda: "normalized-secret",
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
        bind_raw_object_reader=bound.append,
    )

    assert len(bound) == 1
    assert isinstance(bound[0], Objects)
    process.close()


def test_raw_runtime_rolls_back_partial_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class Consumer:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            events.append("consumer")

        def close(self) -> None:
            events.append("close-consumer")

    class Objects:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            events.append("objects")

        def close(self) -> None:
            events.append("close-objects")

    def fail_publisher(*_args: object, **_kwargs: object) -> Any:
        raise RuntimeError("publisher construction failed")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaConfirmedPublisher", fail_publisher)

    with pytest.raises(RuntimeError, match="publisher construction failed"):
        compose_concrete_raw_normalizer_role_process(
            _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
            capabilities=_capabilities(),
            configuration=_raw_configuration(),
            raw_transport_password=lambda: "raw-secret",
            normalized_transport_password=lambda: "normalized-secret",
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )

    assert events == ["consumer", "objects", "close-objects", "close-consumer"]


@pytest.mark.parametrize("password", (None, "", "   "))
def test_sasl_secret_must_be_available_before_client_construction(
    monkeypatch: pytest.MonkeyPatch,
    password: str | None,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("client was constructed without a usable SASL secret")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", forbidden)

    with pytest.raises(RuntimeError, match="Kafka SASL credential is unavailable"):
        compose_concrete_raw_normalizer_role_process(
            _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
            capabilities=_capabilities(),
            configuration=_raw_configuration(),
            raw_transport_password=lambda: password,
            normalized_transport_password=lambda: "normalized-secret",
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )


def test_postgres_factory_reads_secret_at_connection_time_and_applies_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    urls = iter(
        (
            "postgresql://synthetic:first@db/fyralis",
            "postgresql://synthetic:second@db/fyralis",
        )
    )
    calls: list[tuple[str, int]] = []

    def connect(url: str, *, connect_timeout: int) -> object:
        calls.append((url, connect_timeout))
        return object()

    monkeypatch.setattr("fyralis.app.ingestion_runtime.psycopg.connect", connect)
    factory = PostgresConnectionFactoryV1(lambda: next(urls), connect_timeout_seconds=7)

    factory()
    factory()

    assert calls == [
        ("postgresql://synthetic:first@db/fyralis", 7),
        ("postgresql://synthetic:second@db/fyralis", 7),
    ]


def test_postgres_factory_closes_connection_when_tenant_binding_fails(monkeypatch):
    closed = []

    class Connection:
        def close(self):
            closed.append(True)

    connection = Connection()
    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.psycopg.connect", lambda *a, **kw: connection
    )

    def reject(*args):
        raise RuntimeError("tenant binding failed")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.bind_tenant_session", reject)
    factory = PostgresConnectionFactoryV1(lambda: "synthetic", 7, tenant_id="tenant-one")
    with pytest.raises(RuntimeError, match="tenant binding failed"):
        factory()
    assert closed == [True]


def test_postgres_readiness_executes_bounded_query_and_closes_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []

    class Result:
        def fetchone(self) -> tuple[int]:
            events.append("fetch")
            return (1,)

    class Connection:
        def __enter__(self) -> Connection:
            events.append("enter")
            return self

        def __exit__(self, *_args: object) -> None:
            events.append("close")

        def execute(self, statement: str) -> Result:
            events.append(("execute", statement))
            return Result()

    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.psycopg.connect",
        lambda *_args, **_kwargs: Connection(),
    )
    factory = PostgresConnectionFactoryV1(
        lambda: "postgresql://synthetic@db/fyralis", connect_timeout_seconds=7
    )

    factory.check_ready()

    assert events == ["enter", ("execute", "SELECT 1"), "fetch", "close"]


def test_raw_runtime_recovers_dependency_readiness_and_latches_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    consumer_attempts = iter((False, True))

    class Consumer:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def check_ready(self) -> None:
            events.append("consumer-ready")
            if not next(consumer_attempts):
                raise RuntimeError("broker unavailable")

        def close(self) -> None:
            events.append("close-consumer")

    class Objects:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def check_ready(self) -> None:
            events.append("objects-ready")

        def close(self) -> None:
            events.append("close-objects")

    class Publisher:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def check_ready(self, *, topics: tuple[str, ...]) -> None:
            assert topics == (
                ingestion_topic_v1("normalized", "jira"),
                ingestion_topic_v1("control", "jira"),
                ingestion_topic_v1("dlq", "jira"),
            )
            events.append("publisher-ready")

        def close(self) -> None:
            events.append("close-publisher")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.S3RawObjectStore", Objects)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaConfirmedPublisher", Publisher)
    monkeypatch.setattr(
        "fyralis.app.ingestion_runtime.KafkaNormalizationBroker", lambda publisher: publisher
    )

    process = compose_concrete_raw_normalizer_role_process(
        _environment(RuntimeRole.RAW_NORMALIZER, enabled=True),
        capabilities=_capabilities(),
        configuration=_raw_configuration(),
        raw_transport_password=lambda: "raw-secret",
        normalized_transport_password=lambda: "normalized-secret",
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "dependencies_unready"
    assert process.probe(ProbeKind.READY).status == "ready"
    assert process.probe(ProbeKind.READY).status == "ready"
    process.run()

    assert events == [
        "consumer-ready",
        "consumer-ready",
        "objects-ready",
        "publisher-ready",
        "close-publisher",
        "close-objects",
        "close-consumer",
    ]


def test_evidence_runtime_subscribes_to_normalized_and_control_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[object] = []

    class Consumer:
        def __init__(
            self,
            configuration: KafkaRuntimeConfig,
            *,
            topics: tuple[str, ...],
            group_id: str,
            accepted_stages: tuple[str, ...],
            sasl_password: str | None,
        ) -> None:
            events.append(
                (
                    configuration.client_id,
                    topics,
                    group_id,
                    accepted_stages,
                    sasl_password,
                )
            )

        def poll(self) -> None:
            return None

        def check_ready(self) -> None:
            return None

        def commit_durable(self, _receipt: object) -> None:
            raise AssertionError("no delivery was polled")

        def close(self) -> None:
            events.append("close-consumer")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)

    process = compose_concrete_evidence_coordinator_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
        capabilities=_capabilities(),
        configuration=_evidence_configuration(),
        normalized_transport_password=lambda: "normalized-secret",
        database_url=lambda: "postgresql://synthetic@db/fyralis",
        clock=lambda: datetime(2026, 11, 3, tzinfo=UTC),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    process.run()

    assert events == [
        (
            "evidence-consumer",
            (
                ingestion_topic_v1("normalized", "jira"),
                ingestion_topic_v1("control", "jira"),
            ),
            "fyralis-evidence-coordinator-v1",
            ("normalized", "control"),
            "normalized-secret",
        ),
        "close-consumer",
    ]


def test_evidence_runtime_requires_kafka_and_database_before_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class Consumer:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def check_ready(self) -> None:
            events.append("kafka-ready")

        def close(self) -> None:
            events.append("close-consumer")

    class Database:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def check_ready(self) -> None:
            events.append("database-ready")
            if events.count("database-ready") == 1:
                raise RuntimeError("database unavailable")

    monkeypatch.setattr("fyralis.app.ingestion_runtime.KafkaManualConsumer", Consumer)
    monkeypatch.setattr("fyralis.app.ingestion_runtime.PostgresConnectionFactoryV1", Database)

    process = compose_concrete_evidence_coordinator_role_process(
        _environment(RuntimeRole.EVIDENCE_COORDINATOR, enabled=True),
        capabilities=_capabilities(),
        configuration=_evidence_configuration(),
        normalized_transport_password=lambda: "normalized-secret",
        database_url=lambda: "postgresql://synthetic@db/fyralis",
        clock=lambda: datetime(2026, 11, 3, tzinfo=UTC),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "dependencies_unready"
    assert process.probe(ProbeKind.READY).status == "ready"
    assert process.probe(ProbeKind.READY).status == "ready"
    process.run()

    assert events == [
        "kafka-ready",
        "database-ready",
        "kafka-ready",
        "database-ready",
        "close-consumer",
    ]


@pytest.mark.parametrize(
    "value",
    ("", " spaces", "has/slash", "a" * 129),
)
def test_runtime_identity_fields_are_strict(value: str) -> None:
    with pytest.raises(ValueError):
        RawNormalizerRuntimeConfigV1(
            raw_consumer_kafka=_kafka("raw-consumer"),
            normalized_publisher_kafka=_kafka("normalized-publisher"),
            raw_objects=_raw_configuration().raw_objects,
            consumer_group_id=value,
        )
    with pytest.raises(ValueError):
        EvidenceCoordinatorRuntimeConfigV1(
            normalized_consumer_kafka=_kafka("evidence-consumer"),
            consumer_group_id="fyralis-evidence-coordinator-v1",
            cluster_id=value,
        )
    with pytest.raises(ValueError):
        NotionAggregateRuntimeConfigV1(
            tenant_id="tenant-notion-runtime",
            raw_consumer_kafka=_kafka("notion-aggregate-consumer"),
            consumer_group_id=value,
        )


def test_runtime_configs_reject_unknown_fields() -> None:
    values = _raw_configuration().model_dump()
    values["database_url"] = "must-not-be-a-setting"

    with pytest.raises(ValueError):
        RawNormalizerRuntimeConfigV1.model_validate(values, strict=True)

    notion_values = _notion_aggregate_configuration().model_dump()
    notion_values["raw_bucket"] = "must-not-be-a-setting"
    with pytest.raises(ValueError):
        NotionAggregateRuntimeConfigV1.model_validate(notion_values, strict=True)
