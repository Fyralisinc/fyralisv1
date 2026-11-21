from __future__ import annotations

import socket
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.app.source_onboarding_machine_runtime import (
    AshbySourceOnboardingRuntimeConfigV1,
    FigmaSourceOnboardingRuntimeConfigV1,
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
    HiBobSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_slack_notion_runtime import SlackNotionTokenTargetV1
from fyralis.app.source_webhook_runtime_environment import (
    compose_environment_source_webhook_probe_process,
    compose_environment_source_webhook_role_process,
)
from fyralis.app.webhook_ingress import WebhookIngressResponseV1
from fyralis.app.worker import ProbeKind


def _environment() -> dict[str, str]:
    return {
        "FYRALIS_ROLE": RuntimeRole.WEBHOOK_API.value,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
        "FYRALIS_DATABASE_URL": "postgresql://synthetic.invalid/fyralis",
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/etc/fyralis/source-onboarding/config.json",
        "FYRALIS_WEBHOOK_LISTEN_HOST": "0.0.0.0",
        "FYRALIS_WEBHOOK_LISTEN_PORT": "8788",
    }


def test_composes_exact_github_route_with_lifecycle_and_raw_custody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = KubernetesSecretTargetV1(
        namespace="fyralis",
        secret_name="github-webhook",
        secret_key="webhook-secret",
    )
    authority = SimpleNamespace(
        credential_private_key_reference=SimpleNamespace(
            secret_id="secret://kubernetes/fyralis/github-private/private-key.pem"
        )
    )
    github = SimpleNamespace(
        activation_directory=Path("/var/lib/fyralis/source-onboarding/github"),
        webhook_mount_root=Path("/var/run/secrets/fyralis/github-webhook"),
        authority=authority,
        policy=None,
        private_key_target=lambda: KubernetesSecretTargetV1(
            namespace="fyralis", secret_name="github-private", secret_key="private-key.pem"),
        _reference=lambda value: (
            f"secret://kubernetes/{value.namespace}/{value.secret_name}/{value.secret_key}"),
        webhook_target=lambda: target,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            github=github, machine_sources=(), tenant_id="tenant-atlas"
        ),
    )
    observed: dict[str, Any] = {}

    class Handler:
        def __init__(self, **values: Any) -> None:
            observed["handler"] = values

        def __call__(self, request: object) -> None:
            observed["request"] = request

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.GitHubWebhookWakeHandlerV1",
        Handler,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._object_configuration",
        lambda environment: object(),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._kafka_configuration",
        lambda environment: object(),
    )

    class Transport:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def close(self) -> None:
            pass

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.S3RawObjectStore", Transport
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.KafkaConfirmedPublisher", Transport
    )

    class Server:
        timeout: float | None = None

        def handle_request(self) -> None:
            observed["handled"] = True

        def server_close(self) -> None:
            observed["closed"] = True

    server = Server()

    def build(application: object, **values: object) -> Server:
        observed["application"] = application
        observed["server"] = values
        return server

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1",
        build,
    )
    process = compose_environment_source_webhook_role_process(
        _environment(),
        now=lambda: datetime(2026, 11, 8, tzinfo=UTC),
        shutdown_requested=lambda: True,
        readiness=lambda: True,
    )

    assert process.settings.execution_enabled is True
    assert process.runtime is not None
    assert observed["server"] == {
        "host": "0.0.0.0",
        "port": 8788,
        "allow_non_loopback": True,
    }
    assert server.timeout == 0.5
    assert observed["handler"]["credential_reference"] == (
        "secret://kubernetes/fyralis/github-private/private-key.pem"
    )
    assert isinstance(observed["handler"]["objects"], Transport)
    assert isinstance(observed["handler"]["broker"], Transport)
    process.close()
    assert observed["closed"] is True


