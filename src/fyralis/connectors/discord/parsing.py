from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from pydantic import TypeAdapter

from .types import (
    DiscordAttachmentMetadataV1,
    DiscordLifecycleRecordV1,
    DiscordMessageRecordV1,
    DiscordNativeAuthorityV1,
    DiscordNormalizedRecordV1,
    Snowflake,
)


class DiscordNativeIngestionError(RuntimeError):
    pass


def parse_json_object_v1(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate field")
            value[key] = item
        return value

    try:
        parsed = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise DiscordNativeIngestionError("Discord native response is malformed") from error
    if type(parsed) is not dict:
        raise DiscordNativeIngestionError("Discord native response must be an object")
    return parsed


def parse_json_array_v1(raw: bytes) -> list[object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate field")
            value[key] = item
        return value

    try:
        parsed = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise DiscordNativeIngestionError("Discord native response is malformed") from error
    if type(parsed) is not list:
        raise DiscordNativeIngestionError("Discord native response must be an array")
    return parsed


def parse_message_v1(
    value: object,
    authority: DiscordNativeAuthorityV1,
    *,
    expected_channel_id: str | None = None,
    thread_parent_channel_id: str | None = None,
) -> DiscordMessageRecordV1:
    item = _object(value, "message")
    guild_id = _snowflake(item.get("guild_id"), "message guild")
    channel_id = _snowflake(item.get("channel_id"), "message channel")
    if guild_id != authority.guild_id or (
        expected_channel_id is not None and channel_id != expected_channel_id
    ):
        raise DiscordNativeIngestionError("Discord message escaped guild or channel authority")
    author = _object(item.get("author"), "message author")
    attachments: list[DiscordAttachmentMetadataV1] = []
    for value in _list(item.get("attachments", []), "message attachments"):
        attachment = _object(value, "attachment")
        attachments.append(
            DiscordAttachmentMetadataV1(
                attachment_id=_snowflake(attachment.get("id"), "attachment"),
                filename=_string(attachment.get("filename"), "attachment filename"),
                size_bytes=_integer(attachment.get("size"), "attachment size", minimum=0),
                content_type=_optional_string(attachment.get("content_type")),
                width=_optional_positive_integer(attachment.get("width")),
                height=_optional_positive_integer(attachment.get("height")),
                description=_optional_string(attachment.get("description")),
                ephemeral=attachment.get("ephemeral") is True,
                provider_url_present=type(attachment.get("url")) is str,
            )
        )
    referenced = item.get("message_reference")
    referenced_message_id = None
    if referenced is not None:
        referenced_message_id = _optional_snowflake(
            _object(referenced, "message reference").get("message_id"), "referenced message"
        )
    return DiscordMessageRecordV1(
        application_id=authority.application_id,
        guild_id=guild_id,
        channel_id=channel_id,
        message_id=_snowflake(item.get("id"), "message"),
        author_id=_snowflake(author.get("id"), "message author"),
        content=_string(item.get("content", ""), "message content", allow_empty=True),
        created_at=_time(item.get("timestamp"), "message timestamp"),
        edited_at=_optional_time(item.get("edited_timestamp"), "message edit timestamp"),
        thread_parent_channel_id=thread_parent_channel_id,
        referenced_message_id=referenced_message_id,
        attachments=tuple(attachments),
        reaction_count=sum(
            _integer(_object(value, "reaction").get("count"), "reaction count", minimum=0)
            for value in _list(item.get("reactions", []), "message reactions")
        ),
    )


_GATEWAY_EVENTS = frozenset(
    {
        "READY",
        "RESUMED",
        "MESSAGE_CREATE",
        "MESSAGE_UPDATE",
        "MESSAGE_DELETE",
        "MESSAGE_DELETE_BULK",
        "MESSAGE_REACTION_ADD",
        "MESSAGE_REACTION_REMOVE",
        "MESSAGE_REACTION_REMOVE_ALL",
        "MESSAGE_REACTION_REMOVE_EMOJI",
        "GUILD_MEMBER_ADD",
        "GUILD_MEMBER_UPDATE",
        "GUILD_MEMBER_REMOVE",
        "GUILD_BAN_ADD",
        "GUILD_BAN_REMOVE",
        "GUILD_ROLE_CREATE",
        "GUILD_ROLE_UPDATE",
        "GUILD_ROLE_DELETE",
        "CHANNEL_CREATE",
        "CHANNEL_UPDATE",
        "CHANNEL_DELETE",
        "THREAD_CREATE",
        "THREAD_UPDATE",
        "THREAD_DELETE",
        "THREAD_LIST_SYNC",
        "THREAD_MEMBER_UPDATE",
        "THREAD_MEMBERS_UPDATE",
        "GUILD_SCHEDULED_EVENT_CREATE",
        "GUILD_SCHEDULED_EVENT_UPDATE",
        "GUILD_SCHEDULED_EVENT_DELETE",
        "GUILD_SCHEDULED_EVENT_USER_ADD",
        "GUILD_SCHEDULED_EVENT_USER_REMOVE",
        "GUILD_AUDIT_LOG_ENTRY_CREATE",
        "GUILD_EMOJIS_UPDATE",
        "GUILD_STICKERS_UPDATE",
        "GUILD_SOUNDBOARD_SOUND_CREATE",
        "GUILD_SOUNDBOARD_SOUND_UPDATE",
        "GUILD_SOUNDBOARD_SOUND_DELETE",
        "GUILD_SOUNDBOARD_SOUNDS_UPDATE",
        "GUILD_INTEGRATIONS_UPDATE",
        "INTEGRATION_CREATE",
        "INTEGRATION_UPDATE",
        "INTEGRATION_DELETE",
        "INVITE_CREATE",
        "INVITE_DELETE",
        "WEBHOOKS_UPDATE",
        "TYPING_START",
        "VOICE_STATE_UPDATE",
        "VOICE_CHANNEL_EFFECT_SEND",
        "GUILD_CREATE",
        "GUILD_UPDATE",
        "GUILD_DELETE",
    }
)

_EVENT_INTENT = {
    **{
        event: "GUILDS"
        for event in (
            "GUILD_CREATE",
            "GUILD_UPDATE",
            "GUILD_DELETE",
            "GUILD_ROLE_CREATE",
            "GUILD_ROLE_UPDATE",
            "GUILD_ROLE_DELETE",
            "CHANNEL_CREATE",
            "CHANNEL_UPDATE",
            "CHANNEL_DELETE",
            "THREAD_CREATE",
            "THREAD_UPDATE",
            "THREAD_DELETE",
            "THREAD_LIST_SYNC",
            "THREAD_MEMBER_UPDATE",
            "THREAD_MEMBERS_UPDATE",
        )
    },
    **{
        event: "GUILD_MEMBERS"
        for event in ("GUILD_MEMBER_ADD", "GUILD_MEMBER_UPDATE", "GUILD_MEMBER_REMOVE")
    },
    **{
        event: "GUILD_MODERATION"
        for event in ("GUILD_BAN_ADD", "GUILD_BAN_REMOVE", "GUILD_AUDIT_LOG_ENTRY_CREATE")
    },
    **{
        event: "GUILD_EXPRESSIONS"
        for event in (
            "GUILD_EMOJIS_UPDATE",
            "GUILD_STICKERS_UPDATE",
            "GUILD_SOUNDBOARD_SOUND_CREATE",
            "GUILD_SOUNDBOARD_SOUND_UPDATE",
            "GUILD_SOUNDBOARD_SOUND_DELETE",
            "GUILD_SOUNDBOARD_SOUNDS_UPDATE",
        )
    },
    **{
        event: "GUILD_INTEGRATIONS"
        for event in (
            "GUILD_INTEGRATIONS_UPDATE",
            "INTEGRATION_CREATE",
            "INTEGRATION_UPDATE",
            "INTEGRATION_DELETE",
        )
    },
    **{event: "GUILD_INVITES" for event in ("INVITE_CREATE", "INVITE_DELETE")},
    "WEBHOOKS_UPDATE": "GUILD_WEBHOOKS",
    **{
        event: "GUILD_VOICE_STATES" for event in ("VOICE_STATE_UPDATE", "VOICE_CHANNEL_EFFECT_SEND")
    },
    **{
        event: "GUILD_MESSAGES"
        for event in ("MESSAGE_CREATE", "MESSAGE_UPDATE", "MESSAGE_DELETE", "MESSAGE_DELETE_BULK")
    },
    **{
        event: "GUILD_MESSAGE_REACTIONS"
        for event in (
            "MESSAGE_REACTION_ADD",
            "MESSAGE_REACTION_REMOVE",
            "MESSAGE_REACTION_REMOVE_ALL",
            "MESSAGE_REACTION_REMOVE_EMOJI",
        )
    },
    "TYPING_START": "GUILD_MESSAGE_TYPING",
    **{
        event: "GUILD_SCHEDULED_EVENTS"
        for event in (
            "GUILD_SCHEDULED_EVENT_CREATE",
            "GUILD_SCHEDULED_EVENT_UPDATE",
            "GUILD_SCHEDULED_EVENT_DELETE",
            "GUILD_SCHEDULED_EVENT_USER_ADD",
            "GUILD_SCHEDULED_EVENT_USER_REMOVE",
        )
    },
}


def parse_gateway_dispatch_v1(
    raw: bytes,
    authority: DiscordNativeAuthorityV1,
    *,
    observed_at: datetime,
) -> tuple[str, int, DiscordNormalizedRecordV1 | None, dict[str, object]]:
    envelope = parse_json_object_v1(raw)
    if envelope.get("op") != 0:
        raise DiscordNativeIngestionError("Discord Gateway payload is not a dispatch")
    event_type = _string(envelope.get("t"), "Gateway event type")
    if event_type not in _GATEWAY_EVENTS:
        raise DiscordNativeIngestionError("Discord Gateway event type is outside native authority")
    required_intent = _EVENT_INTENT.get(event_type)
    if required_intent is not None and required_intent not in authority.granted_intents:
        raise DiscordNativeIngestionError("Discord Gateway event exceeds granted intent authority")
    sequence = _integer(envelope.get("s"), "Gateway sequence", minimum=0)
    data = _object(envelope.get("d"), "Gateway event data")
    if event_type == "READY":
        user = _object(data.get("user"), "READY user")
        guilds = _list(data.get("guilds"), "READY guilds")
        if _snowflake(user.get("id"), "READY user") != authority.bot_user_id or not any(
            _snowflake(_object(item, "READY guild").get("id"), "READY guild") == authority.guild_id
            for item in guilds
        ):
            raise DiscordNativeIngestionError("Discord READY escaped bot or guild authority")
        return event_type, sequence, None, envelope
    if event_type == "RESUMED":
        return event_type, sequence, None, envelope
    guild_id = data.get("guild_id")
    if event_type in {"GUILD_CREATE", "GUILD_UPDATE", "GUILD_DELETE"} and guild_id is None:
        guild_id = data.get("id")
    if _snowflake(guild_id, "Gateway guild") != authority.guild_id:
        raise DiscordNativeIngestionError("Discord Gateway event escaped guild authority")
    if event_type == "MESSAGE_CREATE":
        message = parse_message_v1(data, authority)
        if message.channel_id in authority.excluded_channel_ids:
            raise DiscordNativeIngestionError(
                "Discord Gateway event belongs to an excluded channel"
            )
        return event_type, sequence, message, envelope
    channel_id = _optional_snowflake(data.get("channel_id"), "Gateway channel")
    if channel_id in authority.excluded_channel_ids:
        raise DiscordNativeIngestionError("Discord Gateway event belongs to an excluded channel")
    resource_kind, resource_id = _gateway_identity(event_type, data)
    record = DiscordLifecycleRecordV1(
        event_type=event_type,
        guild_id=authority.guild_id,
        resource_kind=resource_kind,
        resource_id=resource_id,
        channel_id=channel_id,
        sequence=sequence,
        observed_at=observed_at.astimezone(UTC),
        deletion="DELETE" in event_type or event_type == "GUILD_MEMBER_REMOVE",
        raw_digest=hashlib.sha256(raw).hexdigest(),
    )
    return event_type, sequence, record, envelope


def _gateway_identity(event_type: str, data: dict[str, object]) -> tuple[str, str]:
    if event_type in {"MESSAGE_UPDATE", "MESSAGE_DELETE"}:
        return "message", _snowflake(data.get("id"), "changed message")
    if event_type == "MESSAGE_DELETE_BULK":
        return "messages", ",".join(
            _snowflake(value, "deleted message")
            for value in _list(data.get("ids"), "bulk delete ids")
        )
    if event_type in {"GUILD_ROLE_CREATE", "GUILD_ROLE_UPDATE"}:
        role = _object(data.get("role"), "role event")
        return "role", _snowflake(role.get("id"), "role event")
    if event_type in {"GUILD_MEMBER_ADD", "GUILD_MEMBER_UPDATE", "GUILD_MEMBER_REMOVE"}:
        user = _object(data.get("user"), "member event user")
        return "user", _snowflake(user.get("id"), "member event user")
    if event_type in {"GUILD_BAN_ADD", "GUILD_BAN_REMOVE"}:
        user = _object(data.get("user"), "ban event user")
        return "user", _snowflake(user.get("id"), "ban event user")
    if event_type in {"INVITE_CREATE", "INVITE_DELETE"}:
        return "invite", _string(data.get("code"), "invite code")
    for kind, value in (
        ("message", data.get("message_id")),
        ("scheduled_event", data.get("guild_scheduled_event_id")),
        ("role", data.get("role_id")),
        ("soundboard_sound", data.get("sound_id")),
        ("user", data.get("user_id")),
        ("resource", data.get("id")),
    ):
        if value is not None:
            return kind, _snowflake(value, f"{event_type} resource")
    if event_type in {
        "GUILD_UPDATE",
        "GUILD_CREATE",
        "GUILD_DELETE",
        "GUILD_INTEGRATIONS_UPDATE",
        "WEBHOOKS_UPDATE",
        "THREAD_LIST_SYNC",
        "GUILD_EMOJIS_UPDATE",
        "GUILD_STICKERS_UPDATE",
        "GUILD_SOUNDBOARD_SOUNDS_UPDATE",
    }:
        return "guild", _snowflake(data.get("guild_id", data.get("id")), "guild resource")
    raise DiscordNativeIngestionError("Discord Gateway event omitted a stable resource identity")


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _string(value: object, label: str, *, allow_empty: bool = False) -> str:
    if type(value) is not str or (not allow_empty and not value):
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _optional_string(value: object) -> str | None:
    return None if value is None else _string(value, "optional string", allow_empty=True)


def _integer(value: object, label: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _optional_positive_integer(value: object) -> int | None:
    return None if value is None else _integer(value, "optional integer", minimum=1)


def _snowflake(value: object, label: str) -> str:
    try:
        return TypeAdapter(Snowflake).validate_python(value, strict=True)
    except ValueError as error:
        raise DiscordNativeIngestionError(f"Discord {label} snowflake is malformed") from error


def _optional_snowflake(value: object, label: str) -> str | None:
    return None if value is None else _snowflake(value, label)


def _time(value: object, label: str) -> datetime:
    text = _string(value, label)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DiscordNativeIngestionError(f"Discord {label} must be timezone-aware")
    return parsed.astimezone(UTC)


def _optional_time(value: object, label: str) -> datetime | None:
    return None if value is None else _time(value, label)
