"""Current native Discord approval with a positive channel boundary.

The public V1 snapshot connector remains a component API. Managed acquisition must
use this reviewed selection before making a channel request or admitting an item.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.connectors.discord import DiscordNativeAuthorityV1, DiscordNativeRequestV1
from fyralis.connectors.discord.normalization import discord_authority_digest_v1
from fyralis.foundation import AccessLabel
from fyralis.ingestion import (
    TrustedNativeChatAuthorityV1,
    TrustedNativeChatReferenceV1,
    TrustedSourceAuthorityV1,
)

if TYPE_CHECKING:
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.app.source_onboarding_discord_runtime import DiscordSourceOnboardingRuntimeConfigV1


@dataclass(frozen=True, slots=True)
class CurrentDiscordSelectionV1:
    authority: DiscordNativeAuthorityV1
    selected_channel_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        selected = self.selected_channel_ids
        if (
            not self.authority.enabled
            or not selected
            or selected != tuple(sorted(set(selected)))
            or set(selected) & set(self.authority.excluded_channel_ids)
            or any(
                not value.isascii()
                or not value.isdigit()
                or value.startswith("0")
                or len(value) > 20
                for value in selected
            )
        ):
            raise PermissionError("Discord current selection is not a reviewed positive scope")

    def trusted_authority(self) -> TrustedNativeChatAuthorityV1:
        """Bind the existing native-chat adapter to only current reviewed channels."""
        authority = self.authority
        return TrustedNativeChatAuthorityV1(
            installation=TrustedSourceAuthorityV1(
                active=True,
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="discord",
            ),
            authority_digest=discord_authority_digest_v1(authority),
            accepted_references=tuple(
                TrustedNativeChatReferenceV1(
                    reference_namespace="discord.channel.identity.v1",
                    reference_value=json.dumps(
                        [authority.guild_id, channel], separators=(",", ":")
                    ),
                    access=AccessLabel(
                        tenant_id=authority.tenant_id,
                        required_compartments=frozenset(
                            {f"discord:guild:{authority.guild_id}:channel:{channel}"}
                        ),
                    ),
                )
                for channel in self.selected_channel_ids
            ),
        )

    def require_channel(self, *, guild_id: str, channel_id: str) -> None:
        """Shared capture/current-read/admission fence; unknown threads require review.

        No implicit parent expansion is authorized by the current onboarding UI.
        A thread is allowed only when its own ID is in the durable reviewed scope.
        """
        if guild_id != self.authority.guild_id or channel_id not in self.selected_channel_ids:
            raise PermissionError("Discord channel requires explicit scope review")

    def message_request(
        self, *, channel_id: str, before: str | None = None
    ) -> DiscordNativeRequestV1:
        self.require_channel(guild_id=self.authority.guild_id, channel_id=channel_id)
        arguments: dict[str, str | int] = {
            "channel_id": channel_id,
            "limit": self.authority.limits.page_size,
        }
        if before is not None:
            if (
                not before.isascii()
                or not before.isdigit()
                or before.startswith("0")
                or len(before) > 20
            ):
                raise ValueError("Discord history cursor must be a message snowflake")
            arguments["before"] = before
        return DiscordNativeRequestV1("get_channel_messages", arguments)


def _artifact(path: Path) -> DiscordNativeAuthorityV1:
    try:
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise PermissionError("Discord authority artifact is unavailable")
        metadata = path.stat()
        if metadata.st_mode & 0o077 or metadata.st_size > 1_048_576:
            raise PermissionError("Discord authority artifact is not protected")
        return DiscordNativeAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
    except (OSError, ValueError) as error:
        raise PermissionError("Discord authority artifact is unreadable") from error


def load_current_discord_selection_v1(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> CurrentDiscordSelectionV1 | None:
    """Load current ACTIVE/HEALTHY scope from existing lifecycle and exact artifacts.

    Follow the latest native generation through source-owned isolated artifacts.
    An unreviewed, paused or incomplete successor fences every predecessor.
    """
    template = configuration.authority
    floor = template.installation_generation
    if str(template.tenant_id) != tenant_id:
        raise PermissionError("Discord current selection tenant differs")
    from fyralis.app.source_onboarding_discord_runtime import discord_runtime_generation_v1

    generation = store.latest_generation(
        connector_installation_id=template.connector_installation_id,
        minimum_generation=template.installation_generation,
    )
    configuration = discord_runtime_generation_v1(configuration, generation)
    template = configuration.authority
    lifecycle = store.load(
        connector_installation_id=template.connector_installation_id,
        installation_generation=template.installation_generation,
    )
    if lifecycle is None or lifecycle.snapshot.state not in {
        SourceConnectionStateV1.ACTIVE,
        SourceConnectionStateV1.HEALTHY,
    }:
        return None
    if generation > 1:
        previous = store.load(
            connector_installation_id=template.connector_installation_id,
            installation_generation=generation - 1,
        )
        if generation > floor and (
            previous is None or previous.snapshot.authority_reference is None
        ):
            raise PermissionError("Discord successor lacks its reviewed predecessor")
        if (
            previous is not None
            and previous.snapshot.authority_reference is not None
            and (
                previous.snapshot.state is not SourceConnectionStateV1.DISCONNECTED
                or previous.snapshot.authority_reference != lifecycle.snapshot.authority_reference
            )
        ):
            raise PermissionError(
                "Discord successor changed the reviewed bot, application or guild"
            )
    active = _artifact(configuration.activation_directory / "discord-native-authority.json")
    disabled = _artifact(configuration.disabled_authority_path)
    verified = _artifact(configuration.verified_path())
    if (
        not active.enabled
        or disabled.enabled
        or verified.enabled
        or disabled.model_copy(update={"enabled": True}) != active
        or disabled.model_copy(update={"excluded_channel_ids": ()}) != verified
        or verified.model_copy(
            update={
                "application_id": template.application_id,
                "bot_user_id": template.bot_user_id,
                "guild_id": template.guild_id,
            }
        )
        != template
    ):
        raise PermissionError("Discord current artifact differs from reviewed authority")
    snapshot = lifecycle.snapshot
    target = configuration.target()
    expected_reference = SourceSecretReferenceV1(
        secret_id=(
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )
    )
    if snapshot.secret_reference != expected_reference or snapshot.authority_reference != (
        f"discord-installation:{active.application_id}:{active.bot_user_id}:{active.guild_id}"
    ):
        raise PermissionError("Discord native approval differs from current authority")
    return CurrentDiscordSelectionV1(active, snapshot.selected_scope_ids)


def resolve_discord_selection_credential_v1(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    selection: CurrentDiscordSelectionV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> SecretStr:
    """Resolve only the exact current generation's durably confirmed token projection."""
    from fyralis.app.source_credential_projection import VersionedSourceCredentialResolverV1
    from fyralis.app.source_onboarding_credential_custody import (
        MountedKubernetesSourceCredentialResolverV1,
    )
    from fyralis.app.source_onboarding_discord_runtime import discord_runtime_generation_v1

    if (
        load_current_discord_selection_v1(configuration, store=store, tenant_id=tenant_id)
        != selection
    ):
        raise PermissionError("Discord credential selection is no longer current")
    selected = discord_runtime_generation_v1(
        configuration, selection.authority.installation_generation
    )
    target = selected.target()
    reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    mounted = MountedKubernetesSourceCredentialResolverV1(
        targets={"discord": target}, mount_roots={"discord": selected.secret_mount_root}
    )
    versions = store.credential_version_store(
        source_key="discord",
        connector_installation_id=selection.authority.connector_installation_id,
        installation_generation=selection.authority.installation_generation,
    )
    credential = VersionedSourceCredentialResolverV1(mounted.resolve, versions).resolve(reference)
    if (
        load_current_discord_selection_v1(configuration, store=store, tenant_id=tenant_id)
        != selection
    ):
        raise PermissionError("Discord native approval changed during credential confirmation")
    return credential


def confirm_discord_selection_projection_v1(
    configuration: DiscordSourceOnboardingRuntimeConfigV1,
    selection: CurrentDiscordSelectionV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    tenant_id: str,
) -> None:
    resolve_discord_selection_credential_v1(
        configuration, selection, store=store, tenant_id=tenant_id
    )
