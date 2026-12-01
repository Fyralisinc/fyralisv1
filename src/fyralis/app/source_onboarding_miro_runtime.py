"""Miro-only latest-generation onboarding and locally fenced fresh consent."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_machine_recovery import MachineCredentialRecoveryStoreV1
from fyralis.app.source_onboarding_miro_oauth import MiroOAuthError

if TYPE_CHECKING:
    from fyralis.app.source_onboarding_machine_runtime import MachineSourceOnboardingRuntimeV1


class CurrentMiroHttpApp:
    def __init__(self, current: Any) -> None:
        self._current = current

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        # Callback routing must not construct/resolve a provider grant before session dispatch.
        from fyralis.app.source_onboarding_miro_http import MiroSourceOnboardingHttpApp

        return MiroSourceOnboardingHttpApp.allows_unauthenticated(method, path)

    def handle(self, *args: Any, **kwargs: Any) -> Any:
        return self._current().mounted_app.handle(*args, **kwargs)


def compose_current_miro_runtime(config: Any, **values: Any) -> MachineSourceOnboardingRuntimeV1:
    from fyralis.app.source_onboarding_machine_runtime import (
        MachineSourceOnboardingRuntimeV1,
        _MountedMachineActions,
        compose_machine_source_onboarding_runtime_v1,
        miro_runtime_generation_v1,
    )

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
            cached is None
            or generation != latest
            or (saved is not None and saved.snapshot != cached.binding.lifecycle.snapshot)
        ):
            team = None
            if saved is not None and saved.snapshot.authority_reference is not None:
                reference = saved.snapshot.authority_reference
                if reference.startswith("team:") and ":user:" in reference:
                    team = reference[5:].partition(":user:")[0]
            elif saved is not None and saved.snapshot.state is not SourceConnectionStateV1.SETUP:
                recovery_path = miro_runtime_generation_v1(config, latest).artifact_paths()[0]
                recovery = MachineCredentialRecoveryStoreV1(recovery_path).load()
                team = dict(recovery.setup_values).get("team_id")
            if latest > config.installation_generation:
                previous = store.load(
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=latest - 1,
                )
                if previous is None:
                    raise ValueError("Miro predecessor approval is unavailable")
                authority = previous.snapshot.authority_reference
                if (
                    authority is not None
                    and authority.startswith("team:")
                    and ":user:" in authority
                ):
                    team = authority[5:].partition(":user:")[0]
                else:
                    predecessor = miro_runtime_generation_v1(config, latest - 1)
                    recovery = MachineCredentialRecoveryStoreV1(
                        predecessor.artifact_paths()[0]
                    ).load()
                    team = dict(recovery.setup_values).get("team_id")
                if not team:
                    raise ValueError("Miro predecessor team is unavailable")
            cached = compose_machine_source_onboarding_runtime_v1(
                miro_runtime_generation_v1(config, latest),
                **values,
                _dynamic_miro=False,
                _expected_miro_team_id=team,
            )
            generation = latest
            cached.mounted_app._reconnect = lambda expected=latest: reconnect(expected)
        return cached

    def reconnect(expected_generation: int) -> None:
        runtime = current()
        snapshot = runtime.binding.lifecycle.snapshot
        if snapshot.installation_generation != expected_generation:
            raise MiroOAuthError("Miro reconnect generation is stale")
        if snapshot.state is SourceConnectionStateV1.SETUP:
            raise MiroOAuthError("Finish the current Miro authorization first")
        versions = store.credential_version_store(
            source_key="miro",
            connector_installation_id=config.connector_installation_id,
            installation_generation=snapshot.installation_generation,
        )
        active, pending = versions.active(), versions.pending()
        now, owner = datetime.now(UTC), secrets.token_urlsafe(18)
        if active is not None and not versions.claim_refresh(
            active.credential_version,
            owner=owner,
            now=now,
            lease_expires_at=now + timedelta(minutes=2),
        ):
            raise MiroOAuthError("Wait for the in-flight Miro refresh, then retry reconnect")
        # This is a reviewed local handoff, not a provider revoke. Retire every usable old
        # version before allocating the disabled successor or exposing a fresh OAuth state.
        if pending is not None:
            versions.require_reconnect(pending.credential_version, now=now)
        if active is not None:
            versions.require_reconnect(
                active.credential_version, now=now, expected_refresh_owner=owner
            )
        lifecycle = runtime.binding.lifecycle
        if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
            lifecycle.disconnect(installation_generation=snapshot.installation_generation)
        store.start_successor(
            connector_installation_id=config.connector_installation_id,
            predecessor_generation=snapshot.installation_generation,
        )

    initial = current()
    return MachineSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(
            initial.binding.lifecycle,
            _MountedMachineActions(),
            lifecycle_provider=lambda: current().binding.lifecycle,
        ),
        mounted_app=CurrentMiroHttpApp(current),
    )


class MiroVersionedCredentialStore(VersionedSourceCredentialStoreV1):
    """Fence a stale HTTP/refresh closure before digest staging or external Secret writes."""

    def __init__(self, *args: Any, validate_current: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._validate_current = validate_current

    def put(self, **values: Any) -> Any:
        self._validate_current()
        return super().put(**values)


class MiroCredentialResolver(VersionedSourceCredentialResolverV1):
    def __init__(self, *args: Any, validate_current: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._validate_current = validate_current

    def resolve(self, reference: Any) -> Any:
        self._validate_current()
        # Expired pending bytes cannot become an active credential after a delayed mount.
        # Preserve the generic digest promotion; expiry is checked before mount confirmation.
        from datetime import UTC, datetime

        from fyralis.connectors.http import SourceAuthenticationError

        pending = self._versions.pending()
        if (
            pending is not None
            and pending.provider_expires_at is not None
            and pending.provider_expires_at <= datetime.now(UTC)
        ):
            self._versions.require_reconnect(pending.credential_version, now=datetime.now(UTC))
            raise SourceAuthenticationError(
                "Miro pending credential expired; reconnect is required"
            )
        return super().resolve(reference)
