import unicodedata
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, SecretStr, field_validator, model_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
SlackChannelId = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
SlackConversationKind = Literal[
    "public_channel", "private_channel", "direct_message", "group_direct_message"
]
PUBLIC_SLACK_CONVERSATION_KINDS: frozenset[SlackConversationKind] = frozenset({"public_channel"})


class SlackTrustedChannelV1(Contract):
    channel_id: SlackChannelId
    display_name: NonBlank
    access: AccessLabel
    conversation_kind: SlackConversationKind = "public_channel"


class SlackInstallationAuthorityV1(Contract):
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    workspace_id: NonBlank
    authorized_user_id: NonBlank | None = None
    approved_history_start: AwareDatetime
    public_channels: tuple[SlackTrustedChannelV1, ...]
    restricted_conversations: tuple[SlackTrustedChannelV1, ...] = ()

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id", "workspace_id")
    @classmethod
    def normalize_authority_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Slack authority identity cannot be blank")
        return normalized

    @field_validator("public_channels", "restricted_conversations")
    @classmethod
    def channels_are_unique_and_sorted(
        cls, values: tuple[SlackTrustedChannelV1, ...]
    ) -> tuple[SlackTrustedChannelV1, ...]:
        identifiers = [value.channel_id for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Slack conversations must be unique")
        return tuple(sorted(values, key=lambda value: value.channel_id))

    @model_validator(mode="after")
    def channel_access_matches_tenant(self) -> "SlackInstallationAuthorityV1":
        if self.approved_history_start <= datetime(1970, 1, 1, tzinfo=UTC):
            raise ValueError("Slack approved history start must be after the Unix epoch")
        conversations = (*self.public_channels, *self.restricted_conversations)
        identifiers = [item.channel_id for item in conversations]
        if not conversations or len(identifiers) != len(set(identifiers)):
            raise ValueError("Slack authority requires unique selected conversations")
        if any(channel.access.tenant_id != self.tenant_id for channel in conversations):
            raise ValueError("Slack channel access must match the installation tenant")
        if any(item.conversation_kind != "public_channel" for item in self.public_channels):
            raise ValueError("Slack public authority can contain only public channels")
        if any(
            item.conversation_kind == "public_channel" for item in self.restricted_conversations
        ):
            raise ValueError("Slack restricted authority cannot contain public channels")
        if self.restricted_conversations and self.authorized_user_id is None:
            raise ValueError("Slack restricted authority requires an authorized user")
        if any(not item.access.required_compartments for item in self.restricted_conversations):
            raise ValueError("restricted Slack access must be non-empty")
        return self


class SlackRuntimeCredentialV1(Contract):
    secret: SecretStr


class SlackTrialLimitsV1(Contract):
    acquisition_workers: Annotated[int, Field(ge=1, le=16)] = 1
    page_size: Annotated[int, Field(ge=1, le=200)] = 100
    max_inventory_pages: Annotated[int, Field(ge=1, le=10_000)] = 100
    max_pages_per_resource: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_messages: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_requests: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_export_file_bytes: Annotated[int, Field(ge=1024, le=268_435_456)] = 67_108_864
    max_message_characters: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000


class SlackInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    base_url: NonBlank
    expected_workspace_id: NonBlank
    credential_reference: EnvironmentSecretReferenceV1
    allowed_channel_ids: Annotated[frozenset[NonBlank], Field(min_length=1, max_length=10_000)]
    authorized_user_id: NonBlank | None = None
    selected_conversations: Annotated[
        tuple[SlackTrustedChannelV1, ...], Field(max_length=10_000)
    ] = ()
    conversation_kinds: Annotated[frozenset[SlackConversationKind], Field(min_length=1)] = (
        PUBLIC_SLACK_CONVERSATION_KINDS
    )
    oldest_timestamp: Annotated[str, Field(pattern=r"^[0-9]{1,20}\.[0-9]{1,10}$")]
    http_limits: SourceHttpLimitsV1
    limits: SlackTrialLimitsV1

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "expected_workspace_id",
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Slack identity cannot be blank")
        return normalized

    @field_validator("base_url")
    @classmethod
    def base_url_is_safe(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @field_validator("oldest_timestamp")
    @classmethod
    def oldest_timestamp_is_positive(cls, value: str) -> str:
        if Decimal(value) <= 0:
            raise ValueError("Slack oldest timestamp must be greater than zero")
        return value

    @model_validator(mode="after")
    def selected_authority_matches_scope(self) -> "SlackInstallationConfigV1":
        if not self.selected_conversations:
            return self
        identifiers = frozenset(item.channel_id for item in self.selected_conversations)
        kinds = frozenset(item.conversation_kind for item in self.selected_conversations)
        if identifiers != self.allowed_channel_ids or kinds != self.conversation_kinds:
            raise ValueError("Slack selected conversation authority differs from reviewed scope")
        if any(item.access.tenant_id != self.tenant_id for item in self.selected_conversations):
            raise ValueError("Slack selected conversation access differs from tenant")
        restricted = tuple(
            item
            for item in self.selected_conversations
            if item.conversation_kind != "public_channel"
        )
        if restricted and self.authorized_user_id is None:
            raise ValueError("Slack restricted scope requires its authorizing user")
        if any(not item.access.required_compartments for item in restricted):
            raise ValueError("Slack restricted scope requires explicit access compartments")
        return self


class SlackCaptureSummaryV1(Contract):
    workspace_id: NonBlank
    channels: Annotated[int, Field(ge=0)]
    inventory_pages: Annotated[int, Field(ge=0)]
    history_pages: Annotated[int, Field(ge=0)]
    thread_pages: Annotated[int, Field(ge=0)]
    messages_seen: Annotated[int, Field(ge=0)]


class SlackExportSelectionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    allowed_channel_ids: Annotated[frozenset[NonBlank], Field(min_length=1, max_length=10_000)]
    limits: SlackTrialLimitsV1


class SlackExportSummaryV1(Contract):
    channels: Annotated[int, Field(ge=0)]
    files: Annotated[int, Field(ge=0)]
    messages_seen: Annotated[int, Field(ge=0)]


class SlackNormalizationSummaryV1(Contract):
    staged: Annotated[int, Field(ge=0)]
    duplicates: Annotated[int, Field(ge=0)]
    skip_reasons: tuple[str, ...]
    truncation_reasons: tuple[str, ...]


class SlackDiscoveryConfigV1(Contract):
    base_url: NonBlank
    include_private_channels: bool = False
    include_direct_messages: bool = False
    http_limits: SourceHttpLimitsV1
    max_inventory_pages: Annotated[int, Field(ge=1, le=10_000)] = 100
    page_size: Annotated[int, Field(ge=1, le=200)] = 100

    @field_validator("base_url")
    @classmethod
    def base_url_is_safe(cls, value: str) -> str:
        return validate_trial_base_url(value)


class SlackDiscoveredConversationV1(Contract):
    conversation_id: NonBlank
    display_name: NonBlank
    kind: SlackConversationKind
    is_member: bool


class SlackDiscoveryResultV1(Contract):
    workspace_id: NonBlank
    workspace_name: NonBlank | None
    authorizing_user_id: NonBlank
    conversations: tuple[SlackDiscoveredConversationV1, ...]
