"""Production raw-normalizer composition for activated native sources."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import psycopg

from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_gateway_hydration_runtime import PersistedDiscordHydrationRawNormalizerV1
from fyralis.app.discord_gateway_ingestion import PersistedDiscordGatewayRawNormalizerV1
from fyralis.app.discord_sourceauthority import load_current_discord_selection_v1
from fyralis.app.figma_authority import load_current_figma_configuration_v1
from fyralis.app.figma_ingestion_capability import FIGMA_MANAGED_PRODUCER_VERSIONS
from fyralis.app.fireflies_current_authority import load_current_fireflies_configuration_v1
from fyralis.app.fireflies_ingestion_capability import (
    fireflies_document_ingestion_capability_v1,
)
from fyralis.app.github_ingestion_capability import (
    github_v3_raw_normalizer_registration,
)
from fyralis.app.github_installation_authority import (
    PostgresGitHubInstallationAuthorityStore,
)
from fyralis.app.google_calendar_current_authority import load_current_calendar_configuration_v1
from fyralis.app.google_drive_native_current_authority import (
    DriveAdaptation,
    assert_drive_current_selection_v1,
    load_current_drive_approval_v1,
)
from fyralis.app.google_gmail_current_authority import load_current_gmail_configuration_v1
from fyralis.app.google_workspace_ingestion_capability import (
    gmail_raw_normalizer_registration_v1,
    google_calendar_raw_normalizer_registration_v1,
    google_drive_raw_normalizer_registration_v1,
)
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.grafana_ingestion_capability import GRAFANA_MANAGED_PRODUCER_VERSIONS
from fyralis.app.hr_source_authority import load_current_hr_configuration_v1
from fyralis.app.hr_source_ingestion_capability import HR_MANAGED_PRODUCER_VERSIONS
from fyralis.app.ingestion_runtime import (
    RawNormalizerRuntimeConfigV1,
    compose_concrete_raw_normalizer_role_process,
)
from fyralis.app.jira_ingestion_capability import jira_v3_raw_normalizer_registration
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.miro_ingestion_capability import PersistedMiroRawNormalizerV2
from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    StaticRawNormalizerRegistry,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_ingestion_capability import slack_v3_raw_normalizer_registration
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_ashby import PersistedAshbyRawNormalizerV1
from fyralis.app.source_activation_aws import PersistedAwsRawNormalizerV1
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    PersistedDiscordRestRawNormalizerV1,
)
from fyralis.app.source_activation_figma import PersistedFigmaRawNormalizerV1
from fyralis.app.source_activation_hibob import PersistedHiBobRawNormalizerV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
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
    _load_enabled_aws,
    _object_configuration,
    _required,
    load_current_miro_configuration_v1,
)
from fyralis.app.telegram_current import load_current_telegram_configuration_v2
from fyralis.app.telegram_normalized_retirement import TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2
from fyralis.app.worker import RoleProcess
from fyralis.connectors import (
    FirefliesInstallationConfigV1,
    GoogleDriveProviderFreeConfigV1,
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
from fyralis.connectors.telegram.managed import TelegramManagedRawNormalizerV2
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
        connection = psycopg.connect(database_url, connect_timeout=connect_timeout)
        try:
            bind_tenant_session(connection, runtime.tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    lifecycles = PostgresSourceConnectionStoreV1(connect, tenant_id=runtime.tenant_id)
    registrations: list[RawNormalizerRegistrationV1] = []
    source_reader = _BoundRawObjectReaderV1()
    needs_source_reader = runtime.discord is not None
    if runtime.google_workspace is not None:
        workspace = runtime.google_workspace

        def current_drive_configuration() -> GoogleDriveProviderFreeConfigV1 | None:
            approval = load_current_drive_approval_v1(
                workspace, store=lifecycles, tenant_id=runtime.tenant_id
            )
            return approval.configuration if approval is not None else None

        def validate_current_drive_selection(adaptation: DriveAdaptation) -> None:
            approval = load_current_drive_approval_v1(
                workspace, store=lifecycles, tenant_id=runtime.tenant_id
            )
            if approval is None:
                raise ValueError("Google Drive current normalization approval is unavailable")
            try:
                assert_drive_current_selection_v1(connect, approval, adaptation)
            except PermissionError as error:
                raise ValueError("Google Drive raw selection is no longer current") from error

        registrations.extend(
            (
                gmail_raw_normalizer_registration_v1(
                    load_configuration=lambda: load_current_gmail_configuration_v1(
                        workspace.gmail,
                        store=lifecycles,
                        tenant_id=runtime.tenant_id,
                    ),
                    producer_versions=_versions("gmail", "gmail-document-v1"),
                    legacy_normalized_at=now,
                ),
                google_calendar_raw_normalizer_registration_v1(
                    load_configuration=lambda: load_current_calendar_configuration_v1(
                        workspace,
                        store=lifecycles,
                        tenant_id=runtime.tenant_id,
                    ),
                    producer_versions=_versions("google_calendar", "google-calendar-document-v1"),
                    legacy_normalized_at=now,
                ),
                google_drive_raw_normalizer_registration_v1(
                    load_configuration=current_drive_configuration,
                    validate_current_selection=validate_current_drive_selection,
                    producer_versions=_versions("google_drive", "google-drive-document-v1"),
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
        telegram_config = runtime.telegram

        def normalize_telegram(
            message: RawCaptureMessage, raw: bytes, delivery: RawDeliveryV1
        ) -> tuple[NormalizationOutputV1, ...]:
            configuration = load_current_telegram_configuration_v2(
                telegram_config, store=lifecycles, tenant_id=runtime.tenant_id
            )
            if configuration is None or not configuration.enabled:
                raise PermissionError("Telegram normalization authority is unavailable")
            return TelegramManagedRawNormalizerV2(
                configuration,
                producer_versions=TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2,
            )(message, raw, delivery)

        registrations.append(
            RawNormalizerRegistrationV1(
                source="telegram",
                ingress_kinds=frozenset({"telegram_process"}),
                normalizer=cast(RawNormalizer, normalize_telegram),
            )
        )
    if runtime.discord is not None:
        discord_config = runtime.discord
        target = discord_config.target()
        reference = (
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )

        def current_discord() -> Any:
            return load_current_discord_selection_v1(
                discord_config, store=lifecycles, tenant_id=runtime.tenant_id
            )

        discord_normalizers: dict[str, RawNormalizer] = {
            "discord_rest": PersistedDiscordRestRawNormalizerV1(
                state=PostgresAcquisitionState(connect),
                load_current=current_discord,
                producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
                credential_reference=reference,
                read_connect=connect,
                maximum_concurrent_leases=2,
            ),
            "discord_gateway": PersistedDiscordGatewayRawNormalizerV1(
                read_connect=connect,
                load_current=current_discord,
                credential_reference=reference,
                maximum_concurrent_leases=2,
            ),
            "discord_hydration": PersistedDiscordHydrationRawNormalizerV1(
                read_connect=connect,
                load_current=current_discord,
                reader=source_reader,
                credential_reference=reference,
            ),
        }

        def normalize_discord(
            message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
        ) -> tuple[NormalizationOutputV1, ...]:
            normalizer = discord_normalizers.get(message.ingress_kind)
            if normalizer is None:
                raise ValueError("Discord ingress is not registered")
            try:
                return normalizer(message, raw_page, delivery)
            except PermissionError as error:
                # Preserve the original delivery in the existing DLQ while this
                # source is fenced; it must not stop the shared raw worker.
                from fyralis.connectors import NormalizationDlqReasonV1, NormalizationRejected

                raise NormalizationRejected(
                    NormalizationDlqReasonV1.NORMALIZATION_REJECTED
                ) from error

        registrations.append(
            RawNormalizerRegistrationV1(
                source="discord",
                ingress_kinds=frozenset(discord_normalizers),
                normalizer=normalize_discord,
            )
        )
    for machine in runtime.machine_sources:
        if isinstance(machine, AshbySourceOnboardingRuntimeConfigV1):
            selected_ashby: AshbySourceOnboardingRuntimeConfigV1 = machine

            def load_ashby(
                configuration: AshbySourceOnboardingRuntimeConfigV1 = selected_ashby,
            ) -> AshbyAuthorityV1 | None:
                value = load_current_hr_configuration_v1(
                    configuration, store=lifecycles, tenant_id=runtime.tenant_id
                )
                if value is not None and not isinstance(value, AshbyAuthorityV1):
                    raise TypeError("Ashby loader returned another source")
                return value

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="ashby",
                    ingress_kinds=frozenset({"ashby_jobs_page", "ashby_webhook_wakeup"}),
                    normalizer=PersistedAshbyRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        load_authority=load_ashby,
                        producer_versions=HR_MANAGED_PRODUCER_VERSIONS["ashby"],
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
            selected_hibob: HiBobSourceOnboardingRuntimeConfigV1 = machine

            def load_hibob(
                configuration: HiBobSourceOnboardingRuntimeConfigV1 = selected_hibob,
            ) -> HiBobInstallationV1 | None:
                value = load_current_hr_configuration_v1(
                    configuration, store=lifecycles, tenant_id=runtime.tenant_id
                )
                if value is not None and not isinstance(value, HiBobInstallationV1):
                    raise TypeError("HiBob loader returned another source")
                return value

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="hibob",
                    ingress_kinds=frozenset({"native_poll", "native_webhook"}),
                    normalizer=PersistedHiBobRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        load_authority=load_hibob,
                        producer_versions=HR_MANAGED_PRODUCER_VERSIONS["hibob"],
                    ),
                )
            )
        elif isinstance(machine, FigmaSourceOnboardingRuntimeConfigV1):
            selected_figma: FigmaSourceOnboardingRuntimeConfigV1 = machine
            needs_source_reader = True

            def load_figma(
                configuration: FigmaSourceOnboardingRuntimeConfigV1 = selected_figma,
            ) -> FigmaAuthorityV1 | None:
                return load_current_figma_configuration_v1(
                    configuration, store=lifecycles, tenant_id=runtime.tenant_id
                )

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="figma",
                    ingress_kinds=frozenset({"figma_rest", "figma_webhook"}),
                    normalizer=PersistedFigmaRawNormalizerV1(
                        state=PostgresAcquisitionState(connect),
                        reader=source_reader,
                        load_authority=load_figma,
                        producer_versions=FIGMA_MANAGED_PRODUCER_VERSIONS,
                    ),
                )
            )
        elif isinstance(machine, MiroSourceOnboardingRuntimeConfigV1):
            selected_miro: MiroSourceOnboardingRuntimeConfigV1 = machine

            def load_miro(
                configuration: MiroSourceOnboardingRuntimeConfigV1 = selected_miro,
            ) -> MiroInstallationV1 | None:
                return load_current_miro_configuration_v1(
                    configuration, store=lifecycles, tenant_id=runtime.tenant_id
                )

            registrations.append(
                RawNormalizerRegistrationV1(
                    source="miro",
                    ingress_kinds=frozenset({"native_poll"}),
                    normalizer=PersistedMiroRawNormalizerV2(
                        connect=connect,
                        load_authority=load_miro,
                    ),
                )
            )
        elif isinstance(machine, FirefliesSourceOnboardingRuntimeConfigV1):
            selected_fireflies: FirefliesSourceOnboardingRuntimeConfigV1 = machine
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def normalize_fireflies(
                message: RawCaptureMessage,
                raw: bytes,
                delivery: RawDeliveryV1,
                machine_configuration: FirefliesSourceOnboardingRuntimeConfigV1 = (
                    selected_fireflies
                ),
            ) -> tuple[NormalizationOutputV1, ...]:
                configuration = load_current_fireflies_configuration_v1(
                    machine_configuration, store=lifecycles, tenant_id=runtime.tenant_id
                )
                if configuration is None or not configuration.enabled:
                    raise ValueError("Fireflies normalization authority is unavailable")

                def current() -> FirefliesInstallationConfigV1:
                    value = load_current_fireflies_configuration_v1(
                        machine_configuration, store=lifecycles, tenant_id=runtime.tenant_id
                    )
                    if value is None:
                        raise ValueError("Fireflies normalization authority is unavailable")
                    return value

                capability = fireflies_document_ingestion_capability_v1(
                    configuration=configuration,
                    producer_versions=_versions("fireflies", "fireflies-document-v1"),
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
            selected_grafana: GrafanaSourceOnboardingRuntimeConfigV1 = machine
            _recovery, _disabled, enabled_path, _canary = machine.artifact_paths()

            def normalize_grafana(
                message: RawCaptureMessage,
                raw: bytes,
                delivery: RawDeliveryV1,
                machine_configuration: GrafanaSourceOnboardingRuntimeConfigV1 = selected_grafana,
            ) -> tuple[NormalizationOutputV1, ...]:
                configuration = load_current_grafana_configuration_v1(
                    machine_configuration, store=lifecycles, tenant_id=runtime.tenant_id
                )
                if configuration is None or not configuration.enabled:
                    raise ValueError("Grafana normalization authority is unavailable")
                return normalize_grafana_raw_capture_v1(
                    message,
                    raw,
                    delivery,
                    configuration=configuration,
                    producer_versions=GRAFANA_MANAGED_PRODUCER_VERSIONS,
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
    normalized_kafka = raw_kafka.model_copy(update={"client_id": "fyralis-source-normalizer-v1"})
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
        raw_transport_password=lambda: environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        normalized_transport_password=lambda: environment.get(
            "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
            environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        ),
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        bind_raw_object_reader=source_reader.bind if needs_source_reader else None,
    )


__all__ = ["compose_environment_source_raw_normalizer_role_process"]
