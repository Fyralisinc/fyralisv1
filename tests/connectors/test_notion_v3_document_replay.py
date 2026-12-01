from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.connectors.notion import (
    NotionAttachmentDispositionV1,
    NotionInstallationAuthorityV1,
    NotionTrustedPageV1,
    load_notion_v3_capture_receipts,
    prepare_notion_document_capture_from_v3,
    prepare_notion_document_capture_from_v3_receipts,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    capture_raw_page_v3,
)
from fyralis.foundation import AccessLabel

FIXTURES = Path(__file__).parent / "fixtures" / "notion" / "trial_v1"
AUTHORITY = NotionInstallationAuthorityV1(
    enabled=True,
    tenant_id="tenant-synthetic",
    source_instance_id="notion:synthetic",
    connector_installation_id="notion-installation-synthetic",
    installation_generation=2,
    workspace_id="notion-workspace-synthetic",
    selected_pages=(
        NotionTrustedPageV1(
            page_id="page-root",
            display_name="Synthetic root",
            access=AccessLabel(tenant_id="tenant-synthetic"),
        ),
    ),
)


def _capture(
    resource_id: str,
    fixture: str,
    *,
    offset: int,
    partition: int = 2,
    version: int = 3,
) -> tuple[RawDeliveryV1, bytes]:
    raw = (FIXTURES / fixture).read_bytes()
    resource_kind = (
        "notion_page_metadata" if resource_id.endswith("/metadata") else "notion_block_children"
    )
    common = dict(
        tenant_id=AUTHORITY.tenant_id,
        source_instance_id=AUTHORITY.source_instance_id,
        connector_installation_id=AUTHORITY.connector_installation_id,
        installation_generation=AUTHORITY.installation_generation,
        capture_id=hashlib.sha256(f"{resource_id}:{offset}".encode()).hexdigest()[:32],
        ingress_kind="notion_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    message = (
        RawCaptureMessageV3(
            schema_version="raw-capture-message-v3",
            captured_at=datetime(2026, 11, 3, 12, 0, tzinfo=UTC),
            object_key=f"raw/v3/{common['object_content_digest']}",
            **common,
        )
        if version == 3
        else RawCaptureMessageV2(
            schema_version="raw-capture-message-v2",
            object_key=f"raw/v2/{common['object_content_digest']}",
            **common,
        )
    )
    return (
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.notion",
            partition=partition,
            offset=offset,
            message=json.dumps(
                message.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
        ),
        raw,
    )


def _complete_capture() -> tuple[tuple[RawDeliveryV1, bytes], ...]:
    return (
        _capture("page/page-root/metadata", "page.json", offset=10),
        _capture("page/page-root/depth/1/block/page-root", "blocks_page_1.json", offset=13),
        _capture("page/page-root/depth/1/block/page-root", "blocks_page_2.json", offset=17),
        _capture("page/page-root/depth/2/block/block-child", "nested_blocks.json", offset=21),
        _capture("page/page-root/metadata", "page.json", offset=30),
    )


def test_v3_replay_reconstructs_complete_cursor_aware_document_capture() -> None:
    prepared = prepare_notion_document_capture_from_v3(
        _complete_capture(), authority=AUTHORITY, page_id="page-root"
    )
    opening, blocks, closing = prepared.document_pages()

    assert prepared.inventory.page_id == "page-root"
    assert prepared.inventory.delivery_partition == 2
    assert prepared.inventory.opening_delivery_order == 10
    assert prepared.inventory.closing_delivery_order == 30
    assert opening.request_cursor is None
    assert closing.request_cursor is None
    assert tuple(
        (page.resource_id, page.request_cursor, page.next_cursor, page.complete) for page in blocks
    ) == (
        ("page/page-root/depth/1/block/page-root", None, "blocks-next", False),
        ("page/page-root/depth/1/block/page-root", "blocks-next", None, True),
        ("page/page-root/depth/2/block/block-child", None, None, True),
    )

    replay = prepare_notion_document_capture_from_v3(
        _complete_capture(), authority=AUTHORITY, page_id="page-root"
    )
    assert replay.inventory == prepared.inventory
    assert replay.document_pages() == prepared.document_pages()


