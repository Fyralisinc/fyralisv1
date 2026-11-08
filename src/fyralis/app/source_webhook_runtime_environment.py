"""Production webhook composition for activated native sources."""

from __future__ import annotations

import socket
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg

from fyralis.app.commands import RuntimeRole
from fyralis.app.settings import load_role_settings
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_github_webhook import GitHubWebhookWakeHandlerV1
from fyralis.app.source_onboarding_credential_custody import (
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import _load_enabled_github, _positive_integer
from fyralis.app.webhook_ingress import (
    WebhookIngressV1,
    WebhookRouteBindingV1,
    build_webhook_ingress_server_v1,
)
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import PostgresAcquisitionState


def compose_environment_source_webhook_role_process(
    environment: Mapping[str, str],
    *,
    now: Callable[[], datetime],
    shutdown_requested: Callable[[], bool],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Bind the stable ingress only to an activated GitHub installation generation."""

    settings = load_role_settings(RuntimeRole.WEBHOOK_API, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    config_path = Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    runtime = load_source_onboarding_runtime_config_v1(config_path)
    github = runtime.github
    if github is None:
        raise ValueError("webhook ingress requires a configured supported webhook source")
    database_url = _required(environment, "FYRALIS_DATABASE_URL")
    connect_timeout = _positive_integer(
        environment,
        "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
        default=10,
        maximum=120,
    )

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=connect_timeout)

    enabled_path = github.activation_directory / "github-installation.json"
    target = github.webhook_target()
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"github_webhook": target},
        mount_roots={"github_webhook": github.webhook_mount_root},
    )

    def load_authority():  # type: ignore[no-untyped-def]
        authority = _load_enabled_github(enabled_path)
        if authority is None:
            raise ValueError("GitHub webhook authority is unavailable")
        return authority

    handler = GitHubWebhookWakeHandlerV1(
        state=PostgresAcquisitionState(connect),
        load_authority=load_authority,
        resolve_webhook_secret=lambda authority: resolver.resolve(
            SourceSecretReferenceV1(secret_id=authority.webhook_secret_reference.secret_id)
        ),
        credential_reference=github.authority.credential_private_key_reference.secret_id,
        now=now,
    )
    application = WebhookIngressV1(
        (WebhookRouteBindingV1("/webhooks/github", handler),)
    )
    host = environment.get("FYRALIS_WEBHOOK_LISTEN_HOST", "0.0.0.0")
    port = _port(environment.get("FYRALIS_WEBHOOK_LISTEN_PORT", "8788"))
    server = build_webhook_ingress_server_v1(
        application,
        host=host,
        port=port,
        allow_non_loopback=True,
    )
    server.timeout = 0.5
    return compose_ingestion_role_process(
        RuntimeRole.WEBHOOK_API,
        environment,
        process_one=server.handle_request,
        shutdown_requested=shutdown_requested,
        idle_wait=lambda: None,
        readiness=readiness,
        close=server.server_close,
    )


def _required(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name)
    if value is None or not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty canonical value")
    return value


def _port(value: str) -> int:
    if (
        not value.isascii()
        or not value.isdecimal()
        or str(int(value)) != value
    ):
        raise ValueError("webhook listen port must be a canonical integer")
    port = int(value)
    if not 1 <= port <= 65_535:
        raise ValueError("webhook listen port is outside its production bound")
    return port


def compose_environment_source_webhook_probe_process(
    environment: Mapping[str, str],
) -> RoleProcess:
    """Probe the running listener without constructing a competing HTTP server."""

    settings = load_role_settings(RuntimeRole.WEBHOOK_API, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    port = _port(environment.get("FYRALIS_WEBHOOK_LISTEN_PORT", "8788"))

    def listener_ready() -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            return False

    return compose_ingestion_role_process(
        RuntimeRole.WEBHOOK_API,
        environment,
        process_one=lambda: None,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=listener_ready,
    )


__all__ = [
    "compose_environment_source_webhook_probe_process",
    "compose_environment_source_webhook_role_process",
]
