"""Bind reviewed Grafana authority to bounded reconciliation and webhook durability."""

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
from fyralis.connectors.grafana import (
    GrafanaAcquisitionError,
    GrafanaGovernedAcquisitionWorker,
    GrafanaInstallationConfigV1,
    GrafanaRawCustody,
    GrafanaReadOnlyClientV1,
    grafana_acquisition_installation_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_poll_resource_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import AcquisitionLaneV1, PostgresAcquisitionState, RawBroker

LoadGrafanaConfigurationV1 = Callable[[], GrafanaInstallationConfigV1 | None]
LoadGrafanaLifecycleV1 = Callable[[GrafanaInstallationConfigV1], SourceConnectionLifecycleV1 | None]
ResolveGrafanaCredentialV1 = Callable[[GrafanaInstallationConfigV1], SourceRuntimeCredentialV1]


class GrafanaActivationBindingProviderV1:
    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        load_enabled: LoadGrafanaConfigurationV1,
        load_lifecycle: LoadGrafanaLifecycleV1,
        resolve_credential: ResolveGrafanaCredentialV1,
        credential_reference: str,
        objects: GrafanaRawCustody,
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
            raise ValueError("Grafana activation requires an ordered aware backfill window")
        if not credential_reference.startswith("secret://"):
            raise ValueError("Grafana activation credential reference must be opaque")
        if not owner_id.strip():
            raise ValueError("Grafana activation owner cannot be blank")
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
        self._generation_key: tuple[str, int] | None = None
        self._runner: GovernedNativeAcquisitionRunnerV1 | None = None

    def __call__(self) -> Sequence[SourceAcquisitionBindingV1]:
        configuration = self._load_enabled()
        if configuration is None:
            return ()
        if not configuration.enabled:
            raise GrafanaAcquisitionError("Grafana activation artifact is disabled")
        lifecycle = self._load_lifecycle(configuration)
        if lifecycle is None:
            return ()
        snapshot = lifecycle.snapshot
        expected_scopes = _selected_scopes(configuration)
        if (
            snapshot.connector_installation_id != configuration.connector_installation_id
            or snapshot.installation_generation != configuration.installation_generation
            or snapshot.secret_reference is None
            or snapshot.secret_reference.secret_id != self._credential_reference
            or snapshot.authority_reference != f"org:{configuration.expected_organization_id}"
            or snapshot.selected_scope_ids != expected_scopes
            or snapshot.state
            not in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        ):
            raise GrafanaAcquisitionError(
                "Grafana activation artifact does not match reviewed lifecycle authority"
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
        self, configuration: GrafanaInstallationConfigV1
    ) -> GovernedNativeAcquisitionRunnerV1:
        observed_at = self._now()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Grafana activation clock must be timezone-aware")
        installation = grafana_acquisition_installation_v1(configuration)
        resource_ids = (
            [f"folders:{value}" for value in configuration.selected_folder_uids]
            + [f"dashboards:{value}" for value in configuration.selected_dashboard_uids]
            + [f"alert_rules:{value}" for value in configuration.selected_alert_rule_uids]
            + [
                grafana_annotation_scope_resource_id_v1(scope)
                for scope in configuration.annotation_scopes
            ]
        )
        backfills = tuple(
            grafana_poll_resource_v1(
                installation,
                resource_id=resource_id,
                lane=AcquisitionLaneV1.BACKFILL,
                range_start=self._backfill_start,
                range_end=self._backfill_end,
            )
            for resource_id in resource_ids
        )
        lives = tuple(
            grafana_poll_resource_v1(
                installation,
                resource_id=resource_id,
                lane=AcquisitionLaneV1.LIVE,
            )
            for resource_id in resource_ids
        )
        self._state.register_installation(installation, now=observed_at)
        for resource in (*backfills, *lives):
            if (
                self._state.registered_resource(
                    installation,
                    resource_id=resource.resource_id,
                    lane=resource.lane,
                )
                is None
            ):
                self._state.register_resource(resource, now=observed_at)

        def current_configuration() -> GrafanaInstallationConfigV1:
            current = self._load_enabled()
            if current != configuration:
                raise GrafanaAcquisitionError(
                    "Grafana activation generation changed during acquisition"
                )
            return configuration

        def new_client() -> GrafanaReadOnlyClientV1:
            current_configuration()
            credential = self._resolve_credential(configuration)
            current_configuration()
            return GrafanaReadOnlyClientV1(configuration, credential)

        worker = GrafanaGovernedAcquisitionWorker(
            state=self._state,
            installation=installation,
            configuration=configuration,
            current_configuration=current_configuration,
            client=new_client(),
            new_cycle_client=new_client,
            objects=self._objects,
            broker=self._broker,
            owner_id=self._owner_id,
        )
        return GovernedNativeAcquisitionRunnerV1(
            worker,
            tuple(
                durable_cycle_complete_probe_v1(self._state, installation, resource)
                for resource in backfills
            ),
            now=self._now,
        )


def _selected_scopes(configuration: GrafanaInstallationConfigV1) -> tuple[str, ...]:
    return tuple(
        sorted(
            [f"folder:{value}" for value in configuration.selected_folder_uids]
            + [f"dashboard:{value}" for value in configuration.selected_dashboard_uids]
            + [f"alert:{value}" for value in configuration.selected_alert_rule_uids]
        )
    )


__all__ = ["GrafanaActivationBindingProviderV1"]
