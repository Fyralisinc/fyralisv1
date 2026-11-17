"""Bind an enabled Fireflies onboarding generation to its native acquisition worker."""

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
from fyralis.connectors.fireflies.postgres import FirefliesTranscriptCustodyStoreV1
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
ResolveFirefliesCredentialV1 = Callable[[FirefliesInstallationConfigV1], SourceRuntimeCredentialV1]


class FirefliesActivationBindingProviderV1:
    """Discover one reviewed generation and keep its governed native runner stable."""

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadFirefliesConfigurationV1,
        load_lifecycle: LoadFirefliesLifecycleV1,
        resolve_credential: ResolveFirefliesCredentialV1,
        credential_reference: str,
        objects: FirefliesRawCustody,
        broker: RawBroker,
        backfill_start: datetime,
        backfill_end: datetime,
        owner_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        transcript_custody: FirefliesTranscriptCustodyStoreV1 | None = None,
    ) -> None:
        if (
            backfill_start.tzinfo is None
            or backfill_start.utcoffset() is None
            or backfill_end.tzinfo is None
            or backfill_end.utcoffset() is None
            or backfill_start >= backfill_end
        ):
            raise ValueError("Fireflies activation requires an ordered aware backfill window")
        if not credential_reference.startswith("secret://"):
            raise ValueError("Fireflies activation credential reference must be opaque")
        if not owner_id.strip():
            raise ValueError("Fireflies activation owner cannot be blank")
        self._state = state
        self._load_enabled = load_enabled
        self._load_lifecycle = load_lifecycle
        self._resolve_credential = resolve_credential
        self._credential_reference = credential_reference
        self._objects = objects
        self._broker = broker
        self._backfill_start = backfill_start
        self._backfill_end = backfill_end
        self._owner_id = owner_id
        self._now = now
        self._transcript_custody = transcript_custody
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
        snapshot = lifecycle.snapshot
        expected_scopes = (f"coverage:{configuration.coverage_mode.value}",)
        if (
            snapshot.connector_installation_id != configuration.connector_installation_id
            or snapshot.installation_generation != configuration.installation_generation
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._credential_reference
            or snapshot.authority_reference != configuration.expected_user_id
            or snapshot.selected_scope_ids != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise FirefliesAcquisitionError(
                "Fireflies activation artifact does not match reviewed lifecycle authority"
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
        persisted_backfill = self._state.registered_resource(
            installation, resource_id=backfill.resource_id, lane=backfill.lane
        )
        if persisted_backfill is None:
            self._state.register_resource(backfill, now=observed_at)
        else:
            backfill = persisted_backfill
        if (
            self._state.registered_resource(
                installation, resource_id=live.resource_id, lane=live.lane
            )
            is None
        ):
            self._state.register_resource(live, now=observed_at)

        def current_configuration() -> FirefliesInstallationConfigV1:
            current = self._load_enabled()
            if current != configuration:
                raise FirefliesAcquisitionError(
                    "Fireflies activation generation changed during acquisition"
                )
            return configuration

        def new_client() -> FirefliesResourceClientV1:
            current_configuration()
            credential = self._resolve_credential(configuration)
            current_configuration()
            return FirefliesResourceClientV1(
                FirefliesGraphQLClientV1(configuration, credential),
                current_configuration=current_configuration,
            )

        worker = FirefliesGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            client=new_client(),
            new_cycle_client=new_client,
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
            transcript_custody=self._transcript_custody,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            (durable_cycle_complete_probe_v1(self._state, installation, backfill),),
            now=self._now,
        )


__all__ = ["FirefliesActivationBindingProviderV1"]
