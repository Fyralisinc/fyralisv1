from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from fyralis.app.commands import RuntimeRole
from fyralis.app.ingestion_runtime import (
    NotionAggregateRuntimeConfigV1,
    compose_concrete_notion_aggregate_role_process,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.worker import RoleProcess
from fyralis.connectors import KafkaRuntimeConfig, S3RawObjectStoreConfig
from fyralis.foundation import Clock


def _required(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name)
    if value is None or not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty canonical value")
    return value


def _optional(environment: Mapping[str, str], name: str) -> str | None:
    value = environment.get(name)
    if value is None:
        return None
    if not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty canonical value when supplied")
    return value


def _boolean(environment: Mapping[str, str], name: str, *, default: bool = False) -> bool:
    value = environment.get(name)
    if value is None:
        return default
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"{name} must be exactly 'true' or 'false'")


def _integer(environment: Mapping[str, str], name: str, *, default: int) -> int:
    value = environment.get(name)
    if value is None:
        return default
    if not value.isascii() or not value.isdecimal():
        raise ValueError(f"{name} must be a canonical positive integer")
    return int(value)


def _tenant_id(environment: Mapping[str, str]) -> str:
    if "FYRALIS_SOURCE_ONBOARDING_CONFIG" not in environment:
        return _required(environment, "FYRALIS_TENANT_ID")
    configured = load_source_onboarding_runtime_config_v1(
        Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    ).tenant_id
    if (
        "FYRALIS_TENANT_ID" in environment
        and _required(environment, "FYRALIS_TENANT_ID") != configured
    ):
        raise ValueError("aggregate tenant differs from server onboarding configuration")
    return configured


def load_notion_aggregate_runtime_configuration(
    environment: Mapping[str, str],
) -> NotionAggregateRuntimeConfigV1:
    """Load credential-free aggregate transport and storage configuration."""

    kafka = KafkaRuntimeConfig.model_validate(
        {
            "bootstrap_servers": _required(environment, "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"),
            "client_id": "fyralis-notion-aggregate-v1",
            "security_protocol": environment.get("FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL", "SSL"),
            "allow_insecure_plaintext": _boolean(
                environment, "FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT"
            ),
            "sasl_mechanism": environment.get("FYRALIS_RAW_KAFKA_SASL_MECHANISM", "PLAIN"),
            "sasl_username": _optional(environment, "FYRALIS_RAW_KAFKA_SASL_USERNAME"),
            "ssl_ca_location": _optional(environment, "FYRALIS_RAW_KAFKA_SSL_CA_LOCATION"),
            "ssl_certificate_location": _optional(
                environment, "FYRALIS_RAW_KAFKA_SSL_CERTIFICATE_LOCATION"
            ),
            "ssl_key_location": _optional(environment, "FYRALIS_RAW_KAFKA_SSL_KEY_LOCATION"),
        }
    )
    objects = S3RawObjectStoreConfig.model_validate(
        {
            "bucket": _required(environment, "FYRALIS_RAW_S3_BUCKET"),
            "endpoint_url": _optional(environment, "FYRALIS_RAW_S3_ENDPOINT_URL"),
            "allow_insecure_http": _boolean(environment, "FYRALIS_RAW_S3_ALLOW_INSECURE_HTTP"),
            "region": _required(environment, "FYRALIS_RAW_S3_REGION"),
            "addressing_style": environment.get("FYRALIS_RAW_S3_ADDRESSING_STYLE", "path"),
            "retention_class": _required(environment, "FYRALIS_RAW_S3_RETENTION_CLASS"),
            "server_side_encryption": _optional(
                environment, "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION"
            ),
            "kms_key_id": _optional(environment, "FYRALIS_RAW_S3_KMS_KEY_ID"),
        }
    )
    return NotionAggregateRuntimeConfigV1(
        tenant_id=_tenant_id(environment),
        raw_consumer_kafka=kafka,
        raw_objects=objects,
        consumer_group_id=_required(environment, "FYRALIS_NOTION_AGGREGATE_CONSUMER_GROUP_ID"),
        database_connect_timeout_seconds=_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
        ),
    )


def _database_url(environment: Mapping[str, str]) -> str:
    value = environment.get("FYRALIS_DATABASE_URL")
    if value is None or not value.strip():
        raise RuntimeError("PostgreSQL credential is unavailable")
    return value


def compose_environment_notion_aggregate_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Bind exact environment configuration without exposing a CLI or deployment entry point."""

    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    return compose_concrete_notion_aggregate_role_process(
        environment,
        configuration=load_notion_aggregate_runtime_configuration(environment),
        raw_transport_password=lambda: environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        database_url=lambda: _database_url(environment),
        clock=clock,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
    )


__all__ = [
    "compose_environment_notion_aggregate_role_process",
    "load_notion_aggregate_runtime_configuration",
]
