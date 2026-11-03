import hashlib
from typing import Protocol

from fyralis.connectors.runtime.types import (
    RawBrokerReceiptV1,
    RawCaptureCommandV1,
    RawCaptureCommandV2,
    RawCaptureCommandV3,
    RawCustodyReceiptV1,
    RawCustodyReceiptV2,
    RawCustodyReceiptV3,
    RawObjectReceiptV1,
    RawObjectReceiptV2,
    RawObjectReceiptV3,
    raw_broker_message_for_capture_v1,
    raw_broker_message_for_capture_v2,
    raw_broker_message_for_capture_v3,
    raw_capture_identity_digest_v1,
    raw_capture_identity_digest_v2,
    raw_capture_identity_digest_v3,
    raw_object_key_v1,
    raw_object_key_v2,
    raw_object_key_v3,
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
    ) -> RawObjectReceiptV1 | RawObjectReceiptV2 | RawObjectReceiptV3: ...


class RawBroker(Protocol):
    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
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
    try:
        object_receipt_v1 = RawObjectReceiptV1.model_validate(
            object_receipt.model_dump(mode="python"), strict=True
        )
    except ValueError as error:
        raise RawCustodyConflict("raw object store returned a mismatched receipt") from error
    if (
        object_receipt_v1.object_key != object_key
        or object_receipt_v1.content_digest != digest
        or object_receipt_v1.content_length != len(page.raw_response)
    ):
        raise RawCustodyConflict("raw object store returned a mismatched receipt")

    message = raw_broker_message_for_capture_v1(command, object_receipt_v1)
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
        object_receipt=object_receipt_v1,
        broker_receipt=broker_receipt,
        raw_message_digest=message_digest,
    )


def capture_raw_page_v2(
    command: RawCaptureCommandV2,
    page: AcquiredRawPage,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    digest = hashlib.sha256(page.raw_response).hexdigest()
    if page.installation_generation != command.installation_generation:
        raise RawCustodyConflict("capture installation generation does not match page")
    if page.raw_digest != digest:
        raise RawCustodyConflict("captured page digest does not match bytes")
    object_key = raw_object_key_v2(command)
    object_receipt = objects.put_if_absent(object_key, page.raw_response, digest)
    try:
        object_receipt_v2 = RawObjectReceiptV2.model_validate(
            object_receipt.model_dump(mode="python"), strict=True
        )
    except ValueError as error:
        raise RawCustodyConflict("raw object store returned a mismatched receipt") from error
    if (
        object_receipt_v2.object_key != object_key
        or object_receipt_v2.content_digest != digest
        or object_receipt_v2.content_length != len(page.raw_response)
    ):
        raise RawCustodyConflict("raw object store returned a mismatched receipt")

    message = raw_broker_message_for_capture_v2(command, object_receipt_v2)
    message_digest = hashlib.sha256(message).hexdigest()
    broker_receipt = broker.publish_confirmed(
        stream_name=command.stream_name,
        message_key=raw_capture_identity_digest_v2(command),
        message=message,
    )
    if (
        broker_receipt.stream_name != command.stream_name
        or broker_receipt.message_key != raw_capture_identity_digest_v2(command)
        or broker_receipt.message_digest != message_digest
    ):
        raise RawCustodyConflict("raw broker returned a mismatched receipt")
    return RawCustodyReceiptV2(
        tenant_id=command.tenant_id,
        source_instance_id=command.source_instance_id,
        connector_installation_id=command.connector_installation_id,
        installation_generation=command.installation_generation,
        capture_id=command.capture_id,
        ingress_kind=command.ingress_kind,
        resource_kind=command.resource_kind,
        resource_id=command.resource_id,
        stream_name=command.stream_name,
        page_digest=digest,
        object_receipt=object_receipt_v2,
        broker_receipt=broker_receipt,
        raw_message_digest=message_digest,
    )


def capture_raw_page_v3(
    command: RawCaptureCommandV3,
    page: AcquiredRawPage,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
    partition_key: str | None = None,
) -> RawCustodyReceiptV3:
    digest = hashlib.sha256(page.raw_response).hexdigest()
    if page.installation_generation != command.installation_generation:
        raise RawCustodyConflict("capture installation generation does not match page")
    if page.raw_digest != digest:
        raise RawCustodyConflict("captured page digest does not match bytes")
    object_key = raw_object_key_v3(command)
    object_receipt = objects.put_if_absent(object_key, page.raw_response, digest)
    try:
        object_receipt_v3 = RawObjectReceiptV3.model_validate(
            object_receipt.model_dump(mode="python"), strict=True
        )
    except ValueError as error:
        raise RawCustodyConflict("raw object store returned a mismatched receipt") from error
    if (
        object_receipt_v3.object_key != object_key
        or object_receipt_v3.content_digest != digest
        or object_receipt_v3.content_length != len(page.raw_response)
    ):
        raise RawCustodyConflict("raw object store returned a mismatched receipt")

    message = raw_broker_message_for_capture_v3(command, object_receipt_v3)
    message_digest = hashlib.sha256(message).hexdigest()
    identity_digest = raw_capture_identity_digest_v3(command)
    broker_receipt = broker.publish_confirmed(
        stream_name=command.stream_name,
        message_key=identity_digest,
        message=message,
        partition_key=partition_key,
    )
    if (
        broker_receipt.stream_name != command.stream_name
        or broker_receipt.message_key != identity_digest
        or broker_receipt.message_digest != message_digest
    ):
        raise RawCustodyConflict("raw broker returned a mismatched receipt")
    return RawCustodyReceiptV3(
        tenant_id=command.tenant_id,
        source_instance_id=command.source_instance_id,
        connector_installation_id=command.connector_installation_id,
        installation_generation=command.installation_generation,
        capture_id=command.capture_id,
        captured_at=command.captured_at,
        ingress_kind=command.ingress_kind,
        resource_kind=command.resource_kind,
        resource_id=command.resource_id,
        stream_name=command.stream_name,
        page_digest=digest,
        object_receipt=object_receipt_v3,
        broker_receipt=broker_receipt,
        raw_message_digest=message_digest,
    )
