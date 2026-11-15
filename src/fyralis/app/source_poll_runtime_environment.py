"""Production environment composition for activated native source polling."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any, cast

import psycopg
from pydantic import SecretStr, ValidationError

from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
)
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_ashby import AshbyActivationBindingProviderV1
from fyralis.app.source_activation_aws import AwsActivationBindingProviderV1
from fyralis.app.source_activation_figma import FigmaActivationBindingProviderV1
from fyralis.app.source_activation_fireflies import FirefliesActivationBindingProviderV1
from fyralis.app.source_activation_github import GitHubActivationBindingProviderV1
from fyralis.app.source_activation_google_workspace import (
    GoogleWorkspaceActivationBindingProviderV1,
)
from fyralis.app.source_activation_grafana import GrafanaActivationBindingProviderV1
from fyralis.app.source_activation_hibob import HiBobActivationBindingProviderV1
from fyralis.app.source_activation_jira import JiraActivationBindingProviderV1
from fyralis.app.source_activation_miro import MiroActivationBindingProviderV1
from fyralis.app.source_activation_notion import NotionActivationBindingProviderV1
from fyralis.app.source_activation_slack import SlackActivationBindingProviderV1
from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_activation_telegram import TelegramActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_oauth_credential_manager import (
    SourceOAuthCredentialManagerV1,
    SourceOAuthCredentialRefreshError,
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
from fyralis.app.source_onboarding_machine_runtime import (
    AshbySourceOnboardingRuntimeConfigV1,
    AwsSourceOnboardingRuntimeConfigV1,
    FigmaSourceOnboardingRuntimeConfigV1,
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
    HiBobSourceOnboardingRuntimeConfigV1,
    MiroSourceOnboardingRuntimeConfigV1,
    _aws_bootstrap,
)
from fyralis.app.source_onboarding_miro_oauth import (
    MiroOAuthCoordinatorV1,
    miro_access_token_from_bundle,
    miro_token_bundle_expiration,
)
from fyralis.app.source_onboarding_runtime import (
    jira_runtime_generation_v1,
    load_source_onboarding_runtime_config_v1,
)
from fyralis.app.source_onboarding_slack_notion_runtime import (
    SlackNotionSourceOnboardingRuntimeConfigV1,
    slack_runtime_generation_v1,
)
from fyralis.app.source_onboarding_telegram_runtime import (
    TelegramActiveTransportRuntimeV1,
    compose_telegram_active_transport_v1,
)
from fyralis.app.trial_onboarding_oauth import (
    TrialOAuthCoordinator,
    TrialOAuthStateStore,
    TrialSecretStore,
    notion_access_token_from_bundle,
    notion_token_bundle_expiration,
    slack_access_token_from_bundle,
    slack_token_bundle_expiration,
)
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import (
    Boto3AwsSdkV1,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.ashby import AshbyAuthorityV1
from fyralis.connectors.aws import AwsBootstrapCredentialsV1, AwsInstallationV1
from fyralis.connectors.figma import FigmaAuthorityV1
from fyralis.connectors.fireflies import FirefliesInstallationConfigV1
from fyralis.connectors.github import GitHubInstallationAuthorityV1
from fyralis.connectors.gmail import GmailInstallationConfigV1
from fyralis.connectors.google_calendar import GoogleCalendarInstallationConfigV1
from fyralis.connectors.google_drive import (
    GoogleDrivePermissionPolicyV1,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdTokenIssuerV1
from fyralis.connectors.grafana import GrafanaInstallationConfigV1
from fyralis.connectors.hibob import HiBobInstallationV1
from fyralis.connectors.http import SourceAuthenticationError
from fyralis.connectors.jira import (
    JiraCloudTrialInstallationConfigV1,
    JiraSecretReferenceV1,
)
from fyralis.connectors.miro import MiroInstallationV1
from fyralis.connectors.notion import NotionInstallationConfigV1
from fyralis.connectors.slack import SlackInstallationConfigV1
from fyralis.connectors.telegram import TelegramInstallationConfigV1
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
            "bootstrap_servers": _required(environment, "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS"),
            "client_id": "fyralis-source-poll-v1",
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


def _object_configuration(environment: Mapping[str, str]) -> S3RawObjectStoreConfig:
    return S3RawObjectStoreConfig.model_validate(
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


def _load_enabled_jira(
    path: Path, *, approved_path: Path
) -> JiraCloudTrialInstallationConfigV1 | None:
    if not path.exists():
        return None
    artifact = _read_jira_configuration(path)
    approved = _read_jira_configuration(approved_path)
    if (
        not artifact.enabled
        or approved.enabled
        or artifact != approved.model_copy(update={"enabled": True})
    ):
        raise ValueError("Jira activation artifact does not match approved configuration")
    return artifact


def _read_jira_configuration(path: Path) -> JiraCloudTrialInstallationConfigV1:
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


def _load_enabled_slack(path: Path) -> SlackInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Slack activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Slack activation artifact is not protected")
    try:
        return SlackInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Slack activation artifact is malformed") from error


def load_current_slack_configuration_v1(
    configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> SlackInstallationConfigV1 | None:
    """Resolve the single approved successor; predecessor artifacts are never fallback authority."""
    floor = _load_enabled_slack(configuration.activation_directory / "slack-installation.json")
    if floor is None:
        return None
    if (
        floor.tenant_id != tenant_id
        or floor.installation_generation != configuration.installation_generation
    ):
        raise PermissionError("Slack floor artifact differs from configured authority")
    generation = store.latest_generation(
        connector_installation_id=floor.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    selected = slack_runtime_generation_v1(configuration, generation)
    artifact = _load_enabled_slack(selected.activation_directory / "slack-installation.json")
    if artifact is None:
        return None
    approved = _load_enabled_slack(
        selected.disabled_configuration_directory / "slack-installation.json"
    )
    if (
        artifact.tenant_id != tenant_id
        or artifact.connector_installation_id != floor.connector_installation_id
        or artifact.installation_generation != generation
        or not artifact.enabled
        or approved is None
        or approved.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
    ):
        raise PermissionError("Slack activation differs from current reviewed authority")
    return artifact


def _load_enabled_notion(path: Path) -> NotionInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Notion activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Notion activation artifact is not protected")
    try:
        return NotionInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Notion activation artifact is malformed") from error


def _load_enabled_miro(path: Path) -> MiroInstallationV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Miro activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Miro activation artifact is not protected")
    try:
        return MiroInstallationV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Miro activation artifact is malformed") from error


def _load_enabled_hibob(path: Path) -> HiBobInstallationV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("HiBob activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("HiBob activation artifact is not protected")
    try:
        return HiBobInstallationV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("HiBob activation artifact is malformed") from error


def _load_enabled_aws(path: Path) -> AwsInstallationV1 | None:
    return _load_private_artifact(path, AwsInstallationV1, "AWS")


def _load_enabled_ashby(path: Path) -> AshbyAuthorityV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Ashby activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Ashby activation artifact is not protected")
    try:
        return AshbyAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Ashby activation artifact is malformed") from error


def _load_enabled_figma(path: Path) -> FigmaAuthorityV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Figma activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Figma activation artifact is not protected")
    try:
        return FigmaAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Figma activation artifact is malformed") from error


def _load_enabled_github(path: Path) -> GitHubInstallationAuthorityV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("GitHub activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("GitHub activation artifact is not protected")
    try:
        return GitHubInstallationAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("GitHub activation artifact is malformed") from error


def _load_enabled_fireflies(path: Path) -> FirefliesInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Fireflies activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Fireflies activation artifact is not protected")
    try:
        return FirefliesInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Fireflies activation artifact is malformed") from error


def _load_enabled_grafana(path: Path) -> GrafanaInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Grafana activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Grafana activation artifact is not protected")
    try:
        return GrafanaInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Grafana activation artifact is malformed") from error


def _load_enabled_gmail(path: Path) -> GmailInstallationConfigV1 | None:
    return _load_private_artifact(path, GmailInstallationConfigV1, "Gmail")


def _load_enabled_google_calendar(path: Path) -> GoogleCalendarInstallationConfigV1 | None:
    return _load_private_artifact(path, GoogleCalendarInstallationConfigV1, "Google Calendar")


def _load_enabled_google_drive(path: Path) -> GoogleDriveProviderFreeConfigV1 | None:
    return _load_private_artifact(path, GoogleDriveProviderFreeConfigV1, "Google Drive")


def _load_google_drive_permission_policy(path: Path) -> GoogleDrivePermissionPolicyV1 | None:
    return _load_private_artifact(
        path, GoogleDrivePermissionPolicyV1, "Google Drive permission policy"
    )


def _load_private_artifact(path: Path, contract: Any, label: str) -> Any | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError(f"{label} activation artifact is not protected")
    try:
        return contract.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError(f"{label} activation artifact is malformed") from error


def _load_enabled_telegram(path: Path) -> TelegramInstallationConfigV1 | None:
    if not path.exists():
        return None
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Telegram activation artifact is unavailable")
    stat = path.stat()
    if stat.st_mode & 0o077 or stat.st_size > _MAX_ARTIFACT_BYTES:
        raise ValueError("Telegram activation artifact is not protected")
    try:
        return TelegramInstallationConfigV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise ValueError("Telegram activation artifact is malformed") from error


def compose_environment_source_poll_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Compose activated native polling only after the gated role is explicitly enabled."""

    settings = load_role_settings(RuntimeRole.POLL_BACKFILL, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    runtime_config = load_source_onboarding_runtime_config_v1(
        Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    )
    jira = runtime_config.jira
    google_workspace = runtime_config.google_workspace
    github = runtime_config.github
    telegram = runtime_config.telegram
    slack_notion = runtime_config.slack_notion
    fireflies_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, FirefliesSourceOnboardingRuntimeConfigV1)
    )
    grafana_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, GrafanaSourceOnboardingRuntimeConfigV1)
    )
    miro_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, MiroSourceOnboardingRuntimeConfigV1)
    )
    figma_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, FigmaSourceOnboardingRuntimeConfigV1)
    )
    ashby_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, AshbySourceOnboardingRuntimeConfigV1)
    )
    hibob_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, HiBobSourceOnboardingRuntimeConfigV1)
    )
    aws_configurations = tuple(
        value
        for value in runtime_config.machine_sources
        if isinstance(value, AwsSourceOnboardingRuntimeConfigV1)
    )
    if (
        jira is None
        and google_workspace is None
        and github is None
        and telegram is None
        and slack_notion is None
        and not fireflies_configurations
        and not grafana_configurations
        and not miro_configurations
        and not figma_configurations
        and not ashby_configurations
        and not hibob_configurations
        and not aws_configurations
    ):
        raise ValueError("source polling requires a configured native polling source")
    database_url = _required(environment, "FYRALIS_DATABASE_URL")
    owner_id = (
        _required(environment, "FYRALIS_ACQUISITION_OWNER_ID")
        if environment.get("FYRALIS_ACQUISITION_OWNER_ID")
        else _required(environment, "HOSTNAME")
    )
    connect_timeout = _positive_integer(
        environment,
        "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
        default=10,
        maximum=120,
    )

    def connect() -> psycopg.Connection[Any]:
        connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
        try:
            bind_tenant_session(connection, runtime_config.tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    store = PostgresSourceConnectionStoreV1(connect, tenant_id=runtime_config.tenant_id)
    state = PostgresAcquisitionState(connect)
    objects = S3RawObjectStore(_object_configuration(environment))
    try:
        broker = KafkaConfirmedPublisher(
            _kafka_configuration(environment),
            sasl_password=environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        )
    except Exception:
        objects.close()
        raise
    providers: list[Callable[[], Sequence[SourceAcquisitionBindingV1]]] = []
    telegram_transport_runtime: TelegramActiveTransportRuntimeV1 | None = None
    try:
        if google_workspace is not None:
            target = google_workspace.gmail.target()
            secret_reference = SourceSecretReferenceV1(
                secret_id=(
                    f"secret://kubernetes/{target.namespace}/"
                    f"{target.secret_name}/{target.secret_key}"
                )
            )
            google_resolver = MountedKubernetesSourceCredentialResolverV1(
                targets={"google_workspace": target},
                mount_roots={"google_workspace": google_workspace.gmail.secret_mount_root},
            )
            issuer = GoogleWorkspaceDwdTokenIssuerV1(
                google_workspace.gmail.authority,
                key_loader=lambda reference: google_resolver.resolve(
                    SourceSecretReferenceV1(secret_id=reference.secret_id)
                ),
                current_authority=lambda: google_workspace.gmail.authority,
                clock=clock,
            )
            gmail_path = google_workspace.gmail.activation_directory / "gmail-installation.json"
            calendar_path = (
                google_workspace.calendar_activation_directory / "google-calendar-installation.json"
            )
            drive_path = (
                google_workspace.drive_activation_directory / "google-drive-installation.json"
            )
            drive_policy_path = (
                google_workspace.drive_activation_directory / "google-drive-permission-policy.json"
            )
            providers.append(
                GoogleWorkspaceActivationBindingProviderV1(
                    state=state,
                    connect=connect,
                    authority=google_workspace.gmail.authority,
                    issuer=issuer,
                    load_gmail=lambda: _load_enabled_gmail(gmail_path),
                    load_calendar=lambda: _load_enabled_google_calendar(calendar_path),
                    load_drive=lambda: _load_enabled_google_drive(drive_path),
                    load_drive_policy=lambda: _load_google_drive_permission_policy(
                        drive_policy_path
                    ),
                    load_lifecycle=lambda connector_id, generation: store.load(
                        connector_installation_id=connector_id,
                        installation_generation=generation,
                    ),
                    credential_reference=secret_reference.secret_id,
                    drive_subject=google_workspace.drive_impersonation_subject,
                    directory_base_url=google_workspace.gmail.directory_base_url,
                    directory_customer_id=google_workspace.gmail.directory_customer_id,
                    directory_administrator_subject=(google_workspace.gmail.administrator_subject),
                    directory_max_pages=google_workspace.gmail.directory_max_pages,
                    objects=objects,
                    broker=broker,
                    owner_id=owner_id,
                    gmail_template=google_workspace.gmail.gmail,
                    calendar_template=google_workspace.calendar,
                    drive_template=google_workspace.drive,
                    now=clock.now,
                )
            )
        if jira is not None:
            client_secret = environment.get(
                jira.oauth_client_secret_reference.variable_name
            ) or _required(environment, "FYRALIS_SOURCE_CREDENTIAL")
            backfill_days = _positive_integer(
                environment, "FYRALIS_JIRA_BACKFILL_DAYS", default=90, maximum=365
            )
            jira_provider: JiraActivationBindingProviderV1 | None = None
            jira_provider_generation: int | None = None
            jira_projection: Callable[[], None] | None = None

            def current_jira_provider() -> JiraActivationBindingProviderV1 | None:
                nonlocal jira_provider, jira_provider_generation, jira_projection
                selected = jira_runtime_generation_v1(
                    jira,
                    store.latest_generation(
                        connector_installation_id=jira.connector_installation_id,
                        minimum_generation=jira.installation_generation,
                    ),
                )
                if jira_provider_generation == selected.installation_generation:
                    return jira_provider
                target = KubernetesSecretTargetV1(
                    namespace=selected.secret_namespace,
                    secret_name=selected.secret_name,
                    secret_key=selected.secret_key,
                )
                versions = store.credential_version_store(
                    source_key="jira",
                    connector_installation_id=selected.connector_installation_id,
                    installation_generation=selected.installation_generation,
                )
                mounted = MountedKubernetesSourceCredentialResolverV1(
                    targets={"jira": target}, mount_roots={"jira": selected.secret_mount_root}
                )
                resolver = VersionedSourceCredentialResolverV1(
                    mounted.resolve, versions, clock=clock
                )
                custody = VersionedSourceCredentialStoreV1(
                    KubernetesSourceCredentialStoreV1(
                        targets={"jira": target}, patch_secret=InClusterKubernetesSecretPatchV1()
                    ),
                    versions,
                    source_key="jira",
                    connector_installation_id=selected.connector_installation_id,
                    installation_generation=selected.installation_generation,
                    credential_expiration=jira_token_bundle_expiration,
                    clock=clock,
                )
                oauth = JiraOAuthCoordinatorV1(
                    public_base_url=runtime_config.origin,
                    client_id=selected.oauth_client_id,
                    resolve_client_secret=lambda: client_secret,
                    states=store.oauth_state_store(
                        source_key="jira",
                        connector_installation_id=selected.connector_installation_id,
                        installation_generation=selected.installation_generation,
                    ),
                )
                lifecycle = store.load(
                    connector_installation_id=selected.connector_installation_id,
                    installation_generation=selected.installation_generation,
                )
                if lifecycle is None or lifecycle.snapshot.secret_reference is None:
                    return None
                manager = JiraOAuthCredentialManagerV1(
                    oauth=oauth,
                    versions=versions,
                    custody=custody,
                    resolve_bundle=resolver.resolve,
                    secret_reference=lifecycle.snapshot.secret_reference,
                    source_key="jira",
                    connector_installation_id=selected.connector_installation_id,
                    installation_generation=selected.installation_generation,
                )

                reference = lifecycle.snapshot.secret_reference
                assert reference is not None

                def confirm_jira_projection() -> None:
                    resolver.confirm_pending(reference)

                jira_projection = confirm_jira_projection

                def current_credential(*, force_refresh: bool = False) -> SourceRuntimeCredentialV1:
                    latest = store.latest_generation(
                        connector_installation_id=selected.connector_installation_id,
                        minimum_generation=jira.installation_generation,
                    )
                    current = store.load(
                        connector_installation_id=selected.connector_installation_id,
                        installation_generation=selected.installation_generation,
                    )
                    if (
                        latest != selected.installation_generation
                        or current is None
                        or current.snapshot.state
                        not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                    ):
                        raise PermissionError("Jira credential generation is not currently active")
                    return manager.credential(force_refresh=force_refresh)

                observed_at = clock.now()
                active_path = selected.activation_directory / "jira-installation.json"

                def load_enabled() -> JiraCloudTrialInstallationConfigV1 | None:
                    if (
                        store.latest_generation(
                            connector_installation_id=jira.connector_installation_id,
                            minimum_generation=jira.installation_generation,
                        )
                        != selected.installation_generation
                    ):
                        return None
                    return _load_enabled_jira(
                        active_path, approved_path=selected.disabled_configuration_path
                    )

                jira_provider = JiraActivationBindingProviderV1(
                    state=state,
                    load_enabled=load_enabled,
                    load_lifecycle=lambda artifact: store.load(
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    ),
                    resolve_credential=current_credential,
                    refresh_credential=lambda: current_credential(force_refresh=True),
                    record_authority=lambda authority, observed: (
                        PostgresJiraInstallationAuthorityStore(connect).record(
                            authority, recorded_at=observed
                        )
                    ),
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
                jira_provider_generation = selected.installation_generation
                return jira_provider

            # Validate an existing grant at startup while allowing a newly allocated
            # successor to wait for its explicit credential submission and review.
            current_jira_provider()

            def jira_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                provider = current_jira_provider()
                if provider is None:
                    return ()
                assert jira_provider_generation is not None
                try:
                    if jira_projection is not None:
                        jira_projection()
                    bindings = provider()
                except (SourceAuthenticationError, SourceOAuthCredentialRefreshError):
                    current = store.load(
                        connector_installation_id=jira.connector_installation_id,
                        installation_generation=jira_provider_generation,
                    )
                    if current is not None and current.snapshot.state in {
                        SourceConnectionStateV1.ACTIVE,
                        SourceConnectionStateV1.HEALTHY,
                    }:
                        current.require_action(installation_generation=jira_provider_generation)
                    return ()
                return tuple(
                    replace(binding, confirm_credential_projection=jira_projection)
                    for binding in bindings
                )

            providers.append(jira_bindings)
        if github is not None:
            github_provider: GitHubActivationBindingProviderV1 | None = None
            github_provider_generation: int | None = None

            def github_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal github_provider, github_provider_generation
                selected = github
                if github.policy is not None:
                    latest = store.latest_generation(
                        connector_installation_id=github.policy.connector_installation_id,
                        minimum_generation=github.policy.installation_generation,
                    )
                    selected = github.for_generation(latest)
                    if latest != github_provider_generation:
                        github_provider = None
                        github_provider_generation = latest
                current_path = selected.activation_directory / "github-installation.json"
                artifact = _load_enabled_github(current_path)
                if artifact is None:
                    return ()
                if github_provider is None:
                    target = github.private_key_target()
                    resolver = MountedKubernetesSourceCredentialResolverV1(
                        targets={"github": target},
                        mount_roots={"github": github.private_key_mount_root},
                    )
                    authority_store = PostgresGitHubInstallationAuthorityStore(connect)
                    github_provider = GitHubActivationBindingProviderV1(
                        state=state,
                        load_enabled=lambda: _load_enabled_github(current_path),
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.connector_installation_id,
                            installation_generation=value.installation_generation,
                        ),
                        resolve_private_key=lambda value: resolver.resolve(
                            SourceSecretReferenceV1(
                                secret_id=value.credential_private_key_reference.secret_id
                            )
                        ),
                        record_authority=lambda value, observed_at: authority_store.record(
                            value, recorded_at=observed_at
                        ),
                        expected_authority_reference=(
                            "github-app:"
                            + github_authority_digest_v1(selected.candidate_authority())
                        ),
                        credential_reference=(artifact.credential_private_key_reference.secret_id),
                        http_limits=github.http_limits,
                        objects=objects,
                        broker=broker,
                        owner_id=owner_id,
                        page_size=github.production_page_size,
                        max_pages=github.production_max_pages,
                        max_resources=(github.production_page_size * github.production_max_pages),
                        max_requests=github.production_max_requests,
                        now=clock.now,
                    )
                return github_provider()

            providers.append(github_bindings)
        if telegram is not None:
            telegram_transport_runtime = compose_telegram_active_transport_v1(
                telegram, environment=environment
            )
            providers.append(
                TelegramActivationBindingProviderV1(
                    state=state,
                    load_enabled=lambda: _load_enabled_telegram(telegram.active_installation_path),
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    transport=telegram_transport_runtime.transport,
                    session_reference=telegram.session_secret_reference.secret_id,
                    objects=objects,
                    broker=broker,
                    owner_id=owner_id,
                    now=clock.now,
                )
            )
        if slack_notion is not None:
            slack_provider: SlackActivationBindingProviderV1 | None = None
            slack_provider_key: tuple[str, int] | None = None
            slack_projection: Callable[[], None] | None = None

            def load_current_slack() -> SlackInstallationConfigV1 | None:
                return load_current_slack_configuration_v1(
                    slack_notion, store=store, tenant_id=runtime_config.tenant_id
                )

            def slack_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal slack_provider, slack_provider_key, slack_projection
                artifact = load_current_slack()
                if artifact is None:
                    return ()
                key = (artifact.connector_installation_id, artifact.installation_generation)
                current_lifecycle = store.load(
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=artifact.installation_generation,
                )
                if current_lifecycle is None or current_lifecycle.snapshot.state not in {
                    SourceConnectionStateV1.ACTIVE,
                    SourceConnectionStateV1.HEALTHY,
                }:
                    return ()
                if (
                    store.latest_generation(
                        connector_installation_id=artifact.connector_installation_id,
                        minimum_generation=slack_notion.installation_generation,
                    )
                    != artifact.installation_generation
                ):
                    return ()
                if slack_provider is None or slack_provider_key != key:
                    target = slack_notion.slack_token.target()
                    versions = store.credential_version_store(
                        source_key="slack",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    mounted = MountedKubernetesSourceCredentialResolverV1(
                        targets={"slack": target},
                        mount_roots={"slack": slack_notion.slack_token.secret_mount_root},
                    )
                    resolver = VersionedSourceCredentialResolverV1(
                        mounted.resolve, versions, clock=clock
                    )
                    custody = VersionedSourceCredentialStoreV1(
                        KubernetesSourceCredentialStoreV1(
                            targets={"slack": target},
                            patch_secret=InClusterKubernetesSecretPatchV1(),
                        ),
                        versions,
                        source_key="slack",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                        credential_expiration=slack_token_bundle_expiration,
                        clock=clock,
                    )
                    settings = slack_notion.oauth_settings(runtime_config.origin)
                    oauth = TrialOAuthCoordinator(
                        settings,
                        TrialOAuthStateStore(),
                        cast(TrialSecretStore, object()),
                        resolve_client_secret=lambda reference: _required(
                            environment, reference.variable_name
                        ),
                        clock=clock,
                    )
                    lifecycle = store.load(
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    secret_reference = SourceSecretReferenceV1(
                        secret_id=(
                            f"secret://kubernetes/{target.namespace}/"
                            f"{target.secret_name}/{target.secret_key}"
                        )
                    )
                    if lifecycle is None or lifecycle.snapshot.secret_reference != secret_reference:
                        raise ValueError("Slack polling credential authority is unavailable")
                    manager = SourceOAuthCredentialManagerV1(
                        provider_name="Slack",
                        oauth=oauth,
                        access_token=slack_access_token_from_bundle,
                        token_expiration=slack_token_bundle_expiration,
                        versions=versions,
                        custody=custody,
                        resolve_bundle=resolver.resolve,
                        secret_reference=secret_reference,
                        source_key="slack",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                        clock=clock,
                    )

                    def confirm_slack_projection() -> None:
                        resolver.confirm_pending(secret_reference)

                    slack_projection = confirm_slack_projection

                    def load_enabled() -> SlackInstallationConfigV1 | None:
                        if (
                            store.latest_generation(
                                connector_installation_id=artifact.connector_installation_id,
                                minimum_generation=slack_notion.installation_generation,
                            )
                            != artifact.installation_generation
                        ):
                            return None
                        enabled = load_current_slack()
                        selected = slack_runtime_generation_v1(
                            slack_notion, artifact.installation_generation
                        )
                        approved = _load_enabled_slack(
                            selected.disabled_configuration_directory / "slack-installation.json"
                        )
                        if (
                            enabled != artifact
                            or not artifact.enabled
                            or approved is None
                            or approved.enabled
                            or approved.model_copy(update={"enabled": True}) != artifact
                        ):
                            raise PermissionError(
                                "Slack polling artifact differs from approved authority"
                            )
                        return enabled

                    def current_credential(
                        *, force_refresh: bool = False
                    ) -> SourceRuntimeCredentialV1:
                        current = store.load(
                            connector_installation_id=artifact.connector_installation_id,
                            installation_generation=artifact.installation_generation,
                        )
                        if (
                            load_enabled() is None
                            or current is None
                            or current.snapshot.state
                            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                            or current.snapshot.authority_reference
                            != artifact.expected_workspace_id
                            or frozenset(current.snapshot.selected_scope_ids)
                            != artifact.allowed_channel_ids
                            or current.snapshot.secret_reference != secret_reference
                        ):
                            raise PermissionError(
                                "Slack credential generation is not currently active"
                            )
                        return manager.credential(force_refresh=force_refresh)

                    slack_provider = SlackActivationBindingProviderV1(
                        state=state,
                        authorities=PostgresSlackInstallationAuthorityStore(connect),
                        load_enabled=load_enabled,
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.connector_installation_id,
                            installation_generation=value.installation_generation,
                        ),
                        resolve_credential=current_credential,
                        refresh_credential=lambda: current_credential(force_refresh=True),
                        credential_reference=(
                            f"secret://kubernetes/{target.namespace}/"
                            f"{target.secret_name}/{target.secret_key}"
                        ),
                        objects=objects,
                        broker=broker,
                        owner_id=owner_id,
                        now=clock.now,
                    )
                    slack_provider_key = key
                try:
                    if slack_projection is not None:
                        slack_projection()
                    bindings = slack_provider()
                except (SourceAuthenticationError, SourceOAuthCredentialRefreshError):
                    current = store.load(
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    if current is not None and current.snapshot.state in {
                        SourceConnectionStateV1.ACTIVE,
                        SourceConnectionStateV1.HEALTHY,
                    }:
                        current.require_action(
                            installation_generation=artifact.installation_generation
                        )
                    return ()
                return tuple(
                    replace(binding, confirm_credential_projection=slack_projection)
                    for binding in bindings
                )

            providers.append(slack_bindings)

            notion_path = slack_notion.activation_directory / "notion-installation.json"
            notion_provider: NotionActivationBindingProviderV1 | None = None

            def notion_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal notion_provider
                artifact = _load_enabled_notion(notion_path)
                if artifact is None:
                    return ()
                if notion_provider is None:
                    target = slack_notion.notion_token.target()
                    versions = store.credential_version_store(
                        source_key="notion",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    mounted = MountedKubernetesSourceCredentialResolverV1(
                        targets={"notion": target},
                        mount_roots={"notion": slack_notion.notion_token.secret_mount_root},
                    )
                    resolver = VersionedSourceCredentialResolverV1(mounted.resolve, versions)
                    custody = VersionedSourceCredentialStoreV1(
                        KubernetesSourceCredentialStoreV1(
                            targets={"notion": target},
                            patch_secret=InClusterKubernetesSecretPatchV1(),
                        ),
                        versions,
                        source_key="notion",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                        credential_expiration=notion_token_bundle_expiration,
                    )
                    settings = slack_notion.oauth_settings(runtime_config.origin)
                    oauth = TrialOAuthCoordinator(
                        settings,
                        TrialOAuthStateStore(),
                        cast(TrialSecretStore, object()),
                        resolve_client_secret=lambda reference: _required(
                            environment, reference.variable_name
                        ),
                        clock=clock,
                    )
                    lifecycle = store.load(
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    secret_reference = SourceSecretReferenceV1(
                        secret_id=(
                            f"secret://kubernetes/{target.namespace}/"
                            f"{target.secret_name}/{target.secret_key}"
                        )
                    )
                    if lifecycle is None or lifecycle.snapshot.secret_reference != secret_reference:
                        raise ValueError("Notion polling credential authority is unavailable")
                    manager = SourceOAuthCredentialManagerV1(
                        provider_name="Notion",
                        oauth=oauth,
                        access_token=notion_access_token_from_bundle,
                        token_expiration=notion_token_bundle_expiration,
                        versions=versions,
                        custody=custody,
                        resolve_bundle=resolver.resolve,
                        secret_reference=secret_reference,
                        source_key="notion",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                        clock=clock,
                    )
                    notion_provider = NotionActivationBindingProviderV1(
                        state=state,
                        authorities=PostgresNotionInstallationAuthorityStore(connect),
                        load_enabled=lambda: _load_enabled_notion(notion_path),
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.connector_installation_id,
                            installation_generation=value.installation_generation,
                        ),
                        resolve_credential=manager.credential,
                        refresh_credential=lambda: manager.credential(force_refresh=True),
                        credential_reference=secret_reference.secret_id,
                        objects=objects,
                        broker=broker,
                        owner_id=owner_id,
                        now=clock.now,
                    )
                return notion_provider()

            providers.append(notion_bindings)
        for fireflies in fireflies_configurations:
            _recovery, _disabled, fireflies_path, _canary = fireflies.artifact_paths()
            target = fireflies.target()
            secret_reference = SourceSecretReferenceV1(
                secret_id=(
                    f"secret://kubernetes/{target.namespace}/"
                    f"{target.secret_name}/{target.secret_key}"
                )
            )
            fireflies_resolver = MountedKubernetesSourceCredentialResolverV1(
                targets={"fireflies": target},
                mount_roots={"fireflies": fireflies.secret_mount_root},
            )
            observed_at = clock.now()
            backfill_days = _positive_integer(
                environment,
                "FYRALIS_FIREFLIES_BACKFILL_DAYS",
                default=365,
                maximum=3650,
            )

            def fireflies_credential(
                _value: FirefliesInstallationConfigV1,
                reference: SourceSecretReferenceV1 = secret_reference,
                credential_resolver: MountedKubernetesSourceCredentialResolverV1 = (
                    fireflies_resolver
                ),
            ) -> SourceRuntimeCredentialV1:
                return SourceRuntimeCredentialV1(secret=credential_resolver.resolve(reference))

            def fireflies_enabled(
                path: Path = fireflies_path,
            ) -> FirefliesInstallationConfigV1 | None:
                return _load_enabled_fireflies(path)

            providers.append(
                FirefliesActivationBindingProviderV1(
                    state=state,
                    load_enabled=fireflies_enabled,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_credential=fireflies_credential,
                    credential_reference=secret_reference.secret_id,
                    objects=objects,
                    broker=broker,
                    backfill_start=observed_at - timedelta(days=backfill_days),
                    backfill_end=observed_at,
                    owner_id=owner_id,
                    now=clock.now,
                )
            )
        for grafana in grafana_configurations:
            _recovery, _disabled, grafana_path, _canary = grafana.artifact_paths()
            target = grafana.target()
            secret_reference = SourceSecretReferenceV1(
                secret_id=(
                    f"secret://kubernetes/{target.namespace}/"
                    f"{target.secret_name}/{target.secret_key}"
                )
            )
            grafana_resolver = MountedKubernetesSourceCredentialResolverV1(
                targets={"grafana": target},
                mount_roots={"grafana": grafana.secret_mount_root},
            )
            observed_at = clock.now()
            backfill_days = _positive_integer(
                environment,
                "FYRALIS_GRAFANA_BACKFILL_DAYS",
                default=90,
                maximum=3650,
            )

            def grafana_credential(
                _value: GrafanaInstallationConfigV1,
                reference: SourceSecretReferenceV1 = secret_reference,
                credential_resolver: MountedKubernetesSourceCredentialResolverV1 = (
                    grafana_resolver
                ),
            ) -> SourceRuntimeCredentialV1:
                return SourceRuntimeCredentialV1(secret=credential_resolver.resolve(reference))

            def grafana_enabled(
                path: Path = grafana_path,
            ) -> GrafanaInstallationConfigV1 | None:
                return _load_enabled_grafana(path)

            providers.append(
                GrafanaActivationBindingProviderV1(
                    state=state,
                    load_enabled=grafana_enabled,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_credential=grafana_credential,
                    credential_reference=secret_reference.secret_id,
                    objects=objects,
                    broker=broker,
                    backfill_start=observed_at - timedelta(days=backfill_days),
                    backfill_end=observed_at,
                    owner_id=owner_id,
                    now=clock.now,
                )
            )
        for miro in miro_configurations:
            _recovery, _disabled, miro_path, _canary = miro.artifact_paths()
            miro_provider: MiroActivationBindingProviderV1 | None = None

            def miro_bindings(
                configuration: MiroSourceOnboardingRuntimeConfigV1 = miro,
                activation_path: Path = miro_path,
            ) -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal miro_provider
                artifact = _load_enabled_miro(activation_path)
                if artifact is None:
                    return ()
                if miro_provider is None:
                    target = configuration.target()
                    versions = store.credential_version_store(
                        source_key="miro",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    mounted = MountedKubernetesSourceCredentialResolverV1(
                        targets={"miro": target},
                        mount_roots={"miro": configuration.secret_mount_root},
                    )
                    resolver = VersionedSourceCredentialResolverV1(mounted.resolve, versions)
                    custody = VersionedSourceCredentialStoreV1(
                        KubernetesSourceCredentialStoreV1(
                            targets={"miro": target},
                            patch_secret=InClusterKubernetesSecretPatchV1(),
                        ),
                        versions,
                        source_key="miro",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                        credential_expiration=miro_token_bundle_expiration,
                    )
                    lifecycle = store.load(
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                    )
                    secret_reference = SourceSecretReferenceV1(
                        secret_id=(
                            f"secret://kubernetes/{target.namespace}/"
                            f"{target.secret_name}/{target.secret_key}"
                        )
                    )
                    if lifecycle is None or lifecycle.snapshot.secret_reference != secret_reference:
                        raise ValueError("Miro polling credential authority is unavailable")
                    oauth = MiroOAuthCoordinatorV1(
                        public_base_url=runtime_config.origin,
                        client_id=configuration.oauth_client_id,
                        resolve_client_secret=lambda: _required(
                            environment,
                            configuration.oauth_client_secret_reference.variable_name,
                        ),
                        states=store.oauth_state_store(
                            source_key="miro",
                            connector_installation_id=artifact.connector_installation_id,
                            installation_generation=artifact.installation_generation,
                        ),
                    )
                    manager = SourceOAuthCredentialManagerV1(
                        provider_name="Miro",
                        oauth=oauth,
                        access_token=miro_access_token_from_bundle,
                        token_expiration=miro_token_bundle_expiration,
                        versions=versions,
                        custody=custody,
                        resolve_bundle=resolver.resolve,
                        secret_reference=secret_reference,
                        source_key="miro",
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=artifact.installation_generation,
                        clock=clock,
                    )
                    miro_provider = MiroActivationBindingProviderV1(
                        connect=connect,
                        load_enabled=lambda: _load_enabled_miro(activation_path),
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.connector_installation_id,
                            installation_generation=value.installation_generation,
                        ),
                        resolve_credential=manager.credential,
                        refresh_credential=lambda: manager.credential(force_refresh=True),
                        objects=objects,
                        reader=objects,
                        broker=broker,
                        run_id=configuration.run_id,
                        now=clock.now,
                    )
                return miro_provider()

            providers.append(miro_bindings)
        for figma in figma_configurations:
            _recovery, _disabled, figma_path, _canary = figma.artifact_paths()
            target = figma.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"figma": target},
                mount_roots={"figma": figma.secret_mount_root},
            )

            def load_figma(path: Path = figma_path) -> FigmaAuthorityV1 | None:
                return _load_enabled_figma(path)

            def resolve_figma(
                reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
            ) -> SecretStr:
                return resolver.resolve(SourceSecretReferenceV1(secret_id=reference))

            providers.append(
                FigmaActivationBindingProviderV1(
                    state=state,
                    load_enabled=load_figma,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_credential=resolve_figma,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    owner_id=f"{owner_id}:figma",
                    now=clock.now,
                )
            )
        for ashby in ashby_configurations:
            _recovery, _disabled, ashby_path, _canary = ashby.artifact_paths()
            target = ashby.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"ashby": target},
                mount_roots={"ashby": ashby.secret_mount_root},
            )

            def load_ashby(path: Path = ashby_path) -> AshbyAuthorityV1 | None:
                return _load_enabled_ashby(path)

            def resolve_ashby(
                reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
            ) -> SecretStr:
                return resolver.resolve(SourceSecretReferenceV1(secret_id=reference))

            providers.append(
                AshbyActivationBindingProviderV1(
                    state=state,
                    load_enabled=load_ashby,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_credential=resolve_ashby,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    owner_id=f"{owner_id}:ashby",
                    now=clock.now,
                )
            )
        for hibob in hibob_configurations:
            _recovery, _disabled, hibob_path, _canary = hibob.artifact_paths()
            target = hibob.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"hibob": target},
                mount_roots={"hibob": hibob.secret_mount_root},
            )
            expected_reference = (
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )

            def load_hibob(path: Path = hibob_path) -> HiBobInstallationV1 | None:
                return _load_enabled_hibob(path)

            def resolve_hibob(
                _reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
                secret_reference: str = expected_reference,
            ) -> SecretStr:
                return resolver.resolve(SourceSecretReferenceV1(secret_id=secret_reference))

            providers.append(
                HiBobActivationBindingProviderV1(
                    state=state,
                    load_enabled=load_hibob,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    expected_secret_reference=expected_reference,
                    resolve_credential=resolve_hibob,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    owner_id=f"{owner_id}:hibob",
                    now=clock.now,
                )
            )
        for aws in aws_configurations:
            _recovery, _disabled, aws_path, _canary = aws.artifact_paths()
            target = aws.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"aws": target}, mount_roots={"aws": aws.secret_mount_root}
            )
            expected_reference = (
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )

            def load_aws(path: Path = aws_path) -> AwsInstallationV1 | None:
                return _load_enabled_aws(path)

            def resolve_aws(
                _reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
                secret_reference: str = expected_reference,
            ) -> AwsBootstrapCredentialsV1:
                return _aws_bootstrap(
                    resolver.resolve(SourceSecretReferenceV1(secret_id=secret_reference))
                )

            providers.append(
                AwsActivationBindingProviderV1(
                    state=state,
                    load_enabled=load_aws,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    expected_secret_reference=expected_reference,
                    resolve_bootstrap=resolve_aws,
                    sdk=Boto3AwsSdkV1(),
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    owner_id=f"{owner_id}:aws",
                    now=clock.now,
                )
            )
    except Exception:
        if telegram_transport_runtime is not None:
            telegram_transport_runtime.close()
        broker.close()
        objects.close()
        raise

    def active_bindings() -> tuple[SourceAcquisitionBindingV1, ...]:
        return tuple(binding for provider in providers for binding in provider())

    from fyralis.app.source_transport_recovery import retryable_source_transport_failure

    supervisor = SourceActivationSupervisorV1(
        active_bindings,
        retryable_failure=lambda error: retryable_source_transport_failure(
            error, database_url=database_url, connect_timeout=connect_timeout
        ),
    )

    def process_one() -> int | None:
        # PollingRoleRuntime idles on None. Preserve the existing integer supervisor API.
        return supervisor.process_once() or None

    def close() -> None:
        if telegram_transport_runtime is not None:
            telegram_transport_runtime.close()
        broker.close()
        objects.close()

    return compose_ingestion_role_process(
        RuntimeRole.POLL_BACKFILL,
        environment,
        process_one=process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


__all__ = ["compose_environment_source_poll_role_process"]
