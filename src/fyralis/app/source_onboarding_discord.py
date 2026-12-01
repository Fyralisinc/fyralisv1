"""Source-owned Discord bot onboarding without custody or canonical writes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.connectors import DiscordNativeAuthorityV1

VerifyDiscordInstallation = Callable[[DiscordNativeAuthorityV1], "DiscordOnboardingInventoryV1"]
DiscoverDiscordBot = Callable[[DiscordNativeAuthorityV1], "DiscordOnboardingIdentityV1"]
RunDiscordCanary = Callable[[DiscordNativeAuthorityV1, tuple[str, ...], int], int]
PersistDiscordAuthority = Callable[[DiscordNativeAuthorityV1], None]
LoadDiscordAuthority = Callable[[bool], DiscordNativeAuthorityV1]


@dataclass(frozen=True, slots=True)
class DiscordOnboardingChannelV1:
    channel_id: str
    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class DiscordOnboardingGuildV1:
    guild_id: str
    name: str


@dataclass(frozen=True, slots=True)
class DiscordOnboardingIdentityV1:
    application_id: str
    bot_user_id: str
    guilds: tuple[DiscordOnboardingGuildV1, ...]


@dataclass(frozen=True, slots=True)
class DiscordOnboardingInventoryV1:
    application_id: str
    bot_user_id: str
    guild_id: str
    guild_name: str
    channels: tuple[DiscordOnboardingChannelV1, ...]


class DiscordSourceOnboardingBridgeV1:
    """Verify one bot/guild and activate only the reviewed channel inventory subset."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        authority_template: DiscordNativeAuthorityV1,
        verify_installation: VerifyDiscordInstallation,
        run_bounded_canary: RunDiscordCanary,
        persist_authority: PersistDiscordAuthority,
        discover_bot: DiscoverDiscordBot | None = None,
        load_authority: LoadDiscordAuthority | None = None,
        persist_verified_authority: PersistDiscordAuthority | None = None,
        load_verified_authority: Callable[[], DiscordNativeAuthorityV1] | None = None,
        secret_reference: SourceSecretReferenceV1 | None = None,
    ) -> None:
        snapshot = lifecycle.snapshot
        if (
            authority_template.enabled
            or authority_template.connector_installation_id != snapshot.connector_installation_id
            or authority_template.installation_generation != snapshot.installation_generation
        ):
            raise TrialOnboardingError("Discord onboarding authority does not match lifecycle")
        self.lifecycle = lifecycle
        self._configured_template = authority_template
        self._template = authority_template
        self._discover_bot = discover_bot or self._configured_discovery
        self._verify_installation = verify_installation
        self._run_bounded_canary = run_bounded_canary
        self._persist_authority = persist_authority
        self._load_authority = load_authority
        self._persist_verified_authority = persist_verified_authority or persist_authority
        self._load_verified_authority = load_verified_authority
        self._secret_reference = secret_reference or SourceSecretReferenceV1(
            secret_id="env://" + self._template.bot_token_reference.variable_name
        )
        self._inventory: DiscordOnboardingInventoryV1 | None = None
        self._identity: DiscordOnboardingIdentityV1 | None = None
        self._disabled: DiscordNativeAuthorityV1 | None = None
        self._restore()

    @property
    def inventory(self) -> DiscordOnboardingInventoryV1 | None:
        return self._inventory

    @property
    def identity(self) -> DiscordOnboardingIdentityV1 | None:
        return self._identity

    def connect(self, *, installation_generation: int) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        snapshot = self.lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.SETUP:
            self.lifecycle.record_authorization_ready(
                installation_generation=installation_generation,
                secret_reference=self._secret_reference,
            )
        elif snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise TrialOnboardingError("Discord bot installation is not ready to verify")
        identity = self._discover()
        return tuple(item.guild_id for item in identity.guilds)

    def select_guild(self, *, installation_generation: int, guild_id: str) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise TrialOnboardingError("Discord bot must be verified before server selection")
        identity = self._identity or self._discover()
        if guild_id not in {item.guild_id for item in identity.guilds}:
            raise TrialOnboardingError("Discord server selection is outside the bot installation")
        self._template = DiscordNativeAuthorityV1.model_validate(
            self._configured_template.model_copy(
                update={
                    "application_id": identity.application_id,
                    "bot_user_id": identity.bot_user_id,
                    "guild_id": guild_id,
                }
            ).model_dump(mode="python"),
            strict=True,
        )
        inventory = self._verify()
        self._persist_verified_authority(self._template)
        self.lifecycle.record_authority_verified(
            installation_generation=installation_generation,
            authority_reference=self._reference(),
        )
        return tuple(item.channel_id for item in inventory.channels)

    def select_channels(
        self, *, installation_generation: int, channel_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TrialOnboardingError("Discord authority must be verified before selection")
        inventory = self._inventory
        if inventory is None:
            raise TrialOnboardingError("Discord channel inventory is unavailable")
        selected = tuple(sorted(set(channel_ids)))
        discovered = {item.channel_id for item in inventory.channels}
        if not selected or len(selected) != len(channel_ids) or not set(selected) <= discovered:
            raise TrialOnboardingError("Discord channel selection is outside the verified guild")
        excluded = tuple(sorted(discovered - set(selected)))
        disabled = self._template.model_copy(update={"excluded_channel_ids": excluded})
        disabled = DiscordNativeAuthorityV1.model_validate(
            disabled.model_dump(mode="python"), strict=True
        )
        self._persist_authority(disabled)
        self._disabled = disabled
        self.lifecycle.record_scope_selected(
            installation_generation=installation_generation, scope_ids=selected
        )
        return selected

    def run_canary(self, *, installation_generation: int) -> int:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.SCOPE_SELECTED:
            raise TrialOnboardingError("Discord scope must be selected before canary")
        authority = self._exact_disabled()
        count = self._run_bounded_canary(
            authority,
            self.lifecycle.snapshot.selected_scope_ids,
            self.lifecycle.snapshot.canary_item_limit,
        )
        if type(count) is not int or count < 0:
            raise TrialOnboardingError("Discord canary returned an invalid count")
        self.lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation, item_count=count
        )
        return count

    def mark_ready(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        self._exact_disabled()
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> DiscordNativeAuthorityV1:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("Discord canary must be reviewed before activation")
        disabled = self._exact_disabled()
        enabled = DiscordNativeAuthorityV1.model_validate(
            disabled.model_copy(update={"enabled": True}).model_dump(mode="python"), strict=True
        )
        self._persist_authority(enabled)
        self.lifecycle.activate(installation_generation=installation_generation)
        return enabled

    def _verify(self) -> DiscordOnboardingInventoryV1:
        inventory = self._verify_installation(self._template)
        if (
            inventory.application_id != self._template.application_id
            or inventory.bot_user_id != self._template.bot_user_id
            or inventory.guild_id != self._template.guild_id
            or not inventory.guild_name.strip()
        ):
            raise TrialOnboardingError("Discord bot or guild authority differs from configuration")
        ids = tuple(item.channel_id for item in inventory.channels)
        if (
            not ids
            or ids != tuple(sorted(set(ids)))
            or any(not item.name.strip() for item in inventory.channels)
        ):
            raise TrialOnboardingError("Discord channel inventory is invalid")
        self._inventory = inventory
        return inventory

    def _discover(self) -> DiscordOnboardingIdentityV1:
        identity = self._discover_bot(self._configured_template)
        guild_ids = tuple(item.guild_id for item in identity.guilds)
        if (
            not identity.application_id
            or not identity.bot_user_id
            or not guild_ids
            or guild_ids != tuple(sorted(set(guild_ids)))
            or any(not item.name.strip() for item in identity.guilds)
        ):
            raise TrialOnboardingError("Discord bot installation inventory is invalid")
        self._identity = identity
        return identity

    def _configured_discovery(
        self, _authority: DiscordNativeAuthorityV1
    ) -> DiscordOnboardingIdentityV1:
        return DiscordOnboardingIdentityV1(
            application_id=self._configured_template.application_id,
            bot_user_id=self._configured_template.bot_user_id,
            guilds=(
                DiscordOnboardingGuildV1(
                    self._configured_template.guild_id,
                    "Configured Discord server",
                ),
            ),
        )

    def _reference(self) -> str:
        return (
            f"discord-installation:{self._template.application_id}:"
            f"{self._template.bot_user_id}:{self._template.guild_id}"
        )

    def _restore(self) -> None:
        state = self.lifecycle.snapshot.state
        if state is SourceConnectionStateV1.SETUP:
            return
        if self.lifecycle.snapshot.secret_reference != self._secret_reference:
            raise TrialOnboardingError("Discord bot credential reference changed")
        if state in {
            SourceConnectionStateV1.AUTHORIZATION_READY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
            SourceConnectionStateV1.PAUSED,
        }:
            return
        if state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            if self._load_verified_authority is None:
                raise TrialOnboardingError("Discord verified authority is unavailable")
            self._template = self._load_verified_authority()
            disabled = self._load(enabled=False)
            if (
                self.lifecycle.snapshot.authority_reference != self._reference()
                or disabled.model_copy(update={"excluded_channel_ids": ()}) != self._template
                or set(self.lifecycle.snapshot.selected_scope_ids)
                & set(disabled.excluded_channel_ids)
                or not self.lifecycle.snapshot.selected_scope_ids
                or self._load(enabled=True) != disabled.model_copy(update={"enabled": True})
            ):
                raise TrialOnboardingError("Discord active artifacts differ from native approval")
            self._disabled = disabled
            return
        self._discover()
        if self._load_verified_authority is not None:
            self._template = self._load_verified_authority()
        else:
            self._template = self._load(enabled=False)
        self._verify()
        if self.lifecycle.snapshot.authority_reference != self._reference():
            raise TrialOnboardingError("Discord bot installation authority changed")
        if state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            return
        self._disabled = self._load(enabled=False)
        self._validate_selected(self._disabled)
        if state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            active = self._load(enabled=True)
            if active != self._disabled.model_copy(update={"enabled": True}):
                raise TrialOnboardingError("Discord active authority differs from reviewed scope")

    def _load(self, *, enabled: bool) -> DiscordNativeAuthorityV1:
        if self._load_authority is None:
            raise TrialOnboardingError("Discord reviewed authority is unavailable after restart")
        value = self._load_authority(enabled)
        if value.enabled is not enabled:
            raise TrialOnboardingError("Discord authority enablement differs from lifecycle")
        return value

    def _exact_disabled(self) -> DiscordNativeAuthorityV1:
        value = self._disabled or self._load(enabled=False)
        self._validate_selected(value)
        return value

    def _validate_selected(self, value: DiscordNativeAuthorityV1) -> None:
        inventory = self._inventory
        if inventory is None:
            raise TrialOnboardingError("Discord inventory is unavailable")
        discovered = {item.channel_id for item in inventory.channels}
        expected_excluded = tuple(
            sorted(discovered - set(self.lifecycle.snapshot.selected_scope_ids))
        )
        if (
            value.enabled
            or self.lifecycle.snapshot.secret_reference != self._secret_reference
            or value.excluded_channel_ids != expected_excluded
            or value.model_copy(
                update={"excluded_channel_ids": self._template.excluded_channel_ids}
            )
            != self._template
        ):
            raise TrialOnboardingError("Discord disabled authority differs from reviewed scope")

    def _check_generation(self, generation: int) -> None:
        if (
            type(generation) is not int
            or generation != self.lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError("Discord installation generation differs")


__all__ = [
    "DiscordOnboardingChannelV1",
    "DiscordOnboardingGuildV1",
    "DiscordOnboardingIdentityV1",
    "DiscordOnboardingInventoryV1",
    "DiscordSourceOnboardingBridgeV1",
    "DiscoverDiscordBot",
    "LoadDiscordAuthority",
    "PersistDiscordAuthority",
    "RunDiscordCanary",
    "VerifyDiscordInstallation",
]