@pytest.mark.parametrize(
    ("mutator", "message"),
    [
        (
            lambda captures: (*captures[:2], _replace_partition(captures[2], 1), *captures[3:]),
            "one partition",
        ),
        (
            lambda captures: (*captures[:2], _replace_offset(captures[2], 12), *captures[3:]),
            "strictly ordered",
        ),
        (
            lambda captures: (_replace_version(captures[0], 2), *captures[1:]),
            "V3",
        ),
        (
            lambda captures: (*captures[:1], _replace_raw(captures[1], b"{}"), *captures[2:]),
            "digest",
        ),
    ],
)
def test_v3_replay_rejects_untrusted_or_unordered_custody(
    mutator: Callable[
        [tuple[tuple[RawDeliveryV1, bytes], ...]], tuple[tuple[RawDeliveryV1, bytes], ...]
    ],
    message: str,
) -> None:
    captures = mutator(_complete_capture())
    with pytest.raises(ValueError, match=message):
        prepare_notion_document_capture_from_v3(captures, authority=AUTHORITY, page_id="page-root")


def test_v3_replay_rejects_same_revision_different_metadata() -> None:
    captures = _complete_capture()
    changed = captures[-1][1].replace(b'"archived":false', b'"archived":true')
    closing = _capture_with_raw(captures[-1][0], changed)

    with pytest.raises(ValueError, match="same-revision metadata conflict"):
        prepare_notion_document_capture_from_v3(
            (*captures[:-1], closing), authority=AUTHORITY, page_id="page-root"
        )


def test_v3_replay_rejects_incomplete_or_ambiguous_resource_chains() -> None:
    captures = _complete_capture()
    with pytest.raises(ValueError, match="terminal page chain"):
        prepare_notion_document_capture_from_v3(
            (*captures[:2], *captures[3:]), authority=AUTHORITY, page_id="page-root"
        )


def test_v3_replay_verifies_and_prepares_text_attachment_custody() -> None:
    captures = _complete_capture()
    payload = json.loads(captures[1][1])
    payload["results"][0] = {
        "object": "block",
        "id": "block-a",
        "type": "file",
        "has_children": False,
        "file": {
            "caption": [],
            "name": "decision.md",
            "type": "file",
            "file": {"url": "https://temporary.invalid/signed-value"},
        },
    }
    changed_block = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    attachment_raw = "Decision: use café-safe custody.\n".encode()
    prepared = prepare_notion_document_capture_from_v3(
        (
            captures[0],
            _capture_with_raw(captures[1][0], changed_block),
            captures[2],
            captures[3],
            _raw_capture(
                "page/page-root/attachment/block-a",
                "notion_block_attachment",
                attachment_raw,
                offset=25,
            ),
            captures[4],
        ),
        authority=AUTHORITY,
        page_id="page-root",
    )

    assert len(prepared.attachment_pages()) == 1
    assert prepared.attachment_inventory.entries[0].block_id == "block-a"
    assert (
        prepared.attachment_inventory.entries[0].disposition
        is NotionAttachmentDispositionV1.PROMOTED_UTF8_TEXT
    )
    assert "temporary.invalid" not in repr(prepared.attachment_inventory)


def test_v3_replay_rejects_missing_or_unreferenced_attachment_custody() -> None:
    captures = _complete_capture()
    payload = json.loads(captures[1][1])
    payload["results"][0] = {
        "object": "block",
        "id": "block-a",
        "type": "file",
        "has_children": False,
        "file": {
            "caption": [],
            "name": "decision.md",
            "type": "file",
            "file": {"url": "https://temporary.invalid/signed-value"},
        },
    }
    changed_block = _capture_with_raw(
        captures[1][0], json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    )
    with pytest.raises(ValueError, match="attachment custody is incomplete"):
        prepare_notion_document_capture_from_v3(
            (captures[0], changed_block, *captures[2:]),
            authority=AUTHORITY,
            page_id="page-root",
        )
    with pytest.raises(ValueError, match="attachment custody is incomplete"):
        prepare_notion_document_capture_from_v3(
            (
                *captures[:-1],
                _raw_capture(
                    "page/page-root/attachment/unreferenced",
                    "notion_block_attachment",
                    b"unreferenced",
                    offset=25,
                ),
                captures[-1],
            ),
            authority=AUTHORITY,
            page_id="page-root",
        )
    with pytest.raises(ValueError, match="one page cycle"):
        prepare_notion_document_capture_from_v3(
            (
                *captures[:-1],
                _capture(
                    "page/page-root/depth/2/block/block-child",
                    "nested_blocks.json",
                    offset=25,
                ),
                captures[-1],
            ),
            authority=AUTHORITY,
            page_id="page-root",
        )


