from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import RawCustodyReceiptV3
from fyralis.foundation import Contract, SourceInstanceId, TenantId

Snowflake = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]

DISCORD_API_BASE = "https://discord.com/api/v10"
DISCORD_GATEWAY_VERSION = 10
DISCORD_NATIVE_INTENTS = frozenset(
    {
        "GUILDS",
        "GUILD_MEMBERS",
        "GUILD_MODERATION",
        "GUILD_EXPRESSIONS",
        "GUILD_INTEGRATIONS",
        "GUILD_INVITES",
        "GUILD_WEBHOOKS",
        "GUILD_VOICE_STATES",
        "GUILD_MESSAGES",
        "GUILD_MESSAGE_REACTIONS",
        "GUILD_MESSAGE_TYPING",
        "GUILD_SCHEDULED_EVENTS",
        "MESSAGE_CONTENT",
    }
)
DISCORD_PRIVILEGED_INTENTS = frozenset({"GUILD_MEMBERS", "MESSAGE_CONTENT"})


class DiscordChannelKindV1(StrEnum):
    TEXT = "text"
    ANNOUNCEMENT = "announcement"
    FORUM = "forum"
    MEDIA = "media"
    PUBLIC_THREAD = "public_thread"
    PRIVATE_THREAD = "private_thread"
    ANNOUNCEMENT_THREAD = "announcement_thread"


class DiscordCoverageDispositionV1(StrEnum):
    OBSERVED = "observed"
    INACCESSIBLE = "inaccessible"
    UNSUPPORTED = "unsupported"
    EXCLUDED = "excluded"


class DiscordNativeLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=100)] = 100
    member_page_size: Annotated[int, Field(ge=1, le=1000)] = 1000
    audit_log_page_size: Annotated[int, Field(ge=1, le=100)] = 100
    maximum_calls: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    maximum_items: Annotated[int, Field(ge=1, le=1_000_000)] = 250_000
    maximum_response_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 8_388_608
    maximum_total_bytes: Annotated[int, Field(ge=1024, le=1_073_741_824)] = 268_435_456


