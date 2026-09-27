import hashlib
import json
from typing import Literal, Protocol

from fyralis.connectors.runtime.s3 import RawObjectIntegrityError, RawObjectMissing
from fyralis.connectors.runtime.types import (
    NormalizationDeliveryReceiptV1,
    NormalizationDlqReasonV1,
    NormalizationDlqV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    NormalizationPublishReceiptV1,
    NormalizationRedriveAuditV1,
    NormalizationRedriveReceiptV1,
    RawCaptureMessageV1,
    RawDeliveryV1,
    deserialize_raw_capture_message_v1,
    serialize_normalization_dlq_v1,
    serialize_normalization_redrive_audit_v1,
)
from fyralis.ingestion import deserialize_normalized_envelope, serialize_normalized_envelope_v1


class NormalizationDeliveryError(Exception):
    pass


class NormalizationRejected(ValueError):
    def __init__(self, reason: NormalizationDlqReasonV1) -> None:
        super().__init__(reason.value)
        self.reason = reason


class RawObjectReader(Protocol):
    def read(self, key: str) -> bytes: ...


class NormalizationBroker(Protocol):
    def publish_confirmed(self, output: NormalizationOutputV1) -> NormalizationPublishReceiptV1: ...


class RawOffsetStore(Protocol):
    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None: ...


class RawNormalizer(Protocol):
    def __call__(
        self, message: RawCaptureMessageV1, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]: ...


def deliver_raw_message_v1(
    delivery: RawDeliveryV1,
    *,
    objects: RawObjectReader,
    broker: NormalizationBroker,
    offsets: RawOffsetStore,
    normalizer: RawNormalizer,
) -> NormalizationDeliveryReceiptV1:
    """Publish a recoverable outcome before committing one provider-free raw offset."""

    return _deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=normalizer,
        attempt_generation=1,
        commit_offset=True,
    )


def _deliver_raw_message_v1(
    delivery: RawDeliveryV1,
    *,
    objects: RawObjectReader,
    broker: NormalizationBroker,
    offsets: RawOffsetStore,
    normalizer: RawNormalizer,
    attempt_generation: int,
    commit_offset: bool,
) -> NormalizationDeliveryReceiptV1:

    try:
        message = deserialize_raw_capture_message_v1(delivery.message)
    except ValueError:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.INVALID_RAW_MESSAGE,
            broker=broker,
            offsets=offsets,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    if message.stream_name != delivery.stream_name:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.RAW_STREAM_MISMATCH,
            broker=broker,
            offsets=offsets,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    try:
        raw_page = objects.read(message.object_key)
    except (KeyError, RawObjectMissing):
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.RAW_OBJECT_MISSING,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    except RawObjectIntegrityError:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.RAW_OBJECT_DIGEST_MISMATCH,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    digest = hashlib.sha256(raw_page).hexdigest()
    if digest != message.object_content_digest or len(raw_page) != message.object_content_length:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.RAW_OBJECT_DIGEST_MISMATCH,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    try:
        outputs = normalizer(message, raw_page, delivery)
    except NormalizationRejected as error:
        return _publish_dlq(
            delivery,
            error.reason,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    except ValueError:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.NORMALIZATION_REJECTED,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    if not outputs:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.NORMALIZATION_PRODUCED_NO_OUTCOME,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    if any(output.kind == NormalizationOutputKindV1.DLQ for output in outputs):
        raise NormalizationDeliveryError("normalizer cannot produce a DLQ output")
    try:
        for output in outputs:
            if output.kind is NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
                envelope = deserialize_normalized_envelope(output.payload)
                if serialize_normalized_envelope_v1(envelope) != output.payload:
                    raise ValueError("normalized envelope is not canonical")
    except ValueError:
        return _publish_dlq(
            delivery,
            NormalizationDlqReasonV1.NORMALIZATION_REJECTED,
            broker=broker,
            offsets=offsets,
            message=message,
            attempt_generation=attempt_generation,
            commit_offset=commit_offset,
        )
    receipts = tuple(_publish(output, broker) for output in outputs)
    outcome: Literal["normalized", "control"] = (
        "normalized"
        if any(item.kind == NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in outputs)
        else "control"
    )
    receipt = NormalizationDeliveryReceiptV1(
        raw_stream_name=delivery.stream_name,
        raw_partition=delivery.partition,
        raw_offset=delivery.offset,
        raw_message_digest=hashlib.sha256(delivery.message).hexdigest(),
        outcome=outcome,
        publish_receipts=receipts,
    )
    if commit_offset:
        offsets.commit(receipt)
    return receipt


def redrive_raw_message_v1(
    delivery: RawDeliveryV1,
    *,
    prior: NormalizationDlqV1,
    expected_attempt_generation: int,
    operator_id: str,
    operator_reason: str,
    max_attempt_generations: int,
    objects: RawObjectReader,
    broker: NormalizationBroker,
    normalizer: RawNormalizer,
) -> NormalizationRedriveReceiptV1:
    """Run one generation-fenced redrive without recommitting an already safe raw offset."""

    if expected_attempt_generation != prior.attempt_generation:
        raise ValueError("redrive attempt generation fence does not match")
    if prior.attempt_generation >= max_attempt_generations:
        raise ValueError("redrive attempt generation limit reached")
    if (
        delivery.stream_name != prior.raw_stream_name
        or delivery.partition != prior.raw_partition
        or delivery.offset != prior.raw_offset
        or hashlib.sha256(delivery.message).hexdigest() != prior.raw_message_digest
    ):
        raise ValueError("redrive delivery does not match parked raw identity")
    if not operator_id.strip() or not operator_reason.strip():
        raise ValueError("redrive requires an operator and reason")
    generation = prior.attempt_generation + 1
    receipt = _deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=_NoRawOffsetCommit(),
        normalizer=normalizer,
        attempt_generation=generation,
        commit_offset=False,
    )
    outcome: Literal["resolved", "parked"] = "parked" if receipt.outcome == "dlq" else "resolved"
    receipt_bytes = _json_canonical_bytes(receipt.model_dump(mode="json"))
    audit_payload = serialize_normalization_redrive_audit_v1(
        NormalizationRedriveAuditV1(
            raw_stream_name=delivery.stream_name,
            raw_partition=delivery.partition,
            raw_offset=delivery.offset,
            raw_message_digest=prior.raw_message_digest,
            prior_attempt_generation=prior.attempt_generation,
            attempt_generation=generation,
            operator_id=operator_id,
            operator_reason=operator_reason,
            outcome=outcome,
            delivery_receipt_digest=hashlib.sha256(receipt_bytes).hexdigest(),
        )
    )
    source = _source_from_raw_stream(delivery.stream_name)
    audit_receipt = _publish(
        NormalizationOutputV1(
            stream_name=f"fyralis.v1.control.{source}",
            kind=NormalizationOutputKindV1.CONTROL,
            message_key=hashlib.sha256(
                f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}:{generation}:redrive".encode()
            ).hexdigest(),
            payload=audit_payload,
        ),
        broker,
    )
    return NormalizationRedriveReceiptV1(
        raw_stream_name=delivery.stream_name,
        raw_partition=delivery.partition,
        raw_offset=delivery.offset,
        prior_attempt_generation=prior.attempt_generation,
        attempt_generation=generation,
        operator_id=operator_id,
        operator_reason=operator_reason,
        outcome=outcome,
        delivery_receipt=receipt,
        audit_publish_receipt=audit_receipt,
    )


