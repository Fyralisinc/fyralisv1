from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionError
from fyralis.foundation import Contract

from .types import (
    DiscordAttachmentMetadataV1,
    DiscordMcpAuthorityV1,
    DiscordMessageRecordV1,
    DiscordPermissionNarrowingV1,
    DiscordThreadMemberRecordV1,
    Snowflake,
)


class _Application(Contract):
    application_id: Snowflake


class _Channel(Contract):
    channel_id: Snowflake
    guild_id: Snowflake
    kind: Literal["text", "forum", "thread"]
    parent_channel_id: Snowflake | None = None


class _GuildChannels(Contract):
    disposition: Literal["records", "permission_narrowed"]
    guild_id: Snowflake
    channels: list[_Channel]


class _Attachment(Contract):
    attachment_id: Snowflake
    filename: Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
    size_bytes: Annotated[int, Field(ge=0)]
    content_type: str | None = None
    width: Annotated[int, Field(ge=1)] | None = None
    height: Annotated[int, Field(ge=1)] | None = None


class _Message(Contract):
    message_id: Snowflake
    guild_id: Snowflake
    channel_id: Snowflake
    author_id: Snowflake
    content: str
    created_at: str
    edited_at: str | None
    attachments: list[_Attachment]


class _MessagePage(Contract):
    disposition: Literal["records", "permission_narrowed"]
    guild_id: Snowflake
    channel_id: Snowflake
    messages: list[_Message]
    next_before: Snowflake | None = None


class _ThreadMember(Contract):
    guild_id: Snowflake
    channel_id: Snowflake
    user_id: Snowflake
    joined_at: str
    flags: Annotated[int, Field(ge=0)]


class _ThreadMemberPage(Contract):
    disposition: Literal["records", "permission_narrowed"]
    guild_id: Snowflake
    channel_id: Snowflake
    members: list[_ThreadMember]
    next_after: Snowflake | None = None


def parse_application_v1(exchange: McpCapturedExchangeV1, authority: DiscordMcpAuthorityV1) -> None:
    application = _parse(_Application, exchange)
    if application.application_id != authority.application_id:
        raise McpIngestionError("Discord shim application escaped source authority")


def parse_guild_channels_v1(
    exchange: McpCapturedExchangeV1, authority: DiscordMcpAuthorityV1
) -> DiscordPermissionNarrowingV1 | None:
    page = _parse(_GuildChannels, exchange)
    if page.guild_id != authority.guild_id:
        raise McpIngestionError("Discord channel inventory escaped the selected guild")
    if page.disposition == "permission_narrowed":
        if page.channels:
            raise McpIngestionError("Discord narrowed channel inventory returned records")
        return DiscordPermissionNarrowingV1(resource_kind="guild_channels")
    found: dict[str, _Channel] = {}
    for item in page.channels:
        if item.guild_id != authority.guild_id or item.channel_id in found:
            raise McpIngestionError("Discord channel inventory has conflicting authority")
        found[item.channel_id] = item
    for selected in authority.selected_channels:
        actual = found.get(selected.channel_id)
        if actual is None:
            raise McpIngestionError(
                "Discord selected channel was inaccessible; absence is not deletion"
            )
        if actual.kind != selected.kind or actual.parent_channel_id != selected.parent_channel_id:
            raise McpIngestionError("Discord selected channel identity changed")
    return None


def parse_message_page_v1(
    exchange: McpCapturedExchangeV1,
    authority: DiscordMcpAuthorityV1,
    channel_id: str,
) -> tuple[tuple[DiscordMessageRecordV1, ...], str | None, DiscordPermissionNarrowingV1 | None]:
    page = _parse(_MessagePage, exchange)
    _fence(page.guild_id, page.channel_id, authority, channel_id)
    if page.disposition == "permission_narrowed":
        if page.messages or page.next_before is not None:
            raise McpIngestionError("Discord narrowed message page implied records or pagination")
        return (
            (),
            None,
            DiscordPermissionNarrowingV1(resource_kind="channel_messages", channel_id=channel_id),
        )
    records = tuple(
        DiscordMessageRecordV1(
            application_id=authority.application_id,
            guild_id=authority.guild_id,
            channel_id=channel_id,
            message_id=item.message_id,
            author_id=item.author_id,
            content=item.content,
            created_at=_time(item.created_at),
            edited_at=None if item.edited_at is None else _time(item.edited_at),
            attachments=tuple(
                DiscordAttachmentMetadataV1(**attachment.model_dump())
                for attachment in item.attachments
            ),
        )
        for item in page.messages
        if _message_fence(item, authority.guild_id, channel_id)
    )
    return records, page.next_before, None


def parse_thread_member_page_v1(
    exchange: McpCapturedExchangeV1,
    authority: DiscordMcpAuthorityV1,
    channel_id: str,
) -> tuple[
    tuple[DiscordThreadMemberRecordV1, ...], str | None, DiscordPermissionNarrowingV1 | None
]:
    page = _parse(_ThreadMemberPage, exchange)
    _fence(page.guild_id, page.channel_id, authority, channel_id)
    if page.disposition == "permission_narrowed":
        if page.members or page.next_after is not None:
            raise McpIngestionError(
                "Discord narrowed thread-member page implied records or pagination"
            )
        return (
            (),
            None,
            DiscordPermissionNarrowingV1(resource_kind="thread_members", channel_id=channel_id),
        )
    records: list[DiscordThreadMemberRecordV1] = []
    for item in page.members:
        if item.guild_id != authority.guild_id or item.channel_id != channel_id:
            raise McpIngestionError("Discord thread member escaped guild or channel authority")
        records.append(
            DiscordThreadMemberRecordV1(
                application_id=authority.application_id,
                guild_id=authority.guild_id,
                channel_id=channel_id,
                user_id=item.user_id,
                joined_at=_time(item.joined_at),
                flags=item.flags,
            )
        )
    return tuple(records), page.next_after, None


def _parse[T](model: type[T], exchange: McpCapturedExchangeV1) -> T:
    if set(exchange.result) != {"isError", "structuredContent"}:
        raise McpIngestionError("Discord MCP result envelope changed shape")
    if exchange.result.get("isError") is not False:
        raise McpIngestionError("Discord MCP shim call failed")
    structured = exchange.result.get("structuredContent")
    if type(structured) is not dict:
        raise McpIngestionError("Discord MCP result omitted structured content")
    try:
        return TypeAdapter(model).validate_python(structured, strict=True)
    except ValueError as error:
        raise McpIngestionError("Discord MCP result changed from the qualified shape") from error


def _fence(
    guild_id: str,
    actual_channel: str,
    authority: DiscordMcpAuthorityV1,
    channel_id: str,
) -> None:
    try:
        authority.channel(channel_id)
    except ValueError as error:
        raise McpIngestionError("Discord result named an unselected channel") from error
    if guild_id != authority.guild_id or actual_channel != channel_id:
        raise McpIngestionError("Discord result escaped guild or channel authority")


def _message_fence(item: _Message, guild_id: str, channel_id: str) -> bool:
    if item.guild_id != guild_id or item.channel_id != channel_id:
        raise McpIngestionError("Discord message escaped guild or channel authority")
    return True


def _time(value: str) -> datetime:
    try:
        parsed = TypeAdapter(datetime).validate_python(value)
    except ValueError as error:
        raise McpIngestionError("Discord timestamp is malformed") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise McpIngestionError("Discord timestamp must be timezone-aware")
    return parsed