class DiscordNativeAuthorityV1(Contract):
    schema_version: Literal["discord-native-authority-v1"] = "discord-native-authority-v1"
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    application_id: Snowflake
    bot_user_id: Snowflake
    guild_id: Snowflake
    bot_token_reference: EnvironmentSecretReferenceV1
    granted_intents: frozenset[str]
    admitted_channel_ids: tuple[Snowflake, ...] = ()
    excluded_channel_ids: tuple[Snowflake, ...] = ()
    include_audit_log: bool = False
    limits: DiscordNativeLimitsV1 = DiscordNativeLimitsV1()

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def normalized_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip() or any(ord(character) < 32 for character in normalized):
            raise ValueError("Discord authority identity is malformed")
        return normalized

    @field_validator("granted_intents")
    @classmethod
    def intents_are_known(cls, value: frozenset[str]) -> frozenset[str]:
        if not value or not value <= DISCORD_NATIVE_INTENTS:
            raise ValueError("Discord authority contains unknown Gateway intents")
        if not {"GUILDS", "GUILD_MESSAGES", "GUILD_MESSAGE_REACTIONS"} <= value:
            raise ValueError("Discord native authority omits required Gateway intents")
        return value

    @field_validator("admitted_channel_ids", "excluded_channel_ids")
    @classmethod
    def channel_sets_are_unique(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Discord channel authority must be unique")
        return value

    @model_validator(mode="after")
    def channel_sets_are_disjoint(self) -> DiscordNativeAuthorityV1:
        if set(self.admitted_channel_ids) & set(self.excluded_channel_ids):
            raise ValueError("Discord admitted and excluded channels must be disjoint")
        return self

    def admits_channel(self, channel_id: str) -> bool:
        return channel_id not in self.excluded_channel_ids and (
            not self.admitted_channel_ids or channel_id in self.admitted_channel_ids
        )


class DiscordAttachmentMetadataV1(Contract):
    attachment_id: Snowflake
    filename: Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
    size_bytes: Annotated[int, Field(ge=0)]
    content_type: str | None = None
    width: Annotated[int, Field(ge=1)] | None = None
    height: Annotated[int, Field(ge=1)] | None = None
    description: str | None = None
    ephemeral: bool = False
    provider_url_present: bool = False


class DiscordMessageRecordV1(Contract):
    schema_version: Literal["discord-message-record-v1"] = "discord-message-record-v1"
    record_kind: Literal["message"] = "message"
    application_id: Snowflake
    guild_id: Snowflake
    channel_id: Snowflake
    message_id: Snowflake
    author_id: Snowflake
    content: str
    created_at: datetime
    edited_at: datetime | None = None
    thread_parent_channel_id: Snowflake | None = None
    referenced_message_id: Snowflake | None = None
    attachments: tuple[DiscordAttachmentMetadataV1, ...] = ()
    reaction_count: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def temporal_and_attachment_invariants(self) -> DiscordMessageRecordV1:
        if self.created_at.tzinfo is None or (
            self.edited_at is not None and self.edited_at.tzinfo is None
        ):
            raise ValueError("Discord message timestamps must be timezone-aware")
        if self.edited_at is not None and self.edited_at < self.created_at:
            raise ValueError("Discord message edit predates creation")
        if len({item.attachment_id for item in self.attachments}) != len(self.attachments):
            raise ValueError("Discord message attachment IDs must be unique")
        return self

    @property
    def revision_key(self) -> str:
        semantic = json.dumps(
            {
                "attachments": [item.model_dump(mode="json") for item in self.attachments],
                "content": self.content,
                "edited_at": None
                if self.edited_at is None
                else self.edited_at.astimezone(UTC).isoformat(),
                "reactions": self.reaction_count,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        return hashlib.sha256(semantic).hexdigest()


class DiscordLifecycleRecordV1(Contract):
    schema_version: Literal["discord-lifecycle-record-v1"] = "discord-lifecycle-record-v1"
    record_kind: Literal["lifecycle"] = "lifecycle"
    event_type: NonBlank
    guild_id: Snowflake
    resource_kind: NonBlank
    resource_id: NonBlank
    channel_id: Snowflake | None = None
    sequence: Annotated[int, Field(ge=0)]
    observed_at: datetime
    deletion: bool = False
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


DiscordNormalizedRecordV1 = DiscordMessageRecordV1 | DiscordLifecycleRecordV1


class DiscordCoverageItemV1(Contract):
    category: NonBlank
    resource_id: NonBlank
    disposition: DiscordCoverageDispositionV1
    detail: NonBlank


class DiscordCoverageReceiptV1(Contract):
    schema_version: Literal["discord-coverage-receipt-v1"] = "discord-coverage-receipt-v1"
    guild_id: Snowflake
    observed_at: datetime
    items: tuple[DiscordCoverageItemV1, ...]
    accessible_inventory_complete: bool
    history_complete: bool = False
    lifecycle_complete: bool = False
    deletion_claims: tuple[str, ...] = ()
    limitations: tuple[NonBlank, ...]

    @model_validator(mode="after")
    def coverage_is_honest(self) -> DiscordCoverageReceiptV1:
        identities = {(item.category, item.resource_id) for item in self.items}
        if len(identities) != len(self.items):
            raise ValueError("Discord coverage contains duplicate dispositions")
        if self.history_complete or self.lifecycle_complete or self.deletion_claims:
            raise ValueError("Discord native snapshot cannot claim complete history or deletions")
        return self


class DiscordNativeRunV1(Contract):
    schema_version: Literal["discord-native-run-v1"] = "discord-native-run-v1"
    observed_at: datetime
    custody: tuple[RawCustodyReceiptV3, ...]
    records: tuple[DiscordNormalizedRecordV1, ...]
    coverage: DiscordCoverageReceiptV1


class DiscordGatewayCursorV1(Contract):
    session_id: NonBlank
    sequence: Annotated[int, Field(ge=0)]
    resume_gateway_url: Annotated[str, Field(pattern=r"^wss://")]

    @field_validator("resume_gateway_url")
    @classmethod
    def resume_host_is_discord_controlled(cls, value: str) -> str:
        parsed = urlsplit(value)
        hostname = parsed.hostname or ""
        if (
            parsed.scheme != "wss"
            or parsed.username is not None
            or parsed.password is not None
            or (hostname != "gateway.discord.gg" and not hostname.endswith(".discord.gg"))
        ):
            raise ValueError("Discord resume Gateway URL is not provider controlled")
        return value


class DiscordGatewayIngestionV1(Contract):
    schema_version: Literal["discord-gateway-ingestion-v1"] = "discord-gateway-ingestion-v1"
    event_type: NonBlank
    sequence: Annotated[int, Field(ge=0)]
    custody: RawCustodyReceiptV3
    record: DiscordNormalizedRecordV1 | None = None
    next_cursor: DiscordGatewayCursorV1 | None = None


class DiscordGatewayFrameV1(Contract):
    schema_version: Literal["discord-gateway-frame-v1"] = "discord-gateway-frame-v1"
    opcode: Annotated[int, Field(ge=0)]
    custody: RawCustodyReceiptV3
    dispatch: DiscordGatewayIngestionV1 | None = None
    heartbeat_interval_milliseconds: Annotated[int, Field(ge=1, le=300_000)] | None = None
    resumable: bool | None = None
