from __future__ import annotations

import base64
import binascii
import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.foundation import Contract, PrincipalId, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Base64Payload = Annotated[str, Field(min_length=1, max_length=67_108_864, pattern=r"\S")]
TelegramUserId = Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]
TelegramChatId = Annotated[
    int,
    Field(ge=-9_007_199_254_740_991, le=9_007_199_254_740_991),
]


def _identity(value: str, *, label: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    if not normalized.strip() or any(ord(character) < 32 for character in normalized):
        raise ValueError(f"Telegram {label} is malformed")
    return normalized


def _chat_id(value: int) -> int:
    if value == 0:
        raise ValueError("Telegram chat ID cannot be zero")
    return value


class TelegramAuthorizationStateKindV1(StrEnum):
    WAIT_PARAMETERS = "wait_parameters"
    WAIT_PHONE_NUMBER = "wait_phone_number"
    WAIT_OTHER_DEVICE_CONFIRMATION = "wait_other_device_confirmation"
    WAIT_CODE = "wait_code"
    WAIT_PASSWORD = "wait_password"
    READY = "ready"
    CLOSED = "closed"


class TelegramCodeDeliveryKindV1(StrEnum):
    TELEGRAM_MESSAGE = "telegram_message"
    EMAIL = "email"
    SMS = "sms"
    CALL = "call"
    FRAGMENT = "fragment"
    OTHER = "other"


class TelegramAuthorizationStateV1(Contract):
    state: TelegramAuthorizationStateKindV1
    qr_link: SecretStr | None = None
    code_delivery_kind: TelegramCodeDeliveryKindV1 | None = None
    code_timeout_seconds: Annotated[int, Field(ge=0, le=86_400)] | None = None
    password_hint: Annotated[str, Field(max_length=256)] | None = None

    @model_validator(mode="after")
    def fields_match_state(self) -> TelegramAuthorizationStateV1:
        if (self.qr_link is not None) != (
            self.state is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
        ):
            raise ValueError("Telegram QR link does not match authorization state")
        code_fields_present = (
            self.code_delivery_kind is not None,
            self.code_timeout_seconds is not None,
        )
        if (
            self.state is TelegramAuthorizationStateKindV1.WAIT_CODE
            and not all(code_fields_present)
        ) or (
            self.state is not TelegramAuthorizationStateKindV1.WAIT_CODE
            and any(code_fields_present)
        ):
            raise ValueError("Telegram code metadata does not match authorization state")
        if (self.password_hint is not None) != (
            self.state is TelegramAuthorizationStateKindV1.WAIT_PASSWORD
        ):
            raise ValueError("Telegram password metadata does not match authorization state")
        return self


class TelegramChatKindV1(StrEnum):
    PRIVATE = "private"
    BASIC_GROUP = "basic_group"
    SUPERGROUP = "supergroup"
    CHANNEL = "channel"
    SECRET = "secret"


class TelegramAccountIdentityV1(Contract):
    user_id: TelegramUserId
    is_bot: bool
    display_name: NonBlank
    usernames: Annotated[tuple[NonBlank, ...], Field(max_length=100)] = ()

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        return _identity(value, label="account display name")

    @field_validator("usernames")
    @classmethod
    def usernames_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(_identity(item, label="username") for item in values)
        if len({item.casefold() for item in normalized}) != len(normalized):
            raise ValueError("Telegram account usernames must be unique")
        return tuple(sorted(normalized, key=str.casefold))


class TelegramDialogV1(Contract):
    chat_id: TelegramChatId
    kind: TelegramChatKindV1
    title: NonBlank
    username: NonBlank | None
    archived: bool
    is_forum: bool
    has_protected_content: bool

    @field_validator("chat_id")
    @classmethod
    def chat_identity_is_nonzero(cls, value: int) -> int:
        return _chat_id(value)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return _identity(value, label="dialog title")

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str | None) -> str | None:
        return None if value is None else _identity(value, label="dialog username")

    @model_validator(mode="after")
    def forum_is_supergroup_only(self) -> TelegramDialogV1:
        if self.is_forum and self.kind is not TelegramChatKindV1.SUPERGROUP:
            raise ValueError("Telegram forum dialog must be a supergroup")
        return self


