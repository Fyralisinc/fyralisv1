from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from fyralis.connectors import (
    NormalizationBroker,
    NormalizationDeliveryReceiptV1,
    NormalizationDlqReasonV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawDeliveryV1,
    RawNormalizer,
    RawObjectReader,
    RawOffsetStore,
    deliver_raw_message_v1,
    deserialize_raw_capture_message,
    ingestion_topic_v1,
)
from fyralis.connectors.http import SourceHttpUnavailable


class RawDeliveryConsumer(RawOffsetStore, Protocol):
    def poll(self) -> RawDeliveryV1 | None: ...

    def retry_uncommitted(self, delivery: RawDeliveryV1) -> None: ...


class _RetryableSourceNormalization(Exception):
    """Only a source normalizer may request an uncommitted delivery retry."""


@dataclass(frozen=True)
class RawNormalizerRegistrationV1:
    source: str
    ingress_kinds: frozenset[str]
    normalizer: RawNormalizer

    def __post_init__(self) -> None:
        ingestion_topic_v1("raw", self.source)
        if not self.ingress_kinds:
            raise ValueError("normalizer registration requires an ingress kind")


class StaticRawNormalizerRegistry:
    """Closed source dispatch; registrations are built at the application composition root."""

    def __init__(self, registrations: Iterable[RawNormalizerRegistrationV1]) -> None:
        values: dict[str, RawNormalizerRegistrationV1] = {}
        for registration in registrations:
            if registration.source in values:
                raise ValueError("duplicate source normalizer registration")
            values[registration.source] = registration
        if not values:
            raise ValueError("raw normalizer registry cannot be empty")
        self._registrations = values

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted(self._registrations))

    def decode_for_dispatch(self, delivery: RawDeliveryV1) -> RawCaptureMessage:
        return deserialize_raw_capture_message(delivery.message)

    def resolve(self, delivery: RawDeliveryV1) -> RawNormalizerRegistrationV1:
        source = _source_from_delivery(delivery)
        registration = self._registrations.get(source)
        if registration is None:
            return RawNormalizerRegistrationV1(
                source=source,
                ingress_kinds=frozenset({"unsupported"}),
                normalizer=_rejecting(NormalizationDlqReasonV1.UNSUPPORTED_SOURCE),
            )

        def normalize(
            message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
        ) -> tuple[NormalizationOutputV1, ...]:
            if message.ingress_kind not in registration.ingress_kinds:
                from fyralis.connectors import NormalizationRejected

                raise NormalizationRejected(NormalizationDlqReasonV1.UNSUPPORTED_RESOURCE)
            outputs = registration.normalizer(message, raw_page, delivery)
            routed = []
            for output in outputs:
                stage = {
                    NormalizationOutputKindV1.NORMALIZED_ENVELOPE: "normalized",
                    NormalizationOutputKindV1.CONTROL: "control",
                    NormalizationOutputKindV1.DLQ: "dlq",
                }[output.kind]
                routed.append(
                    output.model_copy(update={"stream_name": ingestion_topic_v1(stage, source)})
                )
            return tuple(routed)

        return RawNormalizerRegistrationV1(
            source=source,
            ingress_kinds=registration.ingress_kinds,
            normalizer=normalize,
        )


@dataclass
class RawNormalizerWorker:
    consumer: RawDeliveryConsumer
    objects: RawObjectReader
    broker: NormalizationBroker
    registry: StaticRawNormalizerRegistry
    broker_for_delivery: Callable[[RawDeliveryV1], NormalizationBroker] | None = None

    def process_one(self) -> NormalizationDeliveryReceiptV1 | None:
        delivery = self.consumer.poll()
        if delivery is None:
            return None
        registration = self.registry.resolve(delivery)

        def normalize(
            message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
        ) -> tuple[NormalizationOutputV1, ...]:
            try:
                return registration.normalizer(message, raw_page, delivery)
            except SourceHttpUnavailable:
                raise _RetryableSourceNormalization from None

        try:
            return deliver_raw_message_v1(
                delivery,
                objects=self.objects,
                broker=self.broker_for_delivery(delivery)
                if self.broker_for_delivery is not None
                else self.broker,
                offsets=self.consumer,
                normalizer=normalize,
            )
        except _RetryableSourceNormalization:
            self.consumer.retry_uncommitted(delivery)
            return None

    def run_bounded(self, *, max_messages: int) -> tuple[NormalizationDeliveryReceiptV1, ...]:
        if max_messages < 1:
            raise ValueError("raw normalizer message bound must be positive")
        receipts: list[NormalizationDeliveryReceiptV1] = []
        while len(receipts) < max_messages:
            receipt = self.process_one()
            if receipt is None:
                break
            receipts.append(receipt)
        return tuple(receipts)


def _source_from_delivery(delivery: RawDeliveryV1) -> str:
    prefix = "fyralis.v1.raw."
    if not delivery.stream_name.startswith(prefix):
        raise ValueError("raw delivery stream is outside the ingestion manifest")
    source = delivery.stream_name[len(prefix) :]
    ingestion_topic_v1("raw", source)
    return source


def _rejecting(reason: NormalizationDlqReasonV1) -> RawNormalizer:
    def reject(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[NormalizationOutputV1, ...]:
        del message, raw_page, delivery
        from fyralis.connectors import NormalizationRejected

        raise NormalizationRejected(reason)

    return reject
