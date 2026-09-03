import hashlib
import json
from typing import Literal, Protocol

from fyralis.connectors.runtime.types import (
    NormalizationDeliveryReceiptV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    NormalizationPublishReceiptV1,
    RawCaptureMessageV1,
    RawDeliveryV1,
    deserialize_raw_capture_message_v1,
)


class NormalizationDeliveryError(Exception):
    pass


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

    try:
        message = deserialize_raw_capture_message_v1(delivery.message)
    except ValueError:
        return _publish_dlq(delivery, "invalid_raw_message", broker=broker, offsets=offsets)
    if message.stream_name != delivery.stream_name:
        return _publish_dlq(delivery, "raw_stream_mismatch", broker=broker, offsets=offsets)
    try:
        raw_page = objects.read(message.object_key)
    except KeyError:
        return _publish_dlq(delivery, "raw_object_missing", broker=broker, offsets=offsets)
    digest = hashlib.sha256(raw_page).hexdigest()
    if digest != message.object_content_digest or len(raw_page) != message.object_content_length:
        return _publish_dlq(
            delivery,
            "raw_object_digest_mismatch",
            broker=broker,
            offsets=offsets,
            message=message,
        )
    try:
        outputs = normalizer(message, raw_page, delivery)
    except ValueError:
        return _publish_dlq(
            delivery,
            "normalization_rejected",
            broker=broker,
            offsets=offsets,
            message=message,
        )
    if not outputs:
        return _publish_dlq(
            delivery,
            "normalization_produced_no_outcome",
            broker=broker,
            offsets=offsets,
            message=message,
        )
    if any(output.kind == NormalizationOutputKindV1.DLQ for output in outputs):
        raise NormalizationDeliveryError("normalizer cannot produce a DLQ output")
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
    offsets.commit(receipt)
    return receipt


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
    reason: str,
    *,
    broker: NormalizationBroker,
    offsets: RawOffsetStore,
    message: RawCaptureMessageV1 | None = None,
) -> NormalizationDeliveryReceiptV1:
    raw_message_digest = hashlib.sha256(delivery.message).hexdigest()
    payload = {
        "object_content_digest": message.object_content_digest if message else None,
        "object_key": message.object_key if message else None,
        "raw_message_digest": raw_message_digest,
        "raw_offset": delivery.offset,
        "raw_partition": delivery.partition,
        "raw_stream_name": delivery.stream_name,
        "reason": reason,
        "schema_version": "normalization-dlq-v1",
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    output = NormalizationOutputV1(
        stream_name="normalization.dlq.synthetic.v1",
        kind=NormalizationOutputKindV1.DLQ,
        message_key=hashlib.sha256(
            f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}".encode()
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
    offsets.commit(receipt)
    return receipt
