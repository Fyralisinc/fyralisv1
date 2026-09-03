import hashlib

from fyralis.connectors.runtime.custody import RawCustodyConflict, RawCustodyError
from fyralis.connectors.runtime.types import RawBrokerReceiptV1, RawObjectReceiptV1


class InMemoryRawObjectStore:
    def __init__(self, *, fail_writes: bool = False) -> None:
        self._objects: dict[str, bytes] = {}
        self.fail_writes = fail_writes
        self.write_count = 0

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> RawObjectReceiptV1:
        if self.fail_writes:
            raise RawCustodyError("synthetic raw-object write failed")
        existing = self._objects.get(key)
        if existing is not None and existing != content:
            raise RawCustodyConflict("capture identity already contains different bytes")
        if existing is None:
            self._objects[key] = content
            self.write_count += 1
        return RawObjectReceiptV1(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def read(self, key: str) -> bytes:
        return self._objects[key]


class InMemoryRawBroker:
    def __init__(self, *, fail_publishes: bool = False) -> None:
        self._receipts: dict[str, RawBrokerReceiptV1] = {}
        self._messages: list[bytes] = []
        self.fail_publishes = fail_publishes
        self.publish_count = 0

    @property
    def messages(self) -> tuple[bytes, ...]:
        return tuple(self._messages)

    def publish_confirmed(
        self, *, stream_name: str, message_key: str, message: bytes
    ) -> RawBrokerReceiptV1:
        if self.fail_publishes:
            raise RawCustodyError("synthetic broker publish failed")
        digest = hashlib.sha256(message).hexdigest()
        existing = self._receipts.get(message_key)
        if existing is not None:
            if existing.message_digest != digest or existing.stream_name != stream_name:
                raise RawCustodyConflict("capture identity already published different message")
            return existing
        receipt = RawBrokerReceiptV1(
            stream_name=stream_name,
            partition=0,
            offset=len(self._messages),
            message_key=message_key,
            message_digest=digest,
        )
        self._messages.append(message)
        self._receipts[message_key] = receipt
        self.publish_count += 1
        return receipt