@pytest.mark.parametrize("port", ("0", "65536", "08788", "not-a-port"))
def test_rejects_invalid_listen_port_before_binding(
    monkeypatch: pytest.MonkeyPatch,
    port: str,
) -> None:
    target = KubernetesSecretTargetV1(
        namespace="fyralis", secret_name="github-webhook", secret_key="webhook-secret"
    )
    github = SimpleNamespace(
        activation_directory=Path("/var/lib/fyralis/source-onboarding/github"),
        webhook_mount_root=Path("/var/run/secrets/fyralis/github-webhook"),
        authority=SimpleNamespace(
            credential_private_key_reference=SimpleNamespace(secret_id="secret://github/private")
        ),
        webhook_target=lambda: target,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            github=github, machine_sources=(), tenant_id="tenant-atlas"
        ),
    )
    environment = _environment()
    environment["FYRALIS_WEBHOOK_LISTEN_PORT"] = port

    with pytest.raises(ValueError, match="listen port"):
        compose_environment_source_webhook_role_process(
            environment,
            now=lambda: datetime(2026, 11, 8, tzinfo=UTC),
            shutdown_requested=lambda: True,
            readiness=lambda: True,
        )


def test_readiness_probe_checks_running_listener_without_rebinding() -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    environment = _environment()
    environment["FYRALIS_WEBHOOK_LISTEN_PORT"] = str(listener.getsockname()[1])
    process = compose_environment_source_webhook_probe_process(environment)
    try:
        assert process.probe(ProbeKind.READY).ok is True
    finally:
        listener.close()

    assert process.probe(ProbeKind.READY).ok is False


def test_composes_hibob_signed_wakeup_route_and_closes_transports(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    webhook_mount = (tmp_path / "hibob-webhook").resolve()
    webhook_mount.mkdir()
    config = HiBobSourceOnboardingRuntimeConfigV1(
        source_instance_id="hibob:test",
        connector_installation_id="hibob-test",
        installation_generation=3,
        canary_item_limit=4,
        secret_namespace="fyralis",
        secret_name="hibob-api",
        secret_mount_root=(tmp_path / "api").resolve(),
        artifact_directory=(tmp_path / "artifacts").resolve(),
        required_compartments=frozenset({"hr-private"}),
        native_credential_reference="secret-ref:hibob/token",
        run_id="canary",
        operator_id="operator-1",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="hibob-webhook",
        webhook_secret_mount_root=webhook_mount,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            tenant_id="tenant-test", github=None, machine_sources=(config,)
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._object_configuration",
        lambda environment: object(),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._kafka_configuration",
        lambda environment: object(),
    )
    events: list[str] = []
    observed: dict[str, Any] = {}

    class Objects:
        def __init__(self, configuration: object) -> None:
            events.append("objects-open")

        def close(self) -> None:
            events.append("objects-close")

    class Broker:
        def __init__(self, configuration: object, *, sasl_password: object) -> None:
            events.append("broker-open")

        def close(self) -> None:
            events.append("broker-close")

    class Handler:
        def __init__(self, **values: Any) -> None:
            observed["handler"] = values

        def __call__(self, request: object) -> None:
            observed["request"] = request

    class Server:
        timeout: float | None = None

        def handle_request(self) -> None:
            pass

        def server_close(self) -> None:
            events.append("server-close")

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.S3RawObjectStore", Objects
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.KafkaConfirmedPublisher", Broker
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.HiBobWebhookWakeHandlerV1", Handler
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1",
        lambda application, **values: Server(),
    )

    process = compose_environment_source_webhook_role_process(
        _environment(),
        now=lambda: datetime(2026, 11, 8, tzinfo=UTC),
        shutdown_requested=lambda: True,
        readiness=lambda: True,
    )

    assert observed["handler"]["state"].__class__.__name__ == "PostgresAcquisitionState"
    assert callable(observed["handler"]["load_lifecycle"])
    assert events == ["objects-open", "broker-open"]
    process.close()
    assert events == [
        "objects-open",
        "broker-open",
        "server-close",
        "broker-close",
        "objects-close",
    ]


