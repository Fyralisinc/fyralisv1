import hashlib

from fyralis.connectors.runtime.custody import RawCustodyConflict, RawCustodyError
from fyralis.connectors.runtime.normalization import NormalizationDeliveryError
from fyralis.connectors.runtime.types import (
    NormalizationDeliveryReceiptV1,
    NormalizationOutputV1,
    NormalizationPublishReceiptV1,
    RawBrokerReceiptV1,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
)


class InMemoryRawObjectStore:
    def __init__(self, *, fail_writes: bool = False) -> None:
        self._objects: dict[str, bytes] = {}
        self.fail_writes = fail_writes
        self.write_count = 0

    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3:
        if self.fail_writes:
            raise RawCustodyError("synthetic raw-object write failed")
        existing = self._objects.get(key)
        if existing is not None and existing != content:
            raise RawCustodyConflict("capture identity already contains different bytes")
        if existing is None:
            self._objects[key] = content
            self.write_count += 1
        if key.startswith("raw/v1/"):
            return RawObjectReceiptV1(
                object_key=key, content_digest=content_digest, content_length=len(content)
            )
        if key.startswith("raw/v2/"):
            return RawObjectReceiptV2(
                object_key=key, content_digest=content_digest, content_length=len(content)
            )
        if key.startswith("raw/v3/"):
            return RawObjectReceiptV3(
                object_key=key, content_digest=content_digest, content_length=len(content)
            )
        raise RawCustodyConflict("raw object key is invalid")

    def read(self, key: str) -> bytes:
        return self._objects[key]


class InMemoryRawBroker:
    def __init__(self, *, fail_publishes: bool = False, partition_count: int = 1) -> None:
        if not 1 <= partition_count <= 256:
            raise ValueError("synthetic raw broker partition count is invalid")
        self._receipts: dict[str, RawBrokerReceiptV1] = {}
        self._messages: list[bytes] = []
        self._partition_count = partition_count
        self._partition_offsets: dict[int, int] = {}
        self.fail_publishes = fail_publishes
        self.publish_count = 0

    @property
    def messages(self) -> tuple[bytes, ...]:
        return tuple(self._messages)

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        if self.fail_publishes:
            raise RawCustodyError("synthetic broker publish failed")
        digest = hashlib.sha256(message).hexdigest()
        existing = self._receipts.get(message_key)
        if existing is not None:
            if existing.message_digest != digest or existing.stream_name != stream_name:
                raise RawCustodyConflict("capture identity already published different message")
            return existing
        if partition_key is not None and (
            len(partition_key) != 64
            or any(character not in "0123456789abcdef" for character in partition_key)
        ):
            raise RawCustodyConflict("raw broker partition key is invalid")
        partition = 0 if partition_key is None else int(partition_key, 16) % self._partition_count
        offset = self._partition_offsets.get(partition, 0)
        receipt = RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=partition,
            offset=offset,
            message_key=message_key,
            message_digest=digest,
        )
        self._messages.append(message)
        self._receipts[message_key] = receipt
        self._partition_offsets[partition] = offset + 1
        self.publish_count += 1
        return receipt


class InMemoryNormalizationBroker:
    def __init__(self, *, fail_publishes: bool = False, fail_after: int | None = None) -> None:
        self._receipts: dict[tuple[str, str], NormalizationPublishReceiptV1] = {}
        self._messages: list[NormalizationOutputV1] = []
        self.fail_publishes = fail_publishes
        self.fail_after = fail_after
        self.publish_count = 0

    @property
    def messages(self) -> tuple[NormalizationOutputV1, ...]:
        return tuple(self._messages)

    def publish_confirmed(self, output: NormalizationOutputV1) -> NormalizationPublishReceiptV1:
        if self.fail_publishes or (
            self.fail_after is not None and self.publish_count >= self.fail_after
        ):
            raise NormalizationDeliveryError("synthetic normalization publish failed")
        identity = (output.kind, output.message_key)
        digest = hashlib.sha256(output.payload).hexdigest()
        existing = self._receipts.get(identity)
        if existing is not None:
            if existing.message_digest != digest:
                raise NormalizationDeliveryError("normalization identity contains different bytes")
            return existing
        receipt = NormalizationPublishReceiptV1(
            stream_name=output.stream_name,
            partition=0,
            offset=len(self._messages),
            kind=output.kind,
            message_key=output.message_key,
            message_digest=digest,
        )
        self._messages.append(output)
        self._receipts[identity] = receipt
        self.publish_count += 1
        return receipt


class InMemoryRawOffsetStore:
    def __init__(self) -> None:
        self._receipts: dict[tuple[str, int], NormalizationDeliveryReceiptV1] = {}

    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        key = (receipt.raw_stream_name, receipt.raw_partition)
        current = self._receipts.get(key)
        if current is not None and receipt.raw_offset < current.raw_offset:
            raise NormalizationDeliveryError("raw offset cannot move backwards")
        if current is not None and receipt.raw_offset == current.raw_offset and receipt != current:
            raise NormalizationDeliveryError("raw offset already has a different outcome")
        self._receipts[key] = receipt

    def committed(self, stream_name: str, partition: int) -> int | None:
        receipt = self._receipts.get((stream_name, partition))
        return receipt.raw_offset if receipt is not None else None
