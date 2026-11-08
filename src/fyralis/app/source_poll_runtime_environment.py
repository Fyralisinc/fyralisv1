"""Production environment composition for activated native source polling."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import psycopg
from pydantic import ValidationError

from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import load_role_settings
from fyralis.app.source_activation_jira import JiraActivationBindingProviderV1
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_jira_oauth import (
    JiraOAuthCoordinatorV1,
    jira_token_bundle_expiration,
)
from fyralis.app.source_onboarding_jira_refresh import JiraOAuthCredentialManagerV1
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import (
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.connectors.jira import (
    JiraCloudTrialInstallationConfigV1,
    JiraSecretReferenceV1,
)
from fyralis.foundation import Clock

_MAX_ARTIFACT_BYTES = 1_048_576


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
        raise ValueError(f"{name} must be canonical when supplied")
    return value


def _boolean(environment: Mapping[str, str], name: str) -> bool:
    value = environment.get(name, "false")
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"{name} must be exactly 'true' or 'false'")


def _positive_integer(
    environment: Mapping[str, str], name: str, *, default: int, maximum: int
) -> int:
    value = environment.get(name, str(default))
    if not value.isascii() or not value.isdecimal():
        raise ValueError(f"{name} must be a canonical positive integer")
    parsed = int(value)
    if not 1 <= parsed <= maximum:
        raise ValueError(f"{name} is outside its production bound")
    return parsed


def _kafka_configuration(environment: Mapping[str, str]) -> KafkaRuntimeConfig:
    return KafkaRuntimeConfig.model_validate(
        {
            "bootstrap_servers": _required(
                environment, "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"
            ),
            "client_id": "fyralis-source-poll-v1",
            "security_protocol": environment.get(
                "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL", "SSL"
            ),
            "allow_insecure_plaintext": _boolean(
                environment, "FYRALIS_RAW_KAFKA_ALLOW_INSECURE_PLAINTEXT"
            ),
            "sasl_mechanism": environment.get(
                "FYRALIS_RAW_KAFKA_SASL_MECHANISM", "PLAIN"
            ),
            "sasl_username": _optional(
                environment, "FYRALIS_RAW_KAFKA_SASL_USERNAME"
            ),
            "ssl_ca_location": _optional(
                environment, "FYRALIS_RAW_KAFKA_SSL_CA_LOCATION"
            ),
            "ssl_certificate_location": _optional(
                environment, "FYRALIS_RAW_KAFKA_SSL_CERTIFICATE_LOCATION"
            ),
            "ssl_key_location": _optional(
                environment, "FYRALIS_RAW_KAFKA_SSL_KEY_LOCATION"
            ),
        }
    )


def _object_configuration(environment: Mapping[str, str]) -> S3RawObjectStoreConfig:
    return S3RawObjectStoreConfig.model_validate(
        {
            "bucket": _required(environment, "FYRALIS_RAW_S3_BUCKET"),
            "endpoint_url": _optional(environment, "FYRALIS_RAW_S3_ENDPOINT_URL"),
            "allow_insecure_http": _boolean(
                environment, "FYRALIS_RAW_S3_ALLOW_INSECURE_HTTP"
            ),
            "region": _required(environment, "FYRALIS_RAW_S3_REGION"),
            "addressing_style": environment.get(
                "FYRALIS_RAW_S3_ADDRESSING_STYLE", "path"
            ),
            "retention_class": _required(
                environment, "FYRALIS_RAW_S3_RETENTION_CLASS"
            ),
            "server_side_encryption": _optional(
                environment, "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION"
            ),
            "kms_key_id": _optional(environment, "FYRALIS_RAW_S3_KMS_KEY_ID"),
        }
    )


def _load_enabled_jira(path: Path) -> JiraCloudTrialInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Jira activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Jira activation artifact is not protected")
    try:
        return JiraCloudTrialInstallationConfigV1.model_validate_json(
            path.read_bytes(), strict=True
        )
    except (OSError, ValidationError) as error:
        raise ValueError("Jira activation artifact is malformed") from error


def compose_environment_source_poll_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Compose Jira polling only after the gated role is explicitly enabled."""

    settings = load_role_settings(RuntimeRole.POLL_BACKFILL, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    runtime_config = load_source_onboarding_runtime_config_v1(
        Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    )
    jira = runtime_config.jira
    if jira is None:
        raise ValueError("source polling requires a configured Jira source")
    database_url = _required(environment, "FYRALIS_DATABASE_URL")
    client_secret = environment.get(jira.oauth_client_secret_reference.variable_name) or _required(
        environment, "FYRALIS_SOURCE_CREDENTIAL"
    )
    owner_id = _required(environment, "FYRALIS_ACQUISITION_OWNER_ID") if environment.get(
        "FYRALIS_ACQUISITION_OWNER_ID"
    ) else _required(environment, "HOSTNAME")
    connect_timeout = _positive_integer(
        environment,
        "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
        default=10,
        maximum=120,
    )
    backfill_days = _positive_integer(
        environment, "FYRALIS_JIRA_BACKFILL_DAYS", default=90, maximum=365
    )
    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=connect_timeout)

    store = PostgresSourceConnectionStoreV1(connect, tenant_id=runtime_config.tenant_id)
    state = PostgresAcquisitionState(connect)
    target = KubernetesSecretTargetV1(
        namespace=jira.secret_namespace,
        secret_name=jira.secret_name,
        secret_key=jira.secret_key,
    )
    versions = store.credential_version_store(
        source_key="jira",
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
    )
    mounted = MountedKubernetesSourceCredentialResolverV1(
        targets={"jira": target}, mount_roots={"jira": jira.secret_mount_root}
    )
    resolver = VersionedSourceCredentialResolverV1(mounted.resolve, versions)
    custody = VersionedSourceCredentialStoreV1(
        KubernetesSourceCredentialStoreV1(
            targets={"jira": target}, patch_secret=InClusterKubernetesSecretPatchV1()
        ),
        versions,
        source_key="jira",
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
        credential_expiration=jira_token_bundle_expiration,
    )
    oauth = JiraOAuthCoordinatorV1(
        public_base_url=runtime_config.origin,
        client_id=jira.oauth_client_id,
        resolve_client_secret=lambda: client_secret,
        states=store.oauth_state_store(
            source_key="jira",
            connector_installation_id=jira.connector_installation_id,
            installation_generation=jira.installation_generation,
        ),
    )
    lifecycle = store.load(
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
    )
    if lifecycle is None or lifecycle.snapshot.secret_reference is None:
        raise ValueError("Jira polling credential authority is unavailable")
    manager = JiraOAuthCredentialManagerV1(
        oauth=oauth,
        versions=versions,
        custody=custody,
        resolve_bundle=resolver.resolve,
        secret_reference=lifecycle.snapshot.secret_reference,
        source_key="jira",
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
    )
    objects = S3RawObjectStore(_object_configuration(environment))
    try:
        broker = KafkaConfirmedPublisher(
            _kafka_configuration(environment),
            sasl_password=environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        )
    except Exception:
        objects.close()
        raise
    observed_at = clock.now()
    active_path = jira.activation_directory / "jira-installation.json"
    provider = JiraActivationBindingProviderV1(
        state=state,
        load_enabled=lambda: _load_enabled_jira(active_path),
        load_lifecycle=lambda artifact: store.load(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
        ),
        resolve_credential=manager.credential,
        credential_reference=JiraSecretReferenceV1(
            secret_name=target.secret_name, secret_key=target.secret_key
        ),
        objects=objects,
        broker=broker,
        backfill_start=observed_at - timedelta(days=backfill_days),
        backfill_end=observed_at,
        owner_id=owner_id,
        now=clock.now,
    )
    supervisor = SourceActivationSupervisorV1(provider)

    def close() -> None:
        broker.close()
        objects.close()

    return compose_ingestion_role_process(
        RuntimeRole.POLL_BACKFILL,
        environment,
        process_one=supervisor.process_once,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


__all__ = ["compose_environment_source_poll_role_process"]
