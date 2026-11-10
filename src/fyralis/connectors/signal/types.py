from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.foundation import Contract, PrincipalId, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
SignalTimestamp = Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]


class SignalNativeEventKindV1(StrEnum):
    MESSAGE = "message"
    SENT_MESSAGE = "sent_message"
    EDIT = "edit"
    SENT_EDIT = "sent_edit"
    REMOTE_DELETE = "remote_delete"
    ADMIN_DELETE = "admin_delete"
    REACTION = "reaction"
    RECEIPT = "receipt"
    TYPING = "typing"
    GROUP_CHANGE = "group_change"
    CONTACTS_SYNC = "contacts_sync"
    GROUPS_SYNC = "groups_sync"
    STORY = "story"
    CALL = "call"


class SignalNativeAuthorityV1(Contract):
    """Authority for one locally managed, unofficial signal-cli linked device."""

    schema_version: Literal["signal-native-authority-v1"] = "signal-native-authority-v1"
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    account_aci: NonBlank
    account_owner_principal_id: PrincipalId
    account_wide_collection_approved: Literal[True]
    bridge_kind: Literal["unofficial_signal_cli_json_rpc"] = "unofficial_signal_cli_json_rpc"
    bridge_version: Annotated[str, Field(pattern=r"^0\.14\.[0-9]+$")]
    bridge_executable_sha256: Sha256Hex
    unix_socket_path: NonBlank
    local_state_directory_reference: EnvironmentSecretReferenceV1
    receive_mode: Literal["manual_subscription"] = "manual_subscription"
    attachment_policy: Literal["metadata_only"] = "metadata_only"
    bridge_attachment_downloads_disabled: Literal[True] = True
    automatic_read_receipts_disabled: Literal[True] = True
    protocol_delivery_receipts_may_be_emitted: Literal[True] = True
    include_view_once_content: Literal[False] = False
    include_story_content: Literal[False] = False
    maximum_event_bytes: Annotated[int, Field(ge=1_024, le=16_777_216)] = 1_048_576
    maximum_events_per_run: Annotated[int, Field(ge=1, le=100_000)] = 10_000

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "account_owner_principal_id",
    )
    @classmethod
    def identities_are_normalized(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("Signal authority identity must be normalized")
        return value

    @field_validator("account_aci")
    @classmethod
    def account_is_an_aci(cls, value: str) -> str:
        try:
            parsed = UUID(value)
        except ValueError as error:
            raise ValueError("Signal account authority requires an ACI UUID") from error
        canonical = str(parsed)
        if value != canonical:
            raise ValueError("Signal account ACI must use canonical lowercase UUID form")
        return value

    @field_validator("unix_socket_path")
    @classmethod
    def socket_is_local_absolute_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if not path.is_absolute() or ".." in path.parts or not value.endswith(".sock"):
            raise ValueError("Signal bridge requires an absolute local Unix socket path")
        if not (value.startswith("/run/") or value.startswith("/var/run/")):
            raise ValueError("Signal bridge socket must be confined to a runtime directory")
        return value

    @model_validator(mode="after")
    def source_identity_matches_signal(self) -> SignalNativeAuthorityV1:
        if not self.source_instance_id.startswith("signal:"):
            raise ValueError("Signal source instance must use the signal namespace")
        return self

    @property
    def authority_digest(self) -> str:
        return hashlib.sha256(
            json.dumps(
                self.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class SignalAttachmentMetadataV1(Contract):
    attachment_locator_digest: Sha256Hex | None
    content_type: NonBlank
    filename: NonBlank | None = None
    size_bytes: Annotated[int, Field(ge=0)] | None = None
    width: Annotated[int, Field(ge=1)] | None = None
    height: Annotated[int, Field(ge=1)] | None = None
    caption: Annotated[str, Field(max_length=65_536)] | None = None
    upload_timestamp: SignalTimestamp | None = None
    is_voice_note: bool = False
    content_captured: Literal[False] = False


class SignalReactionV1(Contract):
    emoji: NonBlank
    target_author_aci: NonBlank
    target_sent_timestamp: SignalTimestamp
    removed: bool

    @field_validator("target_author_aci")
    @classmethod
    def author_is_aci(cls, value: str) -> str:
        if str(UUID(value)) != value:
            raise ValueError("Signal reaction target author must be an ACI")
        return value


class SignalReceiptV1(Contract):
    receipt_kind: Literal["delivery", "read", "viewed"]
    message_timestamps: Annotated[tuple[SignalTimestamp, ...], Field(min_length=1)]

    @field_validator("message_timestamps")
    @classmethod
    def timestamps_are_unique_sorted(cls, values: tuple[int, ...]) -> tuple[int, ...]:
        if len(values) != len(set(values)):
            raise ValueError("Signal receipt message timestamps must be unique")
        return tuple(sorted(values))


class SignalQuoteV1(Contract):
    target_sent_timestamp: SignalTimestamp
    author_aci: NonBlank
    text: Annotated[str, Field(max_length=1_048_576)] | None = None
    attachment_count: Annotated[int, Field(ge=0, le=1_000)] = 0

    @field_validator("author_aci")
    @classmethod
    def author_is_aci(cls, value: str) -> str:
        if str(UUID(value)) != value:
            raise ValueError("Signal quote author must be an ACI")
        return value


class SignalNativeObservationV1(Contract):
    schema_version: Literal["signal-native-observation-v1"] = "signal-native-observation-v1"
    account_aci: NonBlank
    event_kind: SignalNativeEventKindV1
    envelope_timestamp: SignalTimestamp
    source_aci: NonBlank | None = None
    source_number: NonBlank | None = None
    source_name: NonBlank | None = None
    source_device: Annotated[int, Field(ge=1)] | None = None
    conversation_id: NonBlank
    group_id: NonBlank | None = None
    group_name: NonBlank | None = None
    group_revision: Annotated[int, Field(ge=0)] | None = None
    message_timestamp: SignalTimestamp | None = None
    target_message_timestamp: SignalTimestamp | None = None
    text: Annotated[str, Field(max_length=1_048_576)] | None = None
    expires_in_seconds: Annotated[int, Field(ge=0)] | None = None
    view_once: bool = False
    reaction: SignalReactionV1 | None = None
    quote: SignalQuoteV1 | None = None
    receipt: SignalReceiptV1 | None = None
    typing_action: Literal["STARTED", "STOPPED"] | None = None
    attachments: Annotated[tuple[SignalAttachmentMetadataV1, ...], Field(max_length=1_000)] = ()
    bridge_event_digest: Sha256Hex

    @field_validator("account_aci", "source_aci")
    @classmethod
    def acis_are_canonical(cls, value: str | None) -> str | None:
        if value is not None and str(UUID(value)) != value:
            raise ValueError("Signal ACI must use canonical lowercase UUID form")
        return value

    @model_validator(mode="after")
    def event_specific_values_match(self) -> SignalNativeObservationV1:
        if self.view_once and self.text is not None:
            raise ValueError("Signal view-once content must not enter normalized observations")
        if (self.event_kind is SignalNativeEventKindV1.REACTION) != (self.reaction is not None):
            raise ValueError("Signal reaction metadata does not match event kind")
        if (self.event_kind is SignalNativeEventKindV1.RECEIPT) != (self.receipt is not None):
            raise ValueError("Signal receipt metadata does not match event kind")
        if (self.event_kind is SignalNativeEventKindV1.TYPING) != (self.typing_action is not None):
            raise ValueError("Signal typing metadata does not match event kind")
        return self


class SignalNativeCoverageReceiptV1(Contract):
    schema_version: Literal["signal-native-coverage-v1"] = "signal-native-coverage-v1"
    account_aci: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    observed_at: AwareDatetime
    event_count: Annotated[int, Field(ge=0)]
    unique_event_count: Annotated[int, Field(ge=0)]
    replayed_event_count: Annotated[int, Field(ge=0)]
    event_kinds: tuple[SignalNativeEventKindV1, ...]
    exact_event_digests: tuple[Sha256Hex, ...]
    acquisition_scope: Literal["linked_device_live_and_sync_events"] = (
        "linked_device_live_and_sync_events"
    )
    history_backfill_complete: Literal[False] = False
    provider_inventory_complete: Literal[False] = False
    deletion_complete: Literal[False] = False
    attachment_content_captured: Literal[False] = False
    contact_profile_inventory_complete: Literal[False] = False
    group_membership_inventory_complete: Literal[False] = False
    bridge_officially_supported_by_signal: Literal[False] = False
    protocol_delivery_receipts_may_be_emitted: Literal[True] = True
    sealed_sender_identity_ceiling: Literal["decrypted_linked_device_view_only"] = (
        "decrypted_linked_device_view_only"
    )
    restart_boundary: Literal["daemon_memory_window_not_durable_checkpoint"] = (
        "daemon_memory_window_not_durable_checkpoint"
    )

    @field_validator("observed_at")
    @classmethod
    def observed_at_is_utc(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("Signal coverage time must be timezone-aware")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def accounting_is_exact(self) -> SignalNativeCoverageReceiptV1:
        if self.event_count != len(self.exact_event_digests):
            raise ValueError("Signal coverage count must match exact event digests")
        if self.unique_event_count != len(set(self.exact_event_digests)):
            raise ValueError("Signal unique event count must match exact event digests")
        if self.replayed_event_count != self.event_count - self.unique_event_count:
            raise ValueError("Signal replay count must match repeated event digests")
        if self.event_kinds != tuple(sorted(set(self.event_kinds), key=str)):
            raise ValueError("Signal coverage event kinds must be unique and sorted")
        return self
