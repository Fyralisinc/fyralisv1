"""Bind an enabled Fireflies onboarding generation to its native acquisition worker."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from fyralis.app.source_activation_supervisor import SourceAcquisitionBindingV1
from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.fireflies import (
    FirefliesAcquisitionError,
    FirefliesGovernedAcquisitionWorker,
    FirefliesGraphQLClientV1,
    FirefliesInstallationConfigV1,
    FirefliesResourceClientV1,
    fireflies_acquisition_installation_v1,
    fireflies_poll_resource_v1,
)
from fyralis.connectors.fireflies.governed import FirefliesRawCustody
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    PostgresAcquisitionState,
    RawBroker,
)

LoadFirefliesConfigurationV1 = Callable[[], FirefliesInstallationConfigV1 | None]
LoadFirefliesLifecycleV1 = Callable[
    [FirefliesInstallationConfigV1], SourceConnectionLifecycleV1 | None
]
ResolveFirefliesCredentialV1 = Callable[
    [FirefliesInstallationConfigV1], SourceRuntimeCredentialV1
]


class FirefliesActivationBindingProviderV1:
    """Discover one reviewed generation and keep its governed native runner stable."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadFirefliesConfigurationV1,
        load_lifecycle: LoadFirefliesLifecycleV1,
        resolve_credential: ResolveFirefliesCredentialV1,
        objects: FirefliesRawCustody,
        broker: RawBroker,
        backfill_start: datetime,
        backfill_end: datetime,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if (
            backfill_start.tzinfo is None
            or backfill_start.utcoffset() is None
            or backfill_end.tzinfo is None
            or backfill_end.utcoffset() is None
            or backfill_start >= backfill_end
        ):
            raise ValueError("Fireflies activation requires an ordered aware backfill window")
        if not owner_id.strip():
            raise ValueError("Fireflies activation owner cannot be blank")
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._objects = objects
        self._broker = broker
        self._backfill_start = backfill_start
        self._backfill_end = backfill_end
        self._owner_id = owner_id
        self._now = now
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        configuration = self._load_enabled()
        if configuration is None:
            return ()
        if not configuration.enabled:
            raise FirefliesAcquisitionError("Fireflies activation artifact is disabled")
        lifecycle = self._load_lifecycle(configuration)
        if lifecycle is None:
            return ()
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
        self, configuration: FirefliesInstallationConfigV1
    ) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Fireflies activation clock must be timezone-aware")
        installation = fireflies_acquisition_installation_v1(configuration)
        backfill = fireflies_poll_resource_v1(
            installation,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=self._backfill_start,
            range_end=self._backfill_end,
        )
        live = fireflies_poll_resource_v1(
            installation,
            lane=AcquisitionLaneV1.LIVE,
        )
        self._state.register_installation(installation, now=observed_at)
        self._state.register_resource(backfill, now=observed_at)
        self._state.register_resource(live, now=observed_at)

        def current_configuration() -> FirefliesInstallationConfigV1:
            current = self._load_enabled()
            if current != configuration:
                raise FirefliesAcquisitionError(
                    "Fireflies activation generation changed during acquisition"
                )
            return configuration

        provider_client = FirefliesGraphQLClientV1(
            configuration,
            self._resolve_credential(configuration),
        )
        worker = FirefliesGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=FirefliesResourceClientV1(
                provider_client,
                current_configuration=current_configuration,
            ),
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            (durable_cycle_complete_probe_v1(self._state, installation, backfill),),
            now=self._now,
        )


__all__ = ["FirefliesActivationBindingProviderV1"]
