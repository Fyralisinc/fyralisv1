"""Production webhook composition for activated native sources."""

from __future__ import annotations

import socket
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
from pydantic import SecretStr

from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.figma_authority import (
    load_current_figma_configuration_v1,
    load_current_prepared_figma_configuration_v1,
)
from fyralis.app.fireflies_current_authority import load_current_fireflies_configuration_v1
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.hr_source_authority import load_current_hr_configuration_v1
from fyralis.app.notion_webhook_runtime import compose_notion_webhook_runtime_v1
from fyralis.app.settings import load_role_settings
from fyralis.app.source_ashby_webhook import AshbyWebhookWakeHandlerV1
from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_figma_webhook import FigmaWebhookWakeHandlerV1
from fyralis.app.source_fireflies_webhook import FirefliesWebhookCustodyHandlerV1
from fyralis.app.source_github_webhook import GitHubWebhookWakeHandlerV1
from fyralis.app.source_grafana_webhook import GrafanaWebhookCustodyHandlerV1
from fyralis.app.source_hibob_webhook import HiBobWebhookWakeHandlerV1
from fyralis.app.source_onboarding_credential_custody import (
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_machine_runtime import (
    AshbySourceOnboardingRuntimeConfigV1,
    FigmaSourceOnboardingRuntimeConfigV1,
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
    HiBobSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_onboarding_slack_notion_runtime import (
    SlackNotionSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_poll_runtime_environment import (
    _kafka_configuration,
    _load_enabled_github,
    _object_configuration,
    _positive_integer,
    load_current_slack_configuration_v1,
)
from fyralis.app.source_slack_webhook import SlackWebhookCustodyHandlerV1
from fyralis.app.webhook_ingress import (
    WebhookIngressV1,
    WebhookRouteBindingV1,
    build_webhook_ingress_server_v1,
)
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import (
    KafkaConfirmedPublisher,
    PostgresAcquisitionState,
    PostgresGrafanaWebhookReplayGuard,
    S3RawObjectStore,
)


def compose_environment_source_webhook_role_process(
    environment: Mapping[str, str],
    *,
    now: Callable[[], datetime],
    shutdown_requested: Callable[[], bool],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Bind stable routes only to activated exact-generation source authority."""

    settings = load_role_settings(RuntimeRole.WEBHOOK_API, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    host = environment.get("FYRALIS_WEBHOOK_LISTEN_HOST", "0.0.0.0")
    port = _port(environment.get("FYRALIS_WEBHOOK_LISTEN_PORT", "8788"))

    config_path = Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    runtime = load_source_onboarding_runtime_config_v1(config_path)
    github = runtime.github
    slack_notion: SlackNotionSourceOnboardingRuntimeConfigV1 | None = getattr(
        runtime, "slack_notion", None
    )
    fireflies = tuple(
        item
        for item in runtime.machine_sources
        if isinstance(item, FirefliesSourceOnboardingRuntimeConfigV1)
    )
    ashby = tuple(
        item
        for item in runtime.machine_sources
        if isinstance(item, AshbySourceOnboardingRuntimeConfigV1)
    )
    grafana = tuple(
        item
        for item in runtime.machine_sources
        if isinstance(item, GrafanaSourceOnboardingRuntimeConfigV1)
    )
    hibob = tuple(
        item
        for item in runtime.machine_sources
        if isinstance(item, HiBobSourceOnboardingRuntimeConfigV1)
    )
    figma = tuple(
        item
        for item in runtime.machine_sources
        if isinstance(item, FigmaSourceOnboardingRuntimeConfigV1)
    )
    if (
        github is None
        and not ashby
        and not fireflies
        and not figma
        and not grafana
        and not hibob
        and slack_notion is None
    ):
        raise ValueError("webhook ingress requires a configured supported webhook source")
    bindings: list[WebhookRouteBindingV1] = []
    closeables: list[Callable[[], None]] = []
    objects: S3RawObjectStore | None = None
    broker: KafkaConfirmedPublisher | None = None

    def raw_transports() -> tuple[S3RawObjectStore, KafkaConfirmedPublisher]:
        nonlocal objects, broker
        if objects is not None and broker is not None:
            return objects, broker
        objects = S3RawObjectStore(_object_configuration(environment))
        try:
            broker = KafkaConfirmedPublisher(
                _kafka_configuration(environment),
                sasl_password=environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
            )
        except Exception:
            objects.close()
            objects = None
            raise
        closeables.extend((broker.close, objects.close))
        return objects, broker

    if ashby:
        if len(ashby) != 1:
            raise ValueError("webhook ingress supports one Ashby installation per tenant")
        ashby_config = ashby[0]
        target = ashby_config.webhook_target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"ashby_webhook": target},
            mount_roots={"ashby_webhook": ashby_config.webhook_secret_mount_root},
        )
        secret_reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect_ashby() -> psycopg.Connection[Any]:
            connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
            try:
                bind_tenant_session(connection, runtime.tenant_id)
            except BaseException:
                connection.close()
                raise
            return connection

        def load_ashby():  # type: ignore[no-untyped-def]
            authority = load_current_hr_configuration_v1(
                ashby_config, store=ashby_lifecycles, tenant_id=runtime.tenant_id
            )
            if authority is None:
                raise ValueError("Ashby webhook authority is unavailable")
            return authority

        ashby_lifecycles = PostgresSourceConnectionStoreV1(
            connect_ashby, tenant_id=runtime.tenant_id
        )

        raw_objects, raw_broker = raw_transports()
        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/ashby",
                AshbyWebhookWakeHandlerV1(
                    state=PostgresAcquisitionState(connect_ashby),
                    load_authority=load_ashby,
                    load_lifecycle=lambda value: ashby_lifecycles.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_signing_secret=lambda: resolver.resolve(secret_reference),
                    objects=raw_objects,
                    broker=raw_broker,
                    now=now,
                ),
            )
        )

    if figma:
        if len(figma) != 1:
            raise ValueError("webhook ingress supports one Figma installation per tenant")
        figma_config = figma[0]
        target = figma_config.webhook_target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"figma_webhook": target},
            mount_roots={"figma_webhook": figma_config.webhook_secret_mount_root},
        )
        secret_reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect_figma() -> psycopg.Connection[Any]:
            connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
            try:
                bind_tenant_session(connection, runtime.tenant_id)
            except BaseException:
                connection.close()
                raise
            return connection

        def resolve_figma_passcode(
            _reference: str,
            value: MountedKubernetesSourceCredentialResolverV1 = resolver,
            reference: SourceSecretReferenceV1 = secret_reference,
        ) -> SecretStr:
            return value.resolve(reference)

        def load_enabled_figma():  # type: ignore[no-untyped-def]
            authority = load_current_figma_configuration_v1(
                figma_config, store=figma_lifecycles, tenant_id=runtime.tenant_id
            )
            if authority is not None and not authority.webhook_ids:
                raise ValueError("Figma polling-only source has no provider webhook configuration")
            return authority

        def load_prepared_figma():  # type: ignore[no-untyped-def]
            return load_current_prepared_figma_configuration_v1(
                figma_config, store=figma_lifecycles, tenant_id=runtime.tenant_id
            )

        figma_lifecycles = PostgresSourceConnectionStoreV1(
            connect_figma, tenant_id=runtime.tenant_id
        )

        raw_objects, raw_broker = raw_transports()
        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/figma",
                FigmaWebhookWakeHandlerV1(
                    state=PostgresAcquisitionState(connect_figma),
                    load_enabled_authority=load_enabled_figma,
                    load_prepared_authority=load_prepared_figma,
                    load_lifecycle=lambda value: figma_lifecycles.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_passcode=resolve_figma_passcode,
                    objects=raw_objects,
                    broker=raw_broker,
                    now=now,
                ),
            )
        )
    if github is not None:
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect() -> psycopg.Connection[Any]:
            return psycopg.connect(database_url, connect_timeout=connect_timeout)

        target = github.webhook_target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"github_webhook": target},
            mount_roots={"github_webhook": github.webhook_mount_root},
        )

        def load_authority():  # type: ignore[no-untyped-def]
            selected = github
            if github.policy is not None:
                selected = github.for_generation(
                    github_lifecycles.latest_generation(
                        connector_installation_id=github.policy.connector_installation_id,
                        minimum_generation=github.policy.installation_generation,
                    )
                )
            authority = _load_enabled_github(
                selected.activation_directory / "github-installation.json"
            )
            if authority is None:
                raise ValueError("GitHub webhook authority is unavailable")
            return authority

        github_lifecycles = PostgresSourceConnectionStoreV1(connect, tenant_id=runtime.tenant_id)
        raw_objects, raw_broker = raw_transports()

        handler = GitHubWebhookWakeHandlerV1(
            state=PostgresAcquisitionState(connect),
            load_authority=load_authority,
            load_lifecycle=lambda value: github_lifecycles.load(
                connector_installation_id=value.connector_installation_id,
                installation_generation=value.installation_generation,
            ),
            resolve_webhook_secret=lambda authority: resolver.resolve(
                SourceSecretReferenceV1(secret_id=authority.webhook_secret_reference.secret_id)
            ),
            credential_reference=github._reference(github.private_key_target()),
            objects=raw_objects,
            broker=raw_broker,
            now=now,
        )
        bindings.append(WebhookRouteBindingV1("/webhooks/github", handler))

    if fireflies:
        if len(fireflies) != 1:
            raise ValueError("webhook ingress supports one Fireflies installation per tenant")
        fireflies_config = fireflies[0]
        target = fireflies_config.webhook_target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"fireflies_webhook": target},
            mount_roots={"fireflies_webhook": fireflies_config.webhook_secret_mount_root},
        )
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect_fireflies() -> psycopg.Connection[Any]:
            connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
            try:
                bind_tenant_session(connection, runtime.tenant_id)
            except BaseException:
                connection.close()
                raise
            return connection

        fireflies_lifecycles = PostgresSourceConnectionStoreV1(
            connect_fireflies, tenant_id=runtime.tenant_id
        )
        raw_objects, raw_broker = raw_transports()

        def load_fireflies():  # type: ignore[no-untyped-def]
            configuration = load_current_fireflies_configuration_v1(
                fireflies_config, store=fireflies_lifecycles, tenant_id=runtime.tenant_id
            )
            if configuration is None:
                raise ValueError("Fireflies webhook authority is unavailable")
            return configuration

        secret_reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )

        def resolve_fireflies_signing_secret(
            value: MountedKubernetesSourceCredentialResolverV1 = resolver,
            reference: SourceSecretReferenceV1 = secret_reference,
        ) -> SecretStr:
            return value.resolve(reference)

        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/fireflies",
                FirefliesWebhookCustodyHandlerV1(
                    load_configuration=load_fireflies,
                    load_lifecycle=lambda value: fireflies_lifecycles.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_signing_secret=resolve_fireflies_signing_secret,
                    objects=raw_objects,
                    broker=raw_broker,
                    now=now,
                ),
            )
        )

    if grafana:
        if len(grafana) != 1:
            raise ValueError("webhook ingress supports one Grafana installation per tenant")
        grafana_config = grafana[0]
        target = grafana_config.webhook_target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"grafana_webhook": target},
            mount_roots={"grafana_webhook": grafana_config.webhook_secret_mount_root},
        )
        secret_reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect_grafana() -> psycopg.Connection[Any]:
            connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
            try:
                bind_tenant_session(connection, runtime.tenant_id)
            except BaseException:
                connection.close()
                raise
            return connection

        def load_grafana():  # type: ignore[no-untyped-def]
            configuration = load_current_grafana_configuration_v1(
                grafana_config, store=grafana_lifecycles, tenant_id=runtime.tenant_id
            )
            if configuration is None:
                raise ValueError("Grafana webhook authority is unavailable")
            return configuration

        grafana_lifecycles = PostgresSourceConnectionStoreV1(
            connect_grafana, tenant_id=runtime.tenant_id
        )

        raw_objects, raw_broker = raw_transports()

        def resolve_grafana_signing_secret(
            value: MountedKubernetesSourceCredentialResolverV1 = resolver,
            reference: SourceSecretReferenceV1 = secret_reference,
        ) -> SecretStr:
            return value.resolve(reference)

        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/grafana",
                GrafanaWebhookCustodyHandlerV1(
                    load_configuration=load_grafana,
                    load_lifecycle=lambda value: grafana_lifecycles.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_signing_secret=resolve_grafana_signing_secret,
                    replay_guard=lambda configuration: PostgresGrafanaWebhookReplayGuard(
                        connect_grafana, configuration, clock=now
                    ),
                    objects=raw_objects,
                    broker=raw_broker,
                    now=now,
                ),
            )
        )

    if hibob:
        if len(hibob) != 1:
            raise ValueError("webhook ingress supports one HiBob installation per tenant")
        hibob_config = hibob[0]
        target = hibob_config.webhook_target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"hibob_webhook": target},
            mount_roots={"hibob_webhook": hibob_config.webhook_secret_mount_root},
        )
        secret_reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect_hibob() -> psycopg.Connection[Any]:
            connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
            try:
                bind_tenant_session(connection, runtime.tenant_id)
            except BaseException:
                connection.close()
                raise
            return connection

        def load_hibob():  # type: ignore[no-untyped-def]
            configuration = load_current_hr_configuration_v1(
                hibob_config, store=hibob_lifecycles, tenant_id=runtime.tenant_id
            )
            if configuration is None:
                raise ValueError("HiBob webhook authority is unavailable")
            return configuration

        hibob_lifecycles = PostgresSourceConnectionStoreV1(
            connect_hibob, tenant_id=runtime.tenant_id
        )

        raw_objects, raw_broker = raw_transports()
        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/hibob",
                HiBobWebhookWakeHandlerV1(
                    state=PostgresAcquisitionState(connect_hibob),
                    load_authority=load_hibob,
                    load_lifecycle=lambda value: hibob_lifecycles.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_signing_secret=lambda: resolver.resolve(secret_reference),
                    objects=raw_objects,
                    broker=raw_broker,
                    now=now,
                ),
            )
        )

    if slack_notion is not None:
        target = slack_notion.slack_signing_secret.target()
        resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"slack_signing": target},
            mount_roots={"slack_signing": slack_notion.slack_signing_secret.secret_mount_root},
        )
        secret_reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        raw_objects, raw_broker = raw_transports()
        database_url = _required(environment, "FYRALIS_DATABASE_URL")
        connect_timeout = _positive_integer(
            environment,
            "FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS",
            default=10,
            maximum=120,
        )

        def connect_slack() -> psycopg.Connection[Any]:
            connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
            try:
                bind_tenant_session(connection, runtime.tenant_id)
            except BaseException:
                connection.close()
                raise
            return connection

        slack_lifecycles = PostgresSourceConnectionStoreV1(
            connect_slack, tenant_id=runtime.tenant_id
        )

        def load_slack():  # type: ignore[no-untyped-def]
            configuration = load_current_slack_configuration_v1(
                slack_notion,
                store=slack_lifecycles,
                tenant_id=runtime.tenant_id,
            )
            if configuration is None:
                raise ValueError("Slack webhook authority is unavailable")
            return configuration

        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/slack",
                SlackWebhookCustodyHandlerV1(
                    load_configuration=load_slack,
                    load_lifecycle=lambda value: slack_lifecycles.load(
                        connector_installation_id=value.connector_installation_id,
                        installation_generation=value.installation_generation,
                    ),
                    resolve_signing_secret=lambda: resolver.resolve(secret_reference),
                    objects=raw_objects,
                    broker=raw_broker,
                    now=now,
                ),
            )
        )

    if slack_notion is not None and getattr(slack_notion, "notion_webhook", None) is not None:
        # Slack already owns its configured transports; Notion signals use objects only.
        if objects is None:
            raise ValueError("Notion webhook raw object custody is unavailable")

        def no_public_operator() -> None:
            raise PermissionError("Notion webhook callbacks cannot perform operator actions")

        notion_runtime = compose_notion_webhook_runtime_v1(
            configuration=slack_notion,
            tenant_id=runtime.tenant_id,
            origin=runtime.origin,
            store=slack_lifecycles,
            require_operator=no_public_operator,
            objects=objects,
            acquisition_state=PostgresAcquisitionState(connect_slack),
        )
        if notion_runtime is None:
            raise ValueError("Notion webhook runtime configuration is unavailable")
        bindings.append(
            WebhookRouteBindingV1(
                "/webhooks/notion/setup/", notion_runtime.handle, nonce_suffix=True
            )
        )

    application = WebhookIngressV1(tuple(bindings))
    try:
        server = build_webhook_ingress_server_v1(
            application,
            host=host,
            port=port,
            allow_non_loopback=True,
        )
    except Exception:
        for closeable in closeables:
            closeable()
        raise
    server.timeout = 0.5

    def close() -> None:
        server.server_close()
        for closeable in closeables:
            closeable()

    return compose_ingestion_role_process(
        RuntimeRole.WEBHOOK_API,
        environment,
        process_one=server.handle_request,
        shutdown_requested=shutdown_requested,
        idle_wait=lambda: None,
        readiness=readiness,
        close=close,
    )


def _required(environment: Mapping[str, str], name: str) -> str:
    value = environment.get(name)
    if value is None or not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty canonical value")
    return value


def _port(value: str) -> int:
    if not value.isascii() or not value.isdecimal() or str(int(value)) != value:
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
