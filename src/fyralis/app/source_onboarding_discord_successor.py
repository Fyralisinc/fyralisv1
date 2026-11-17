"""Reviewed Discord successor setup using the existing native lifecycle store."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_discord import DiscordOnboardingIdentityV1

if TYPE_CHECKING:
    from fyralis.app.source_connection_lifecycle import SourceConnectionLifecycleV1
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_credential_custody import KubernetesSecretPatch
    from fyralis.app.source_onboarding_discord_runtime import (
        DiscordSourceOnboardingRuntimeConfigV1,
        DiscordSourceOnboardingRuntimeV1,
    )
    from fyralis.connectors.discord import DiscordNativeAuthorityV1


class CurrentDiscordGuardV1:
    def __init__(
        self,
        config: DiscordSourceOnboardingRuntimeConfigV1,
        store: PostgresSourceConnectionStoreV1,
        lifecycle: SourceConnectionLifecycleV1,
    ) -> None:
        self.config, self.store, self.lifecycle = config, store, lifecycle

    def validate(self) -> None:
        authority = self.config.authority
        latest = self.store.latest_generation(
            connector_installation_id=authority.connector_installation_id,
            minimum_generation=authority.installation_generation,
        )
        saved = self.store.load(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
        )
        if latest != authority.installation_generation or (
            saved is not None and saved.snapshot != self.lifecycle.snapshot
        ):
            raise SourceConnectionGenerationError(
                "Discord generation is stale; return to current setup"
            )

    def _previous_reference(self) -> tuple[str, str, str] | None:
        generation = self.config.authority.installation_generation
        if generation <= 1:
            return None
        previous = self.store.load(
            connector_installation_id=self.config.authority.connector_installation_id,
            installation_generation=generation - 1,
        )
        if previous is None:
            return None
        reference = previous.snapshot.authority_reference
        if previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED or reference is None:
            raise TrialOnboardingError("Discord predecessor must be reviewed and disconnected")
        fields = reference.split(":")
        if len(fields) != 4 or fields[0] != "discord-installation":
            raise TrialOnboardingError("Discord predecessor authority is malformed")
        return fields[1], fields[2], fields[3]

    def verify_identity(self, identity: DiscordOnboardingIdentityV1) -> None:
        self.validate()
        previous = self._previous_reference()
        if previous is not None and (
            (identity.application_id, identity.bot_user_id) != previous[:2]
            or previous[2] not in {guild.guild_id for guild in identity.guilds}
        ):
            raise TrialOnboardingError(
                "Supply the previously reviewed Discord application's bot token"
            )

    def verify_authority(self, authority: DiscordNativeAuthorityV1) -> None:
        self.validate()
        previous = self._previous_reference()
        if (
            previous is not None
            and (authority.application_id, authority.bot_user_id, authority.guild_id) != previous
        ):
            raise TrialOnboardingError(
                "Discord successor must retain its reviewed application, bot and guild"
            )


class _CurrentDiscordHttpApp:
    def __init__(self, current: Callable[[], DiscordSourceOnboardingRuntimeV1]) -> None:
        self._current = current

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        return False

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        return self._current().mounted_app.handle(
            method, path, headers, body, csrf_token=csrf_token
        )


def compose_current_discord_runtime_v1(
    config: DiscordSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    patch_secret: KubernetesSecretPatch | None = None,
) -> DiscordSourceOnboardingRuntimeV1:
    from fyralis.app.source_onboarding_discord_runtime import (
        DiscordSourceOnboardingRuntimeV1,
        _MountedDiscordActions,
        compose_discord_source_onboarding_runtime_v1,
        discord_runtime_generation_v1,
    )

    cached: DiscordSourceOnboardingRuntimeV1 | None = None
    generation = config.authority.installation_generation

    def current() -> DiscordSourceOnboardingRuntimeV1:
        nonlocal cached, generation
        latest = store.latest_generation(
            connector_installation_id=config.authority.connector_installation_id,
            minimum_generation=config.authority.installation_generation,
        )
        saved = store.load(
            connector_installation_id=config.authority.connector_installation_id,
            installation_generation=latest,
        )
        if (
            cached is None
            or generation != latest
            or (saved is not None and saved.snapshot != cached.binding.lifecycle.snapshot)
        ):

            def reconnect_current() -> None:
                reconnect(latest)

            cached = compose_discord_source_onboarding_runtime_v1(
                discord_runtime_generation_v1(config, latest),
                tenant_id=tenant_id,
                origin=origin,
                store=store,
                patch_secret=patch_secret,
                _dynamic_discord=False,
                _reconnect=reconnect_current,
            )
            generation = latest
        return cached

    def reconnect(expected: int) -> None:
        runtime = current()
        lifecycle = runtime.binding.lifecycle
        snapshot = lifecycle.snapshot
        if snapshot.installation_generation != expected:
            raise SourceConnectionGenerationError(
                "Discord reconnect is stale; return to current setup"
            )
        if (
            snapshot.state
            not in {
                SourceConnectionStateV1.ACTIVE,
                SourceConnectionStateV1.HEALTHY,
                SourceConnectionStateV1.ACTION_REQUIRED,
                SourceConnectionStateV1.DISCONNECTED,
            }
            or snapshot.authority_reference is None
            or snapshot.secret_reference is None
        ):
            raise TrialOnboardingError(
                "Reconnect requires a reviewed Discord generation; paused setup stays paused"
            )
        # Discord onboarding creates no provider resources. Retire local authority,
        # preserve the bot installation/token, then allocate one disabled successor.
        if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
            lifecycle.disconnect(installation_generation=expected)
        store.start_successor(
            connector_installation_id=config.authority.connector_installation_id,
            predecessor_generation=expected,
        )

    initial = current()
    return DiscordSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(
            initial.binding.lifecycle,
            _MountedDiscordActions(),
            lifecycle_provider=lambda: current().binding.lifecycle,
        ),
        mounted_app=_CurrentDiscordHttpApp(current),
    )
