from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .types import (
    DISCORD_API_BASE,
    DISCORD_GATEWAY_VERSION,
    DiscordNativeAuthorityV1,
)

DISCORD_READ_OPERATIONS_V1 = (
    "get_channel_messages",
    "get_channel",
    "get_current_application",
    "get_current_user",
    "get_guild",
    "get_guild_audit_log",
    "get_guild_channels",
    "get_guild_roles",
    "get_guild_scheduled_events",
    "list_active_guild_threads",
    "list_guild_members",
    "list_joined_private_archived_threads",
    "list_private_archived_threads",
    "list_public_archived_threads",
    "list_thread_members",
)


class DiscordLiveQualificationConfigV1(Contract):
    schema_version: Literal["discord-live-qualification-config-v1"] = (
        "discord-live-qualification-config-v1"
    )
    enabled: bool = False
    authorization_reference: Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
    authority: DiscordNativeAuthorityV1
    gateway_dispatch_limit: Annotated[int, Field(ge=1, le=100_000)] = 100
    gateway_duration_seconds: Annotated[int, Field(ge=1, le=86_400)] = 900

    @model_validator(mode="after")
    def live_scope_is_exact_and_read_only(self) -> DiscordLiveQualificationConfigV1:
        if self.enabled != self.authority.enabled:
            raise ValueError("Discord qualification and native authority enablement must match")
        if not self.authority.admitted_channel_ids:
            raise ValueError("Discord live qualification requires exact admitted channels")
        if self.authority.excluded_channel_ids:
            raise ValueError(
                "Discord live qualification uses an exact admitted set, not exclusions"
            )
        reference = self.authority.bot_token_reference.variable_name
        if not reference.startswith("FYRALIS_DISCORD_BOT_"):
            raise ValueError("Discord bot secret reference is outside the qualification namespace")
        return self


def discord_qualification_profile_digest_v1(
    configuration: DiscordLiveQualificationConfigV1,
) -> str:
    basis = {
        "api_base": DISCORD_API_BASE,
        "gateway_version": DISCORD_GATEWAY_VERSION,
        "intents": sorted(configuration.authority.granted_intents),
        "read_operations": DISCORD_READ_OPERATIONS_V1,
        "schema": configuration.schema_version,
    }
    return hashlib.sha256(
        json.dumps(basis, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class DiscordLiveQualificationReceiptV1(Contract):
    schema_version: Literal["discord-live-qualification-receipt-v1"] = (
        "discord-live-qualification-receipt-v1"
    )
    configuration_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    profile_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authorization_reference_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    application_id_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    bot_user_id_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    guild_id_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    admitted_channel_count: Annotated[int, Field(ge=1)]
    granted_intent_count: Annotated[int, Field(ge=1)]
    rest_exchange_count: Annotated[int, Field(ge=1)]
    rest_record_count: Annotated[int, Field(ge=0)]
    inaccessible_count: Annotated[int, Field(ge=0)]
    excluded_count: Annotated[int, Field(ge=0)]
    unsupported_count: Annotated[int, Field(ge=0)]
    gateway_frame_count: Annotated[int, Field(ge=1)]
    gateway_cursor_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_object_count: Annotated[int, Field(ge=1)]
    raw_object_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    provider_off_replay: bool
    rate_limit_observations: Annotated[int, Field(ge=0)]
    canonical_write: Literal[False] = False
    discord_write: Literal[False] = False
    model_egress: Literal[False] = False
    production_activation: Literal[False] = False
    self_bot: Literal[False] = False
    think_enabled: Literal[False] = False


def discord_identity_digest_v1(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


__all__ = [
    "DISCORD_READ_OPERATIONS_V1",
    "DiscordLiveQualificationConfigV1",
    "DiscordLiveQualificationReceiptV1",
    "discord_identity_digest_v1",
    "discord_qualification_profile_digest_v1",
]
