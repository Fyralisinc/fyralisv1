from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.notion_aggregate_runtime_environment import (
    compose_environment_notion_aggregate_role_process,
    load_notion_aggregate_runtime_configuration,
)
from fyralis.app.worker import ProbeKind, RoleProcess
from fyralis.foundation import FrozenClock

RUNTIME_CLOCK = FrozenClock(datetime(2026, 11, 3, tzinfo=UTC))


def _role_environment(*, enabled: bool) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": RuntimeRole.EVIDENCE_COORDINATOR.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
    }


def _runtime_environment() -> dict[str, str]:
    return {
        "FYRALIS_TENANT_ID": "tenant-notion-runtime",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SASL_SSL",
        "FYRALIS_RAW_KAFKA_SASL_USERNAME": "notion-aggregate",
        "FYRALIS_RAW_KAFKA_SSL_CA_LOCATION": "/run/fyralis/kafka/ca.pem",
        "FYRALIS_NOTION_AGGREGATE_CONSUMER_GROUP_ID": "fyralis-notion-aggregate-v1",
        "FYRALIS_RAW_S3_BUCKET": "fyralis-v1-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        "FYRALIS_RAW_S3_ENDPOINT_URL": "https://s3.internal.example",
        "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS": "17",
    }


def test_runtime_configuration_loads_only_nonsecret_exact_values() -> None:
    class SecretRejectingEnvironment(dict[str, str]):
        def get(self, key: str, default: str | None = None) -> str | None:
            if key in {"FYRALIS_RAW_TRANSPORT_CREDENTIAL", "FYRALIS_DATABASE_URL"}:
                raise AssertionError("configuration loader read a secret")
            return super().get(key, default)

    configuration = load_notion_aggregate_runtime_configuration(
        SecretRejectingEnvironment(_runtime_environment())
    )

    assert configuration.consumer_group_id == "fyralis-notion-aggregate-v1"
    assert configuration.database_connect_timeout_seconds == 17
    assert configuration.raw_consumer_kafka.model_dump(mode="json") == {
        "bootstrap_servers": "kafka.internal:9093",
        "client_id": "fyralis-notion-aggregate-v1",
        "security_protocol": "SASL_SSL",
        "allow_insecure_plaintext": False,
        "sasl_mechanism": "PLAIN",
        "sasl_username": "notion-aggregate",
        "ssl_ca_location": "/run/fyralis/kafka/ca.pem",
        "ssl_certificate_location": None,
        "ssl_key_location": None,
        "publish_timeout_seconds": 30.0,
        "flush_timeout_seconds": 30.0,
        "poll_timeout_seconds": 5.0,
        "admin_timeout_seconds": 30.0,
        "max_message_bytes": 10_000_000,
        "max_pending_deliveries": 1_000,
        "topic_partitions": 3,
        "topic_replication_factor": 1,
    }
    assert configuration.raw_objects.model_dump(mode="json") == {
        "bucket": "fyralis-v1-raw",
        "endpoint_url": "https://s3.internal.example",
        "allow_insecure_http": False,
        "region": "us-east-1",
        "addressing_style": "path",
        "connect_timeout_seconds": 5,
        "read_timeout_seconds": 30,
        "max_attempts": 3,
        "max_object_bytes": 268_435_456,
        "retention_class": "raw-30d",
        "server_side_encryption": None,
        "kms_key_id": None,
    }


def test_runtime_configuration_defaults_to_secure_transports_and_bounded_timeout() -> None:
    environment = _runtime_environment()
    for name in (
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL",
        "FYRALIS_RAW_KAFKA_SASL_USERNAME",
        "FYRALIS_RAW_KAFKA_SSL_CA_LOCATION",
        "FYRALIS_RAW_S3_ENDPOINT_URL",
        "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
    ):
        del environment[name]

    configuration = load_notion_aggregate_runtime_configuration(environment)

    assert configuration.raw_consumer_kafka.security_protocol == "SSL"
    assert configuration.raw_consumer_kafka.allow_insecure_plaintext is False
    assert configuration.raw_objects.endpoint_url is None
    assert configuration.raw_objects.allow_insecure_http is False
    assert configuration.database_connect_timeout_seconds == 10


@pytest.mark.parametrize(
    ("name", "value"),
    (
        ("FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS", ""),
        ("FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS", " kafka.internal:9093"),
        ("FYRALIS_NOTION_AGGREGATE_CONSUMER_GROUP_ID", "notion aggregate"),
        ("FYRALIS_RAW_S3_BUCKET", "UPPERCASE"),
        ("FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS", "0"),
        ("FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS", "ten"),
    ),
)
def test_runtime_configuration_rejects_missing_or_noncanonical_values(
    name: str,
    value: str,
) -> None:
    environment = _runtime_environment()
    environment[name] = value

    with pytest.raises(ValueError):
        load_notion_aggregate_runtime_configuration(environment)


