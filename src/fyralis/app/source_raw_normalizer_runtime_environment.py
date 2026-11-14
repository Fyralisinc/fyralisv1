"""Production raw-normalizer composition for activated native sources."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import psycopg

from fyralis.app.commands import RuntimeRole
from fyralis.app.fireflies_ingestion_capability import (
    fireflies_document_ingestion_capability_v1,
)
from fyralis.app.github_ingestion_capability import (
    github_v3_raw_normalizer_registration,
)
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
)
from fyralis.app.google_workspace_ingestion_capability import (
    gmail_raw_normalizer_registration_v1,
    google_calendar_raw_normalizer_registration_v1,
    google_drive_raw_normalizer_registration_v1,
)
from fyralis.app.ingestion_runtime import (
    RawNormalizerRuntimeConfigV1,
    compose_concrete_raw_normalizer_role_process,
)
from fyralis.app.jira_ingestion_capability import jira_v3_raw_normalizer_registration
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.miro_ingestion_capability import PersistedMiroRawNormalizerV1
from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    StaticRawNormalizerRegistry,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_ingestion_capability import slack_v3_raw_normalizer_registration
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_ashby import PersistedAshbyRawNormalizerV1
from fyralis.app.source_activation_aws import PersistedAwsRawNormalizerV1
from fyralis.app.source_activation_figma import PersistedFigmaRawNormalizerV1
from fyralis.app.source_activation_hibob import PersistedHiBobRawNormalizerV1
from fyralis.app.source_onboarding_machine_runtime import (
    AshbySourceOnboardingRuntimeConfigV1,
    AwsSourceOnboardingRuntimeConfigV1,
    FigmaSourceOnboardingRuntimeConfigV1,
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
    HiBobSourceOnboardingRuntimeConfigV1,
    MiroSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_poll_runtime_environment import (
    _kafka_configuration,
    _load_enabled_ashby,
    _load_enabled_aws,
    _load_enabled_figma,
    _load_enabled_fireflies,
    _load_enabled_gmail,
    _load_enabled_google_calendar,
    _load_enabled_google_drive,
    _load_enabled_grafana,
    _load_enabled_hibob,
    _load_enabled_miro,
    _load_enabled_telegram,
    _object_configuration,
    _required,
)
from fyralis.app.worker import RoleProcess
from fyralis.connectors import (
    FirefliesInstallationConfigV1,
    GrafanaInstallationConfigV1,
    NormalizationOutputV1,
    PostgresAcquisitionState,
    RawCaptureMessage,
    RawDeliveryV1,
    RawNormalizer,
    RawObjectReader,
    normalize_grafana_raw_capture_v1,
)
from fyralis.connectors.ashby import AshbyAuthorityV1
from fyralis.connectors.aws import AwsInstallationV1
from fyralis.connectors.figma import FigmaAuthorityV1
from fyralis.connectors.hibob import HiBobInstallationV1
from fyralis.connectors.miro import MiroInstallationV1
from fyralis.connectors.telegram.transport import TelegramRawNormalizerV1
from fyralis.ingestion import ProducerVersionsV1


@dataclass(frozen=True, slots=True)
class _RawCapabilitiesV1:
    registrations: tuple[RawNormalizerRegistrationV1, ...]

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(item.source for item in self.registrations)

    def raw_normalizers(self) -> StaticRawNormalizerRegistry:
        return StaticRawNormalizerRegistry(self.registrations)


@dataclass(slots=True)
class _BoundRawObjectReaderV1:
    reader: RawObjectReader | None = None

    def bind(self, reader: RawObjectReader) -> None:
        if self.reader is not None:
            raise ValueError("raw object reader is already bound")
        self.reader = reader

    def read(self, object_key: str) -> bytes:
        if self.reader is None:
            raise RuntimeError("raw object reader is not bound")
        return self.reader.read(object_key)


def _versions(source: str, normalizer: str) -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version=f"{source}-native-v1",
        parser_version=f"{source}-parser-v1",
        normalizer_version=normalizer,
    )


def compose_environment_source_raw_normalizer_role_process(
    environment: Mapping[str, str],
    *,
    now: Callable[[], datetime],
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)

    runtime = load_source_onboarding_runtime_config_v1(
        Path(_required(environment, "FYRALIS_SOURCE_ONBOARDING_CONFIG"))
    )
    database_url = _required(environment, "FYRALIS_DATABASE_URL")
    connect_timeout = int(environment.get("FYRALIS_DATABASE_CONNECT_TIMEOUT_SECONDS", "10"))
    if not 1 <= connect_timeout <= 120:
        raise ValueError("database connect timeout is outside its production bound")

    def connect() -> psycopg.Connection[Any]:
        return psycopg.connect(database_url, connect_timeout=connect_timeout)

    registrations: list[RawNormalizerRegistrationV1] = []
    figma_reader = _BoundRawObjectReaderV1()
    has_figma = False
    if runtime.google_workspace is not None:
        workspace = runtime.google_workspace
        gmail_path = workspace.gmail.activation_directory / "gmail-installation.json"
        calendar_path = (
            workspace.calendar_activation_directory / "google-calendar-installation.json"
        )
        drive_path = (
            workspace.drive_activation_directory / "google-drive-installation.json"
        )
        registrations.extend(
            (
                gmail_raw_normalizer_registration_v1(
                    load_configuration=lambda: _load_enabled_gmail(gmail_path),
                    producer_versions=_versions("gmail", "gmail-document-v1"),
                    legacy_normalized_at=now,
                ),
                google_calendar_raw_normalizer_registration_v1(
                    load_configuration=lambda: _load_enabled_google_calendar(calendar_path),
                    producer_versions=_versions(
                        "google_calendar", "google-calendar-document-v1"
                    ),
                    legacy_normalized_at=now,
                ),
                google_drive_raw_normalizer_registration_v1(
                    load_configuration=lambda: _load_enabled_google_drive(drive_path),
                    producer_versions=_versions(
                        "google_drive", "google-drive-document-v1"
                    ),
                    legacy_normalized_at=now,
                ),
            )
        )
    if runtime.jira is not None:
        registrations.append(
            jira_v3_raw_normalizer_registration(
                authority_store=PostgresJiraInstallationAuthorityStore(connect),
                producer_versions=_versions("jira", "jira-normalizer-v1"),
            )
        )
    if runtime.github is not None:
        registrations.append(
            github_v3_raw_normalizer_registration(
                authority_store=PostgresGitHubInstallationAuthorityStore(connect),
                producer_versions=_versions("github", "github-normalizer-v1"),
            )
        )
    if runtime.slack_notion is not None:
        registrations.append(
            slack_v3_raw_normalizer_registration(
                authority_store=PostgresSlackInstallationAuthorityStore(connect)
            )
        )
    if runtime.telegram is not None:
        telegram_path = runtime.telegram.active_installation_path

        def normalize_telegram(
            message: RawCaptureMessage, raw: bytes, delivery: RawDeliveryV1
        ) -> tuple[NormalizationOutputV1, ...]:
            configuration = _load_enabled_telegram(telegram_path)
            if configuration is None or not configuration.enabled:
                raise ValueError("Telegram normalization authority is unavailable")
            return TelegramRawNormalizerV1(
                configuration,
                producer_versions=_versions("telegram", "telegram-native-v1"),
            )(message, raw, delivery)

        registrations.append(
            RawNormalizerRegistrationV1(
                source="telegram",
                ingress_kinds=frozenset({"telegram_process"}),
                normalizer=cast(RawNormalizer, normalize_telegram),
            )
        )
    for machine in runtime.machine_sources:
        if isinstance(machine, AshbySourceOnboardingRuntimeConfigV1):
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def load_ashby(path: Path = enabled_path) -> AshbyAuthorityV1 | None:
                return _load_enabled_ashby(path)

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="ashby",
                    ingress_kinds=frozenset(
                        {"ashby_jobs_page", "ashby_webhook_wakeup"}
                    ),
                    normalizer=PersistedAshbyRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        load_authority=load_ashby,
                        producer_versions=_versions("ashby", "ashby-envelope-v1"),
                    ),
                )
            )
        elif isinstance(machine, AwsSourceOnboardingRuntimeConfigV1):
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def load_aws(path: Path = enabled_path) -> AwsInstallationV1 | None:
                return _load_enabled_aws(path)

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="aws",
                    ingress_kinds=frozenset({"native_poll"}),
                    normalizer=PersistedAwsRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        load_authority=load_aws,
                    ),
                )
            )
        elif isinstance(machine, HiBobSourceOnboardingRuntimeConfigV1):
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def load_hibob(path: Path = enabled_path) -> HiBobInstallationV1 | None:
                return _load_enabled_hibob(path)

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="hibob",
                    ingress_kinds=frozenset({"native_poll", "native_webhook"}),
                    normalizer=PersistedHiBobRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        load_authority=load_hibob,
                        producer_versions=_versions("hibob", "hibob-envelope-v1"),
                    ),
                )
            )
        elif isinstance(machine, FigmaSourceOnboardingRuntimeConfigV1):
            has_figma = True
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def load_figma(path: Path = enabled_path) -> FigmaAuthorityV1 | None:
                return _load_enabled_figma(path)

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="figma",
                    ingress_kinds=frozenset({"figma_rest", "figma_webhook"}),
                    normalizer=PersistedFigmaRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        reader=figma_reader,
                        load_authority=load_figma,
                        producer_versions=_versions(
                            "figma", "figma-file-snapshot-v1"
                        ),
                    ),
                )
            )
        elif isinstance(machine, MiroSourceOnboardingRuntimeConfigV1):
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def load_miro(path: Path = enabled_path) -> MiroInstallationV1 | None:
                return _load_enabled_miro(path)

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="miro",
                    ingress_kinds=frozenset({"native_poll"}),
                    normalizer=PersistedMiroRawNormalizerV1(
                        connect=connect,
                        load_authority=load_miro,
                    ),
                )
            )
        elif isinstance(machine, FirefliesSourceOnboardingRuntimeConfigV1):
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def normalize_fireflies(
                message: RawCaptureMessage,
                raw: bytes,
                delivery: RawDeliveryV1,
                path: Path = enabled_path,
            ) -> tuple[NormalizationOutputV1, ...]:
                configuration = _load_enabled_fireflies(path)
                if configuration is None or not configuration.enabled:
                    raise ValueError("Fireflies normalization authority is unavailable")

                def current() -> FirefliesInstallationConfigV1:
                    value = _load_enabled_fireflies(path)
                    if value is None:
                        raise ValueError("Fireflies normalization authority is unavailable")
                    return value

                capability = fireflies_document_ingestion_capability_v1(
                    configuration=configuration,
                    producer_versions=_versions(
                        "fireflies", "fireflies-document-v1"
                    ),
                    legacy_normalized_at=now,
                    projector=lambda _envelope: (_ for _ in ()).throw(
                        RuntimeError("projection is unavailable in raw-normalizer role")
                    ),
                    current_configuration=current,
                )
                return capability.raw_normalizer.normalizer(message, raw, delivery)

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="fireflies",
                    ingress_kinds=frozenset({"fireflies_poll", "fireflies_webhook"}),
                    normalizer=cast(RawNormalizer, normalize_fireflies),
                )
            )
        elif isinstance(machine, GrafanaSourceOnboardingRuntimeConfigV1):
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def normalize_grafana(
                message: RawCaptureMessage,
                raw: bytes,
                delivery: RawDeliveryV1,
                path: Path = enabled_path,
            ) -> tuple[NormalizationOutputV1, ...]:
                configuration: GrafanaInstallationConfigV1 | None = (
                    _load_enabled_grafana(path)
                )
                if configuration is None or not configuration.enabled:
                    raise ValueError("Grafana normalization authority is unavailable")
                return normalize_grafana_raw_capture_v1(
                    message,
                    raw,
                    delivery,
                    configuration=configuration,
                    producer_versions=_versions("grafana", "grafana-normalizer-v1"),
                    normalized_at=now(),
                )

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="grafana",
                    ingress_kinds=frozenset({"grafana_poll", "grafana_webhook"}),
                    normalizer=cast(RawNormalizer, normalize_grafana),
                )
            )
    if not registrations:
        raise ValueError("raw normalization requires a configured supported native source")
    raw_kafka = _kafka_configuration(environment)
    normalized_kafka = raw_kafka.model_copy(
        update={"client_id": "fyralis-source-normalizer-v1"}
    )
    return compose_concrete_raw_normalizer_role_process(
        environment,
        capabilities=_RawCapabilitiesV1(tuple(registrations)),
        configuration=RawNormalizerRuntimeConfigV1(
            raw_consumer_kafka=raw_kafka,
            normalized_publisher_kafka=normalized_kafka,
            raw_objects=_object_configuration(environment),
            consumer_group_id=environment.get(
                "FYRALIS_RAW_NORMALIZER_CONSUMER_GROUP", "fyralis-source-normalizer-v1"
            ),
        ),
        raw_transport_password=lambda: environment.get(
            "FYRALIS_RAW_TRANSPORT_CREDENTIAL"
        ),
        normalized_transport_password=lambda: environment.get(
            "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
            environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        ),
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        bind_raw_object_reader=figma_reader.bind if has_figma else None,
    )


__all__ = ["compose_environment_source_raw_normalizer_role_process"]
