from __future__ import annotations

import hashlib
import ipaddress
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.connectors.runtime import RawCustodyReceiptV2
from fyralis.foundation import Contract, PrincipalId, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"


def _email_address(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value).casefold()
    if (
        len(normalized) > 320
        or normalized.count("@") != 1
        or normalized.startswith("@")
        or normalized.endswith("@")
        or any(character.isspace() or ord(character) < 32 for character in normalized)
    ):
        raise ValueError("Gmail mailbox address is malformed")
    return normalized


def _opaque_id(value: str, *, label: str) -> str:
    if (
        len(value) > 2048
        or not value.isascii()
        or not value
        or any(character.isspace() or ord(character) < 33 for character in value)
    ):
        raise ValueError(f"Gmail {label} is malformed")
    return value


def validate_gmail_api_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Gmail API URL must be an unambiguous origin")
    normalized = value.rstrip("/")
    if normalized == "https://gmail.googleapis.com":
        return normalized
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError("Gmail provider-free API URL must use literal loopback HTTP") from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("Gmail provider-free API URL must use literal loopback HTTP")
    return normalized


class GmailAuthorizationModeV1(StrEnum):
    USER_OAUTH = "user_oauth"
    DOMAIN_WIDE_DELEGATION = "domain_wide_delegation"


class GmailMailboxV1(Contract):
    email_address: Annotated[str, Field(min_length=3, max_length=320)]
    owner_principal_id: PrincipalId

    @field_validator("email_address")
    @classmethod
    def normalize_email_address(cls, value: str) -> str:
        return _email_address(value)

    @field_validator("owner_principal_id")
    @classmethod
    def normalize_owner_principal(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Gmail mailbox owner principal cannot be blank")
        return normalized


class GmailAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=500)] = 100
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_messages: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_requests: Annotated[int, Field(ge=1, le=10_000_000)] = 1_100_000


class GmailInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    api_url: NonBlank = "https://gmail.googleapis.com"
    credential_reference: EnvironmentSecretReferenceV1
    authorization_mode: GmailAuthorizationModeV1
    granted_scopes: Annotated[tuple[NonBlank, ...], Field(min_length=1, max_length=8)]
    selected_mailboxes: Annotated[
        tuple[GmailMailboxV1, ...], Field(min_length=1, max_length=100_000)
    ]
    query: Annotated[str, Field(max_length=4096)] | None = None
    label_ids: Annotated[tuple[NonBlank, ...], Field(max_length=100)] = ()
    include_spam_trash: bool = False
    limits: GmailAcquisitionLimitsV1 = GmailAcquisitionLimitsV1()
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1()

    @field_validator("api_url")
    @classmethod
    def api_origin_is_exact(cls, value: str) -> str:
        return validate_gmail_api_url(value)

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Gmail installation identity cannot be blank")
        return normalized

    @field_validator("granted_scopes")
    @classmethod
    def scope_is_exactly_readonly(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if values != (GMAIL_READONLY_SCOPE,):
            raise ValueError("Gmail installation must use exactly gmail.readonly")
        return values

    @field_validator("selected_mailboxes")
    @classmethod
    def mailboxes_are_unique_and_sorted(
        cls, values: tuple[GmailMailboxV1, ...]
    ) -> tuple[GmailMailboxV1, ...]:
        addresses = [item.email_address for item in values]
        if len(addresses) != len(set(addresses)):
            raise ValueError("selected Gmail mailboxes must be unique")
        return tuple(sorted(values, key=lambda item: item.email_address))

    @field_validator("query")
    @classmethod
    def query_has_no_controls(cls, value: str | None) -> str | None:
        if value is not None and (
            not value.strip() or any(ord(character) < 32 for character in value)
        ):
            raise ValueError("Gmail query is malformed")
        return value

    @field_validator("label_ids")
    @classmethod
    def labels_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(_opaque_id(value, label="label ID") for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Gmail label IDs must be unique")
        return tuple(sorted(normalized))

    @model_validator(mode="after")
    def user_oauth_selects_one_mailbox(self) -> GmailInstallationConfigV1:
        if (
            self.authorization_mode is GmailAuthorizationModeV1.USER_OAUTH
            and len(self.selected_mailboxes) != 1
        ):
            raise ValueError("Gmail user OAuth must select exactly one mailbox")
        return self


def gmail_authority_digest_v1(configuration: GmailInstallationConfigV1) -> str:
    basis = {
        "authorization_mode": configuration.authorization_mode,
        "connector_installation_id": configuration.connector_installation_id,
        "granted_scopes": configuration.granted_scopes,
        "include_spam_trash": configuration.include_spam_trash,
        "installation_generation": configuration.installation_generation,
        "label_ids": configuration.label_ids,
        "query": configuration.query,
        "selected_mailboxes": [
            {
                "email_address": item.email_address,
                "owner_principal_id": item.owner_principal_id,
            }
            for item in configuration.selected_mailboxes
        ],
        "source_instance_id": configuration.source_instance_id,
        "tenant_id": configuration.tenant_id,
    }
    raw = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class GmailProfileV1(Contract):
    email_address: Annotated[str, Field(min_length=3, max_length=320)]
    messages_total: Annotated[int, Field(ge=0)]
    threads_total: Annotated[int, Field(ge=0)]
    history_id: NonBlank

    @field_validator("email_address")
    @classmethod
    def normalize_email_address(cls, value: str) -> str:
        return _email_address(value)

    @field_validator("history_id")
    @classmethod
    def history_id_is_decimal(cls, value: str) -> str:
        if not value.isascii() or not value.isdigit():
            raise ValueError("Gmail history ID is malformed")
        return value


class GmailMessageReferenceV1(Contract):
    message_id: NonBlank
    thread_id: NonBlank

    @field_validator("message_id", "thread_id")
    @classmethod
    def ids_are_opaque(cls, value: str) -> str:
        return _opaque_id(value, label="message identity")


class GmailMessagePageV1(Contract):
    raw_response: bytes
    messages: tuple[GmailMessageReferenceV1, ...]
    next_page_token: NonBlank | None = None
    result_size_estimate: Annotated[int, Field(ge=0)]


class GmailLabelChangeV1(Contract):
    message_id: NonBlank
    thread_id: NonBlank
    label_ids: Annotated[tuple[NonBlank, ...], Field(min_length=1)]

    @field_validator("message_id", "thread_id")
    @classmethod
    def ids_are_opaque(cls, value: str) -> str:
        return _opaque_id(value, label="history message identity")

    @field_validator("label_ids")
    @classmethod
    def labels_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(_opaque_id(value, label="label ID") for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Gmail label IDs must be unique")
        return tuple(sorted(normalized))


class GmailHistoryRecordV1(Contract):
    history_id: NonBlank
    messages_added: tuple[GmailMessageReferenceV1, ...] = ()
    messages_deleted: tuple[GmailMessageReferenceV1, ...] = ()
    labels_added: tuple[GmailLabelChangeV1, ...] = ()
    labels_removed: tuple[GmailLabelChangeV1, ...] = ()

    @field_validator("history_id")
    @classmethod
    def history_id_is_decimal(cls, value: str) -> str:
        if not value.isascii() or not value.isdigit():
            raise ValueError("Gmail history ID is malformed")
        return value


class GmailHistoryPageV1(Contract):
    raw_response: bytes
    records: tuple[GmailHistoryRecordV1, ...]
    next_page_token: NonBlank | None = None
    history_id: NonBlank

    @field_validator("history_id")
    @classmethod
    def history_id_is_decimal(cls, value: str) -> str:
        if not value.isascii() or not value.isdigit():
            raise ValueError("Gmail history ID is malformed")
        return value


class GmailAttachmentHydrationV1(Contract):
    part_id: NonBlank
    attachment_id: NonBlank
    filename: str
    mime_type: NonBlank
    provider_response: bytes
    provider_response_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def response_digest_matches(self) -> GmailAttachmentHydrationV1:
        if hashlib.sha256(self.provider_response).hexdigest() != self.provider_response_digest:
            raise ValueError("Gmail attachment response digest does not match bytes")
        return self


class GmailMessageHydrationV1(Contract):
    mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    message_id: NonBlank
    thread_id: NonBlank
    history_id: NonBlank
    installation_generation: PositiveInteger
    provider_response: bytes
    provider_response_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    attachments: tuple[GmailAttachmentHydrationV1, ...]

    @model_validator(mode="after")
    def message_response_digest_matches(self) -> GmailMessageHydrationV1:
        if hashlib.sha256(self.provider_response).hexdigest() != self.provider_response_digest:
            raise ValueError("Gmail message response digest does not match bytes")
        return self


class GmailMessageCaptureResultV1(Contract):
    hydration: GmailMessageHydrationV1
    receipt: RawCustodyReceiptV2


class GmailNormalizationLimitsV1(Contract):
    max_raw_bundle_bytes: Annotated[int, Field(ge=1_024, le=512_000_000)] = 128_000_000
    max_message_response_bytes: Annotated[int, Field(ge=1_024, le=256_000_000)] = 64_000_000
    max_mime_parts: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_mime_depth: Annotated[int, Field(ge=1, le=1_000)] = 100
    max_headers: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_body_bytes: Annotated[int, Field(ge=1_024, le=512_000_000)] = 64_000_000
    max_body_blocks: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_attachments: Annotated[int, Field(ge=0, le=10_000)] = 1_000
    max_attachment_bytes: Annotated[int, Field(ge=1_024, le=1_000_000_000)] = 64_000_000


class GmailBodyRoleV1(StrEnum):
    AUTHORED = "authored"
    QUOTED = "quoted"
    SIGNATURE = "signature"


class GmailHeaderV1(Contract):
    ordinal: Annotated[int, Field(ge=0)]
    name: Annotated[str, Field(max_length=1_000)]
    value: Annotated[str, Field(max_length=1_000_000)]


class GmailBodyBlockV1(Contract):
    ordinal: Annotated[int, Field(ge=0)]
    part_id: Annotated[str, Field(max_length=2_048)]
    mime_type: Literal["text/plain", "text/html"]
    role: GmailBodyRoleV1
    first_line: Annotated[int, Field(ge=1)]
    last_line: Annotated[int, Field(ge=1)]
    content: Annotated[str, Field(min_length=1, max_length=64_000_000)]


class GmailAttachmentDescriptorV1(Contract):
    ordinal: Annotated[int, Field(ge=0)]
    part_id: NonBlank
    attachment_id: NonBlank
    filename: Annotated[str, Field(max_length=4_096)]
    mime_type: NonBlank
    decoded_size: Annotated[int, Field(ge=0)]
    decoded_content_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    provider_response_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GmailAttachmentPayloadV1(Contract):
    descriptor: GmailAttachmentDescriptorV1
    content: bytes

    @model_validator(mode="after")
    def content_matches_descriptor(self) -> GmailAttachmentPayloadV1:
        if len(self.content) != self.descriptor.decoded_size:
            raise ValueError("Gmail attachment payload size does not match descriptor")
        if hashlib.sha256(self.content).hexdigest() != self.descriptor.decoded_content_sha256:
            raise ValueError("Gmail attachment payload digest does not match descriptor")
        return self


class GmailMessageDossierV1(Contract):
    schema_version: Literal["gmail-message-dossier-v1"] = "gmail-message-dossier-v1"
    installation_generation: PositiveInteger
    mailbox_address: Annotated[str, Field(min_length=3, max_length=320)]
    message_id: NonBlank
    thread_id: NonBlank
    history_id: NonBlank
    internal_date_milliseconds: Annotated[int, Field(ge=0)]
    message_size_estimate: Annotated[int, Field(ge=0)]
    provider_snippet: Annotated[str, Field(max_length=100_000)]
    label_ids: tuple[NonBlank, ...]
    headers: tuple[GmailHeaderV1, ...]
    body_blocks: tuple[GmailBodyBlockV1, ...]
    attachments: tuple[GmailAttachmentDescriptorV1, ...]
    message_response_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    content_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    mailbox_state_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_bundle_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GmailActorReferenceV1(Contract):
    reference_namespace: Literal["gmail.header.email"] = "gmail.header.email"
    reference_value: Annotated[str, Field(min_length=3, max_length=320)]
    roles: tuple[Literal["author", "recipient", "reply_to"], ...]
    display_name: Annotated[str, Field(max_length=1_000)] | None = None

    @model_validator(mode="after")
    def guarded_header_assertion(self) -> GmailActorReferenceV1:
        if self.reference_value != _email_address(self.reference_value):
            raise ValueError("Gmail actor email must be canonical")
        if not self.roles or tuple(sorted(set(self.roles))) != self.roles:
            raise ValueError("Gmail actor roles must be unique and sorted")
        return self
