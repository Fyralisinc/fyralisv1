"""Reviewed latest-generation reconnect for the three bounded API-key sources."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_machine_recovery import (
    MachineCredentialRecoveryRecordV1,
    MachineCredentialRecoveryStoreV1,
)

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_machine_runtime import MachineSourceOnboardingRuntimeV1


def machine_runtime_generation_v1(config: Any, generation: int) -> Any:
    if type(generation) is not int or generation < config.installation_generation:
        raise ValueError("Machine runtime generation is below its configured floor")
    if generation == config.installation_generation:
        return config
    return config.model_copy(
        update={
            "installation_generation": generation,
            "artifact_directory": config.artifact_directory / f"generation-{generation}",
        }
    )


class CurrentMachineHttpApp:
    def __init__(self, current: Any) -> None:
        self._current = current

    def allows_unauthenticated(self, _method: str, _path: str) -> bool:
        return False

    def handle(self, *args: Any, **kwargs: Any) -> Any:
        return self._current().mounted_app.handle(*args, **kwargs)


def compose_current_machine_runtime(config: Any, **values: Any) -> MachineSourceOnboardingRuntimeV1:
    from fyralis.app.source_onboarding_machine_runtime import (
        MachineSourceOnboardingRuntimeV1,
        _MountedMachineActions,
        compose_machine_source_onboarding_runtime_v1,
    )

    if config.source_key not in {"fireflies", "grafana", "figma", "ashby", "hibob"}:
        raise ValueError("Reviewed machine successor is not supported for this source")
    store = values["store"]
    cached: Any = None
    generation = config.installation_generation

    def current() -> Any:
        nonlocal cached, generation
        latest = store.latest_generation(
            connector_installation_id=config.connector_installation_id,
            minimum_generation=config.installation_generation,
        )
        saved = store.load(
            connector_installation_id=config.connector_installation_id,
            installation_generation=latest,
        )
        if (
            saved is not None
            and latest > config.installation_generation
            and (saved.snapshot.state is SourceConnectionStateV1.SETUP)
        ):
            pending_path = machine_runtime_generation_v1(config, latest).artifact_paths()[0]
            if pending_path.exists():
                pending = MachineCredentialRecoveryStoreV1(pending_path).load()
                previous = store.load(
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=latest - 1,
                )
                if (
                    pending.source_key != config.source_key
                    or pending.connector_installation_id != config.connector_installation_id
                    or pending.installation_generation != latest
                    or pending.authority_reference is not None
                    or pending.discovered_scopes
                    or pending.selected_scope_ids
                    or pending.canary_item_count is not None
                    or previous is None
                    or previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
                    or previous.snapshot.secret_reference is None
                ):
                    raise ValueError("Pending successor setup differs from the retired source")
                saved.record_authorization_ready(
                    installation_generation=latest,
                    secret_reference=previous.snapshot.secret_reference,
                )
        if (
            cached is None
            or generation != latest
            or (saved is not None and saved.snapshot != cached.binding.lifecycle.snapshot)
        ):
            cached = compose_machine_source_onboarding_runtime_v1(
                machine_runtime_generation_v1(config, latest), **values, _dynamic_machine=False
            )
            generation = latest
            cached.mounted_app._reconnect = lambda expected=latest: reconnect(expected)
        return cached

    def reconnect(expected: int) -> None:
        active = current()
        snapshot = active.binding.lifecycle.snapshot
        if snapshot.installation_generation != expected:
            raise ValueError("Reconnect generation is stale; return to current setup")
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            raise ValueError("Finish or explicitly disconnect the current reviewed source first")
        previous = machine_runtime_generation_v1(config, expected)
        recovery = MachineCredentialRecoveryStoreV1(previous.artifact_paths()[0]).load()
        if snapshot.secret_reference is None or snapshot.authority_reference is None:
            raise ValueError("Reconnect requires the previous reviewed provider authority")
        successor_path = machine_runtime_generation_v1(config, expected + 1).artifact_paths()[0]
        pending = MachineCredentialRecoveryRecordV1(
            source_key=config.source_key,
            connector_installation_id=config.connector_installation_id,
            installation_generation=expected + 1,
            setup_values=recovery.setup_values,
        )
        # Persist retryable successor setup before retiring the current native grant. This
        # secret-free file grants no authority and is safe if the database transition fails.
        MachineCredentialRecoveryStoreV1(successor_path).save(pending)
        active.mounted_app._bridge.prepare_reviewed_successor(installation_generation=expected)
        next_lifecycle = store.start_successor(
            connector_installation_id=config.connector_installation_id,
            predecessor_generation=expected,
        )
        next_lifecycle.record_authorization_ready(
            installation_generation=expected + 1, secret_reference=snapshot.secret_reference
        )

    initial = current()
    return MachineSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(
            initial.binding.lifecycle,
            _MountedMachineActions(),
            lifecycle_provider=lambda: current().binding.lifecycle,
        ),
        mounted_app=CurrentMachineHttpApp(current),
    )


class CurrentMachineGuard:
    def __init__(self, config: Any, store: Any, lifecycle: Any) -> None:
        self.config, self.store, self.lifecycle = config, store, lifecycle

    def validate(self) -> None:
        c = self.config
        latest = self.store.latest_generation(
            connector_installation_id=c.connector_installation_id,
            minimum_generation=c.installation_generation,
        )
        saved = self.store.load(
            connector_installation_id=c.connector_installation_id,
            installation_generation=c.installation_generation,
        )
        if latest != c.installation_generation or (
            saved is not None and saved.snapshot != self.lifecycle.snapshot
        ):
            raise SourceConnectionGenerationError(
                "Machine generation is stale; return to current setup"
            )

    def operation(self, action: Any, *, states: set[SourceConnectionStateV1] | None = None) -> Any:
        def run(*args: Any, **kwargs: Any) -> Any:
            self.validate()
            if states is not None and self.lifecycle.snapshot.state not in states:
                raise ValueError("Credential operation is fenced by the current source state")
            return action(*args, **kwargs)

        return run

    def verify(self, action: Any) -> Any:
        def run(*args: Any, **kwargs: Any) -> Any:
            self.validate()
            result = action(*args, **kwargs)
            if self.config.installation_generation > 1:
                previous = self.store.load(
                    connector_installation_id=self.config.connector_installation_id,
                    installation_generation=self.config.installation_generation - 1,
                )
                if (
                    previous is not None
                    and previous.snapshot.authority_reference is not None
                    and (result.authority_reference != previous.snapshot.authority_reference)
                ):
                    raise ValueError(
                        "Provider authority differs; supply the reviewed account credential "
                        "and verify again"
                    )
            self.validate()
            return result

        return run


class GuardedMachineResolver:
    def __init__(
        self,
        resolver: Any,
        guard: CurrentMachineGuard,
        *,
        main_credential_resolver: Any = None,
        prepare_retained: Any = None,
    ) -> None:
        self._resolver, self._guard = resolver, guard
        self._main_credential_resolver = main_credential_resolver
        self._prepare_retained = prepare_retained

    def resolve(self, reference: Any) -> Any:
        self._guard.validate()
        if self._guard.lifecycle.snapshot.state in {
            SourceConnectionStateV1.PAUSED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            raise ValueError("Machine source is paused or disconnected; return to current setup")
        target = self._guard.config.target()
        main_reference = (
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )
        if self._main_credential_resolver is not None and reference.secret_id == main_reference:
            if self._prepare_retained is not None:
                self._prepare_retained(reference)
            return self._main_credential_resolver.resolve(reference)
        return self._resolver.resolve(reference)


class GuardedMachineCredentialStore:
    def __init__(self, store: Any, guard: CurrentMachineGuard) -> None:
        self._store, self._guard = store, guard

    def put(self, **values: Any) -> Any:
        self._guard.validate()
        if self._guard.lifecycle.snapshot.state not in {
            SourceConnectionStateV1.SETUP,
            SourceConnectionStateV1.AUTHORIZATION_READY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            raise ValueError("Credential mutation is fenced by the current source state")
        return self._store.put(**values)