def test_v3_receipts_rehydrate_exact_ordered_capture_after_process_restart() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(partition_count=3)
    receipts: list[RawCustodyReceiptV3] = []
    for delivery, raw in _complete_capture():
        message = RawCaptureMessageV3.model_validate_json(delivery.message, strict=True)
        receipt = capture_raw_page_v3(
            RawCaptureCommandV3(
                tenant_id=message.tenant_id,
                source_instance_id=message.source_instance_id,
                connector_installation_id=message.connector_installation_id,
                installation_generation=message.installation_generation,
                capture_id=message.capture_id,
                captured_at=message.captured_at,
                ingress_kind=message.ingress_kind,
                resource_kind=message.resource_kind,
                resource_id=message.resource_id,
                stream_name=message.stream_name,
            ),
            SimpleNamespace(
                installation_generation=message.installation_generation,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            ),
            objects=objects,
            broker=broker,
            partition_key="a" * 64,
        )
        receipts.append(
            RawCustodyReceiptV3.model_validate_json(receipt.model_dump_json(), strict=True)
        )

    captures = load_notion_v3_capture_receipts(tuple(reversed(receipts)), objects=objects)
    prepared = prepare_notion_document_capture_from_v3(
        captures, authority=AUTHORITY, page_id="page-root"
    )

    assert tuple(delivery.offset for delivery, _raw in captures) == (0, 1, 2, 3, 4)
    assert prepared.inventory.complete is True


