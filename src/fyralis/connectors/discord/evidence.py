from __future__ import annotations

from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel

from .types import DiscordMessageRecordV1, DiscordNativeAuthorityV1, DiscordNormalizedRecordV1


def discord_evidence_candidate_v1(
    authority: DiscordNativeAuthorityV1,
    record: DiscordNormalizedRecordV1,
    access: AccessLabel,
) -> EvidenceCandidate:
    if not authority.enabled:
        raise ValueError("disabled Discord native authority cannot produce Evidence")
    if not isinstance(record, DiscordMessageRecordV1):
        raise ValueError("Discord thread membership is access metadata, not Evidence")
    if record.application_id != authority.application_id or record.guild_id != authority.guild_id:
        raise ValueError("Discord record escaped application or guild Evidence authority")
    if not authority.admits_channel(record.channel_id):
        if record.channel_id in authority.excluded_channel_ids:
            raise ValueError("Discord record belongs to an excluded channel")
        raise ValueError("Discord record belongs to a channel outside admitted authority")
    required = frozenset({f"discord:guild:{record.guild_id}:channel:{record.channel_id}"})
    if access.tenant_id != authority.tenant_id or access.required_compartments != required:
        raise ValueError("Discord Evidence access must exactly name the selected channel")
    if not record.content.strip() and not record.attachments:
        raise ValueError("empty Discord message cannot produce Evidence")
    attachment_lines = "\n".join(
        f"Attachment: {item.filename} ({item.size_bytes} bytes)" for item in record.attachments
    )
    body = record.content
    if attachment_lines:
        body = f"{body}\n\n{attachment_lines}" if body else attachment_lines
    return EvidenceCandidate(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_item_key=f"guild:{record.guild_id}:channel:{record.channel_id}:message:{record.message_id}",
        revision_key=record.revision_key,
        kind=EvidenceKind.MESSAGE,
        content=body,
        source_created_at=record.created_at,
        source_updated_at=record.edited_at or record.created_at,
        author_locator=f"discord:user:{record.author_id}",
        source_locator=(
            f"https://discord.com/channels/{record.guild_id}/{record.channel_id}/{record.message_id}"
        ),
        access=access,
        attributes=(
            ("discord_application_id", record.application_id),
            ("discord_channel_id", record.channel_id),
            ("discord_guild_id", record.guild_id),
        ),
    )
