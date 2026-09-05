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
    reference_namespace: Literal["slack.channel.id", "notion.page.id"]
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


ObservationPayloadV1 = Annotated[
    SlackMessageObservationPayloadV1 | NotionDocumentObservationPayloadV1,
    Field(discriminator="kind"),
]


class NormalizedObservationV1(Contract):
    schema_version: Literal[1] = 1
    source_type: Literal["slack", "notion"]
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
        else:
            if not isinstance(self.payload, NotionDocumentObservationPayloadV1):
                raise ValueError("Notion observation requires Notion payload")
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
