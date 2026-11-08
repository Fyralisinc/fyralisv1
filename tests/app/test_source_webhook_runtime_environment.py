from __future__ import annotations

import socket
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.app.source_webhook_runtime_environment import (
    compose_environment_source_webhook_probe_process,
    compose_environment_source_webhook_role_process,
)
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


def test_composes_exact_github_route_without_provider_or_raw_credentials(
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
        webhook_target=lambda: target,
    )
    monkeypatch.setattr(
        "fyralis.app.source_webhook_runtime_environment.load_source_onboarding_runtime_config_v1",
        lambda path: SimpleNamespace(github=github),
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
        lambda path: SimpleNamespace(github=github),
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
