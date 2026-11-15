from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from fyralis.app.commands import RuntimeRole
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_poll_runtime_environment import (
    _load_enabled_ashby,
    _load_enabled_aws,
    _load_enabled_figma,
    _load_enabled_fireflies,
    _load_enabled_github,
    _load_enabled_grafana,
    _load_enabled_hibob,
    _load_enabled_jira,
    _load_enabled_miro,
    _load_enabled_notion,
    _load_enabled_slack,
    _load_enabled_telegram,
    compose_environment_source_poll_role_process,
)
from fyralis.app.worker import ProbeKind
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.foundation import SystemClock
from tests.app.test_source_activation_ashby import _authority as _ashby_artifact
from tests.app.test_source_activation_aws import _authority as _aws_artifact
from tests.app.test_source_activation_figma import _authority as _figma_artifact
from tests.app.test_source_activation_fireflies import _configuration as _fireflies_artifact
from tests.app.test_source_activation_github import _artifact as _github_artifact
from tests.app.test_source_activation_grafana import _configuration as _grafana_artifact
from tests.app.test_source_activation_hibob import _authority as _hibob_artifact
from tests.app.test_source_activation_jira import _artifact
from tests.app.test_source_activation_miro import _artifact as _miro_artifact
from tests.app.test_source_activation_notion import _artifact as _notion_artifact
from tests.app.test_source_activation_slack import _artifact as _slack_artifact
from tests.app.test_source_onboarding_runtime import _config
from tests.connectors.test_telegram_normalization import (
    _configuration as _telegram_artifact,
)


def _role_environment(*, enabled: bool) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": RuntimeRole.POLL_BACKFILL.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true" if enabled else "false",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "true" if enabled else "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "2",
    }