@pytest.mark.parametrize(
    "name",
    (
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS",
        "FYRALIS_NOTION_AGGREGATE_CONSUMER_GROUP_ID",
        "FYRALIS_RAW_S3_BUCKET",
        "FYRALIS_RAW_S3_REGION",
        "FYRALIS_RAW_S3_RETENTION_CLASS",
    ),
)
def test_runtime_configuration_rejects_missing_required_values(name: str) -> None:
    environment = _runtime_environment()
    del environment[name]

    with pytest.raises(ValueError, match=name):
        load_notion_aggregate_runtime_configuration(environment)


def test_plaintext_transport_requires_explicit_loopback_opt_in() -> None:
    environment = _runtime_environment()
    environment.update(
        {
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "127.0.0.1:9092",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "PLAINTEXT",
        }
    )
    environment.pop("FYRALIS_RAW_KAFKA_SASL_USERNAME")

    with pytest.raises(ValueError, match="explicit local opt-in"):
        load_notion_aggregate_runtime_configuration(environment)

    environment["FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT"] = "true"
    configuration = load_notion_aggregate_runtime_configuration(environment)
    assert configuration.raw_consumer_kafka.allow_insecure_plaintext is True

    environment["FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"] = "kafka.internal:9092"
    with pytest.raises(ValueError, match="restricted to loopback"):
        load_notion_aggregate_runtime_configuration(environment)


def test_disabled_role_requires_no_runtime_configuration_or_secrets() -> None:
    process = compose_environment_notion_aggregate_role_process(
        _role_environment(enabled=False),
        clock=RUNTIME_CLOCK,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "disabled"


def test_enabled_environment_binds_configuration_and_lazy_secret_callbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment = {
        **_role_environment(enabled=True),
        **_runtime_environment(),
        "FYRALIS_RAW_TRANSPORT_CREDENTIAL": "synthetic-raw-secret",
        "FYRALIS_DATABASE_URL": "postgresql://synthetic@db/fyralis",
    }
    selected = cast(RoleProcess, object())
    observed: dict[str, Any] = {}

    def compose(received: Mapping[str, str], **values: Any) -> RoleProcess:
        observed["environment"] = received
        observed.update(values)
        return selected

    monkeypatch.setattr(
        "fyralis.app.notion_aggregate_runtime_environment."
        "compose_concrete_notion_aggregate_role_process",
        compose,
    )
    clock = RUNTIME_CLOCK

    result = compose_environment_notion_aggregate_role_process(
        environment,
        clock=clock,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert result is selected
    assert observed["environment"] is environment
    assert observed["configuration"] == load_notion_aggregate_runtime_configuration(environment)
    assert observed["clock"] is clock
    assert observed["raw_transport_password"]() == "synthetic-raw-secret"
    assert observed["database_url"]() == "postgresql://synthetic@db/fyralis"


def test_aggregate_derives_tenant_from_existing_server_configuration(tmp_path):
    from fyralis.app.source_onboarding import write_private_contract
    from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
    from tests.app.test_source_onboarding_slack_notion_runtime import configuration

    config_path = tmp_path / "onboarding.json"
    write_private_contract(
        config_path,
        SourceOnboardingRuntimeConfigV1(
            tenant_id="tenant-derived",
            origin="https://onboarding.invalid",
            slack_notion=configuration(tmp_path),
        ),
    )
    environment = _runtime_environment()
    environment.pop("FYRALIS_TENANT_ID")
    environment["FYRALIS_SOURCE_ONBOARDING_CONFIG"] = str(config_path)
    assert load_notion_aggregate_runtime_configuration(environment).tenant_id == "tenant-derived"
    environment["FYRALIS_TENANT_ID"] = "tenant-derived"
    assert load_notion_aggregate_runtime_configuration(environment).tenant_id == "tenant-derived"
    environment["FYRALIS_TENANT_ID"] = "tenant-foreign"
    with pytest.raises(ValueError, match="differs from server"):
        load_notion_aggregate_runtime_configuration(environment)
    environment.pop("FYRALIS_SOURCE_ONBOARDING_CONFIG")
    environment.pop("FYRALIS_TENANT_ID")
    with pytest.raises(ValueError, match="FYRALIS_TENANT_ID"):
        load_notion_aggregate_runtime_configuration(environment)