def test_composes_ashby_signed_wakeup_route(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    webhook_mount = (tmp_path / "ashby-webhook").resolve()
    webhook_mount.mkdir()
    config = AshbySourceOnboardingRuntimeConfigV1(
        source_instance_id="ashby:test",
        connector_installation_id="ashby-test",
        installation_generation=3,
        canary_item_limit=4,
        secret_namespace="fyralis",
        secret_name="ashby-api",
        secret_mount_root=(tmp_path / "api").resolve(),
        artifact_directory=(tmp_path / "artifacts").resolve(),
        required_compartments=frozenset({"recruiting-private"}),
        operator_id="operator-1",
        cycle_id="0123456789abcdef0123456789abcdef",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="ashby-webhook",
        webhook_secret_mount_root=webhook_mount,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            tenant_id="tenant-test", github=None, machine_sources=(config,)
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._object_configuration",
        lambda environment: object(),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._kafka_configuration",
        lambda environment: object(),
    )
    observed: dict[str, Any] = {}

    class Closeable:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def close(self) -> None:
            pass

    class Handler:
        def __init__(self, **values: Any) -> None:
            observed["handler"] = values

        def __call__(self, request: object) -> None:
            pass

    class Server(Closeable):
        timeout: float | None = None

        def handle_request(self) -> None:
            pass

        def server_close(self) -> None:
            pass

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.S3RawObjectStore", Closeable
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.KafkaConfirmedPublisher", Closeable
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.AshbyWebhookWakeHandlerV1", Handler
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1",
        lambda application, **values: Server(),
    )

    process = compose_environment_source_webhook_role_process(
        _environment(),
        now=lambda: datetime(2026, 11, 8, tzinfo=UTC),
        shutdown_requested=lambda: True,
        readiness=lambda: True,
    )

    assert observed["handler"]["state"].__class__.__name__ == "PostgresAcquisitionState"
    assert callable(observed["handler"]["load_lifecycle"])
    assert observed["handler"]["resolve_signing_secret"]
    process.close()


def test_composes_figma_passcode_wakeup_route(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    webhook_mount = (tmp_path / "figma-webhook").resolve()
    webhook_mount.mkdir()
    config = FigmaSourceOnboardingRuntimeConfigV1(
        source_instance_id="figma:test",
        connector_installation_id="figma-test",
        installation_generation=3,
        canary_item_limit=4,
        secret_namespace="fyralis",
        secret_name="figma-api",
        secret_mount_root=(tmp_path / "api").resolve(),
        artifact_directory=(tmp_path / "artifacts").resolve(),
        required_compartments=frozenset({"design"}),
        operator_id="operator-1",
        cycle_id="0123456789abcdef0123456789abcdef",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="figma-webhook",
        webhook_secret_mount_root=webhook_mount,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            tenant_id="tenant-test", github=None, machine_sources=(config,)
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._object_configuration",
        lambda environment: object(),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._kafka_configuration",
        lambda environment: object(),
    )
    observed: dict[str, Any] = {}

    class Closeable:
        def __init__(self, *_args: object, **_kwargs: object) -> None:
            pass

        def close(self) -> None:
            pass

    class Handler:
        def __init__(self, **values: Any) -> None:
            observed["handler"] = values

        def __call__(self, request: object) -> None:
            pass

    class Server(Closeable):
        timeout: float | None = None

        def handle_request(self) -> None:
            pass

        def server_close(self) -> None:
            pass

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.S3RawObjectStore", Closeable
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.KafkaConfirmedPublisher", Closeable
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.FigmaWebhookWakeHandlerV1", Handler
    )
    loaded: list[object] = []
    for name in (
        "load_current_figma_configuration_v1", "load_current_prepared_figma_configuration_v1"
    ):
        monkeypatch.setattr(
            "fyralis.app.source_webhook_runtime_environment." + name,
            lambda selected, **_kwargs: loaded.append(selected),
        )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1",
        lambda application, **values: Server(),
    )

    process = compose_environment_source_webhook_role_process(
        _environment(),
        now=lambda: datetime(2026, 11, 14, tzinfo=UTC),
        shutdown_requested=lambda: True,
        readiness=lambda: True,
    )

    assert observed["handler"]["state"].__class__.__name__ == "PostgresAcquisitionState"
    assert observed["handler"]["load_enabled_authority"]
    assert observed["handler"]["load_prepared_authority"]
    assert observed["handler"]["load_lifecycle"]
    assert observed["handler"]["resolve_passcode"]
    observed["handler"]["load_enabled_authority"]()
    observed["handler"]["load_prepared_authority"]()
    assert loaded == [config, config]
    process.close()


