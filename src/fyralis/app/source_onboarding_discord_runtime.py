"""Concrete native Discord bot onboarding composition."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import SourceOnboardingMountedApp
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_discord import (
    DiscordOnboardingChannelV1,
    DiscordOnboardingGuildV1,
    DiscordOnboardingIdentityV1,
    DiscordOnboardingInventoryV1,
    DiscordSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_discord_http import DiscordSourceOnboardingHttpApp
from fyralis.connectors import (
    DISCORD_API_BASE,
    DiscordNativeAuthorityV1,
    DiscordNativeExchangeV1,
    DiscordNativeRequestV1,
    DiscordOnboardingRestClientV1,
    SourceHttpLimitsV1,
    parse_json_array_v1,
    parse_json_object_v1,
    validate_trial_base_url,
)
from fyralis.connectors.discord.parsing import parse_message_v1
from fyralis.foundation import Contract

_ROOT_CHANNEL_KINDS = {0: "text", 5: "announcement", 15: "forum", 16: "media"}


class DiscordSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for one Discord bot installation generation."""

    authority: DiscordNativeAuthorityV1
    api_base_url: str = DISCORD_API_BASE
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1()
    canary_item_limit: int = Field(ge=1, le=100)
    canary_maximum_calls: int = Field(default=20, ge=6, le=100)
    secret_namespace: str
    secret_name: str
    secret_key: str = "bot-token"
    secret_mount_root: Path
    disabled_authority_path: Path
    verified_authority_path: Path | None = None
    activation_directory: Path

    @field_validator("api_base_url")
    @classmethod
    def discord_api_origin(cls, value: str) -> str:
        if value == DISCORD_API_BASE:
            return value
        normalized = validate_trial_base_url(value)
        if not normalized.startswith("http://"):
            raise ValueError("Discord onboarding API must be official or literal loopback HTTP")
        return normalized

    @field_validator(
        "secret_mount_root",
        "disabled_authority_path",
        "verified_authority_path",
        "activation_directory",
    )
    @classmethod
    def absolute_path(cls, value: Path | None) -> Path | None:
        if value is None:
            return None
        if not value.is_absolute():
            raise ValueError("Discord onboarding paths must be absolute")
        return value

    @model_validator(mode="after")
    def disabled_and_distinct(self) -> Self:
        if self.authority.enabled:
            raise ValueError("Discord onboarding authority must start disabled")
        enabled_path = self.activation_directory / "discord-native-authority.json"
        verified_path = self.verified_path()
        paths = {
            self.disabled_authority_path.resolve(),
            enabled_path.resolve(),
            verified_path.resolve(),
        }
        if len(paths) != 3:
            raise ValueError("Discord verified, disabled and enabled authority paths must differ")
        return self

    def verified_path(self) -> Path:
        return self.verified_authority_path or self.disabled_authority_path.with_name(
            "discord-verified-authority.json"
        )

    def target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.secret_namespace,
            secret_name=self.secret_name,
            secret_key=self.secret_key,
        )


def discord_runtime_generation_v1(
    configuration: DiscordSourceOnboardingRuntimeConfigV1, generation: int
) -> DiscordSourceOnboardingRuntimeConfigV1:
    """Keep the configured floor intact and isolate each reviewed successor artifact."""
    if type(generation) is not int or generation < configuration.authority.installation_generation:
        raise ValueError("Discord generation is below the configured floor")
    if generation == configuration.authority.installation_generation:
        return configuration
    return configuration.model_copy(
        update={
            "authority": configuration.authority.model_copy(
                update={"installation_generation": generation}
            ),
            "disabled_authority_path": configuration.disabled_authority_path.parent
            / f"generation-{generation}"
            / configuration.disabled_authority_path.name,
            "verified_authority_path": configuration.verified_path().parent
            / f"generation-{generation}"
            / configuration.verified_path().name,
            "activation_directory": configuration.activation_directory / f"generation-{generation}",
        }
    )