class TelegramDialogPageV1(Contract):
    installation_generation: PositiveInteger
    account_user_id: TelegramUserId
    request_cursor: NonBlank | None
    next_cursor: NonBlank | None
    complete: bool
    dialogs: tuple[TelegramDialogV1, ...]
    raw_response: bytes
    raw_digest: Sha256Hex

    @field_validator("dialogs")
    @classmethod
    def dialogs_are_unique(
        cls, values: tuple[TelegramDialogV1, ...]
    ) -> tuple[TelegramDialogV1, ...]:
        identities = [item.chat_id for item in values]
        if len(identities) != len(set(identities)):
            raise ValueError("Telegram dialog page contains duplicate chat identity")
        return values

    @model_validator(mode="after")
    def completion_matches_cursor(self) -> TelegramDialogPageV1:
        if self.complete != (self.next_cursor is None):
            raise ValueError("Telegram dialog completion and continuation disagree")
        return self

    @model_validator(mode="after")
    def raw_digest_matches_bytes(self) -> TelegramDialogPageV1:
        if hashlib.sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Telegram dialog page raw digest does not match bytes")
        return self


class TelegramOnboardingLimitsV1(Contract):
    max_dialogs_per_page: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_history_items_per_page: Annotated[int, Field(ge=1, le=100_000)] = 1_000
    max_updates_per_batch: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_process_response_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 8_388_608


class TelegramOnboardingAuthorityV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    api_id_reference: EnvironmentSecretReferenceV1
    api_hash_reference: EnvironmentSecretReferenceV1
    session_encryption_key_reference: EnvironmentSecretReferenceV1
    account_owner_principal_id: PrincipalId
    limits: TelegramOnboardingLimitsV1 = TelegramOnboardingLimitsV1()

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "account_owner_principal_id",
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        return _identity(value, label="authority identity")

    @model_validator(mode="after")
    def secret_references_are_distinct(self) -> TelegramOnboardingAuthorityV1:
        names = {
            self.api_id_reference.variable_name,
            self.api_hash_reference.variable_name,
            self.session_encryption_key_reference.variable_name,
        }
        if len(names) != 3:
            raise ValueError("Telegram secret references must be distinct")
        return self