def test_github_composition_sizes_work_budget_from_pages_not_repository_count(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fyralis.app import source_poll_runtime_environment as runtime
    from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
    from fyralis.connectors.github import (
        GitHubCloudAcquisitionConfigV1,
        GitHubResourceClientV1,
        GitHubRuntimeCredentialV1,
    )
    from tests.app.test_source_onboarding_github_runtime import _config as github_config

    github = github_config(tmp_path)
    github = github.model_copy(
        update={
            "production_page_size": 10,
            "production_max_pages": 2,
            "authority": github.authority.model_copy(update={"allowed_repository_ids": (501,)}),
        }
    )
    artifact = github.authority.model_copy(update={"enabled": True})
    write_private_contract(github.activation_directory / "github-installation.json", artifact)
    config = SourceOnboardingRuntimeConfigV1(
        tenant_id=artifact.tenant_id, origin="https://fyralis.example", github=github
    )
    observed: dict[str, Any] = {}

    class Dependency:
        def __init__(self, *args, **kwargs):
            pass  # type: ignore[no-untyped-def]

        def close(self):
            pass  # type: ignore[no-untyped-def]

    class Provider:
        def __init__(self, **kwargs):
            observed.update(kwargs)  # type: ignore[no-untyped-def]

        def __call__(self):
            return ()  # type: ignore[no-untyped-def]

    class Supervisor:
        def __init__(self, provider, **kwargs):
            self.provider = provider  # type: ignore[no-untyped-def]
            observed["retryable_failure"] = kwargs["retryable_failure"]

        def process_once(self):
            self.provider()
            return 0  # type: ignore[no-untyped-def]

    for name in (
        "PostgresSourceConnectionStoreV1",
        "PostgresAcquisitionState",
        "S3RawObjectStore",
        "KafkaConfirmedPublisher",
        "MountedKubernetesSourceCredentialResolverV1",
        "PostgresGitHubInstallationAuthorityStore",
    ):
        monkeypatch.setattr(runtime, name, Dependency)
    monkeypatch.setattr(runtime, "load_source_onboarding_runtime_config_v1", lambda _: config)
    monkeypatch.setattr(runtime, "GitHubActivationBindingProviderV1", Provider)
    monkeypatch.setattr(runtime, "SourceActivationSupervisorV1", Supervisor)
    env = {
        **_role_environment(enabled=True),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/config.json",
        "FYRALIS_DATABASE_URL": "unused",
        "FYRALIS_ACQUISITION_OWNER_ID": "proof",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
        "FYRALIS_RAW_S3_BUCKET": "unused",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }
    calls = 0

    def stop() -> bool:
        nonlocal calls
        calls += 1
        return calls > 1

    process = compose_environment_source_poll_role_process(
        env,
        clock=SystemClock(),
        shutdown_requested=stop,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )
    process.run()
    assert process.runtime is not None and process.runtime.process_one() is None
    assert observed["max_resources"] == 20
    GitHubResourceClientV1(
        GitHubCloudAcquisitionConfigV1(
            authority=artifact,
            http_limits=github.http_limits,
            page_size=observed["page_size"],
            max_pages=observed["max_pages"],
            max_resources=observed["max_resources"],
            max_requests=observed["max_requests"],
        ),
        GitHubRuntimeCredentialV1(secret=SecretStr("synthetic")),
        current_authority=lambda: artifact,
    )


def test_disabled_poll_role_requires_no_provider_or_custody_configuration() -> None:
    process = compose_environment_source_poll_role_process(
        _role_environment(enabled=False),
        clock=SystemClock(),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "disabled"


def test_enabled_poll_role_fails_before_io_when_configuration_path_is_missing() -> None:
    with pytest.raises(ValueError, match="FYRALIS_SOURCE_ONBOARDING_CONFIG"):
        compose_environment_source_poll_role_process(
            _role_environment(enabled=True),
            clock=SystemClock(),
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )


def test_enabled_artifact_loader_requires_private_regular_exact_contract(
    tmp_path: Path,
) -> None:
    path = tmp_path / "jira-installation.json"
    approved_path = tmp_path / "approved-jira-installation.json"
    write_private_contract(path, _artifact())
    write_private_contract(approved_path, _artifact(enabled=False))

    assert _load_enabled_jira(path, approved_path=approved_path) == _artifact()
    path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_jira(path, approved_path=approved_path)
    assert _load_enabled_jira(tmp_path / "not-created.json", approved_path=approved_path) is None

    slack_path = tmp_path / "slack-installation.json"
    write_private_contract(slack_path, _slack_artifact())
    assert _load_enabled_slack(slack_path) == _slack_artifact()
    slack_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_slack(slack_path)

    notion_path = tmp_path / "notion-installation.json"
    write_private_contract(notion_path, _notion_artifact())
    assert _load_enabled_notion(notion_path) == _notion_artifact()
    notion_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_notion(notion_path)

    miro_path = tmp_path / "enabled.json"
    write_private_contract(miro_path, _miro_artifact())
    assert _load_enabled_miro(miro_path) == _miro_artifact()
    miro_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_miro(miro_path)

    hibob_path = tmp_path / "hibob-enabled.json"
    write_private_contract(hibob_path, _hibob_artifact())
    assert _load_enabled_hibob(hibob_path) == _hibob_artifact()
    hibob_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_hibob(hibob_path)

    aws_path = tmp_path / "aws-enabled.json"
    write_private_contract(aws_path, _aws_artifact())
    assert _load_enabled_aws(aws_path) == _aws_artifact()
    aws_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_aws(aws_path)

    ashby_path = tmp_path / "ashby-enabled.json"
    write_private_contract(ashby_path, _ashby_artifact())
    assert _load_enabled_ashby(ashby_path) == _ashby_artifact()
    ashby_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_ashby(ashby_path)

    figma_path = tmp_path / "figma-enabled.json"
    write_private_contract(figma_path, _figma_artifact())
    assert _load_enabled_figma(figma_path) == _figma_artifact()
    figma_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_figma(figma_path)

    github_path = tmp_path / "github-installation.json"
    write_private_contract(github_path, _github_artifact())
    assert _load_enabled_github(github_path) == _github_artifact()
    github_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_github(github_path)

    fireflies_path = tmp_path / "fireflies-enabled.json"
    write_private_contract(fireflies_path, _fireflies_artifact())
    assert _load_enabled_fireflies(fireflies_path) == _fireflies_artifact()
    fireflies_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_fireflies(fireflies_path)

    grafana_path = tmp_path / "grafana-enabled.json"
    write_private_contract(grafana_path, _grafana_artifact())
    assert _load_enabled_grafana(grafana_path) == _grafana_artifact()
    grafana_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_grafana(grafana_path)

    telegram_path = tmp_path / "telegram-enabled.json"
    write_private_contract(telegram_path, _telegram_artifact())
    assert _load_enabled_telegram(telegram_path) == _telegram_artifact()
    telegram_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_telegram(telegram_path)


@pytest.mark.parametrize(
    "change",
    [
        {"cloud_id": "cloud-substituted"},
        {"site_url": "https://other.atlassian.net"},
        {"expected_account_id": "account-substituted"},
        {"allowed_project_ids": frozenset({"10001"})},
        {"http_limits": SourceHttpLimitsV1(request_timeout_seconds=9)},
    ],
)
def test_jira_activation_configuration_mutation_rejects_then_explicit_restore_succeeds(
    tmp_path: Path, change: dict[str, object]
) -> None:
    active_path = tmp_path / "active-jira.json"
    approved_path = tmp_path / "approved-jira.json"
    approved = _artifact(enabled=False)
    write_private_contract(approved_path, approved)
    write_private_contract(active_path, _artifact().model_copy(update=change))
    with pytest.raises(ValueError, match="approved configuration"):
        _load_enabled_jira(active_path, approved_path=approved_path)
    active_path.unlink()
    write_private_contract(active_path, approved.model_copy(update={"enabled": True}))
    assert _load_enabled_jira(active_path, approved_path=approved_path) == _artifact()


def test_jira_approved_configuration_is_required_and_private(tmp_path: Path) -> None:
    active_path = tmp_path / "active-jira.json"
    approved_path = tmp_path / "approved-jira.json"
    write_private_contract(active_path, _artifact())
    with pytest.raises(ValueError, match="unavailable"):
        _load_enabled_jira(active_path, approved_path=approved_path)
    write_private_contract(approved_path, _artifact(enabled=False))
    approved_path.chmod(0o644)
    with pytest.raises(ValueError, match="not protected"):
        _load_enabled_jira(active_path, approved_path=approved_path)


def test_enabled_role_composes_jira_provider_with_durable_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from fyralis.app import source_poll_runtime_environment as runtime
    from fyralis.app.source_activation_jira import jira_activation_authority_v1
    from tests.app.test_source_activation_jira import _lifecycle

    values = _config(tmp_path)
    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(json.dumps(values))
    closed: list[str] = []
    observed: dict[str, Any] = {}

    class Store:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def load(self, **kwargs: object):
            return _lifecycle()

        def latest_generation(self, **kwargs: object) -> int:
            return 3

        def credential_version_store(self, **kwargs: object) -> object:
            return object()

        def oauth_state_store(self, **kwargs: object) -> object:
            return object()

    class Closeable:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def close(self) -> None:
            closed.append(type(self).__name__)

    class Resolver:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def resolve(self, reference: object) -> SecretStr:
            return SecretStr("bundle")

    class Manager:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def credential(self, *, force_refresh: bool = False) -> SourceRuntimeCredentialV1:
            return SourceRuntimeCredentialV1(secret=SecretStr("access-token"))

    class Provider:
        def __init__(self, **kwargs: object) -> None:
            observed.update(kwargs)

        def __call__(self) -> tuple[object, ...]:
            return ()

    class AuthorityStore:
        def __init__(self, connect: object) -> None:
            observed["authority_connect"] = connect

        def record(self, authority: object, *, recorded_at: object) -> None:
            observed["recorded_authority"] = (authority, recorded_at)

    class Supervisor:
        def __init__(self, provider: object, **kwargs: object) -> None:
            observed["provider"] = provider

        def process_once(self) -> int:
            return 0

    for name, value in {
        "PostgresSourceConnectionStoreV1": Store,
        "PostgresAcquisitionState": lambda connect: "state",
        "MountedKubernetesSourceCredentialResolverV1": Resolver,
        "VersionedSourceCredentialResolverV1": Resolver,
        "VersionedSourceCredentialStoreV1": Resolver,
        "KubernetesSourceCredentialStoreV1": Resolver,
        "InClusterKubernetesSecretPatchV1": Resolver,
        "JiraOAuthCoordinatorV1": Resolver,
        "JiraOAuthCredentialManagerV1": Manager,
        "S3RawObjectStore": Closeable,
        "KafkaConfirmedPublisher": Closeable,
        "JiraActivationBindingProviderV1": Provider,
        "PostgresJiraInstallationAuthorityStore": AuthorityStore,
        "SourceActivationSupervisorV1": Supervisor,
    }.items():
        monkeypatch.setattr(runtime, name, value)

    environment = {
        **_role_environment(enabled=True),
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
        "FYRALIS_DATABASE_URL": "postgresql://db/fyralis",
        "JIRA_OAUTH_CLIENT_SECRET": "client-secret",
        "FYRALIS_ACQUISITION_OWNER_ID": "poll-a",
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
    }
    process = compose_environment_source_poll_role_process(
        environment,
        clock=SystemClock(),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "ready"
    assert observed["owner_id"] == "poll-a"
    authority = jira_activation_authority_v1(_artifact())
    observed["record_authority"](authority, datetime(2026, 11, 8, tzinfo=UTC))
    assert observed["recorded_authority"] == (
        authority,
        datetime(2026, 11, 8, tzinfo=UTC),
    )
    assert callable(observed["authority_connect"])
    assert observed["state"] == "state"
    process.close()
    assert closed == ["Closeable", "Closeable"]


def test_enabled_role_composes_bounded_providers_with_mounted_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from fyralis.app import source_poll_runtime_environment as runtime

    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(
        json.dumps(
            {
                "tenant_id": "tenant-acme",
                "origin": "https://fyralis.example",
                "machine_raw_custody": {
                    "s3": {
                        "bucket": "fyralis-raw",
                        "region": "us-east-1",
                        "retention_class": "raw-30d",
                    },
                    "kafka": {
                        "bootstrap_servers": "kafka.internal:9093",
                        "client_id": "fyralis-machine-onboarding-v1",
                        "security_protocol": "SSL",
                    },
                },
                "machine_sources": [
                    {
                        "source_key": "figma",
                        "source_instance_id": "figma:acme",
                        "connector_installation_id": "figma-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "figma-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "figma-token"),
                        "artifact_directory": str(tmp_path / "figma-artifacts"),
                        "required_compartments": ["design"],
                        "operator_id": "operator-1",
                        "cycle_id": "0123456789abcdef0123456789abcdef",
                        "webhook_secret_namespace": "fyralis",
                        "webhook_secret_name": "figma-webhook",
                        "webhook_secret_mount_root": str(tmp_path / "figma-webhook"),
                    },
                    {
                        "source_key": "ashby",
                        "source_instance_id": "ashby:acme",
                        "connector_installation_id": "ashby-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "ashby-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "ashby-token"),
                        "artifact_directory": str(tmp_path / "ashby-artifacts"),
                        "required_compartments": ["recruiting-private"],
                        "operator_id": "operator-1",
                        "cycle_id": "0123456789abcdef0123456789abcdef",
                        "webhook_secret_namespace": "fyralis",
                        "webhook_secret_name": "ashby-webhook",
                        "webhook_secret_mount_root": str(tmp_path / "ashby-webhook"),
                    },
                    {
                        "source_key": "hibob",
                        "source_instance_id": "hibob:acme",
                        "connector_installation_id": "hibob-acme",
                        "installation_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "hibob-token",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "hibob-token"),
                        "artifact_directory": str(tmp_path / "hibob-artifacts"),
                        "required_compartments": ["hr-private"],
                        "native_credential_reference": "secret-ref:hibob/token",
                        "run_id": "production",
                        "operator_id": "operator-1",
                        "webhook_secret_namespace": "fyralis",
                        "webhook_secret_name": "hibob-webhook",
                        "webhook_secret_mount_root": str(tmp_path / "hibob-webhook"),
                    },
                    {
                        "source_key": "aws",
                        "source_instance_id": "aws:acme",
                        "connector_installation_id": "aws-acme",
                        "installation_generation": 2,
                        "canary_generation": 1,
                        "canary_item_limit": 10,
                        "secret_namespace": "fyralis",
                        "secret_name": "aws-bootstrap",
                        "secret_key": "credential",
                        "secret_mount_root": str(tmp_path / "aws-bootstrap"),
                        "artifact_directory": str(tmp_path / "aws-artifacts"),
                        "required_compartments": ["infra-private"],
                        "native_credential_reference": "secret-ref:aws/bootstrap",
                        "run_id": "production",
                        "workload_principal_arn": (
                            "arn:aws:iam::210987654321:role/FyralisWorkload"
                        ),
                        "external_id": "01234567-89ab-cdef-0123-456789abcdef",
                    },
                ],
            }
        )
    )
    observed: dict[str, Any] = {}
    owners: list[object] = []

    class Store:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def load(self, **_kwargs: object) -> None:
            return None

    class Closeable:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def close(self) -> None:
            pass

    class Resolver:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def resolve(self, _reference: object) -> SecretStr:
            return SecretStr("figma-token")

    class Provider:
        def __init__(self, **kwargs: object) -> None:
            observed.update(kwargs)
            owners.append(kwargs["owner_id"])

        def __call__(self) -> tuple[object, ...]:
            return ()

    class Supervisor:
        def __init__(self, provider: object, **kwargs: object) -> None:
            observed["provider"] = provider

        def process_once(self) -> int:
            return 0

    for name, value in {
        "PostgresSourceConnectionStoreV1": Store,
        "PostgresAcquisitionState": lambda connect: "state",
        "MountedKubernetesSourceCredentialResolverV1": Resolver,
        "S3RawObjectStore": Closeable,
        "KafkaConfirmedPublisher": Closeable,
        "FigmaActivationBindingProviderV1": Provider,
        "AshbyActivationBindingProviderV1": Provider,
        "HiBobActivationBindingProviderV1": Provider,
        "AwsActivationBindingProviderV1": Provider,
        "Boto3AwsSdkV1": lambda: object(),
        "SourceActivationSupervisorV1": Supervisor,
    }.items():
        monkeypatch.setattr(runtime, name, value)

    process = compose_environment_source_poll_role_process(
        {
            **_role_environment(enabled=True),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
            "FYRALIS_DATABASE_URL": "postgresql://db/fyralis",
            "FYRALIS_ACQUISITION_OWNER_ID": "poll-a",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
            "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        },
        clock=SystemClock(),
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
    )

    assert process.probe(ProbeKind.READY).status == "ready"
    assert owners == ["poll-a:figma", "poll-a:ashby", "poll-a:hibob", "poll-a:aws"]
    assert observed["state"] == "state"
    assert callable(observed["resolve_credential"])
    assert callable(observed["resolve_bootstrap"])
    process.close()
