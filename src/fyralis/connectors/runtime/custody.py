import hashlib
from typing import Protocol

from fyralis.connectors.runtime.types import (
    RawBrokerReceiptV1,
    RawCaptureCommandV1,
    RawCustodyReceiptV1,
    RawObjectReceiptV1,
    raw_broker_message_for_capture_v1,
    raw_capture_identity_digest_v1,
    raw_object_key_v1,
)


class RawCustodyError(Exception):
    pass


class RawCustodyConflict(RawCustodyError):
    pass


class AcquiredRawPage(Protocol):
    installation_generation: int
    raw_response: bytes
    raw_digest: str


class RawObjectStore(Protocol):
    def put_if_absent(
        self, key: str, content: bytes, content_digest: str
    ) -> RawObjectReceiptV1: ...


class RawBroker(Protocol):
    def publish_confirmed(
        self, *, stream_name: str, message_key: str, message: bytes
    ) -> RawBrokerReceiptV1: ...


def capture_raw_page_v1(
    command: RawCaptureCommandV1,
    page: AcquiredRawPage,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV1:
    digest = hashlib.sha256(page.raw_response).hexdigest()
    if page.installation_generation != command.installation_generation:
        raise RawCustodyConflict("capture installation generation does not match page")
    if page.raw_digest != digest:
        raise RawCustodyConflict("captured page digest does not match bytes")
    object_key = raw_object_key_v1(command)
    object_receipt = objects.put_if_absent(object_key, page.raw_response, digest)
    if (
        object_receipt.object_key != object_key
        or object_receipt.content_digest != digest
        or object_receipt.content_length != len(page.raw_response)
    ):
        raise RawCustodyConflict("raw object store returned a mismatched receipt")

    message = raw_broker_message_for_capture_v1(command, object_receipt)
    message_digest = hashlib.sha256(message).hexdigest()
    broker_receipt = broker.publish_confirmed(
        stream_name=command.stream_name,
        message_key=raw_capture_identity_digest_v1(command),
        message=message,
    )
    if (
        broker_receipt.stream_name != command.stream_name
        or broker_receipt.message_key != raw_capture_identity_digest_v1(command)
        or broker_receipt.message_digest != message_digest
    ):
        raise RawCustodyConflict("raw broker returned a mismatched receipt")
    return RawCustodyReceiptV1(
        tenant_id=command.tenant_id,
        source_instance_id=command.source_instance_id,
        connector_installation_id=command.connector_installation_id,
        installation_generation=command.installation_generation,
        capture_id=command.capture_id,
        ingress_kind=command.ingress_kind,
        stream_name=command.stream_name,
        page_digest=digest,
        object_receipt=object_receipt,
        broker_receipt=broker_receipt,
        raw_message_digest=message_digest,
    )
