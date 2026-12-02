"""Bind configured native Evidence sources to the existing canonical coordinator."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import psycopg

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.bounded_source_ingestion_capability import (
    bounded_source_ingestion_capability,
    trusted_aws_authority_v1,
)
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_gateway_hydration_runtime import PersistedDiscordHydrationRawNormalizerV1
from fyralis.app.discord_gateway_ingestion import (
    DiscordGatewayLifecycleControlHandlerV2,
    PersistedDiscordGatewayRawNormalizerV1,
)
from fyralis.app.discord_normalized_retirement import (
    build_retired_discord_delivery_v1,
    build_retired_discord_gateway_control_v2,
)
from fyralis.app.discord_sourceauthority import load_current_discord_selection_v1
from fyralis.app.evidence_coordinator import (
    AuthorityLoader,
    TrustedAuthorityV1,
    native_source_descriptor,
)
from fyralis.app.figma_authority import (
    load_current_figma_configuration_v1,
)
from fyralis.app.figma_folder_inventory import FigmaFolderInventoryProjector
from fyralis.app.figma_ingestion_capability import build_persisted_figma_ingestion_capability
from fyralis.app.github_ingestion_capability import github_v3_ingestion_capability
from fyralis.app.github_installation_authority import PostgresGitHubInstallationAuthorityStore
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.grafana_ingestion_capability import (
    GRAFANA_MANAGED_NORMALIZER_VERSION,
    build_grafana_ingestion_capability,
)
from fyralis.app.hr_source_authority import load_current_hr_configuration_v1
from fyralis.app.hr_source_ingestion_capability import build_persisted_hr_ingestion_capability_v1
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.ingestion_runtime import (
    EvidenceCoordinatorRuntimeConfigV1,
    compose_concrete_evidence_coordinator_role_process,
)
from fyralis.app.jira_ingestion_capability import jira_v3_ingestion_capability
from fyralis.app.jira_installation_authority import PostgresJiraInstallationAuthorityStore
from fyralis.app.machine_normalized_retirement import (
    build_retired_figma_control_callback,
    build_retired_native_evidence_callback,
)
from fyralis.app.managed_native_chat_authority import (
    ManagedNativeChatAuthorizationProjectorV2,
    current_managed_chat_authority_v2,
)
from fyralis.app.miro_ingestion_capability import (
    CurrentApprovedMiroInstallationV1,
    build_persisted_miro_ingestion_capability,
)
from fyralis.app.native_chat_ingestion_capability import native_chat_ingestion_capability
from fyralis.app.settings import load_role_settings
from fyralis.app.slack_ingestion_capability import slack_v3_ingestion_capability
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_aws import PersistedAwsRawNormalizerV1
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    PersistedDiscordRestRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_discord_runtime import DiscordSourceOnboardingRuntimeConfigV1
from fyralis.app.source_onboarding_runtime import load_source_onboarding_runtime_config_v1
from fyralis.app.source_onboarding_telegram_runtime import TelegramSourceOnboardingRuntimeConfigV1
from fyralis.app.source_poll_runtime_environment import (
    _kafka_configuration,
    _load_enabled_aws,
    _object_configuration,
    load_current_miro_configuration_v1,
)
from fyralis.app.telegram_current import (
    load_current_telegram_configuration_v2,
    load_current_telegram_native_chat_authority_v2,
)
from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2
from fyralis.app.telegram_normalized_retirement import (
    TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2,
    build_retired_telegram_control_callback,
    build_retired_telegram_evidence_callback,
)
from fyralis.app.worker import RoleProcess, compose_role_process
from fyralis.connectors.discord.normalization import DiscordNativeControlV1
from fyralis.connectors.runtime import PostgresAcquisitionState, RawObjectReader, S3RawObjectStore
from fyralis.connectors.telegram.managed import TelegramManagedRawNormalizerV2
from fyralis.evidence import (
    EvidenceLedger,
    SourceDescriptor,
)
from fyralis.foundation import Clock
from fyralis.ingestion import (
    AuthorityAssertionV1,
    IngestionCoordinator,
    NormalizedEnvelopeV1,
    ProducerVersionsV1,
    TrustedNativeChatAuthorityV1,
)


def compose_environment_native_evidence_role_process(
    environment: Mapping[str, str],
    *,
    clock: Clock,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    load_miro_authority: CurrentApprovedMiroInstallationV1 | None = None,
    retired_raw_reader: RawObjectReader | None = None,
) -> RoleProcess:
    settings = load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    if not settings.execution_enabled or not environment.get("FYRALIS_SOURCE_ONBOARDING_CONFIG"):
        return compose_role_process(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    runtime = load_source_onboarding_runtime_config_v1(
        Path(environment["FYRALIS_SOURCE_ONBOARDING_CONFIG"])
    )

    miro_configurations = tuple(
        item for item in getattr(runtime, "machine_sources", ()) if item.source_key == "miro"
    )
    if len(miro_configurations) > 1:
        raise ValueError("native Evidence supports one configured Miro source")
    if (
        miro_configurations
        or any(
            item.source_key in {"aws", "figma", "grafana", "ashby", "hibob"}
            for item in runtime.machine_sources
        )
        or any(
            (runtime.github, runtime.jira, runtime.slack_notion, runtime.discord, runtime.telegram)
        )
        or load_miro_authority is not None
    ) and not environment.get("FYRALIS_AUTHORITY_DATABASE_URL", "").strip():
        raise ValueError(
            "FYRALIS_AUTHORITY_DATABASE_URL is required for native authority projection"
        )

    def tenant_connect(variable: str) -> Any:
        connection = psycopg.connect(environment[variable], connect_timeout=10)
        try:
            bind_tenant_session(connection, runtime.tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    def connect() -> Any:
        return tenant_connect("FYRALIS_DATABASE_URL")

    def authority_connect() -> Any:
        return tenant_connect("FYRALIS_AUTHORITY_DATABASE_URL")

    if load_miro_authority is None and miro_configurations:
        miro_store = PostgresSourceConnectionStoreV1(authority_connect, tenant_id=runtime.tenant_id)

        def current_miro() -> Any:
            return load_current_miro_configuration_v1(
                miro_configurations[0], store=miro_store, tenant_id=runtime.tenant_id
            )

        load_miro_authority = current_miro

    ledger = EvidenceLedger(connect, clock=clock)
    descriptor_ledger = EvidenceLedger(authority_connect, clock=clock)

    def descriptor(authority: TrustedAuthorityV1) -> SourceDescriptor:
        return native_source_descriptor(descriptor_ledger, authority)

    capabilities = []
    for source, configured, factory, store, version in (
        (
            "github",
            runtime.github,
            github_v3_ingestion_capability,
            PostgresGitHubInstallationAuthorityStore,
            "github-normalizer-v1",
        ),
        (
            "jira",
            runtime.jira,
            jira_v3_ingestion_capability,
            PostgresJiraInstallationAuthorityStore,
            "jira-normalizer-v1",
        ),
        (
            "slack",
            runtime.slack_notion,
            slack_v3_ingestion_capability,
            PostgresSlackInstallationAuthorityStore,
            "slack-governed-v1",
        ),
    ):
        if configured is None:
            continue
        arguments: dict[str, Any] = dict(
            authority_store=store(authority_connect),
            descriptor_loader=descriptor,
            coordinator=IngestionCoordinator(
                connect, ledger, clock=clock.now, accepted_normalizer_version=version
            ),
        )
        if source in {"jira", "slack"}:
            arguments["authority_connect"] = authority_connect
        if source != "slack":
            arguments["producer_versions"] = ProducerVersionsV1(
                connector_version=f"{source}-native-v1",
                parser_version=f"{source}-parser-v1",
                normalizer_version=version,
            )
        capability = factory(**arguments)

        def tenant_loader(
            assertion: AuthorityAssertionV1,
            loader: AuthorityLoader = capability.evidence_capability.authority_loader,
        ) -> Any:
            if assertion.tenant_id != runtime.tenant_id:
                raise PermissionError("native authority belongs to another tenant")
            # A reconnect replaces the acquisition head while old normalized records can
            # remain queued. Only a proven newer head permits terminal authority denial;
            # missing/current/future authority still goes through the typed native loader.
            with authority_connect() as connection:
                head = connection.execute(
                    """SELECT installation_generation
                       FROM connector_runtime.ingestion_installations
                       WHERE tenant_id=%s AND source_instance_id=%s
                         AND connector_installation_id=%s AND source_type=%s""",
                    (
                        assertion.tenant_id,
                        assertion.source_instance_id,
                        assertion.connector_installation_id,
                        assertion.source_type,
                    ),
                ).fetchone()
            if head is not None and head[0] > assertion.installation_generation:
                raise PermissionError("native authority generation was superseded")
            return loader(assertion)

        capabilities.append(
            replace(
                capability,
                evidence_capability=replace(
                    capability.evidence_capability, authority_loader=tenant_loader
                ),
            )
        )
    if load_miro_authority is not None:

        def approved_miro() -> Any:
            installation = load_miro_authority()
            if installation is not None and installation.tenant_id != runtime.tenant_id:
                raise PermissionError("Miro approved loader belongs to another tenant")
            return installation

        capabilities.append(
            build_persisted_miro_ingestion_capability(
                connect=authority_connect,
                authority_connect=authority_connect,
                load_authority=approved_miro,
                descriptor_loader=descriptor,
                coordinator=IngestionCoordinator(
                    connect,
                    ledger,
                    clock=clock.now,
                    accepted_normalizer_version="miro-evidence-v2",
                ),
            )
        )
    managed_retired_reader = _PendingRetiredRawReader(environment, retired_raw_reader)
    control_handlers: dict[str, Callable[[bytes], None]] = {}
    source_lifecycles = PostgresSourceConnectionStoreV1(
        authority_connect, tenant_id=runtime.tenant_id
    )
    for chat_source, chat_configuration in (
        ("discord", runtime.discord),
        ("telegram", runtime.telegram),
    ):
        if chat_configuration is None:
            continue

        def load_chat(configuration: Any = chat_configuration, kind: str = chat_source) -> Any:
            if kind == "discord":
                selected = load_current_discord_selection_v1(
                    configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
                )
                return None if selected is None else selected.trusted_authority()
            return load_current_telegram_native_chat_authority_v2(
                configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
            )

        def chat_authority(assertion: AuthorityAssertionV1, load: Any = load_chat) -> Any:
            trusted = current_managed_chat_authority_v2(authority_connect, load)
            if (
                trusted is None
                or trusted.installation.model_dump(exclude={"active"}) != assertion.model_dump()
            ):
                raise PermissionError("Managed chat canonical authority is unavailable or stale")
            return trusted

        if chat_source == "discord":
            assert isinstance(chat_configuration, DiscordSourceOnboardingRuntimeConfigV1)
            target = chat_configuration.target()
            reference = (
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )

            def chat_selection(configuration: Any = chat_configuration) -> Any:
                return load_current_discord_selection_v1(
                    configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
                )

            discord_replayers = {
                "discord_rest": PersistedDiscordRestRawNormalizerV1(
                    state=PostgresAcquisitionState(authority_connect),
                    load_current=chat_selection,
                    producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
                    credential_reference=reference,
                    read_connect=authority_connect,
                    maximum_concurrent_leases=2,
                ),
                "discord_gateway": PersistedDiscordGatewayRawNormalizerV1(
                    read_connect=authority_connect,
                    load_current=chat_selection,
                    credential_reference=reference,
                    maximum_concurrent_leases=2,
                ),
                "discord_hydration": PersistedDiscordHydrationRawNormalizerV1(
                    read_connect=authority_connect,
                    load_current=chat_selection,
                    reader=managed_retired_reader,
                    credential_reference=reference,
                ),
            }

            def normalize_discord_chat(
                message: Any, raw_page: bytes, delivery: Any, replayers: Any = discord_replayers
            ) -> Any:
                normalizer = replayers.get(message.ingress_kind)
                if normalizer is None:
                    raise ValueError("Discord ingress is not registered")
                return normalizer(message, raw_page, delivery)

            chat_normalizer: Any = normalize_discord_chat
        else:

            def normalize_telegram_chat(
                message: Any,
                raw_page: bytes,
                delivery: Any,
                configuration: Any = chat_configuration,
            ) -> Any:
                current = load_current_telegram_configuration_v2(
                    configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
                )
                if current is None:
                    raise PermissionError("Telegram raw authority is unavailable")
                return TelegramManagedRawNormalizerV2(
                    current,
                    producer_versions=TELEGRAM_NORMALIZED_PRODUCER_VERSIONS_V2,
                )(message, raw_page, delivery)

            chat_normalizer = normalize_telegram_chat

        chat_capability = native_chat_ingestion_capability(
            source="discord" if chat_source == "discord" else "telegram",
            ingress_kinds=frozenset(
                {"discord_rest", "discord_gateway", "discord_hydration"}
                if chat_source == "discord"
                else {"telegram_process"}
            ),
            normalizer=chat_normalizer,
            authority_loader=chat_authority,
            accepted_normalizer_version=f"{chat_source}-native-v2",
            descriptor_loader=descriptor,
            coordinator=IngestionCoordinator(
                connect,
                ledger,
                clock=clock.now,
                accepted_normalizer_version=f"{chat_source}-native-v2",
            ),
            authorization=AuthorizationCoordinator(authority_connect, clock=clock),
        )
        chat_cluster_id = environment.get("FYRALIS_KAFKA_CLUSTER_ID", "")
        if not chat_cluster_id or chat_cluster_id != chat_cluster_id.strip():
            raise ValueError("FYRALIS_KAFKA_CLUSTER_ID is required for native retirement")
        if chat_source == "telegram":
            assert isinstance(chat_configuration, TelegramSourceOnboardingRuntimeConfigV1)
            chat_retirement = build_retired_telegram_evidence_callback(
                chat_configuration,
                tenant_id=runtime.tenant_id,
                connect=connect,
                authority_connect=authority_connect,
                reader=managed_retired_reader,
                cluster_id=chat_cluster_id,
            )
            control_handlers["telegram"] = TelegramManagedLifecycleControlHandlerV2(
                authority_connect,
                load_chat,
                journal_connect=connect,
                retire_control=build_retired_telegram_control_callback(
                    chat_configuration,
                    tenant_id=runtime.tenant_id,
                    connect=connect,
                    authority_connect=authority_connect,
                    reader=managed_retired_reader,
                ),
            )
        else:
            assert isinstance(chat_configuration, DiscordSourceOnboardingRuntimeConfigV1)
            chat_retirement = build_retired_discord_delivery_v1(
                chat_configuration,
                tenant_id=runtime.tenant_id,
                connect=connect,
                authority_connect=authority_connect,
                reader=managed_retired_reader,
                cluster_id=chat_cluster_id,
                managed_gateway=True,
                maximum_concurrent_leases=2,
            )
            gateway_control = DiscordGatewayLifecycleControlHandlerV2(
                connect=authority_connect,
                load_current=chat_selection,
                reader=managed_retired_reader,
                credential_reference=reference,
                maximum_concurrent_leases=2,
                retire_control=build_retired_discord_gateway_control_v2(
                    chat_configuration,
                    tenant_id=runtime.tenant_id,
                    connect=connect,
                    authority_connect=authority_connect,
                    reader=managed_retired_reader,
                    managed_gateway=True,
                    maximum_concurrent_leases=2,
                ),
            )

            def handle_discord_control(payload: bytes, handler: Any = gateway_control) -> None:
                if (
                    json.loads(payload).get("schema_version")
                    == "discord-managed-gateway-control-v2"
                ):
                    handler(payload)
                else:
                    # Preserve informational V1 completion (REST empty pages and inactive
                    # legacy observations). Only exact managed V2 custody may mutate heads.
                    DiscordNativeControlV1.model_validate_json(payload, strict=True)

            control_handlers["discord"] = handle_discord_control
        chat_projector = ManagedNativeChatAuthorizationProjectorV2(authority_connect, load_chat)

        def observe_chat(
            envelope: NormalizedEnvelopeV1,
            authority: TrustedAuthorityV1,
            projector: ManagedNativeChatAuthorizationProjectorV2 = chat_projector,
        ) -> None:
            if not isinstance(authority, TrustedNativeChatAuthorityV1):
                raise TypeError("Managed chat observer received another source authority")
            projector.observe(envelope, authority)

        capabilities.append(
            replace(
                chat_capability,
                evidence_capability=replace(
                    chat_capability.evidence_capability,
                    authority_observer=observe_chat,
                    retire_delivery=chat_retirement,
                ),
            )
        )
    for machine in runtime.machine_sources:
        retirement = None
        if machine.source_key in {"figma", "grafana", "ashby", "hibob"}:
            cluster_id = environment.get("FYRALIS_KAFKA_CLUSTER_ID", "")
            if not cluster_id or cluster_id != cluster_id.strip():
                raise ValueError("FYRALIS_KAFKA_CLUSTER_ID is required for native retirement")
            retirement = build_retired_native_evidence_callback(
                machine,
                tenant_id=runtime.tenant_id,
                connect=connect,
                authority_connect=authority_connect,
                reader=managed_retired_reader,
                cluster_id=cluster_id,
            )
        if machine.source_key == "aws":

            def current_aws(configuration: Any = machine) -> Any:
                _recovery, _disabled, enabled, _canary = configuration.artifact_paths()
                value = _load_enabled_aws(enabled)
                if value is None:
                    raise PermissionError("AWS enabled authority is unavailable")
                if (
                    not value.enabled
                    or value.tenant_id != runtime.tenant_id
                    or value.source_instance_id != configuration.source_instance_id
                    or value.connector_installation_id != configuration.connector_installation_id
                    or value.installation_generation != configuration.installation_generation
                    or value.credential_reference != configuration.native_credential_reference
                    or source_lifecycles.latest_generation(
                        connector_installation_id=value.connector_installation_id,
                        minimum_generation=value.installation_generation,
                    )
                    != value.installation_generation
                ):
                    raise PermissionError("AWS enabled authority differs from current source")
                lifecycle = source_lifecycles.load(
                    connector_installation_id=value.connector_installation_id,
                    installation_generation=value.installation_generation,
                )
                target = configuration.target()
                expected_secret = f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
                expected_scope = tuple(
                    sorted(
                        [f"region:{region}" for region in value.selected_regions]
                        + [f"type:{kind}" for kind in value.selected_resource_types]
                    )
                )
                if (
                    lifecycle is None
                    or lifecycle.snapshot.state
                    not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                    or lifecycle.snapshot.secret_reference is None
                    or lifecycle.snapshot.secret_reference.secret_id != expected_secret
                    or lifecycle.snapshot.authority_reference
                    != f"account:{value.account_id}:role:{value.role_arn}"
                    or lifecycle.snapshot.selected_scope_ids != expected_scope
                ):
                    raise PermissionError("AWS authority differs from reviewed lifecycle")
                # The protected artifact must also match the acquisition owner's current grant.
                installed = value.acquisition_installation()
                with authority_connect() as connection:
                    row = connection.execute(
                        "SELECT installation_generation,source_type,authority_digest,credential_reference,enabled,paused "
                        "FROM connector_runtime.ingestion_installations "
                        "WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s",
                        (
                            installed.tenant_id,
                            installed.source_instance_id,
                            installed.connector_installation_id,
                        ),
                    ).fetchone()
                if row != (
                    installed.installation_generation,
                    "aws",
                    installed.authority_digest,
                    installed.credential_reference,
                    True,
                    False,
                ):
                    raise PermissionError("AWS authority differs from current acquisition grant")
                return value

            def aws_authority(assertion: AuthorityAssertionV1, load: Any = current_aws) -> Any:
                if assertion.tenant_id != runtime.tenant_id:
                    raise PermissionError("AWS authority belongs to another tenant")
                return trusted_aws_authority_v1(load())

            capabilities.append(
                bounded_source_ingestion_capability(
                    source="aws",
                    ingress_kinds=frozenset({"native_poll"}),
                    normalizer=PersistedAwsRawNormalizerV1(
                        state=PostgresAcquisitionState(authority_connect),
                        load_authority=current_aws,
                    ),
                    authority_loader=aws_authority,
                    accepted_normalizer_version="aws-evidence-v2",
                    descriptor_loader=descriptor,
                    coordinator=IngestionCoordinator(
                        connect,
                        ledger,
                        clock=clock.now,
                        accepted_normalizer_version="aws-evidence-v2",
                    ),
                )
            )
        elif machine.source_key in {"ashby", "hibob"}:

            def current_hr(configuration: Any = machine) -> Any:
                return load_current_hr_configuration_v1(
                    configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
                )

            capabilities.append(
                build_persisted_hr_ingestion_capability_v1(
                    source="ashby" if machine.source_key == "ashby" else "hibob",
                    connect=connect,
                    authority_connect=authority_connect,
                    load_authority=current_hr,
                    retire_delivery=retirement,
                    descriptor_loader=descriptor,
                    coordinator=IngestionCoordinator(
                        connect,
                        ledger,
                        clock=clock.now,
                        accepted_normalizer_version=f"{machine.source_key}-envelope-v2",
                    ),
                )
            )
        elif machine.source_key == "grafana":

            def current_grafana(configuration: Any = machine) -> Any:
                return load_current_grafana_configuration_v1(
                    configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
                )

            capabilities.append(
                build_grafana_ingestion_capability(
                    connect=connect,
                    authority_connect=authority_connect,
                    load_authority=current_grafana,
                    retire_delivery=retirement,
                    descriptor_loader=descriptor,
                    coordinator=IngestionCoordinator(
                        connect,
                        ledger,
                        clock=clock.now,
                        accepted_normalizer_version=GRAFANA_MANAGED_NORMALIZER_VERSION,
                    ),
                    now=clock.now,
                )
            )
        elif machine.source_key == "figma":

            def current_figma(configuration: Any = machine) -> Any:
                return load_current_figma_configuration_v1(
                    configuration, store=source_lifecycles, tenant_id=runtime.tenant_id
                )

            capabilities.append(
                build_persisted_figma_ingestion_capability(
                    connect=connect,
                    authority_connect=authority_connect,
                    state=PostgresAcquisitionState(authority_connect),
                    reader=_CanonicalOnlyRawReader(),
                    load_authority=current_figma,
                    retire_delivery=retirement,
                    descriptor_loader=descriptor,
                    coordinator=IngestionCoordinator(
                        connect,
                        ledger,
                        clock=clock.now,
                        accepted_normalizer_version="figma-file-snapshot-v2",
                    ),
                )
            )
            control_handlers["figma"] = FigmaFolderInventoryProjector(
                connect,
                current_figma,
                authority_connect=authority_connect,
                retire_control=build_retired_figma_control_callback(
                    machine,
                    tenant_id=runtime.tenant_id,
                    connect=connect,
                    authority_connect=authority_connect,
                    reader=managed_retired_reader,
                    cluster_id=cluster_id,
                ),
            ).observe_control
    if not capabilities:
        return compose_role_process(RuntimeRole.EVIDENCE_COORDINATOR, environment)
    process = compose_concrete_evidence_coordinator_role_process(
        environment,
        capabilities=StaticIngestionCapabilitiesV1(tuple(capabilities)),
        control_handlers=control_handlers,
        configuration=EvidenceCoordinatorRuntimeConfigV1(
            normalized_consumer_kafka=_kafka_configuration(environment),
            consumer_group_id=environment.get(
                "FYRALIS_EVIDENCE_CONSUMER_GROUP", "fyralis-native-evidence-v1"
            ),
            cluster_id=environment.get("FYRALIS_KAFKA_CLUSTER_ID", "fyralis-native"),
        ),
        normalized_transport_password=lambda: environment.get(
            "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL",
            environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL"),
        ),
        database_url=lambda: environment["FYRALIS_DATABASE_URL"],
        clock=clock.now,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
    )
    if process.runtime is None:
        return process
    original_close = process.runtime.close

    def close() -> None:
        try:
            original_close()
        finally:
            managed_retired_reader.close()

    return replace(process, runtime=replace(process.runtime, close=close))


class _PendingRetiredRawReader:
    def __init__(self, environment: Mapping[str, str], injected: RawObjectReader | None) -> None:
        self._environment = environment
        self._injected = injected
        self._store: S3RawObjectStore | None = None

    def read(self, object_key: str) -> bytes:
        if self._injected is not None:
            return self._injected.read(object_key)
        if self._store is None:
            self._store = S3RawObjectStore(_object_configuration(self._environment))
        return self._store.read(object_key)

    def close(self) -> None:
        if self._store is not None:
            self._store.close()
            self._store = None


class _CanonicalOnlyRawReader:
    def read(self, object_key: str) -> bytes:
        raise RuntimeError("Raw bytes belong to the raw-normalizer role, not canonical projection")
