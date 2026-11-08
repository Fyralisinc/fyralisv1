"""Bind an enabled Telegram onboarding generation to native TDLib acquisition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState, RawBroker
from fyralis.connectors.telegram import (
    TelegramAcquisitionClientV1,
    TelegramAcquisitionError,
    TelegramGovernedAcquisitionWorker,
    TelegramInstallationConfigV1,
    TelegramProcessTransportV1,
    telegram_acquisition_installation_v1,
    telegram_live_resources_v1,
)
from fyralis.connectors.telegram.governed import TelegramRawCustody

LoadTelegramConfigurationV1 = Callable[[], TelegramInstallationConfigV1 | None]
LoadTelegramLifecycleV1 = Callable[
    [TelegramInstallationConfigV1], SourceConnectionLifecycleV1 | None
]


class TelegramActivationBindingProviderV1:
    """Run selected-chat history and continuous update acquisition from one TDLib owner."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadTelegramConfigurationV1,
        load_lifecycle: LoadTelegramLifecycleV1,
        transport: TelegramProcessTransportV1,
        session_reference: str,
        objects: TelegramRawCustody,
        broker: RawBroker,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not session_reference.startswith("secret://"):
            raise ValueError("Telegram activation session reference must be opaque")
        if not owner_id.strip():
            raise ValueError("Telegram activation owner cannot be blank")
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._transport = transport
        self._session_reference = session_reference
        self._objects = objects
        self._broker = broker
        self._owner_id = owner_id
        self._now = now
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        configuration = self._load_enabled()
        if configuration is None:
            return ()
        if not configuration.enabled:
            raise TelegramAcquisitionError("Telegram activation artifact is disabled")
        lifecycle = self._load_lifecycle(configuration)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        if (
            snapshot.connector_installation_id
            != configuration.connector_installation_id
            or snapshot.installation_generation
            != configuration.installation_generation
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._session_reference
            or snapshot.authority_reference
            != str(configuration.expected_account_user_id)
            or frozenset(snapshot.selected_scope_ids)
            != frozenset(str(item.chat_id) for item in configuration.selected_dialogs)
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise TelegramAcquisitionError(
                "Telegram activation artifact does not match reviewed lifecycle authority"
            )
        key = (
            configuration.connector_installation_id,
            configuration.installation_generation,
        )
        if self._generation_key != key:
            self._runner = self._build_runner(configuration)
            self._generation_key = key
        assert self._runner is not None
        return (SourceAcquisitionBindingV1(lifecycle, self._runner),)

    def _build_runner(
        self, configuration: TelegramInstallationConfigV1
    ) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Telegram activation clock must be timezone-aware")
        installation = telegram_acquisition_installation_v1(configuration)
        resources = telegram_live_resources_v1(configuration)
        self._state.register_installation(installation, now=observed_at)
        for resource in resources:
            self._state.register_resource(resource, now=observed_at)

        def current_configuration() -> TelegramInstallationConfigV1:
            current = self._load_enabled()
            if current != configuration:
                raise TelegramAcquisitionError(
                    "Telegram activation generation changed during acquisition"
                )
            return configuration

        worker = TelegramGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            configuration=configuration,
            client=TelegramAcquisitionClientV1(
                configuration,
                self._transport,
                current_configuration=current_configuration,
            ),
            current_configuration=current_configuration,
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        history_resources = tuple(
            resource for resource in resources if resource.resource_id.endswith(":history")
        )
        if not history_resources:
            raise TelegramAcquisitionError(
                "Telegram activation requires at least one selected history resource"
            )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            tuple(
                durable_cycle_complete_probe_v1(self._state, installation, resource)
                for resource in history_resources
            ),
            now=self._now,
        )


__all__ = ["TelegramActivationBindingProviderV1"]