def test_composes_fireflies_custody_route_and_closes_transports(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    webhook_mount = (tmp_path / "webhook").resolve()
    webhook_mount.mkdir()
    config = FirefliesSourceOnboardingRuntimeConfigV1(
        source_instance_id="fireflies:test",
        connector_installation_id="fireflies-test",
        installation_generation=3,
        canary_item_limit=4,
        secret_namespace="fyralis",
        secret_name="fireflies-api",
        secret_mount_root=(tmp_path / "api").resolve(),
        artifact_directory=(tmp_path / "artifacts").resolve(),
        credential_variable_name="FIREFLIES_API_KEY",
        webhook_signing_secret_variable_name="FIREFLIES_WEBHOOK_SIGNING_SECRET",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="fireflies-webhook",
        webhook_secret_mount_root=webhook_mount,
    )
    grafana_webhook_mount = (tmp_path / "grafana-webhook").resolve()
    grafana_webhook_mount.mkdir()
    grafana = GrafanaSourceOnboardingRuntimeConfigV1(
        source_instance_id="grafana:test",
        connector_installation_id="grafana-test",
        installation_generation=3,
        canary_item_limit=4,
        secret_namespace="fyralis",
        secret_name="grafana-api",
        secret_mount_root=(tmp_path / "grafana-api").resolve(),
        artifact_directory=(tmp_path / "grafana-artifacts").resolve(),
        credential_variable_name="GRAFANA_TOKEN",
        webhook_signing_secret_variable_name="GRAFANA_WEBHOOK_SIGNING_SECRET",
        webhook_secret_namespace="fyralis",
        webhook_secret_name="grafana-webhook",
        webhook_secret_mount_root=grafana_webhook_mount,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            tenant_id="tenant-test", github=None, machine_sources=(config, grafana)
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._object_configuration",
        lambda environment: object(),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._kafka_configuration",
        lambda environment: object(),
    )
    events: list[str] = []

    class Objects:
        def __init__(self, configuration: object) -> None:
            events.append("objects-open")

        def close(self) -> None:
            events.append("objects-close")

    class Broker:
        def __init__(self, configuration: object, *, sasl_password: object) -> None:
            events.append("broker-open")

        def close(self) -> None:
            events.append("broker-close")

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.S3RawObjectStore", Objects
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.KafkaConfirmedPublisher", Broker
    )
    observed: dict[str, Any] = {}

    class Handler:
        def __init__(self, **values: Any) -> None:
            observed["handler"] = values

        def __call__(self, request: object) -> None:
            return None

    class GrafanaHandler:
        def __init__(self, **values: Any) -> None:
            observed["grafana_handler"] = values

        def __call__(self, request: object) -> None:
            return None

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.FirefliesWebhookCustodyHandlerV1",
        Handler,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.GrafanaWebhookCustodyHandlerV1",
        GrafanaHandler,
    )

    class Server:
        timeout: float | None = None

        def handle_request(self) -> None:
            return None

        def server_close(self) -> None:
            events.append("server-close")

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1",
        lambda *args, **values: Server(),
    )
    process = compose_environment_source_webhook_role_process(
        _environment(),
        now=lambda: datetime(2026, 11, 8, tzinfo=UTC),
        shutdown_requested=lambda: True,
        readiness=lambda: True,
    )

    assert observed["handler"]["objects"].__class__ is Objects
    assert observed["handler"]["broker"].__class__ is Broker
    assert callable(observed["handler"]["load_lifecycle"])
    assert callable(observed["grafana_handler"]["load_lifecycle"])
    process.close()
    assert events == [
        "objects-open",
        "broker-open",
        "server-close",
        "broker-close",
        "objects-close",
    ]


