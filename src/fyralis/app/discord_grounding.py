"""Intrinsic Discord grounding from exact accepted managed message custody."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1
from fyralis.objects import ObjectKind, RegisterObjectRequest, SourceReferenceInput

if TYPE_CHECKING:
    from fyralis.app.grounding import GroundingWorkLease

_SNOWFLAKE = r"[1-9][0-9]{0,19}"


def _channel(lease: GroundingWorkLease) -> tuple[str, str]:
    claim = SourceGroundedPrimaryObjectClaimV1.model_validate(
        lease.primary_object_claim, strict=True
    )
    try:
        values = json.loads(claim.reference_value)
    except (ValueError, TypeError) as error:
        raise ValueError("Discord primary identity is malformed") from error
    if (
        lease.source_grounding_policy_version != "discord-channel-v1"
        or claim.object_kind != "other"
        or claim.relationship != "message_belongs_to_discord_channel"
        or claim.reference_namespace != "discord.channel.identity.v1"
        or claim.reference_value != lease.captured_primary_reference
        or type(values) is not list
        or len(values) != 2
        or any(
            type(value) is not str or re.fullmatch(_SNOWFLAKE, value) is None for value in values
        )
        or json.dumps(values, separators=(",", ":")) != claim.reference_value
    ):
        raise ValueError("Discord primary differs from exact accepted custody")
    guild, channel = values
    if (
        lease.source_item_key is None
        or re.fullmatch(
            rf"guild:{guild}:channel:{channel}:message:{_SNOWFLAKE}", lease.source_item_key
        )
        is None
    ):
        raise ValueError("Discord message differs from exact accepted channel custody")
    return guild, channel


def discord_primary_registration_v1(lease: GroundingWorkLease) -> RegisterObjectRequest:
    guild, channel = _channel(lease)
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.OTHER,
        canonical_name=f"Discord guild {guild} channel {channel}",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace="discord.channel.identity.v1",
            value=lease.captured_primary_reference,
        ),
    )


def discord_actor_registration_v1(lease: GroundingWorkLease) -> RegisterObjectRequest | None:
    _channel(lease)
    if lease.author_locator is None:
        return None
    match = re.fullmatch(rf"discord:user:({_SNOWFLAKE})", lease.author_locator)
    if match is None:
        raise ValueError("Discord actor lacks an exact captured user locator")
    actor = match.group(1)
    # Native V1 captures an author ID, not a verified human/bot classification.
    return RegisterObjectRequest(
        tenant_id=TenantId(lease.tenant_id),
        kind=ObjectKind.OTHER,
        canonical_name=f"Discord user {actor}",
        source_reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId(lease.source_instance_id),
            namespace="discord.actor.user_id",
            value=actor,
        ),
    )


__all__ = ["discord_actor_registration_v1", "discord_primary_registration_v1"]
