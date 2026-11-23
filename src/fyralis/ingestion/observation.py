import hashlib
import json
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field, ValidationError, field_validator, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=100_000, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
PositiveInteger = Annotated[int, Field(ge=1)]


class TrialSourceAuthorityAssertionV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger


class RawObjectLineageV1(Contract):
    object_key: Annotated[str, Field(pattern=r"^raw/[a-f0-9]{64}\.json$")]
    content_digest: Sha256Hex
    content_length: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def key_matches_digest(self) -> "RawObjectLineageV1":
        if self.object_key != f"raw/{self.content_digest}.json":
            raise ValueError("raw object key must match its content digest")
        return self


class SourceContainerClaimV1(Contract):
    claim_kind: Literal["source_container"] = "source_container"
    reference_namespace: Literal[
        "slack.channel.id", "notion.page.id", "fireflies.transcript.id", "web.url"
    ]
    reference_value: NonBlank
    display_name: NonBlank
    object_kind: Literal["other", "document"]


class SlackMessageObservationPayloadV1(Contract):
    kind: Literal["slack_message"] = "slack_message"
    channel_id: NonBlank
    message_timestamp: Annotated[str, Field(pattern=r"^[0-9]{1,20}\.[0-9]{1,10}$")]
    thread_timestamp: Annotated[str, Field(pattern=r"^[0-9]{1,20}\.[0-9]{1,10}$")] | None
    text: NonBlank
    truncated: bool


class NotionBlockObservationV1(Contract):
    block_id: NonBlank
    parent_block_id: NonBlank | None
    kind: Literal["heading", "paragraph", "list_item", "table", "code", "quote", "callout"]
    text: NonBlank
    heading_level: Annotated[int, Field(ge=1, le=6)] | None = None

    @model_validator(mode="after")
    def heading_shape(self) -> "NotionBlockObservationV1":
        if (self.kind == "heading") != (self.heading_level is not None):
            raise ValueError("only heading blocks require a heading level")
        return self


class NotionDocumentObservationPayloadV1(Contract):
    kind: Literal["notion_document"] = "notion_document"
    page_id: NonBlank
    title: NonBlank
    blocks: Annotated[tuple[NotionBlockObservationV1, ...], Field(min_length=1)]
    truncated: bool


class NotionDocumentObservationPayloadV2(Contract):
    """Page lifecycle capture; old notion_document payload bytes remain unchanged."""

    kind: Literal["notion_document_v2"] = "notion_document_v2"
    page_id: NonBlank
    title: NonBlank
    blocks: tuple[NotionBlockObservationV1, ...]
    truncated: bool
    is_deleted: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def lifecycle_shape(self) -> "NotionDocumentObservationPayloadV2":
        if self.is_deleted:
            if self.blocks or self.truncated:
                raise ValueError("deleted Notion page carries metadata only, without blocks")
        elif not self.blocks:
            raise ValueError("active Notion page requires complete captured blocks")
        return self


class FirefliesTranscriptObservationPayloadV1(Contract):
    kind: Literal["fireflies_transcript"] = "fireflies_transcript"
    transcript_id: NonBlank
    title: NonBlank
    host_email: NonBlank | None
    participants: tuple[NonBlank, ...]
    blocks: Annotated[tuple[NotionBlockObservationV1, ...], Field(min_length=1)]
    duration_minutes: Annotated[int, Field(ge=0)] | None
    truncated: bool


class WebDocumentObservationPayloadV1(Contract):
    kind: Literal["web_document"] = "web_document"
    url: NonBlank
    title: NonBlank
    blocks: Annotated[tuple[NotionBlockObservationV1, ...], Field(min_length=1)]
    truncated: bool


ObservationPayloadV1 = Annotated[
    SlackMessageObservationPayloadV1
    | NotionDocumentObservationPayloadV1
    | NotionDocumentObservationPayloadV2
    | FirefliesTranscriptObservationPayloadV1
    | WebDocumentObservationPayloadV1,
    Field(discriminator="kind"),
]


