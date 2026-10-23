import unicodedata
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, ValidationInfo, field_validator

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    validate_trial_base_url,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
SlackConversationKind = Literal[
    "public_channel", "private_channel", "direct_message", "group_direct_message"
]
PUBLIC_SLACK_CONVERSATION_KINDS: frozenset[SlackConversationKind] = frozenset({"public_channel"})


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
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("end_date")
    @classmethod
    def ordered_window(cls, value: date | None, info: ValidationInfo) -> date | None:
        start = info.data.get("start_date")
        if value is not None and start is not None and value < start:
            raise ValueError("Slack export end date cannot precede start date")
        return value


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