class _MountedDiscordActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Discord setup route")


@dataclass(frozen=True, slots=True)
class DiscordSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: SourceOnboardingMountedApp


def compose_discord_source_onboarding_runtime_v1(
    config: DiscordSourceOnboardingRuntimeConfigV1,
    *,
    tenant_id: str,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    patch_secret: KubernetesSecretPatch | None = None,
    _dynamic_discord: bool = True,
    _reconnect: Callable[[], None] | None = None,
) -> DiscordSourceOnboardingRuntimeV1:
    """Bind one projected bot token to durable disabled/reviewed/active authority files."""
    if _dynamic_discord:
        from fyralis.app.source_onboarding_discord_successor import (
            compose_current_discord_runtime_v1,
        )

        return compose_current_discord_runtime_v1(
            config,
            tenant_id=tenant_id,
            origin=origin,
            store=store,
            patch_secret=patch_secret,
        )
    authority = config.authority
    if str(authority.tenant_id) != tenant_id:
        raise ValueError("Discord source onboarding tenant does not match runtime")
    if not config.secret_mount_root.is_dir():
        raise ValueError("Discord credential mount directory is unavailable")
    target = config.target()
    secret_reference = SourceSecretReferenceV1(
        secret_id=(
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"discord": target}, mount_roots={"discord": config.secret_mount_root}
    )
    lifecycle = store.load(
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
    )
    if lifecycle is None:
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            canary_item_limit=config.canary_item_limit,
            commit_transition=store.commit_transition,
        )
    elif lifecycle.snapshot.canary_item_limit != config.canary_item_limit:
        raise ValueError("Discord canary bound changed for the saved generation")

    from fyralis.app.source_credential_projection import (
        VersionedSourceCredentialResolverV1,
        VersionedSourceCredentialStoreV1,
    )
    from fyralis.app.source_onboarding_discord_successor import CurrentDiscordGuardV1

    guard = CurrentDiscordGuardV1(config, store, lifecycle)
    versions = store.credential_version_store(
        source_key="discord",
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
    )
    versioned_resolver = VersionedSourceCredentialResolverV1(resolver.resolve, versions)
    provider = _DiscordOnboardingProvider(
        authority=authority,
        secret_reference=secret_reference,
        resolve_secret=versioned_resolver.resolve,
        api_base_url=config.api_base_url,
        http_limits=config.http_limits,
        canary_maximum_calls=config.canary_maximum_calls,
        validate_current=guard.validate,
    )
    enabled_path = config.activation_directory / "discord-native-authority.json"
    verified_path = config.verified_path()

    def persist(value: DiscordNativeAuthorityV1) -> None:
        guard.verify_authority(value)
        path = enabled_path if value.enabled else config.disabled_authority_path
        write_private_contract(path, value)

    def load(enabled: bool) -> DiscordNativeAuthorityV1:
        path = enabled_path if enabled else config.disabled_authority_path
        try:
            value = DiscordNativeAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
        except (OSError, ValueError) as error:
            raise TrialOnboardingError("Discord reviewed authority is unavailable") from error
        if value.enabled is not enabled:
            raise TrialOnboardingError("Discord authority enablement differs from artifact")
        return value

    def persist_verified(value: DiscordNativeAuthorityV1) -> None:
        guard.verify_authority(value)
        if value.enabled or value.excluded_channel_ids:
            raise TrialOnboardingError("Discord verified identity is not an unscoped authority")
        write_private_contract(verified_path, value)

    def load_verified() -> DiscordNativeAuthorityV1:
        try:
            value = DiscordNativeAuthorityV1.model_validate_json(
                verified_path.read_bytes(), strict=True
            )
        except (OSError, ValueError) as error:
            raise TrialOnboardingError("Discord verified identity is unavailable") from error
        if value.enabled or value.excluded_channel_ids:
            raise TrialOnboardingError("Discord verified identity artifact is invalid")
        return value

    def discover(value: DiscordNativeAuthorityV1) -> DiscordOnboardingIdentityV1:
        identity = provider.discover(value)
        guard.verify_identity(identity)
        return identity

    def verify(value: DiscordNativeAuthorityV1) -> DiscordOnboardingInventoryV1:
        guard.verify_authority(value)
        return provider.verify(value)

    bridge = DiscordSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        authority_template=authority,
        discover_bot=discover,
        verify_installation=verify,
        run_bounded_canary=provider.canary,
        persist_authority=persist,
        load_authority=load,
        persist_verified_authority=persist_verified,
        load_verified_authority=load_verified,
        secret_reference=secret_reference,
    )
    patch = patch_secret or InClusterKubernetesSecretPatchV1()

    def patch_current(*, target: KubernetesSecretTargetV1, merge_patch: bytes) -> None:
        guard.validate()
        patch(target=target, merge_patch=merge_patch)

    custody = KubernetesSourceCredentialStoreV1(
        targets={"discord": target},
        patch_secret=patch_current,
    )
    return DiscordSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedDiscordActions()),
        mounted_app=DiscordSourceOnboardingHttpApp(
            bridge,
            installation_generation=authority.installation_generation,
            origin=origin,
            credential_entry=SourceOnboardingCredentialEntryV1(
                source_key="discord",
                lifecycle=lifecycle,
                store=VersionedSourceCredentialStoreV1(
                    custody,
                    versions,
                    source_key="discord",
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    credential_expiration=lambda _credential, _now: None,
                ),
                resolve_credential=versioned_resolver.resolve,
                validate_current=guard.validate,
            ),
            application_id=authority.application_id,
            guild_id=authority.guild_id,
            validate_current=guard.validate,
            reconnect=_reconnect,
        ),
    )