class TelegramDialogSelectionPolicyV1(Contract):
    include_private_chats: bool = False
    include_basic_groups: bool = True
    include_supergroups: bool = True
    include_channels: bool = True
    include_archived: bool = True
    explicitly_included_dialog_ids: Annotated[
        tuple[TelegramChatId, ...], Field(max_length=100_000)
    ] = ()
    explicitly_excluded_dialog_ids: Annotated[
        tuple[TelegramChatId, ...], Field(max_length=100_000)
    ] = ()

    @field_validator("explicitly_included_dialog_ids", "explicitly_excluded_dialog_ids")
    @classmethod
    def dialog_ids_are_unique_sorted_nonzero(cls, values: tuple[int, ...]) -> tuple[int, ...]:
        normalized = tuple(_chat_id(value) for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Telegram explicit dialog identities must be unique")
        return tuple(sorted(normalized))

    @model_validator(mode="after")
    def explicit_sets_do_not_overlap(self) -> TelegramDialogSelectionPolicyV1:
        if set(self.explicitly_included_dialog_ids) & set(self.explicitly_excluded_dialog_ids):
            raise ValueError("Telegram explicit include and exclude sets cannot overlap")
        return self


class TelegramSelectedDialogV1(Contract):
    chat_id: TelegramChatId
    kind: Literal[
        TelegramChatKindV1.PRIVATE,
        TelegramChatKindV1.BASIC_GROUP,
        TelegramChatKindV1.SUPERGROUP,
        TelegramChatKindV1.CHANNEL,
    ]

    @field_validator("chat_id")
    @classmethod
    def chat_identity_is_nonzero(cls, value: int) -> int:
        return _chat_id(value)


class TelegramDialogSelectionResultV1(Contract):
    selected_dialogs: tuple[TelegramSelectedDialogV1, ...]
    unsupported_secret_chat_ids: tuple[TelegramChatId, ...]

    @field_validator("selected_dialogs")
    @classmethod
    def selected_dialogs_are_unique_and_sorted(
        cls, values: tuple[TelegramSelectedDialogV1, ...]
    ) -> tuple[TelegramSelectedDialogV1, ...]:
        identities = tuple(item.chat_id for item in values)
        if len(identities) != len(set(identities)) or identities != tuple(sorted(identities)):
            raise ValueError("selected Telegram dialogs must be unique and sorted")
        return values

    @field_validator("unsupported_secret_chat_ids")
    @classmethod
    def unsupported_ids_are_nonzero_unique_and_sorted(
        cls, values: tuple[int, ...]
    ) -> tuple[int, ...]:
        normalized = tuple(_chat_id(value) for value in values)
        if len(normalized) != len(set(normalized)) or normalized != tuple(sorted(normalized)):
            raise ValueError("unsupported Telegram chat identities must be unique and sorted")
        return normalized


def select_telegram_dialogs_v1(
    dialogs: tuple[TelegramDialogV1, ...],
    policy: TelegramDialogSelectionPolicyV1,
) -> TelegramDialogSelectionResultV1:
    seen: set[int] = set()
    selected: list[TelegramSelectedDialogV1] = []
    unsupported: list[int] = []
    explicit_included = set(policy.explicitly_included_dialog_ids)
    explicit_excluded = set(policy.explicitly_excluded_dialog_ids)
    for dialog in dialogs:
        if dialog.chat_id in seen:
            raise ValueError("Telegram dialog inventory contains duplicate chat identity")
        seen.add(dialog.chat_id)
        if dialog.kind is TelegramChatKindV1.SECRET:
            unsupported.append(dialog.chat_id)
            continue
        if dialog.chat_id in explicit_excluded:
            continue
        include = dialog.chat_id in explicit_included
        if not include and (policy.include_archived or not dialog.archived):
            include = {
                TelegramChatKindV1.PRIVATE: policy.include_private_chats,
                TelegramChatKindV1.BASIC_GROUP: policy.include_basic_groups,
                TelegramChatKindV1.SUPERGROUP: policy.include_supergroups,
                TelegramChatKindV1.CHANNEL: policy.include_channels,
            }[dialog.kind]
        if include:
            selected.append(TelegramSelectedDialogV1(chat_id=dialog.chat_id, kind=dialog.kind))
    return TelegramDialogSelectionResultV1(
        selected_dialogs=tuple(sorted(selected, key=lambda item: item.chat_id)),
        unsupported_secret_chat_ids=tuple(sorted(unsupported)),
    )


class TelegramInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    api_id_reference: EnvironmentSecretReferenceV1
    api_hash_reference: EnvironmentSecretReferenceV1
    session_encryption_key_reference: EnvironmentSecretReferenceV1
    expected_account_user_id: TelegramUserId
    account_owner_principal_id: PrincipalId
    direct_message_consent: bool = False
    selected_dialogs: Annotated[
        tuple[TelegramSelectedDialogV1, ...], Field(min_length=1, max_length=100_000)
    ]
    limits: TelegramOnboardingLimitsV1 = TelegramOnboardingLimitsV1()

    @field_validator(
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "account_owner_principal_id",
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        return _identity(value, label="installation identity")

    @field_validator("selected_dialogs")
    @classmethod
    def selected_dialogs_are_unique_sorted(
        cls, values: tuple[TelegramSelectedDialogV1, ...]
    ) -> tuple[TelegramSelectedDialogV1, ...]:
        identities = [item.chat_id for item in values]
        if len(identities) != len(set(identities)):
            raise ValueError("selected Telegram dialogs must be unique")
        return tuple(sorted(values, key=lambda item: item.chat_id))

    @model_validator(mode="after")
    def direct_messages_require_consent(self) -> TelegramInstallationConfigV1:
        if not self.direct_message_consent and any(
            item.kind is TelegramChatKindV1.PRIVATE for item in self.selected_dialogs
        ):
            raise ValueError("Telegram private dialog selection requires direct-message consent")
        return self

    @model_validator(mode="after")
    def secret_references_are_distinct(self) -> TelegramInstallationConfigV1:
        names = {
            self.api_id_reference.variable_name,
            self.api_hash_reference.variable_name,
            self.session_encryption_key_reference.variable_name,
        }
        if len(names) != 3:
            raise ValueError("Telegram secret references must be distinct")
        return self


def finalize_telegram_installation_v1(
    authority: TelegramOnboardingAuthorityV1,
    account: TelegramAccountIdentityV1,
    selection: TelegramDialogSelectionResultV1,
    *,
    direct_message_consent: bool,
) -> TelegramInstallationConfigV1:
    if account.is_bot:
        raise ValueError("Telegram installation requires a human user account")
    return TelegramInstallationConfigV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        api_id_reference=authority.api_id_reference,
        api_hash_reference=authority.api_hash_reference,
        session_encryption_key_reference=authority.session_encryption_key_reference,
        expected_account_user_id=account.user_id,
        account_owner_principal_id=authority.account_owner_principal_id,
        direct_message_consent=direct_message_consent,
        selected_dialogs=selection.selected_dialogs,
        limits=authority.limits,
    )


def telegram_authority_digest_v1(configuration: TelegramInstallationConfigV1) -> str:
    basis = {
        "account_owner_principal_id": configuration.account_owner_principal_id,
        "api_hash_reference": configuration.api_hash_reference.variable_name,
        "api_id_reference": configuration.api_id_reference.variable_name,
        "connector_installation_id": configuration.connector_installation_id,
        "direct_message_consent": configuration.direct_message_consent,
        "enabled": configuration.enabled,
        "expected_account_user_id": configuration.expected_account_user_id,
        "installation_generation": configuration.installation_generation,
        "limits": configuration.limits.model_dump(mode="json"),
        "selected_dialogs": [
            {"chat_id": item.chat_id, "kind": item.kind} for item in configuration.selected_dialogs
        ],
        "session_encryption_key_reference": (
            configuration.session_encryption_key_reference.variable_name
        ),
        "source_instance_id": configuration.source_instance_id,
        "tenant_id": configuration.tenant_id,
    }
    encoded = json.dumps(
        basis,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


class TelegramProcessMethodV1(StrEnum):
    AUTHORIZATION_STATE = "authorization_state"
    ACCOUNT_IDENTITY = "account_identity"
    DIALOG_PAGE = "dialog_page"
    HISTORY_PAGE = "history_page"
    UPDATE_BATCH = "update_batch"


class TelegramProcessCommandV1(Contract):
    protocol_version: Literal[1] = 1
    method: TelegramProcessMethodV1
    chat_id: TelegramChatId | None = None
    cursor: NonBlank | None = None

    @model_validator(mode="after")
    def request_coordinates_match_method(self) -> TelegramProcessCommandV1:
        if (self.chat_id is not None) != (self.method is TelegramProcessMethodV1.HISTORY_PAGE):
            raise ValueError("Telegram process chat identity is valid only for history pages")
        if self.chat_id is not None:
            _chat_id(self.chat_id)
        if self.cursor is not None and self.method not in {
            TelegramProcessMethodV1.DIALOG_PAGE,
            TelegramProcessMethodV1.HISTORY_PAGE,
            TelegramProcessMethodV1.UPDATE_BATCH,
        }:
            raise ValueError("Telegram process cursor is not valid for this method")
        return self


class TelegramAuthorizationResponseV1(Contract):
    protocol_version: Literal[1]
    method: Literal[TelegramProcessMethodV1.AUTHORIZATION_STATE]
    authorization: TelegramAuthorizationStateV1


class TelegramAccountResponseV1(Contract):
    protocol_version: Literal[1]
    method: Literal[TelegramProcessMethodV1.ACCOUNT_IDENTITY]
    account: TelegramAccountIdentityV1


class TelegramDialogPageResponseV1(Contract):
    protocol_version: Literal[1]
    method: Literal[TelegramProcessMethodV1.DIALOG_PAGE]
    account_user_id: TelegramUserId
    request_cursor: NonBlank | None
    next_cursor: NonBlank | None
    complete: bool
    dialogs: tuple[TelegramDialogV1, ...]

    def to_page(
        self,
        *,
        installation_generation: int,
        raw_response: bytes,
    ) -> TelegramDialogPageV1:
        return TelegramDialogPageV1(
            installation_generation=installation_generation,
            account_user_id=self.account_user_id,
            request_cursor=self.request_cursor,
            next_cursor=self.next_cursor,
            complete=self.complete,
            dialogs=self.dialogs,
            raw_response=raw_response,
            raw_digest=hashlib.sha256(raw_response).hexdigest(),
        )


class TelegramRawPageResponseV1(Contract):
    protocol_version: Literal[1]
    method: Literal[
        TelegramProcessMethodV1.HISTORY_PAGE,
        TelegramProcessMethodV1.UPDATE_BATCH,
    ]
    account_user_id: TelegramUserId
    chat_id: TelegramChatId | None
    chat_ids: Annotated[tuple[TelegramChatId, ...], Field(max_length=100_000)] = ()
    request_cursor: NonBlank | None
    next_cursor: NonBlank | None
    complete: bool
    item_count: Annotated[int, Field(ge=0, le=100_000)]
    provider_payload_base64: Base64Payload
    provider_payload_sha256: Sha256Hex

    @field_validator("chat_id")
    @classmethod
    def chat_identity_is_nonzero(cls, value: int | None) -> int | None:
        return None if value is None else _chat_id(value)

    @field_validator("chat_ids")
    @classmethod
    def chat_identities_are_nonzero_unique_sorted(cls, values: tuple[int, ...]) -> tuple[int, ...]:
        normalized = tuple(_chat_id(value) for value in values)
        if len(normalized) != len(set(normalized)) or normalized != tuple(sorted(normalized)):
            raise ValueError("Telegram update chat identities must be unique and sorted")
        return normalized

    @model_validator(mode="after")
    def page_metadata_is_coherent(self) -> TelegramRawPageResponseV1:
        if self.complete != (self.next_cursor is None):
            raise ValueError("Telegram raw page completion and continuation disagree")
        if self.method is TelegramProcessMethodV1.HISTORY_PAGE:
            if self.chat_id is None or self.chat_ids:
                raise ValueError("Telegram history page requires exactly one dialog identity")
        elif self.chat_id is not None or (self.item_count > 0 and not self.chat_ids):
            raise ValueError("Telegram update batch requires its touched dialog identities")
        try:
            payload = base64.b64decode(self.provider_payload_base64, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError("Telegram provider payload is not valid base64") from error
        if hashlib.sha256(payload).hexdigest() != self.provider_payload_sha256:
            raise ValueError("Telegram provider payload digest does not match bytes")
        return self

    def to_page(
        self,
        *,
        installation_generation: int,
        raw_response: bytes,
    ) -> TelegramRawResourcePageV1:
        return TelegramRawResourcePageV1(
            installation_generation=installation_generation,
            account_user_id=self.account_user_id,
            method=self.method,
            chat_id=self.chat_id,
            chat_ids=self.chat_ids,
            request_cursor=self.request_cursor,
            next_cursor=self.next_cursor,
            complete=self.complete,
            item_count=self.item_count,
            raw_response=raw_response,
            raw_digest=hashlib.sha256(raw_response).hexdigest(),
        )


class TelegramRawResourcePageV1(Contract):
    installation_generation: PositiveInteger
    account_user_id: TelegramUserId
    method: Literal[
        TelegramProcessMethodV1.HISTORY_PAGE,
        TelegramProcessMethodV1.UPDATE_BATCH,
    ]
    chat_id: TelegramChatId | None
    chat_ids: tuple[TelegramChatId, ...]
    request_cursor: NonBlank | None
    next_cursor: NonBlank | None
    complete: bool
    item_count: Annotated[int, Field(ge=0, le=100_000)]
    raw_response: bytes
    raw_digest: Sha256Hex

    @field_validator("chat_id")
    @classmethod
    def chat_identity_is_nonzero(cls, value: int | None) -> int | None:
        return None if value is None else _chat_id(value)

    @field_validator("chat_ids")
    @classmethod
    def chat_identities_are_nonzero_unique_sorted(cls, values: tuple[int, ...]) -> tuple[int, ...]:
        normalized = tuple(_chat_id(value) for value in values)
        if len(normalized) != len(set(normalized)) or normalized != tuple(sorted(normalized)):
            raise ValueError("Telegram resource chat identities must be unique and sorted")
        return normalized

    @model_validator(mode="after")
    def page_metadata_and_raw_digest_are_coherent(self) -> TelegramRawResourcePageV1:
        if self.complete != (self.next_cursor is None):
            raise ValueError("Telegram raw resource completion and continuation disagree")
        if self.method is TelegramProcessMethodV1.HISTORY_PAGE:
            if self.chat_id is None or self.chat_ids:
                raise ValueError("Telegram history resource requires exactly one dialog identity")
        elif self.chat_id is not None or (self.item_count > 0 and not self.chat_ids):
            raise ValueError("Telegram update resource requires its touched dialog identities")
        if hashlib.sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Telegram raw resource page digest does not match bytes")
        return self


def telegram_process_command_bytes_v1(command: TelegramProcessCommandV1) -> bytes:
    payload = command.model_dump(mode="json", exclude_none=True)
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