class NormalizedObservationV1(Contract):
    schema_version: Literal[1] = 1
    source_type: Literal["slack", "notion", "fireflies", "web"]
    authority_assertion: TrialSourceAuthorityAssertionV1
    provider_item_id: NonBlank
    provider_revision_id: NonBlank
    immutable_event_id: NonBlank
    payload: ObservationPayloadV1
    source_created_at: AwareDatetime | None
    source_updated_at: AwareDatetime | None
    author_locator: NonBlank | None
    source_locator: NonBlank
    container_claim: SourceContainerClaimV1
    attributes: tuple[tuple[NonBlank, str], ...]
    raw_objects: Annotated[tuple[RawObjectLineageV1, ...], Field(min_length=1)]
    normalizer_version: NonBlank

    @field_validator("attributes")
    @classmethod
    def canonical_attributes(
        cls, attributes: tuple[tuple[str, str], ...]
    ) -> tuple[tuple[str, str], ...]:
        normalized = tuple(
            (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
            for key, value in attributes
        )
        keys = [key for key, _ in normalized]
        if len(keys) != len(set(keys)):
            raise ValueError("observation attribute keys must be unique after normalization")
        return tuple(sorted(normalized))

    @field_validator("raw_objects")
    @classmethod
    def canonical_raw_objects(
        cls, values: tuple[RawObjectLineageV1, ...]
    ) -> tuple[RawObjectLineageV1, ...]:
        keys = [value.object_key for value in values]
        if len(keys) != len(set(keys)):
            raise ValueError("observation raw objects must be unique")
        return tuple(sorted(values, key=lambda value: value.object_key))

    @model_validator(mode="after")
    def source_shape(self) -> "NormalizedObservationV1":
        if (
            self.source_created_at is not None
            and self.source_updated_at is not None
            and self.source_updated_at < self.source_created_at
        ):
            raise ValueError("source update cannot precede source creation")
        if self.source_type == "slack":
            if not isinstance(self.payload, SlackMessageObservationPayloadV1):
                raise ValueError("Slack observation requires Slack payload")
            if (
                self.container_claim.reference_namespace != "slack.channel.id"
                or self.container_claim.object_kind != "other"
                or self.container_claim.reference_value != self.payload.channel_id
            ):
                raise ValueError("Slack observation requires Slack channel claim")
            expected_item = f"{self.payload.channel_id}:{self.payload.message_timestamp}"
            expected_event = f"slack:{expected_item}:{self.provider_revision_id}"
            if self.provider_item_id != expected_item or self.immutable_event_id != expected_event:
                raise ValueError("Slack observation identity does not match its payload")
        elif self.source_type == "notion":
            if not isinstance(
                self.payload,
                (NotionDocumentObservationPayloadV1, NotionDocumentObservationPayloadV2),
            ):
                raise ValueError("Notion observation requires Notion payload")
            if (
                isinstance(self.payload, NotionDocumentObservationPayloadV2)
                != (self.normalizer_version == "trial-notion-normalizer-v2")
            ):
                raise ValueError("Notion lifecycle payload requires the v2 normalizer contract")
            if (
                self.container_claim.reference_namespace != "notion.page.id"
                or self.container_claim.object_kind != "document"
                or self.container_claim.reference_value != self.payload.page_id
            ):
                raise ValueError("Notion observation requires Notion page claim")
            expected_event = f"notion:{self.payload.page_id}:{self.provider_revision_id}"
            if (
                self.provider_item_id != self.payload.page_id
                or self.immutable_event_id != expected_event
            ):
                raise ValueError("Notion observation identity does not match its payload")
        elif self.source_type == "fireflies":
            if not isinstance(self.payload, FirefliesTranscriptObservationPayloadV1):
                raise ValueError("Fireflies observation requires transcript payload")
            if (
                self.container_claim.reference_namespace != "fireflies.transcript.id"
                or self.container_claim.object_kind != "document"
                or self.container_claim.reference_value != self.payload.transcript_id
            ):
                raise ValueError("Fireflies observation requires transcript claim")
            expected_event = f"fireflies:{self.payload.transcript_id}:{self.provider_revision_id}"
            if (
                self.provider_item_id != self.payload.transcript_id
                or self.immutable_event_id != expected_event
            ):
                raise ValueError("Fireflies observation identity does not match its payload")
        else:
            if not isinstance(self.payload, WebDocumentObservationPayloadV1):
                raise ValueError("Web observation requires web document payload")
            if (
                self.container_claim.reference_namespace != "web.url"
                or self.container_claim.object_kind != "document"
                or self.container_claim.reference_value != self.payload.url
            ):
                raise ValueError("Web observation requires URL claim")
            expected_event = f"web:{self.provider_item_id}:{self.provider_revision_id}"
            if self.immutable_event_id != expected_event:
                raise ValueError("Web observation identity does not match its payload")
        return self


class JiraSourceUserV2(Contract):
    account_id: NonBlank
    display_name: NonBlank


class JiraSourceContainerClaimV2(Contract):
    claim_kind: Literal["source_container"] = "source_container"
    reference_namespace: Literal["jira.project.id"] = "jira.project.id"
    reference_value: NonBlank
    display_name: NonBlank
    object_kind: Literal["project"] = "project"


class JiraSourceSubjectClaimV2(Contract):
    claim_kind: Literal["source_subject"] = "source_subject"
    reference_namespace: Literal["jira.issue.id"] = "jira.issue.id"
    reference_value: NonBlank
    display_name: NonBlank
    object_kind: Literal["other"] = "other"


class JiraIssueObservationPayloadV2(Contract):
    kind: Literal["jira_issue"] = "jira_issue"
    issue_id: NonBlank
    issue_key: NonBlank
    project_id: NonBlank
    summary: NonBlank
    description: NonBlank | None
    issue_type: NonBlank
    status: NonBlank
    status_category: NonBlank
    priority: NonBlank | None
    labels: tuple[NonBlank, ...]
    reporter: JiraSourceUserV2 | None
    assignee: JiraSourceUserV2 | None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    truncated: bool

    @field_validator("labels")
    @classmethod
    def canonical_labels(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(unicodedata.normalize("NFC", value) for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Jira labels must be unique after normalization")
        return tuple(sorted(normalized))

    @model_validator(mode="after")
    def timestamps_are_ordered(self) -> "JiraIssueObservationPayloadV2":
        if self.updated_at < self.created_at:
            raise ValueError("Jira issue update cannot precede creation")
        return self


class JiraCommentObservationPayloadV2(Contract):
    kind: Literal["jira_comment"] = "jira_comment"
    comment_id: NonBlank
    issue_id: NonBlank
    issue_key: NonBlank
    project_id: NonBlank
    author: JiraSourceUserV2 | None
    body: NonBlank
    created_at: AwareDatetime
    updated_at: AwareDatetime
    visibility: Literal["unrestricted"] = "unrestricted"
    truncated: bool

    @model_validator(mode="after")
    def timestamps_are_ordered(self) -> "JiraCommentObservationPayloadV2":
        if self.updated_at < self.created_at:
            raise ValueError("Jira comment update cannot precede creation")
        return self


JiraObservationPayloadV2 = Annotated[
    JiraIssueObservationPayloadV2 | JiraCommentObservationPayloadV2,
    Field(discriminator="kind"),
]


class NormalizedObservationV2(Contract):
    schema_version: Literal[2] = 2
    source_type: Literal["jira"] = "jira"
    authority_assertion: TrialSourceAuthorityAssertionV1
    provider_item_id: NonBlank
    provider_revision_id: NonBlank
    immutable_event_id: NonBlank
    payload: JiraObservationPayloadV2
    source_created_at: AwareDatetime
    source_updated_at: AwareDatetime
    author_locator: NonBlank | None
    source_locator: NonBlank
    container_claim: JiraSourceContainerClaimV2
    subject_claim: JiraSourceSubjectClaimV2
    attributes: tuple[tuple[NonBlank, str], ...]
    raw_objects: Annotated[tuple[RawObjectLineageV1, ...], Field(min_length=1)]
    normalizer_version: NonBlank

    @field_validator("attributes")
    @classmethod
    def canonical_attributes(
        cls, attributes: tuple[tuple[str, str], ...]
    ) -> tuple[tuple[str, str], ...]:
        normalized = tuple(
            (unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", value))
            for key, value in attributes
        )
        keys = [key for key, _ in normalized]
        if len(keys) != len(set(keys)):
            raise ValueError("observation attribute keys must be unique after normalization")
        if any(key.startswith(("trial_", "source_primary_")) for key in keys):
            raise ValueError("Jira observation uses a reserved attribute namespace")
        return tuple(sorted(normalized))

    @field_validator("raw_objects")
    @classmethod
    def canonical_raw_objects(
        cls, values: tuple[RawObjectLineageV1, ...]
    ) -> tuple[RawObjectLineageV1, ...]:
        keys = [value.object_key for value in values]
        if len(keys) != len(set(keys)):
            raise ValueError("observation raw objects must be unique")
        return tuple(sorted(values, key=lambda value: value.object_key))

    @model_validator(mode="after")
    def jira_shape(self) -> "NormalizedObservationV2":
        payload = self.payload
        if self.source_updated_at < self.source_created_at:
            raise ValueError("source update cannot precede source creation")
        if payload.project_id != self.container_claim.reference_value:
            raise ValueError("Jira observation Project claim does not match payload")
        if payload.issue_id != self.subject_claim.reference_value:
            raise ValueError("Jira observation issue claim does not match payload")
        if payload.created_at != self.source_created_at or payload.updated_at != (
            self.source_updated_at
        ):
            raise ValueError("Jira observation timestamps do not match payload")
        expected_revision = self.source_updated_at.astimezone(UTC).isoformat(
            timespec="microseconds"
        )
        if self.provider_revision_id != expected_revision:
            raise ValueError("Jira observation revision does not match its update timestamp")
        if isinstance(payload, JiraIssueObservationPayloadV2):
            expected_item = f"jira:issue:{payload.issue_id}"
            if self.author_locator is not None:
                raise ValueError("Jira issue snapshot cannot assert one author")
        else:
            expected_item = f"jira:comment:{payload.comment_id}"
            if payload.author is None:
                if self.author_locator is not None:
                    raise ValueError("anonymous Jira comment cannot assert an author")
            else:
                expected_author = f"jira:user:{payload.author.account_id}"
                if self.author_locator != expected_author:
                    raise ValueError("Jira comment author does not match payload")
        if self.provider_item_id != expected_item:
            raise ValueError("Jira observation provider identity does not match payload")
        if self.immutable_event_id != f"{expected_item}:{self.provider_revision_id}":
            raise ValueError("Jira observation immutable identity does not match payload")
        return self


def serialize_normalized_observation_v1(value: NormalizedObservationV1) -> bytes:
    if type(value) is not NormalizedObservationV1:
        raise TypeError("observation serializer requires exact NormalizedObservationV1")
    validated = NormalizedObservationV1.model_validate(value.model_dump(mode="python"), strict=True)
    return _encode(_canonical_value(validated.model_dump(mode="python")))


def deserialize_normalized_observation_v1(payload: bytes) -> NormalizedObservationV1:
    if not isinstance(payload, bytes):
        raise TypeError("normalized observation payload must be bytes")
    try:
        value = json.loads(
            payload,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("invalid normalized observation UTF-8 JSON") from error
    if type(value) is not dict:
        raise ValueError("normalized observation must be a JSON object")
    if value.get("schema_version") != 1 or type(value.get("schema_version")) is not int:
        raise ValueError("unsupported normalized observation schema version")
    try:
        return NormalizedObservationV1.model_validate_json(
            _encode(_canonical_value(value)), strict=True
        )
    except ValidationError as error:
        raise ValueError("invalid normalized observation contract") from error


def serialize_normalized_observation_v2(value: NormalizedObservationV2) -> bytes:
    if type(value) is not NormalizedObservationV2:
        raise TypeError("observation serializer requires exact NormalizedObservationV2")
    validated = NormalizedObservationV2.model_validate(value.model_dump(mode="python"), strict=True)
    return _encode(_canonical_value(validated.model_dump(mode="python")))


def deserialize_normalized_observation_v2(payload: bytes) -> NormalizedObservationV2:
    value = _decode_observation_json(payload)
    if value.get("schema_version") != 2 or type(value.get("schema_version")) is not int:
        raise ValueError("unsupported normalized observation schema version")
    try:
        return NormalizedObservationV2.model_validate_json(
            _encode(_canonical_value(value)), strict=True
        )
    except ValidationError as error:
        raise ValueError("invalid normalized observation contract") from error


def deserialize_normalized_observation(
    payload: bytes,
) -> NormalizedObservationV1 | NormalizedObservationV2:
    value = _decode_observation_json(payload)
    version = value.get("schema_version")
    if version == 1 and type(version) is int:
        return deserialize_normalized_observation_v1(payload)
    if version == 2 and type(version) is int:
        return deserialize_normalized_observation_v2(payload)
    raise ValueError("unsupported normalized observation schema version")


def observation_identity_digest_v2(value: NormalizedObservationV2) -> str:
    basis = {
        "provider_item_id": value.provider_item_id,
        "provider_revision_id": value.provider_revision_id,
        "source_instance_id": value.authority_assertion.source_instance_id,
        "source_type": value.source_type,
        "tenant_id": value.authority_assertion.tenant_id,
    }
    return hashlib.sha256(_encode(_canonical_value(basis))).hexdigest()


def observation_semantic_digest_v2(value: NormalizedObservationV2) -> str:
    basis = value.model_dump(mode="python")
    basis.pop("raw_objects")
    return hashlib.sha256(_encode(_canonical_value(basis))).hexdigest()


def observation_identity_digest_v1(value: NormalizedObservationV1) -> str:
    basis = {
        "provider_item_id": value.provider_item_id,
        "provider_revision_id": value.provider_revision_id,
        "source_instance_id": value.authority_assertion.source_instance_id,
        "source_type": value.source_type,
        "tenant_id": value.authority_assertion.tenant_id,
    }
    return hashlib.sha256(_encode(_canonical_value(basis))).hexdigest()


def observation_semantic_digest_v1(value: NormalizedObservationV1) -> str:
    basis = value.model_dump(mode="python")
    basis.pop("raw_objects")
    return hashlib.sha256(_encode(_canonical_value(basis))).hexdigest()


def _canonical_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if isinstance(value, Enum):
        return _canonical_value(value.value)
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            normalized = unicodedata.normalize("NFC", key)
            if normalized in result:
                raise ValueError("normalized observation fields collide after NFC normalization")
            result[normalized] = _canonical_value(item)
        return result
    if isinstance(value, (set, frozenset)):
        return sorted((_canonical_value(item) for item in value), key=_sort_key)
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        return [_canonical_value(item) for item in value]
    raise TypeError(f"unsupported normalized observation value: {type(value).__name__}")


def _sort_key(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _encode(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate normalized observation field")
        result[key] = value
    return result


def _reject_non_finite(value: str) -> None:
    raise ValueError(f"non-finite number is forbidden: {value}")


def _decode_observation_json(payload: bytes) -> dict[str, Any]:
    if not isinstance(payload, bytes):
        raise TypeError("normalized observation payload must be bytes")
    try:
        value = json.loads(
            payload,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("invalid normalized observation UTF-8 JSON") from error
    if type(value) is not dict:
        raise ValueError("normalized observation must be a JSON object")
    return value