class _DiscordOnboardingProvider:
    def __init__(
        self,
        *,
        authority: DiscordNativeAuthorityV1,
        secret_reference: SourceSecretReferenceV1,
        resolve_secret: Callable[[SourceSecretReferenceV1], SecretStr],
        api_base_url: str,
        http_limits: SourceHttpLimitsV1,
        canary_maximum_calls: int,
        validate_current: Callable[[], None] = lambda: None,
    ) -> None:
        self._authority = authority
        self._validate_current = validate_current
        self._reference = secret_reference
        self._resolve_secret = resolve_secret
        self._api_base_url = api_base_url
        self._http_limits = http_limits
        self._canary_calls = canary_maximum_calls

    def _client(self, request_budget: int) -> DiscordOnboardingRestClientV1:
        return DiscordOnboardingRestClientV1(
            self._resolve_secret(self._reference),
            base_url=self._api_base_url,
            limits=self._http_limits,
            request_budget=request_budget,
        )

    def verify(self, authority: DiscordNativeAuthorityV1) -> DiscordOnboardingInventoryV1:
        if (
            authority.model_copy(
                update={
                    "application_id": self._authority.application_id,
                    "bot_user_id": self._authority.bot_user_id,
                    "guild_id": self._authority.guild_id,
                }
            )
            != self._authority
        ):
            raise TrialOnboardingError("Discord onboarding authority changed")
        return self._inventory(self._client(4), authority)

    def discover(self, authority: DiscordNativeAuthorityV1) -> DiscordOnboardingIdentityV1:
        if authority != self._authority:
            raise TrialOnboardingError("Discord onboarding configuration changed")
        client = self._client(3)
        application = _object(
            self._call(client, DiscordNativeRequestV1("get_current_application", {}))
        )
        bot = _object(self._call(client, DiscordNativeRequestV1("get_current_user", {})))
        guilds = _array(
            self._call(
                client,
                DiscordNativeRequestV1("get_current_user_guilds", {"limit": 200}),
            )
        )
        application_id = _snowflake(application.get("id"))
        bot_user_id = _snowflake(bot.get("id"))
        if bot.get("bot") is not True:
            raise TrialOnboardingError("Discord credential is not a bot token")
        discovered: list[DiscordOnboardingGuildV1] = []
        for raw in guilds:
            value = _object_value(raw)
            name = value.get("name")
            if type(name) is not str or not name.strip():
                raise TrialOnboardingError("Discord server inventory is malformed")
            discovered.append(DiscordOnboardingGuildV1(_snowflake(value.get("id")), name))
        discovered.sort(key=lambda item: item.guild_id)
        if not discovered or len({item.guild_id for item in discovered}) != len(discovered):
            raise TrialOnboardingError("Discord bot is not installed in a unique server inventory")
        return DiscordOnboardingIdentityV1(application_id, bot_user_id, tuple(discovered))

    def canary(
        self, authority: DiscordNativeAuthorityV1, selected: tuple[str, ...], item_limit: int
    ) -> int:
        if (
            authority.enabled
            or authority.model_copy(
                update={
                    "application_id": self._authority.application_id,
                    "bot_user_id": self._authority.bot_user_id,
                    "guild_id": self._authority.guild_id,
                    "excluded_channel_ids": self._authority.excluded_channel_ids,
                }
            )
            != self._authority
        ):
            raise TrialOnboardingError("Discord canary authority changed")
        if "MESSAGE_CONTENT" not in authority.granted_intents:
            raise TrialOnboardingError("Discord message canary requires Message Content authority")
        client = self._client(self._canary_calls)
        inventory = self._inventory(client, authority, require_message_content=True)
        channel_kind = {item.channel_id: item.kind for item in inventory.channels}
        if not selected or not set(selected) <= set(channel_kind):
            raise TrialOnboardingError("Discord canary scope escaped verified inventory")
        if authority.excluded_channel_ids != tuple(sorted(set(channel_kind) - set(selected))):
            raise TrialOnboardingError("Discord canary authority differs from reviewed channels")

        candidates = [item for item in selected if channel_kind[item] in {"text", "announcement"}]
        calls_used = 4
        if not candidates and any(channel_kind[item] in {"forum", "media"} for item in selected):
            threads = _object(
                self._call(
                    client,
                    DiscordNativeRequestV1(
                        "list_active_guild_threads", {"guild_id": authority.guild_id}
                    ),
                )
            )
            calls_used += 1
            for raw in _list(threads.get("threads")):
                thread = _object_value(raw)
                if thread.get("parent_id") in selected:
                    if thread.get("guild_id") != authority.guild_id:
                        raise TrialOnboardingError("Discord thread escaped the selected guild")
                    candidates.append(_snowflake(thread.get("id")))
        total = 0
        inspected = 0
        for channel_id in candidates:
            if calls_used >= self._canary_calls or inspected >= item_limit:
                break
            remaining = item_limit - inspected
            page = _array(
                self._call(
                    client,
                    DiscordNativeRequestV1(
                        "get_channel_messages", {"channel_id": channel_id, "limit": remaining}
                    ),
                )
            )
            calls_used += 1
            if len(page) > remaining:
                raise TrialOnboardingError("Discord canary exceeded its item bound")
            inspected += len(page)
            for raw in page:
                message = dict(_object_value(raw))
                # REST channel responses omit guild_id. The freshly verified inventory
                # and exact endpoint supply it; a conflicting provider identity still fails.
                message.setdefault("guild_id", authority.guild_id)
                try:
                    record = parse_message_v1(message, authority, expected_channel_id=channel_id)
                except (ValueError, RuntimeError) as error:
                    raise TrialOnboardingError("Discord canary message is invalid") from error
                if record.content.strip():
                    total += 1
        if total == 0:
            raise TrialOnboardingError("Discord canary did not verify a readable message body")
        return total

    def _inventory(
        self,
        client: DiscordOnboardingRestClientV1,
        authority: DiscordNativeAuthorityV1,
        *,
        require_message_content: bool = False,
    ) -> DiscordOnboardingInventoryV1:
        application = _object(
            self._call(client, DiscordNativeRequestV1("get_current_application", {}))
        )
        bot = _object(self._call(client, DiscordNativeRequestV1("get_current_user", {})))
        guild = _object(
            self._call(
                client,
                DiscordNativeRequestV1("get_guild", {"guild_id": authority.guild_id}),
            )
        )
        channels = _array(
            self._call(
                client,
                DiscordNativeRequestV1("get_guild_channels", {"guild_id": authority.guild_id}),
            )
        )
        if (
            application.get("id") != authority.application_id
            or bot.get("id") != authority.bot_user_id
            or bot.get("bot") is not True
            or guild.get("id") != authority.guild_id
            or type(guild.get("name")) is not str
            or not str(guild["name"]).strip()
        ):
            raise TrialOnboardingError("Discord bot or guild identity differs from authority")
        if require_message_content:
            flags = application.get("flags_new", application.get("flags"))
            if type(flags) is str and flags.isascii() and flags.isdigit():
                flags = int(flags)
            if type(flags) is not int or flags < 0 or not flags & ((1 << 18) | (1 << 19)):
                raise TrialOnboardingError("Discord application lacks Message Content access")
        discovered: list[DiscordOnboardingChannelV1] = []
        for raw in channels:
            value = _object_value(raw)
            channel_id = _snowflake(value.get("id"))
            channel_type = value.get("type")
            if value.get("guild_id") not in {None, authority.guild_id}:
                raise TrialOnboardingError("Discord channel escaped configured guild")
            if type(channel_type) is not int or channel_type not in _ROOT_CHANNEL_KINDS:
                continue
            name = value.get("name")
            if type(name) is not str or not name.strip():
                raise TrialOnboardingError("Discord channel inventory is malformed")
            discovered.append(
                DiscordOnboardingChannelV1(channel_id, name, _ROOT_CHANNEL_KINDS[channel_type])
            )
        discovered.sort(key=lambda item: item.channel_id)
        if len({item.channel_id for item in discovered}) != len(discovered):
            raise TrialOnboardingError("Discord channel inventory contains duplicates")
        return DiscordOnboardingInventoryV1(
            application_id=authority.application_id,
            bot_user_id=authority.bot_user_id,
            guild_id=authority.guild_id,
            guild_name=str(guild["name"]),
            channels=tuple(discovered),
        )

    def _call(
        self, client: DiscordOnboardingRestClientV1, request: DiscordNativeRequestV1
    ) -> bytes:
        self._validate_current()
        try:
            exchange: DiscordNativeExchangeV1 = client.execute(request)
        except Exception as error:
            raise TrialOnboardingError("Discord provider request failed safely") from error
        self._validate_current()
        if exchange.status_code == 429:
            raise TrialOnboardingError("Discord provider rate limit requires retry")
        if not 200 <= exchange.status_code < 300:
            raise TrialOnboardingError("Discord provider denied onboarding verification")
        return exchange.body


def _object(raw: bytes) -> dict[str, object]:
    try:
        return parse_json_object_v1(raw)
    except Exception as error:
        raise TrialOnboardingError("Discord provider returned malformed data") from error


def _array(raw: bytes) -> list[object]:
    try:
        return parse_json_array_v1(raw)
    except Exception as error:
        raise TrialOnboardingError("Discord provider returned malformed data") from error


def _object_value(value: object) -> dict[str, object]:
    if type(value) is not dict:
        raise TrialOnboardingError("Discord provider returned malformed data")
    return value


def _list(value: object) -> list[object]:
    if type(value) is not list:
        raise TrialOnboardingError("Discord provider returned malformed data")
    return value


def _snowflake(value: object) -> str:
    if (
        type(value) is not str
        or not value.isascii()
        or not value.isdigit()
        or value.startswith("0")
    ):
        raise TrialOnboardingError("Discord provider returned an invalid identity")
    return value


__all__ = [
    "DiscordSourceOnboardingRuntimeConfigV1",
    "DiscordSourceOnboardingRuntimeV1",
    "compose_discord_source_onboarding_runtime_v1",
]
