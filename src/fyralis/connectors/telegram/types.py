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


class TelegramTDLibNativeResponseV1(Contract):
    operation: NonBlank
    raw_base64: Base64Payload
    raw_sha256: Sha256Hex

    @model_validator(mode="after")
    def raw_digest_matches_bytes(self) -> TelegramTDLibNativeResponseV1:
        try:
            raw = base64.b64decode(self.raw_base64, validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError("Telegram native response is not valid base64") from error
        if hashlib.sha256(raw).hexdigest() != self.raw_sha256:
            raise ValueError("Telegram native response digest does not match bytes")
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


class TelegramDialogAudienceV1(Contract):
    chat_id: TelegramChatId
    allowed_principal_ids: Annotated[
        tuple[PrincipalId, ...], Field(min_length=1, max_length=100_000)
    ]

    @field_validator("chat_id")
    @classmethod
    def chat_identity_is_nonzero(cls, value: int) -> int:
        return _chat_id(value)

    @field_validator("allowed_principal_ids")
    @classmethod
    def principals_are_unique_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(_identity(item, label="audience principal") for item in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Telegram audience principals must be unique")
        return tuple(sorted(normalized))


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
    dialog_audiences: Annotated[
        tuple[TelegramDialogAudienceV1, ...], Field(max_length=100_000)
    ] = ()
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

    @field_validator("dialog_audiences")
    @classmethod
    def dialog_audiences_are_unique_sorted(
        cls, values: tuple[TelegramDialogAudienceV1, ...]
    ) -> tuple[TelegramDialogAudienceV1, ...]:
        identities = tuple(item.chat_id for item in values)
        if len(identities) != len(set(identities)):
            raise ValueError("Telegram dialog audiences must be unique")
        return tuple(sorted(values, key=lambda item: item.chat_id))

    @model_validator(mode="after")
    def direct_messages_require_consent(self) -> TelegramInstallationConfigV1:
        if not self.direct_message_consent and any(
            item.kind is TelegramChatKindV1.PRIVATE for item in self.selected_dialogs
        ):
            raise ValueError("Telegram private dialog selection requires direct-message consent")
        return self

    @model_validator(mode="after")
    def audiences_match_selected_non_private_dialogs(self) -> TelegramInstallationConfigV1:
        selected = {item.chat_id: item.kind for item in self.selected_dialogs}
        for audience in self.dialog_audiences:
            if (
                audience.chat_id not in selected
                or selected[audience.chat_id] is TelegramChatKindV1.PRIVATE
            ):
                raise ValueError(
                    "Telegram dialog audience must target a selected non-private dialog"
                )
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
        "dialog_audiences": [
            item.model_dump(mode="json") for item in configuration.dialog_audiences
        ],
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
    REQUEST_QR_AUTHORIZATION = "request_qr_authorization"
    SET_PHONE_NUMBER = "set_phone_number"
    CANCEL_PENDING_QR = "cancel_pending_qr"
    SUBMIT_AUTHENTICATION_CODE = "submit_authentication_code"
    SUBMIT_AUTHENTICATION_PASSWORD = "submit_authentication_password"
    ACCOUNT_IDENTITY = "account_identity"
    DIALOG_PAGE = "dialog_page"
    HISTORY_PAGE = "history_page"
    UPDATE_BATCH = "update_batch"


class TelegramProcessCommandV1(Contract):
    protocol_version: Literal[1] = 1
    method: TelegramProcessMethodV1
    chat_id: TelegramChatId | None = None
    cursor: NonBlank | None = None
    phone_number: SecretStr | None = None
    authentication_code: SecretStr | None = None
    authentication_password: SecretStr | None = None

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
        secret_coordinates = {
            TelegramProcessMethodV1.SET_PHONE_NUMBER: self.phone_number,
            TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_CODE: self.authentication_code,
            TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_PASSWORD: (self.authentication_password),
        }
        for method, secret in secret_coordinates.items():
            if (self.method is method) != (secret is not None):
                raise ValueError("Telegram authorization secret does not match process method")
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
    native_responses: Annotated[
        tuple[TelegramTDLibNativeResponseV1, ...], Field(max_length=100_000)
    ] = ()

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


class TelegramNormalizationLimitsV1(Contract):
    max_raw_bundle_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 16_777_216
    max_process_response_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 8_388_608
    max_provider_payload_bytes: Annotated[int, Field(ge=1024, le=67_108_864)] = 8_388_608
    max_messages_per_page: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_text_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_entities_per_message: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_media_per_message: Annotated[int, Field(ge=1, le=100_000)] = 1_000
    max_reactions_per_message: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_poll_options: Annotated[int, Field(ge=1, le=10_000)] = 1_000


class TelegramSenderV1(Contract):
    kind: Literal["user", "chat"]
    provider_id: TelegramChatId
    is_bot: bool
    display_name: NonBlank
    username: NonBlank | None = None

    @field_validator("provider_id")
    @classmethod
    def provider_identity_is_nonzero(cls, value: int) -> int:
        return _chat_id(value)

    @model_validator(mode="after")
    def bot_state_matches_sender_kind(self) -> TelegramSenderV1:
        if self.kind == "chat" and self.is_bot:
            raise ValueError("Telegram chat sender cannot be a bot account")
        if self.kind == "user" and self.provider_id < 0:
            raise ValueError("Telegram user sender identity must be positive")
        return self


class TelegramSenderReferenceV1(Contract):
    kind: Literal["user", "chat"]
    provider_id: TelegramChatId

    @field_validator("provider_id")
    @classmethod
    def provider_identity_is_nonzero(cls, value: int) -> int:
        return _chat_id(value)

    @model_validator(mode="after")
    def user_identity_is_positive(self) -> TelegramSenderReferenceV1:
        if self.kind == "user" and self.provider_id < 0:
            raise ValueError("Telegram user sender identity must be positive")
        return self


class TelegramTextEntityV1(Contract):
    kind: Literal[
        "mention",
        "text_link",
        "text_mention",
        "url",
        "email",
        "hashtag",
        "bot_command",
        "code",
        "pre",
        "bold",
        "italic",
        "underline",
        "strikethrough",
        "spoiler",
        "custom_emoji",
    ]
    offset_utf16: Annotated[int, Field(ge=0)]
    length_utf16: PositiveInteger
    url: Annotated[str, Field(max_length=8192)] | None = None
    user_id: TelegramUserId | None = None


class TelegramReplyV1(Contract):
    target_message_id: PositiveInteger
    quoted_text: Annotated[str, Field(max_length=1_000_000)] | None = None


class TelegramForwardV1(Contract):
    kind: Literal["user", "chat", "hidden", "imported"]
    source_id: TelegramChatId | None = None
    source_name: Annotated[str, Field(max_length=4096)] | None = None
    source_message_id: PositiveInteger | None = None
    sent_at: Annotated[str, Field(max_length=64)] | None = None
    author_signature: Annotated[str, Field(max_length=4096)] | None = None

    @field_validator("source_id")
    @classmethod
    def source_identity_is_nonzero(cls, value: int | None) -> int | None:
        return None if value is None else _chat_id(value)

    @model_validator(mode="after")
    def source_identity_matches_kind(self) -> TelegramForwardV1:
        if self.kind in {"user", "chat"} and self.source_id is None:
            raise ValueError("Telegram identified forward requires a source identity")
        if self.kind == "user" and self.source_id is not None and self.source_id < 0:
            raise ValueError("Telegram forwarded user identity must be positive")
        return self


class TelegramMediaDescriptorV1(Contract):
    ordinal: Annotated[int, Field(ge=0)]
    provider_file_id: NonBlank
    kind: Literal["photo", "video", "document", "audio", "voice", "animation", "sticker"]
    file_name: Annotated[str, Field(max_length=4096)] | None = None
    mime_type: Annotated[str, Field(max_length=512)] | None = None
    size_bytes: Annotated[int, Field(ge=0)] | None = None


class TelegramReactionV1(Contract):
    key: NonBlank
    total_count: Annotated[int, Field(ge=0)]
    actor_senders: tuple[TelegramSenderReferenceV1, ...] = ()
    actors_complete: bool

    @model_validator(mode="after")
    def known_actors_fit_total(self) -> TelegramReactionV1:
        if (
            len(self.actor_senders)
            != len({(item.kind, item.provider_id) for item in self.actor_senders})
            or self.actor_senders
            != tuple(sorted(self.actor_senders, key=lambda item: (item.kind, item.provider_id)))
            or len(self.actor_senders) > self.total_count
            or (self.actors_complete and len(self.actor_senders) != self.total_count)
        ):
            raise ValueError("Telegram reaction attribution is inconsistent")
        return self


class TelegramPollOptionV1(Contract):
    option_id: NonBlank
    text: Annotated[str, Field(max_length=1_000_000)]
    voter_count: Annotated[int, Field(ge=0)]
    is_chosen: bool


class TelegramPollV1(Contract):
    poll_id: NonBlank
    question: Annotated[str, Field(max_length=1_000_000)]
    total_voter_count: Annotated[int, Field(ge=0)]
    is_anonymous: bool
    is_closed: bool
    options: Annotated[tuple[TelegramPollOptionV1, ...], Field(min_length=1)]


class TelegramServiceEventV1(Contract):
    kind: Literal[
        "member_added",
        "member_removed",
        "title_changed",
        "photo_changed",
        "message_pinned",
        "topic_created",
        "topic_edited",
        "topic_closed",
        "topic_reopened",
        "other",
    ]
    subject_user_ids: tuple[TelegramUserId, ...] = ()
    target_message_id: PositiveInteger | None = None
    title: Annotated[str, Field(max_length=4096)] | None = None

    @field_validator("subject_user_ids")
    @classmethod
    def subjects_are_unique_and_sorted(cls, values: tuple[int, ...]) -> tuple[int, ...]:
        if len(values) != len(set(values)) or values != tuple(sorted(values)):
            raise ValueError("Telegram service subjects must be unique and sorted")
        return values


class TelegramNormalizedMessageV1(Contract):
    installation_generation: PositiveInteger
    account_user_id: TelegramUserId
    chat_id: TelegramChatId
    message_id: PositiveInteger
    sender: TelegramSenderV1
    sent_at: Annotated[str, Field(max_length=64)]
    edited_at: Annotated[str, Field(max_length=64)] | None = None
    text: Annotated[str, Field(max_length=10_000_000)]
    entities: tuple[TelegramTextEntityV1, ...] = ()
    reply: TelegramReplyV1 | None = None
    topic_root_message_id: PositiveInteger | None = None
    forward: TelegramForwardV1 | None = None
    media: tuple[TelegramMediaDescriptorV1, ...] = ()
    album_id: NonBlank | None = None
    reactions: tuple[TelegramReactionV1, ...] = ()
    poll: TelegramPollV1 | None = None
    service: TelegramServiceEventV1 | None = None
    has_protected_content: bool
    ttl_seconds: Annotated[int, Field(ge=1)] | None = None
    reply_markup_present: bool
    raw_revision_sha256: Sha256Hex
    content_revision_sha256: Sha256Hex
    relationship_revision_sha256: Sha256Hex
    interaction_revision_sha256: Sha256Hex
    semantic_revision_sha256: Sha256Hex

    @field_validator("chat_id")
    @classmethod
    def chat_identity_is_nonzero(cls, value: int) -> int:
        return _chat_id(value)


class TelegramMessagePageDossierV1(Contract):
    installation_generation: PositiveInteger
    authority_digest: Sha256Hex
    account_user_id: TelegramUserId
    custody_kind: Literal["history", "updates"]
    request_cursor: NonBlank | None
    next_cursor: NonBlank | None
    complete: bool
    messages: tuple[TelegramNormalizedMessageV1, ...]
    provider_payload_sha256: Sha256Hex
    semantic_revision_sha256: Sha256Hex
    raw_bundle_sha256: Sha256Hex

    @field_validator("messages")
    @classmethod
    def messages_are_unique_and_sorted(
        cls, values: tuple[TelegramNormalizedMessageV1, ...]
    ) -> tuple[TelegramNormalizedMessageV1, ...]:
        identities = tuple((item.chat_id, item.message_id) for item in values)
        if len(identities) != len(set(identities)) or identities != tuple(sorted(identities)):
            raise ValueError("Telegram dossier messages must be unique and sorted")
        return values


def telegram_process_command_bytes_v1(command: TelegramProcessCommandV1) -> bytes:
    payload = command.model_dump(mode="json", exclude_none=True)
    for field in ("phone_number", "authentication_code", "authentication_password"):
        secret = getattr(command, field)
        if secret is not None:
            payload[field] = secret.get_secret_value()
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
