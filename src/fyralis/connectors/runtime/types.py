import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, ValidationError, field_validator, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CaptureId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
SafeName = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]


class RawCaptureCommandV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    capture_id: CaptureId
    ingress_kind: SafeName
    stream_name: SafeName

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def normalized_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("capture authority cannot be blank")
        return normalized


class RawCaptureMessageV1(Contract):
    schema_version: Literal["raw-capture-message-v1"]
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    capture_id: CaptureId
    ingress_kind: SafeName
    stream_name: SafeName
    object_key: Annotated[str, Field(pattern=r"^raw/v1/[a-f0-9]{64}$")]
    object_content_digest: Sha256Hex
    object_content_length: NonNegativeInteger


class RawDeliveryV1(Contract):
    stream_name: SafeName
    partition: NonNegativeInteger
    offset: NonNegativeInteger
    message: bytes


class NormalizationOutputKindV1(StrEnum):
    NORMALIZED_ENVELOPE = "normalized_envelope"
    CONTROL = "control"
    DLQ = "dlq"


class NormalizationOutputV1(Contract):
    stream_name: SafeName
    kind: NormalizationOutputKindV1
    message_key: Sha256Hex
    payload: bytes


class NormalizationPublishReceiptV1(Contract):
    stream_name: SafeName
    partition: NonNegativeInteger
    offset: NonNegativeInteger
    kind: NormalizationOutputKindV1
    message_key: Sha256Hex
    message_digest: Sha256Hex


class NormalizationDeliveryReceiptV1(Contract):
    schema_version: Literal["normalization-delivery-receipt-v1"] = (
        "normalization-delivery-receipt-v1"
    )
    raw_stream_name: SafeName
    raw_partition: NonNegativeInteger
    raw_offset: NonNegativeInteger
    raw_message_digest: Sha256Hex
    outcome: Literal["normalized", "control", "dlq"]
    publish_receipts: tuple[NormalizationPublishReceiptV1, ...]

    @model_validator(mode="after")
    def outcome_matches_publishes(self) -> "NormalizationDeliveryReceiptV1":
        kinds = {receipt.kind for receipt in self.publish_receipts}
        if not kinds:
            raise ValueError("normalization delivery requires a confirmed output")
        if self.outcome == "dlq" and kinds != {NormalizationOutputKindV1.DLQ}:
            raise ValueError("DLQ outcome must contain only a DLQ receipt")
        if self.outcome != "dlq" and NormalizationOutputKindV1.DLQ in kinds:
            raise ValueError("successful normalization cannot contain a DLQ receipt")
        return self


class RawObjectReceiptV1(Contract):
    object_key: Annotated[str, Field(pattern=r"^raw/v1/[a-f0-9]{64}$")]
    content_digest: Sha256Hex
    content_length: NonNegativeInteger


class RawBrokerReceiptV1(Contract):
    stream_name: NonBlank
    partition: NonNegativeInteger
    offset: NonNegativeInteger
    message_key: Sha256Hex
    message_digest: Sha256Hex


class RawCustodyReceiptV1(Contract):
    schema_version: Literal["raw-custody-receipt-v1"] = "raw-custody-receipt-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    capture_id: CaptureId
    ingress_kind: SafeName
    stream_name: SafeName
    page_digest: Sha256Hex
    object_receipt: RawObjectReceiptV1
    broker_receipt: RawBrokerReceiptV1
    raw_message_digest: Sha256Hex

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def authority_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("custody authority cannot be blank")
        return value

    @model_validator(mode="after")
    def receipts_agree(self) -> "RawCustodyReceiptV1":
        if self.object_receipt.content_digest != self.page_digest:
            raise ValueError("raw object receipt does not match page digest")
        if self.object_receipt.object_key != raw_object_key_v1(self):
            raise ValueError("raw object receipt does not match capture identity")
        if self.broker_receipt.stream_name != self.stream_name:
            raise ValueError("raw broker receipt does not match stream")
        message = raw_broker_message_bytes_v1(self)
        digest = hashlib.sha256(message).hexdigest()
        if self.raw_message_digest != digest or self.broker_receipt.message_digest != digest:
            raise ValueError("raw broker receipt does not match message digest")
        if self.broker_receipt.message_key != raw_capture_identity_digest_v1(self):
            raise ValueError("raw broker receipt does not match capture identity")
        return self


def raw_capture_identity_digest_v1(value: RawCaptureCommandV1 | RawCustodyReceiptV1) -> str:
    basis = {
        "capture_id": value.capture_id,
        "connector_installation_id": value.connector_installation_id,
        "installation_generation": value.installation_generation,
        "source_instance_id": value.source_instance_id,
        "tenant_id": value.tenant_id,
    }
    raw = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def raw_object_key_v1(value: RawCaptureCommandV1 | RawCustodyReceiptV1) -> str:
    return f"raw/v1/{raw_capture_identity_digest_v1(value)}"


def raw_broker_message_bytes_v1(value: RawCustodyReceiptV1) -> bytes:
    return _raw_broker_message_bytes_v1(
        tenant_id=value.tenant_id,
        source_instance_id=value.source_instance_id,
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        capture_id=value.capture_id,
        ingress_kind=value.ingress_kind,
        stream_name=value.stream_name,
        object_receipt=value.object_receipt,
    )


def raw_broker_message_for_capture_v1(
    command: RawCaptureCommandV1, object_receipt: RawObjectReceiptV1
) -> bytes:
    return _raw_broker_message_bytes_v1(
        tenant_id=command.tenant_id,
        source_instance_id=command.source_instance_id,
        connector_installation_id=command.connector_installation_id,
        installation_generation=command.installation_generation,
        capture_id=command.capture_id,
        ingress_kind=command.ingress_kind,
        stream_name=command.stream_name,
        object_receipt=object_receipt,
    )


def deserialize_raw_capture_message_v1(payload: bytes) -> RawCaptureMessageV1:
    if not isinstance(payload, bytes):
        raise TypeError("raw capture message must be bytes")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        decoded = json.loads(payload, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("invalid raw capture message UTF-8 JSON") from error
    if not isinstance(decoded, dict):
        raise ValueError("invalid raw capture message object")
    if decoded.get("schema_version") != "raw-capture-message-v1":
        raise ValueError("unsupported raw capture message schema version")
    try:
        message = RawCaptureMessageV1.model_validate(decoded, strict=True)
    except ValidationError as error:
        raise ValueError("invalid raw capture message contract") from error
    canonical = json.dumps(
        message.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    if canonical != payload:
        raise ValueError("invalid raw capture message canonical bytes")
    return message


def _raw_broker_message_bytes_v1(
    *,
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    installation_generation: int,
    capture_id: str,
    ingress_kind: str,
    stream_name: str,
    object_receipt: RawObjectReceiptV1,
) -> bytes:
    payload = {
        "capture_id": capture_id,
        "connector_installation_id": connector_installation_id,
        "ingress_kind": ingress_kind,
        "installation_generation": installation_generation,
        "object_content_digest": object_receipt.content_digest,
        "object_content_length": object_receipt.content_length,
        "object_key": object_receipt.object_key,
        "schema_version": "raw-capture-message-v1",
        "source_instance_id": source_instance_id,
        "stream_name": stream_name,
        "tenant_id": tenant_id,
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