def test_v3_receipt_rehydration_rejects_missing_or_changed_object() -> None:
    captures = _complete_capture()
    delivery, raw = captures[0]
    message = RawCaptureMessageV3.model_validate_json(delivery.message, strict=True)
    objects = InMemoryRawObjectStore()
    receipt = capture_raw_page_v3(
        RawCaptureCommandV3(
            tenant_id=message.tenant_id,
            source_instance_id=message.source_instance_id,
            connector_installation_id=message.connector_installation_id,
            installation_generation=message.installation_generation,
            capture_id=message.capture_id,
            captured_at=message.captured_at,
            ingress_kind=message.ingress_kind,
            resource_kind=message.resource_kind,
            resource_id=message.resource_id,
            stream_name=message.stream_name,
        ),
        SimpleNamespace(
            installation_generation=message.installation_generation,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=InMemoryRawBroker(),
    )

    with pytest.raises((KeyError, ValueError)):
        load_notion_v3_capture_receipts((receipt,), objects=_MissingObjectReader())
    with pytest.raises(ValueError, match="digest"):
        load_notion_v3_capture_receipts((receipt,), objects=_ChangedObjectReader())


def test_v3_receipt_selector_uses_only_latest_metadata_fence() -> None:
    objects, receipts = _custody_receipts(
        (
            _capture("page/page-root/metadata", "page.json", offset=1),
            *_complete_capture(),
        )
    )

    prepared = prepare_notion_document_capture_from_v3_receipts(
        tuple(reversed(receipts)),
        objects=objects,
        authority=AUTHORITY,
        page_id="page-root",
    )

    assert prepared.inventory.opening_delivery_order == 1
    assert prepared.inventory.closing_delivery_order == 5
    assert prepared.inventory.complete is True


def test_v3_receipt_selector_rejects_latest_incomplete_fence() -> None:
    objects, receipts = _custody_receipts(
        (
            *_complete_capture(),
            _capture("page/page-root/metadata", "page.json", offset=40),
        )
    )

    with pytest.raises(ValueError, match="complete page window"):
        prepare_notion_document_capture_from_v3_receipts(
            receipts,
            objects=objects,
            authority=AUTHORITY,
            page_id="page-root",
        )


def test_v3_receipt_selector_checks_authority_before_raw_object_read() -> None:
    objects, receipts = _custody_receipts(_complete_capture())
    guarded = _FailOnReadObjectReader(objects)
    mismatched = AUTHORITY.model_copy(update={"tenant_id": "tenant-other"})

    with pytest.raises(ValueError, match="tenant"):
        prepare_notion_document_capture_from_v3_receipts(
            receipts,
            objects=guarded,
            authority=mismatched,
            page_id="page-root",
        )

    assert guarded.read_count == 0


def _replace_partition(
    capture: tuple[RawDeliveryV1, bytes], partition: int
) -> tuple[RawDeliveryV1, bytes]:
    delivery, raw = capture
    return delivery.model_copy(update={"partition": partition}), raw


def _replace_offset(
    capture: tuple[RawDeliveryV1, bytes], offset: int
) -> tuple[RawDeliveryV1, bytes]:
    delivery, raw = capture
    return delivery.model_copy(update={"offset": offset}), raw


def _replace_version(
    capture: tuple[RawDeliveryV1, bytes], version: int
) -> tuple[RawDeliveryV1, bytes]:
    delivery, _raw = capture
    message = json.loads(delivery.message)
    resource_id = message["resource_id"]
    fixture = "page.json"
    return _capture(
        resource_id,
        fixture,
        offset=delivery.offset,
        partition=delivery.partition,
        version=version,
    )


def _replace_raw(capture: tuple[RawDeliveryV1, bytes], raw: bytes) -> tuple[RawDeliveryV1, bytes]:
    return capture[0], raw


def _capture_with_raw(delivery: RawDeliveryV1, raw: bytes) -> tuple[RawDeliveryV1, bytes]:
    message = json.loads(delivery.message)
    digest = hashlib.sha256(raw).hexdigest()
    message["object_content_digest"] = digest
    message["object_content_length"] = len(raw)
    message["object_key"] = f"raw/v3/{digest}"
    return (
        delivery.model_copy(
            update={
                "message": json.dumps(
                    message,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            }
        ),
        raw,
    )


def _raw_capture(
    resource_id: str,
    resource_kind: str,
    raw: bytes,
    *,
    offset: int,
    partition: int = 2,
) -> tuple[RawDeliveryV1, bytes]:
    digest = hashlib.sha256(raw).hexdigest()
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id=AUTHORITY.tenant_id,
        source_instance_id=AUTHORITY.source_instance_id,
        connector_installation_id=AUTHORITY.connector_installation_id,
        installation_generation=AUTHORITY.installation_generation,
        capture_id=hashlib.sha256(f"{resource_id}:{offset}".encode()).hexdigest()[:32],
        captured_at=datetime(2026, 11, 3, 12, 0, tzinfo=UTC),
        ingress_kind="notion_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_key=f"raw/v3/{digest}",
        object_content_digest=digest,
        object_content_length=len(raw),
    )
    return (
        RawDeliveryV1(
            stream_name="fyralis.v1.raw.notion",
            partition=partition,
            offset=offset,
            message=json.dumps(
                message.model_dump(mode="json"),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
        ),
        raw,
    )


class _MissingObjectReader:
    def read(self, _key: str) -> bytes:
        raise KeyError("missing")


class _ChangedObjectReader:
    def read(self, _key: str) -> bytes:
        return b"changed"


class _FailOnReadObjectReader:
    def __init__(self, delegate: InMemoryRawObjectStore) -> None:
        self._delegate = delegate
        self.read_count = 0

    def read(self, key: str) -> bytes:
        self.read_count += 1
        return self._delegate.read(key)


def _custody_receipts(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
) -> tuple[InMemoryRawObjectStore, tuple[RawCustodyReceiptV3, ...]]:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(partition_count=3)
    receipts: list[RawCustodyReceiptV3] = []
    for delivery, raw in captures:
        message = RawCaptureMessageV3.model_validate_json(delivery.message, strict=True)
        receipts.append(
            capture_raw_page_v3(
                RawCaptureCommandV3(
                    tenant_id=message.tenant_id,
                    source_instance_id=message.source_instance_id,
                    connector_installation_id=message.connector_installation_id,
                    installation_generation=message.installation_generation,
                    capture_id=message.capture_id,
                    captured_at=message.captured_at,
                    ingress_kind=message.ingress_kind,
                    resource_kind=message.resource_kind,
                    resource_id=message.resource_id,
                    stream_name=message.stream_name,
                ),
                SimpleNamespace(
                    installation_generation=message.installation_generation,
                    raw_response=raw,
                    raw_digest=hashlib.sha256(raw).hexdigest(),
                ),
                objects=objects,
                broker=broker,
                partition_key="a" * 64,
            )
        )
    return objects, tuple(receipts)
