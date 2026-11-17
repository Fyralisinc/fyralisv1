"""Minimal restrictive metadata proof; never a provider dispatch custody receipt."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal

from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors.discord.normalization import discord_authority_digest_v1
from fyralis.connectors.http import SourceAuthenticationError
from fyralis.foundation import Contract
from fyralis.ingestion import AuthorityAssertionV1


class DiscordGatewayAuthorityFenceV1(Contract):
    version: Literal["discord-restrictive-authority-fence-v1"] = (
        "discord-restrictive-authority-fence-v1"
    )
    authority_assertion: AuthorityAssertionV1
    authority_digest: str
    selected_channel_ids: tuple[str, ...]
    event_type: str
    resource_id: str
    original_frame_digest: str
    observed_at: datetime
    sequence: int


class DiscordGatewayAuthorityChanged(SourceAuthenticationError):
    def __init__(self, proof: DiscordGatewayAuthorityFenceV1) -> None:
        self.proof = proof
        super().__init__(
            "Discord permissions or membership changed; reviewed reconnect is required"
        )


def discord_gateway_authority_fence_v1(
    selection: CurrentDiscordSelectionV1,
    event: str,
    data: dict[str, object],
    raw: bytes,
    *,
    observed_at: datetime,
    sequence: int,
) -> DiscordGatewayAuthorityFenceV1 | None:
    authority = selection.authority
    guild = data.get("id") if event == "GUILD_DELETE" else data.get("guild_id")
    if guild != authority.guild_id:
        return None
    resource: object = data.get("id", authority.guild_id)
    if event == "GUILD_DELETE":
        pass  # Both definite removal and unknown availability require explicit re-review.
    elif event in {"CHANNEL_UPDATE", "CHANNEL_DELETE"}:
        # An unselected category or parent can change selected-channel permissions.
        # Its names/topics never enter this projection or raw custody.
        pass
    elif event in {"GUILD_ROLE_CREATE", "GUILD_ROLE_UPDATE", "GUILD_ROLE_DELETE"}:
        role = data.get("role")
        resource = role.get("id") if isinstance(role, dict) else data.get("role_id")
    elif event == "GUILD_MEMBER_UPDATE":
        user = data.get("user")
        if not isinstance(user, dict) or user.get("id") != authority.bot_user_id:
            return None
        resource = authority.bot_user_id
    elif event in {"THREAD_DELETE", "THREAD_UPDATE", "THREAD_MEMBERS_UPDATE"}:
        if resource not in selection.selected_channel_ids:
            return None
        if event == "THREAD_MEMBERS_UPDATE":
            removed, added = data.get("removed_member_ids", []), data.get("added_members", [])
            own_removed = isinstance(removed, list) and authority.bot_user_id in removed
            own_added = isinstance(added, list) and any(
                isinstance(item, dict) and item.get("user_id") == authority.bot_user_id
                for item in added
            )
            if not own_removed and not own_added:
                return None
    else:
        return None
    if (
        not isinstance(resource, str)
        or not resource.isascii()
        or not resource.isdigit()
        or resource.startswith("0")
        or len(resource) > 20
    ):
        resource = authority.guild_id
    return DiscordGatewayAuthorityFenceV1(
        authority_assertion=AuthorityAssertionV1(
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="discord",
        ),
        authority_digest=discord_authority_digest_v1(authority),
        selected_channel_ids=selection.selected_channel_ids,
        event_type=event,
        resource_id=resource,
        original_frame_digest=hashlib.sha256(raw).hexdigest(),
        observed_at=observed_at,
        sequence=sequence,
    )
