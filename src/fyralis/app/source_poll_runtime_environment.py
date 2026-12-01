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
from fyralis.app.discord_sourceauthority import (
    CurrentDiscordSelectionV1,
    confirm_discord_selection_projection_v1,
    load_current_discord_selection_v1,
    resolve_discord_selection_credential_v1,
)
from fyralis.app.figma_authority import load_current_figma_configuration_v1
from fyralis.app.fireflies_current_authority import load_current_fireflies_configuration_v1
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
    github_authority_digest_v1,
)
from fyralis.app.google_calendar_current_authority import load_current_calendar_configuration_v1
from fyralis.app.google_drive_native_current_authority import (
    CurrentGoogleDriveApprovalV1,
    load_current_drive_approval_v1,
)
from fyralis.app.google_gmail_current_authority import load_current_gmail_configuration_v1
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.hr_source_authority import load_current_hr_configuration_v1
from fyralis.app.jira_byoc_client import JiraBrokerOAuthCoordinatorV1
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.jira_publisher_app import JiraPublisherAppStoreV1
from fyralis.app.miro_app_credentials import (
    MiroAppConfigurationError,
    MiroAppCredentialStoreV1,
)
from fyralis.app.notion_app_credentials import (
    NotionAppConfigurationError,
    NotionAppCredentialStoreV1,
)
from fyralis.app.notion_configuration import (
    NotionInstallationConfiguration,
    notion_configuration_scope_ids_v1,
    read_notion_configuration_v1,
)
from fyralis.app.notion_ingestion_service_authorization import (
    NotionIngestionServiceAuthorizationIssuerV1,
)
from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_app_credentials import SlackAppCredentialStoreV1
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_ashby import AshbyActivationBindingProviderV1
from fyralis.app.source_activation_aws import AwsActivationBindingProviderV1
from fyralis.app.source_activation_discord_gateway import DiscordManagedGatewayBindingProviderV1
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
    SourceCredentialProjectionPendingError,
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
    miro_runtime_generation_v1,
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
    notion_runtime_generation_v1,
    slack_runtime_generation_v1,
)
from fyralis.app.source_onboarding_telegram_runtime import (
    TelegramManagedActiveTransportV2,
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
from fyralis.connectors.discord import DiscordOnboardingRestClientV1
from fyralis.connectors.figma import FigmaAuthorityV1
from fyralis.connectors.fireflies import FirefliesInstallationConfigV1
from fyralis.connectors.fireflies.postgres import FirefliesTranscriptCustodyStoreV1
from fyralis.connectors.github import GitHubInstallationAuthorityV1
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
from fyralis.connectors.slack import SlackInstallationConfigV1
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


def _load_current_or_fence_v1[CurrentConfiguration](
    load: Callable[[], CurrentConfiguration | None],
    *,
    store: PostgresSourceConnectionStoreV1,
    connector_installation_id: str,
    minimum_generation: int,
    fence_during_discovery: bool = True,
) -> CurrentConfiguration | None:
    """Attribute private approval faults using trusted native identity, never artifact fields."""
    try:
        return load()
    except (PermissionError, ValidationError):
        if not fence_during_discovery:
            # A deferred runner already has an exact native binding. Its supervisor
            # must own the single failure transition on that same lifecycle object.
            raise
        generation = store.latest_generation(
            connector_installation_id=connector_installation_id,
            minimum_generation=minimum_generation,
        )
        current = store.load(
            connector_installation_id=connector_installation_id,
            installation_generation=generation,
        )
        if current is not None and current.snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            current.require_action(installation_generation=generation)
        return None


def _fenced_machine_provider_v1(
    provider: Callable[[], Sequence[SourceAcquisitionBindingV1]],
    *,
    store: PostgresSourceConnectionStoreV1,
    connector_installation_id: str,
    minimum_generation: int,
) -> Callable[[], Sequence[SourceAcquisitionBindingV1]]:
    def discover() -> Sequence[SourceAcquisitionBindingV1]:
        bindings = _load_current_or_fence_v1(
            provider,
            store=store,
            connector_installation_id=connector_installation_id,
            minimum_generation=minimum_generation,
        )
        return () if bindings is None else bindings

    return discover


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


def load_current_notion_configuration_v1(
    configuration: SlackNotionSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> NotionInstallationConfiguration | None:
    """Resolve the single approved successor; predecessor artifacts are never fallback authority."""
    floor = _load_enabled_notion(configuration.activation_directory / "notion-installation.json")
    if floor is None:
        return None
    if (
        floor.tenant_id != tenant_id
        or floor.installation_generation != configuration.installation_generation
    ):
        raise PermissionError("Notion floor artifact differs from configured authority")
    generation = store.latest_generation(
        connector_installation_id=floor.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    selected = notion_runtime_generation_v1(configuration, generation)
    artifact = _load_enabled_notion(selected.activation_directory / "notion-installation.json")
    if artifact is None:
        return None
    approved = _load_enabled_notion(
        selected.disabled_configuration_directory / "notion-installation.json"
    )
    if (
        artifact.tenant_id != tenant_id
        or artifact.connector_installation_id != floor.connector_installation_id
        or artifact.source_instance_id != floor.source_instance_id
        or artifact.expected_workspace_identity != floor.expected_workspace_identity
        or artifact.installation_generation != generation
        or not artifact.enabled
        or approved is None
        or approved.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
    ):
        raise PermissionError("Notion activation differs from current reviewed authority")
    return artifact


def _load_enabled_notion(path: Path) -> NotionInstallationConfiguration | None:
    if not path.exists():
        return None
    try:
        return read_notion_configuration_v1(path)
    except (OSError, ValueError) as error:
        raise ValueError("Notion activation artifact is malformed or not protected") from error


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


def load_current_miro_configuration_v1(
    configuration: MiroSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> MiroInstallationV1 | None:
    """Return only the exact active native grant and protected reviewed Miro artifact pair."""
    generation = store.latest_generation(
        connector_installation_id=configuration.connector_installation_id,
        minimum_generation=configuration.installation_generation,
    )
    selected = miro_runtime_generation_v1(configuration, generation)
    _recovery, approved_path, enabled_path, _canary = selected.artifact_paths()
    artifact = _load_enabled_miro(enabled_path)
    if artifact is None:
        return None
    approved = _load_enabled_miro(approved_path)
    if (
        artifact.tenant_id != tenant_id
        or artifact.source_instance_id != configuration.source_instance_id
        or artifact.connector_installation_id != configuration.connector_installation_id
        or artifact.installation_generation != generation
        or artifact.credential_reference != configuration.native_credential_reference
        or not artifact.enabled
        or approved is None
        or approved.enabled
        or approved.model_copy(update={"enabled": True}) != artifact
    ):
        raise PermissionError("Miro activation differs from current reviewed authority")
    lifecycle = store.load(
        connector_installation_id=artifact.connector_installation_id,
        installation_generation=generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    target = configuration.target()
    reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    if (
        lifecycle.snapshot.authority_reference != f"team:{artifact.team_id}:user:{artifact.user_id}"
        or frozenset(lifecycle.snapshot.selected_scope_ids)
        != frozenset(f"board:{board_id}" for board_id in artifact.selected_board_ids)
        or lifecycle.snapshot.secret_reference != reference
    ):
        raise PermissionError("Miro reviewed artifact differs from active native approval")
    return artifact


def _load_enabled_aws(path: Path) -> AwsInstallationV1 | None:
    return _load_private_artifact(path, AwsInstallationV1, "AWS")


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


def _deny_provider_app_patch(*, target: KubernetesSecretTargetV1, merge_patch: bytes) -> None:
    """Refresh may read the reviewed app, never reconfigure the publisher credentials."""
    raise PermissionError("Provider app configuration is restricted to onboarding")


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
    discord = runtime_config.discord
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
        and discord is None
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
    telegram_transport_runtime: TelegramManagedActiveTransportV2 | None = None
    discord_gateway_provider: DiscordManagedGatewayBindingProviderV1 | None = None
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
            # This supervisor discovers and executes bindings serially. Attribute
            # discovery faults here; bound runner failures belong to its lifecycle.
            google_discovery = False

            def current_drive_approval() -> CurrentGoogleDriveApprovalV1 | None:
                return _load_current_or_fence_v1(
                    lambda: load_current_drive_approval_v1(
                        google_workspace, store=store, tenant_id=runtime_config.tenant_id
                    ),
                    store=store,
                    connector_installation_id=google_workspace.drive.connector_installation_id,
                    minimum_generation=google_workspace.drive.installation_generation,
                    fence_during_discovery=google_discovery,
                )

            def current_drive_configuration() -> GoogleDriveProviderFreeConfigV1 | None:
                approval = current_drive_approval()
                return approval.configuration if approval is not None else None

            def current_drive_policy() -> GoogleDrivePermissionPolicyV1 | None:
                approval = current_drive_approval()
                return approval.permission_policy if approval is not None else None

            google_provider = GoogleWorkspaceActivationBindingProviderV1(
                state=state,
                connect=connect,
                authority=google_workspace.gmail.authority,
                issuer=issuer,
                load_gmail=lambda: _load_current_or_fence_v1(
                    lambda: load_current_gmail_configuration_v1(
                        google_workspace.gmail,
                        store=store,
                        tenant_id=runtime_config.tenant_id,
                    ),
                    store=store,
                    connector_installation_id=(
                        google_workspace.gmail.gmail.connector_installation_id
                    ),
                    minimum_generation=google_workspace.gmail.gmail.installation_generation,
                    fence_during_discovery=google_discovery,
                ),
                load_calendar=lambda: _load_current_or_fence_v1(
                    lambda: load_current_calendar_configuration_v1(
                        google_workspace,
                        store=store,
                        tenant_id=runtime_config.tenant_id,
                    ),
                    store=store,
                    connector_installation_id=google_workspace.calendar.connector_installation_id,
                    minimum_generation=google_workspace.calendar.installation_generation,
                    fence_during_discovery=google_discovery,
                ),
                load_drive=current_drive_configuration,
                load_drive_policy=current_drive_policy,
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

            def google_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal google_discovery
                google_discovery = True
                try:
                    return google_provider()
                finally:
                    google_discovery = False

            providers.append(google_bindings)
        if jira is not None:
            client_secret = ""
            if jira.publisher_app is None and jira.byoc_broker is None:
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
                publisher_app = (
                    None
                    if selected.publisher_app is None
                    else JiraPublisherAppStoreV1(
                        selected.publisher_app,
                        tenant_id=runtime_config.tenant_id,
                        connector_installation_id=selected.connector_installation_id,
                        installation_generation=selected.installation_generation,
                        origin=runtime_config.origin,
                        store=store,
                        patch_secret=None,
                    )
                )
                oauth = (
                    JiraBrokerOAuthCoordinatorV1(
                        configuration=selected.byoc_broker,
                        credential=lambda: (
                            environment.get(
                                selected.byoc_broker.credential_reference.variable_name, ""
                            )
                            if selected.byoc_broker
                            else ""
                        ),
                        tenant_id=runtime_config.tenant_id,
                        connector_id=selected.connector_installation_id,
                        generation=selected.installation_generation,
                        origin=runtime_config.origin,
                        states=store.oauth_state_store(
                            source_key="jira",
                            connector_installation_id=selected.connector_installation_id,
                            installation_generation=selected.installation_generation,
                        ),
                        clock=clock,
                    )
                    if selected.byoc_broker is not None
                    else JiraOAuthCoordinatorV1(
                        public_base_url=runtime_config.origin,
                        client_id=selected.oauth_client_id,
                        resolve_client_secret=lambda: client_secret,
                        app_credentials=None if publisher_app is None else publisher_app.load,
                        states=store.oauth_state_store(
                            source_key="jira",
                            connector_installation_id=selected.connector_installation_id,
                            installation_generation=selected.installation_generation,
                        ),
                        clock=clock,
                    )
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
        if discord is not None:
            target = discord.target()
            discord_reference = SourceSecretReferenceV1(
                secret_id=(
                    f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
                )
            )

            def current_discord() -> CurrentDiscordSelectionV1 | None:
                return load_current_discord_selection_v1(
                    discord, store=store, tenant_id=runtime_config.tenant_id
                )

            def discord_token(selection: CurrentDiscordSelectionV1) -> SecretStr:
                if current_discord() != selection:
                    raise PermissionError("Discord selection changed before credential use")
                return resolve_discord_selection_credential_v1(
                    discord, selection, store=store, tenant_id=runtime_config.tenant_id
                )

            def discord_client(
                selection: CurrentDiscordSelectionV1,
                budget: int,
            ) -> DiscordOnboardingRestClientV1:
                return DiscordOnboardingRestClientV1(
                    discord_token(selection),
                    base_url=discord.api_base_url,
                    limits=discord.http_limits,
                    request_budget=budget,
                )

            backfill_days = _positive_integer(
                environment,
                "FYRALIS_DISCORD_BACKFILL_DAYS",
                default=90,
                maximum=365,
            )
            discord_generation: int | None = None

            def discord_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal discord_gateway_provider, discord_generation
                selection = current_discord()
                if selection is not None and (
                    discord_gateway_provider is None
                    or discord_generation != selection.authority.installation_generation
                ):
                    if discord_gateway_provider is not None:
                        discord_gateway_provider.close()
                    observed_at = clock.now()
                    discord_gateway_provider = DiscordManagedGatewayBindingProviderV1(
                        state=state,
                        connect=connect,
                        load_current=current_discord,
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.authority.connector_installation_id,
                            installation_generation=value.authority.installation_generation,
                        ),
                        resolve_token=discord_token,
                        new_client=discord_client,
                        credential_reference=discord_reference.secret_id,
                        objects=objects,
                        reader=objects,
                        broker=broker,
                        backfill_start=observed_at - timedelta(days=backfill_days),
                        backfill_end=observed_at,
                        owner_id=f"{owner_id}:discord",
                        limits=discord.http_limits,
                        api_base_url=discord.api_base_url,
                        now=clock.now,
                        confirm_projection=lambda selected: confirm_discord_selection_projection_v1(
                            discord, selected, store=store, tenant_id=runtime_config.tenant_id
                        ),
                    )
                    discord_generation = selection.authority.installation_generation
                return () if discord_gateway_provider is None else discord_gateway_provider()

            providers.append(
                _fenced_machine_provider_v1(
                    discord_bindings,
                    store=store,
                    connector_installation_id=discord.authority.connector_installation_id,
                    minimum_generation=discord.authority.installation_generation,
                )
            )
        if telegram is not None:
            telegram_transport_runtime = TelegramManagedActiveTransportV2(
                telegram, store=store, tenant_id=runtime_config.tenant_id, environment=environment
            )
            providers.append(
                TelegramActivationBindingProviderV1(
                    state=state,
                    load_enabled=telegram_transport_runtime.current_configuration,
                    load_lifecycle=lambda value: store.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    transport=telegram_transport_runtime,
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
                    slack_app = (
                        None
                        if slack_notion.slack_app is None
                        else SlackAppCredentialStoreV1(
                            slack_notion.slack_app,
                            tenant_id=runtime_config.tenant_id,
                            connector_installation_id=artifact.connector_installation_id,
                            installation_generation=artifact.installation_generation,
                            origin=runtime_config.origin,
                            store=store,
                            patch_secret=_deny_provider_app_patch,
                        )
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
                        slack_app=None if slack_app is None else slack_app.load,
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

            notion_provider: NotionActivationBindingProviderV1 | None = None
            notion_provider_key: tuple[str, int] | None = None
            notion_projection: Callable[[], None] | None = None

            def load_current_notion() -> NotionInstallationConfiguration | None:
                return load_current_notion_configuration_v1(
                    slack_notion, store=store, tenant_id=runtime_config.tenant_id
                )

            def notion_bindings() -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal notion_provider, notion_provider_key, notion_projection
                artifact = load_current_notion()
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
                if notion_provider is None or notion_provider_key != key:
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
                    resolver = VersionedSourceCredentialResolverV1(
                        mounted.resolve, versions, clock=clock
                    )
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
                        clock=clock,
                    )
                    app_credentials = (
                        None
                        if slack_notion.notion_app is None
                        else NotionAppCredentialStoreV1(
                            slack_notion.notion_app,
                            tenant_id=runtime_config.tenant_id,
                            connector_installation_id=artifact.connector_installation_id,
                            installation_generation=artifact.installation_generation,
                            origin=runtime_config.origin,
                            store=store,
                            patch_secret=InClusterKubernetesSecretPatchV1(),
                        )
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
                        notion_app=None if app_credentials is None else app_credentials.load,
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

                    def confirm_notion_projection() -> None:
                        if app_credentials is not None:
                            app_credentials.load()
                        resolver.confirm_pending(secret_reference)

                    notion_projection = confirm_notion_projection

                    def load_enabled() -> NotionInstallationConfiguration | None:
                        if (
                            store.latest_generation(
                                connector_installation_id=artifact.connector_installation_id,
                                minimum_generation=slack_notion.installation_generation,
                            )
                            != artifact.installation_generation
                        ):
                            return None
                        enabled = load_current_notion()
                        selected = notion_runtime_generation_v1(
                            slack_notion, artifact.installation_generation
                        )
                        approved = _load_enabled_notion(
                            selected.disabled_configuration_directory / "notion-installation.json"
                        )
                        if (
                            enabled != artifact
                            or not artifact.enabled
                            or approved is None
                            or approved.enabled
                            or approved.model_copy(update={"enabled": True}) != artifact
                        ):
                            raise PermissionError(
                                "Notion polling artifact differs from approved authority"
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
                            != artifact.expected_workspace_identity
                            or frozenset(current.snapshot.selected_scope_ids)
                            != frozenset(notion_configuration_scope_ids_v1(artifact))
                            or current.snapshot.secret_reference != secret_reference
                        ):
                            raise PermissionError(
                                "Notion credential generation is not currently active"
                            )
                        if app_credentials is not None:
                            app_credentials.load()
                        return manager.credential(force_refresh=force_refresh)

                    notion_provider = NotionActivationBindingProviderV1(
                        state=state,
                        authorities=PostgresNotionInstallationAuthorityStore(connect),
                        record_ingestion_authorization=(
                            NotionIngestionServiceAuthorizationIssuerV1(connect).issue
                        ),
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
                    notion_provider_key = key
                try:
                    if notion_projection is not None:
                        notion_projection()
                    bindings = notion_provider()
                except SourceCredentialProjectionPendingError:
                    # A mounted app/token projection can lag independently of other sources.
                    return ()
                except (
                    SourceAuthenticationError,
                    SourceOAuthCredentialRefreshError,
                    NotionAppConfigurationError,
                ):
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
                    replace(binding, confirm_credential_projection=notion_projection)
                    for binding in bindings
                )

            providers.append(notion_bindings)
        for fireflies in fireflies_configurations:
            _recovery, _disabled, _fireflies_path, _canary = fireflies.artifact_paths()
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
                configuration: FirefliesSourceOnboardingRuntimeConfigV1 = fireflies,
            ) -> FirefliesInstallationConfigV1 | None:
                return load_current_fireflies_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )

            providers.append(
                _fenced_machine_provider_v1(
                    FirefliesActivationBindingProviderV1(
                        state=state,
                        load_enabled=fireflies_enabled,
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.connector_installation_id,
                            installation_generation=value.installation_generation,
                        ),
                        resolve_credential=fireflies_credential,
                        transcript_custody=FirefliesTranscriptCustodyStoreV1(connect),
                        credential_reference=secret_reference.secret_id,
                        objects=objects,
                        broker=broker,
                        backfill_start=observed_at - timedelta(days=backfill_days),
                        backfill_end=observed_at,
                        owner_id=owner_id,
                        now=clock.now,
                    ),
                    store=store,
                    connector_installation_id=fireflies.connector_installation_id,
                    minimum_generation=fireflies.installation_generation,
                )
            )
        for grafana in grafana_configurations:
            _recovery, _disabled, _grafana_path, _canary = grafana.artifact_paths()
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
                configuration: GrafanaSourceOnboardingRuntimeConfigV1 = grafana,
            ) -> GrafanaInstallationConfigV1 | None:
                return load_current_grafana_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )

            providers.append(
                _fenced_machine_provider_v1(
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
                    ),
                    store=store,
                    connector_installation_id=grafana.connector_installation_id,
                    minimum_generation=grafana.installation_generation,
                )
            )
        if len(miro_configurations) > 1:
            raise ValueError("managed Miro polling supports exactly one configured team")
        for miro in miro_configurations:
            miro_provider: MiroActivationBindingProviderV1 | None = None
            miro_provider_key: tuple[str, int] | None = None
            miro_projection: Callable[[], None] | None = None

            def miro_bindings(
                configuration: MiroSourceOnboardingRuntimeConfigV1 = miro,
            ) -> Sequence[SourceAcquisitionBindingV1]:
                nonlocal miro_provider, miro_provider_key, miro_projection
                artifact = load_current_miro_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )
                if artifact is None:
                    return ()
                key = (artifact.connector_installation_id, artifact.installation_generation)
                versions = store.credential_version_store(
                    source_key="miro",
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=artifact.installation_generation,
                )
                if miro_provider is None or miro_provider_key != key:
                    target = configuration.target()
                    mounted = MountedKubernetesSourceCredentialResolverV1(
                        targets={"miro": target},
                        mount_roots={"miro": configuration.secret_mount_root},
                    )
                    resolver = VersionedSourceCredentialResolverV1(
                        mounted.resolve, versions, clock=clock
                    )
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
                        clock=clock,
                    )
                    secret_reference = SourceSecretReferenceV1(
                        secret_id=(
                            f"secret://kubernetes/{target.namespace}/"
                            f"{target.secret_name}/{target.secret_key}"
                        )
                    )

                    def load_enabled() -> MiroInstallationV1 | None:
                        if (
                            store.latest_generation(
                                connector_installation_id=artifact.connector_installation_id,
                                minimum_generation=configuration.installation_generation,
                            )
                            != artifact.installation_generation
                        ):
                            return None
                        enabled = load_current_miro_configuration_v1(
                            configuration, store=store, tenant_id=runtime_config.tenant_id
                        )
                        if enabled is not None and enabled != artifact:
                            raise PermissionError(
                                "Miro polling artifact differs from approved authority"
                            )
                        return enabled

                    def require_current() -> None:
                        if load_enabled() is None:
                            raise PermissionError(
                                "Miro credential generation is not currently active"
                            )

                    app_credentials = (
                        None
                        if configuration.oauth_app is None
                        else MiroAppCredentialStoreV1(
                            configuration.oauth_app,
                            tenant_id=runtime_config.tenant_id,
                            source_instance_id=configuration.source_instance_id,
                            connector_installation_id=artifact.connector_installation_id,
                            installation_generation=artifact.installation_generation,
                            origin=runtime_config.origin,
                            store=store,
                            patch_secret=InClusterKubernetesSecretPatchV1(),
                        )
                    )

                    def legacy_miro_client_secret() -> str:
                        reference = configuration.oauth_client_secret_reference
                        if reference is None:
                            raise MiroAppConfigurationError(
                                "Miro app credentials are unavailable. Complete app setup."
                            )
                        return _required(environment, reference.variable_name)

                    oauth = MiroOAuthCoordinatorV1(
                        public_base_url=runtime_config.origin,
                        client_id=configuration.oauth_client_id,
                        resolve_client_secret=None
                        if app_credentials is not None
                        else legacy_miro_client_secret,
                        app_credentials=None if app_credentials is None else app_credentials.load,
                        states=store.oauth_state_store(
                            source_key="miro",
                            connector_installation_id=artifact.connector_installation_id,
                            installation_generation=artifact.installation_generation,
                        ),
                        clock=clock,
                        validate_current=require_current,
                        expected_team_id=artifact.team_id,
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

                    def current_credential(
                        *, force_refresh: bool = False
                    ) -> SourceRuntimeCredentialV1:
                        require_current()
                        if app_credentials is not None:
                            app_credentials.load()
                        credential = manager.credential(force_refresh=force_refresh)
                        require_current()
                        return credential

                    def confirm_miro_projection() -> None:
                        require_current()
                        if app_credentials is not None:
                            app_credentials.load()
                        resolver.confirm_pending(secret_reference)

                    miro_projection = confirm_miro_projection
                    miro_provider = MiroActivationBindingProviderV1(
                        connect=connect,
                        load_enabled=load_enabled,
                        load_lifecycle=lambda value: store.load(
                            connector_installation_id=value.connector_installation_id,
                            installation_generation=value.installation_generation,
                        ),
                        resolve_credential=current_credential,
                        refresh_credential=lambda: current_credential(force_refresh=True),
                        objects=objects,
                        reader=objects,
                        broker=broker,
                        run_id=configuration.run_id,
                        now=clock.now,
                    )
                    miro_provider_key = key
                try:
                    if miro_projection is not None:
                        miro_projection()
                    bindings = miro_provider()
                except SourceCredentialProjectionPendingError:
                    return ()
                except (
                    SourceAuthenticationError,
                    SourceOAuthCredentialRefreshError,
                    MiroAppConfigurationError,
                ) as error:
                    if (
                        isinstance(error, SourceOAuthCredentialRefreshError)
                        and versions.active() is not None
                    ):
                        # A rival's live refresh lease is not a terminal source failure.
                        return ()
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
                    replace(binding, confirm_credential_projection=miro_projection)
                    for binding in bindings
                )

            providers.append(miro_bindings)
        for figma in figma_configurations:
            _recovery, _disabled, _figma_path, _canary = figma.artifact_paths()
            target = figma.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"figma": target},
                mount_roots={"figma": figma.secret_mount_root},
            )

            def load_figma(
                configuration: FigmaSourceOnboardingRuntimeConfigV1 = figma,
            ) -> FigmaAuthorityV1 | None:
                return load_current_figma_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )

            def resolve_figma(
                reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
            ) -> SecretStr:
                return resolver.resolve(SourceSecretReferenceV1(secret_id=reference))

            providers.append(
                _fenced_machine_provider_v1(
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
                    ),
                    store=store,
                    connector_installation_id=figma.connector_installation_id,
                    minimum_generation=figma.installation_generation,
                )
            )
        for ashby in ashby_configurations:
            target = ashby.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"ashby": target},
                mount_roots={"ashby": ashby.secret_mount_root},
            )

            def load_ashby(
                configuration: AshbySourceOnboardingRuntimeConfigV1 = ashby,
            ) -> AshbyAuthorityV1 | None:
                value = load_current_hr_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )
                if value is not None and not isinstance(value, AshbyAuthorityV1):
                    raise TypeError("Ashby loader returned another source")
                return value

            def resolve_ashby(
                reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
                configuration: AshbySourceOnboardingRuntimeConfigV1 = ashby,
            ) -> SecretStr:
                current = load_current_hr_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )
                if current is None:
                    raise PermissionError("Ashby credential lacks current reviewed authority")
                versions = store.credential_version_store(
                    source_key="ashby",
                    connector_installation_id=current.connector_installation_id,
                    installation_generation=current.installation_generation,
                )
                credential = VersionedSourceCredentialResolverV1(
                    resolver.resolve,
                    versions,
                    clock=clock,
                ).resolve(SourceSecretReferenceV1(secret_id=reference))
                if (
                    load_current_hr_configuration_v1(
                        configuration, store=store, tenant_id=runtime_config.tenant_id
                    )
                    != current
                ):
                    raise PermissionError("Ashby approval changed during credential confirmation")
                return credential

            providers.append(
                _fenced_machine_provider_v1(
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
                    ),
                    store=store,
                    connector_installation_id=ashby.connector_installation_id,
                    minimum_generation=ashby.installation_generation,
                )
            )
        for hibob in hibob_configurations:
            target = hibob.target()
            mounted = MountedKubernetesSourceCredentialResolverV1(
                targets={"hibob": target},
                mount_roots={"hibob": hibob.secret_mount_root},
            )
            expected_reference = (
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )

            def load_hibob(
                configuration: HiBobSourceOnboardingRuntimeConfigV1 = hibob,
            ) -> HiBobInstallationV1 | None:
                value = load_current_hr_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )
                if value is not None and not isinstance(value, HiBobInstallationV1):
                    raise TypeError("HiBob loader returned another source")
                return value

            def resolve_hibob(
                _reference: str,
                resolver: MountedKubernetesSourceCredentialResolverV1 = mounted,
                secret_reference: str = expected_reference,
                configuration: HiBobSourceOnboardingRuntimeConfigV1 = hibob,
            ) -> SecretStr:
                current = load_current_hr_configuration_v1(
                    configuration, store=store, tenant_id=runtime_config.tenant_id
                )
                if current is None or current.credential_reference != _reference:
                    raise PermissionError("HiBob credential lacks current reviewed authority")
                versions = store.credential_version_store(
                    source_key="hibob",
                    connector_installation_id=current.connector_installation_id,
                    installation_generation=current.installation_generation,
                )
                credential = VersionedSourceCredentialResolverV1(
                    resolver.resolve,
                    versions,
                    clock=clock,
                ).resolve(SourceSecretReferenceV1(secret_id=secret_reference))
                if (
                    load_current_hr_configuration_v1(
                        configuration, store=store, tenant_id=runtime_config.tenant_id
                    )
                    != current
                ):
                    raise PermissionError("HiBob approval changed during credential confirmation")
                return credential

            providers.append(
                _fenced_machine_provider_v1(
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
                    ),
                    store=store,
                    connector_installation_id=hibob.connector_installation_id,
                    minimum_generation=hibob.installation_generation,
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
        if discord_gateway_provider is not None:
            discord_gateway_provider.close()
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
        if discord_gateway_provider is not None:
            discord_gateway_provider.close()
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