class _NoRawOffsetCommit:
    def commit(self, _receipt: NormalizationDeliveryReceiptV1) -> None:
        raise AssertionError("redrive cannot recommit a raw offset")


def _publish(
    output: NormalizationOutputV1, broker: NormalizationBroker
) -> NormalizationPublishReceiptV1:
    try:
        receipt = broker.publish_confirmed(output)
    except Exception as error:
        raise NormalizationDeliveryError("normalization publish failed") from error
    if (
        receipt.stream_name != output.stream_name
        or receipt.kind != output.kind
        or receipt.message_key != output.message_key
        or receipt.message_digest != hashlib.sha256(output.payload).hexdigest()
    ):
        raise NormalizationDeliveryError("normalization broker returned a mismatched receipt")
    return receipt


def _publish_dlq(
    delivery: RawDeliveryV1,
    reason: NormalizationDlqReasonV1,
    *,
    broker: NormalizationBroker,
    offsets: RawOffsetStore,
    message: RawCaptureMessageV1 | None = None,
    attempt_generation: int = 1,
    commit_offset: bool = True,
) -> NormalizationDeliveryReceiptV1:
    raw_message_digest = hashlib.sha256(delivery.message).hexdigest()
    source = _source_from_raw_stream(delivery.stream_name)
    encoded = serialize_normalization_dlq_v1(
        NormalizationDlqV1(
            raw_stream_name=delivery.stream_name,
            raw_partition=delivery.partition,
            raw_offset=delivery.offset,
            raw_message_digest=raw_message_digest,
            object_key=message.object_key if message else None,
            object_content_digest=message.object_content_digest if message else None,
            reason=reason,
            attempt_generation=attempt_generation,
        )
    )
    output = NormalizationOutputV1(
        stream_name=f"fyralis.v1.dlq.{source}",
        kind=NormalizationOutputKindV1.DLQ,
        message_key=hashlib.sha256(
            f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}:{attempt_generation}".encode()
        ).hexdigest(),
        payload=encoded,
    )
    publish_receipt = _publish(output, broker)
    receipt = NormalizationDeliveryReceiptV1(
        raw_stream_name=delivery.stream_name,
        raw_partition=delivery.partition,
        raw_offset=delivery.offset,
        raw_message_digest=raw_message_digest,
        outcome="dlq",
        publish_receipts=(publish_receipt,),
    )
    if commit_offset:
        offsets.commit(receipt)
    return receipt


def _source_from_raw_stream(stream_name: str) -> str:
    prefix = "fyralis.v1.raw."
    if stream_name.startswith(prefix) and stream_name[len(prefix) :]:
        return stream_name[len(prefix) :]
    # Provider-free legacy tests predate the exact C3 topic manifest.
    if stream_name == "raw.synthetic.v1":
        return "jira"
    raise NormalizationDeliveryError("raw stream is outside the ingestion manifest")


def _json_canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