@pytest.mark.parametrize("notion_enabled", [False, True])
def test_composes_slack_signed_event_route_with_mounted_app_secret(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    notion_enabled: bool,
) -> None:
    signing_mount = (tmp_path / "slack-signing").resolve()
    signing_mount.mkdir()
    slack_notion = SimpleNamespace(
        notion_webhook=object() if notion_enabled else None,
        activation_directory=(tmp_path / "active").resolve(),
        slack_signing_secret=SlackNotionTokenTargetV1(
            secret_namespace="fyralis",
            secret_name="slack-signing",
            secret_key="signing-secret",
            secret_mount_root=signing_mount,
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(
            tenant_id="tenant-test",
            origin="https://callbacks.example.test",
            github=None,
            machine_sources=(),
            slack_notion=slack_notion,
        ),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._object_configuration",
        lambda environment: object(),
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment._kafka_configuration",
        lambda environment: object(),
    )
    events: list[str] = []

    class Objects:
        def __init__(self, configuration: object) -> None:
            events.append("objects-open")

        def close(self) -> None:
            events.append("objects-close")

    class Broker:
        def __init__(self, configuration: object, *, sasl_password: object) -> None:
            events.append("broker-open")

        def close(self) -> None:
            events.append("broker-close")

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.S3RawObjectStore", Objects
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.KafkaConfirmedPublisher", Broker
    )
    observed: dict[str, Any] = {}

    class Handler:
        def __init__(self, **values: Any) -> None:
            observed.update(values)

        def __call__(self, request: object) -> None:
            return None

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.SlackWebhookCustodyHandlerV1",
        Handler,
    )

    class Server:
        timeout: float | None = None

        def handle_request(self) -> None:
            return None

        def server_close(self) -> None:
            events.append("server-close")

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1",
        lambda *args, **values: Server(),
    )

    def notion_factory(**values):
        assert notion_enabled
        observed["notion"] = values
        return SimpleNamespace(
            handle=lambda request: WebhookIngressResponseV1(status=200, headers={}, body=b"")
        )

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.compose_notion_webhook_runtime_v1",
        notion_factory,
    )

    def build(application, **values):
        observed["application"] = application
        return Server()

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.build_webhook_ingress_server_v1", build
    )

    process = compose_environment_source_webhook_role_process(
        _environment(),
        now=lambda: datetime(2026, 11, 8, tzinfo=UTC),
        shutdown_requested=lambda: True,
        readiness=lambda: True,
    )

    if notion_enabled:
        assert observed["notion"]["configuration"] is slack_notion
        assert observed["notion"]["tenant_id"] == "tenant-test"
        assert observed["notion"]["objects"].__class__ is Objects
        with pytest.raises(PermissionError):
            observed["notion"]["require_operator"]()
        assert observed["application"].handle(
            "POST", "/webhooks/notion/setup/nonce", {}, b"{}"
        ).status == 200
    else:
        assert "notion" not in observed
        assert observed["application"].handle(
            "POST", "/webhooks/notion/setup/nonce", {}, b"{}"
        ).status == 404
    assert observed["objects"].__class__ is Objects
    assert observed["broker"].__class__ is Broker
    assert callable(observed["load_lifecycle"])
    connection = SimpleNamespace(closed=False)

    def close_connection() -> None:
        connection.closed = True

    connection.close = close_connection
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.psycopg.connect",
        lambda *args, **kwargs: connection,
    )

    def reject_binding(*args, **kwargs):
        raise RuntimeError("synthetic tenant binding failure")

    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.bind_tenant_session", reject_binding
    )
    with pytest.raises(RuntimeError, match="tenant binding failure"):
        observed["load_lifecycle"](
            SimpleNamespace(connector_installation_id="slack-synthetic", installation_generation=3)
        )
    assert connection.closed
    process.close()
    assert events == [
        "objects-open",
        "broker-open",
        "server-close",
        "broker-close",
        "objects-close",
    ]
