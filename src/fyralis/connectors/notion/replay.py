from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import InitVar, dataclass
from datetime import datetime
from types import MappingProxyType
from typing import cast

from fyralis.connectors.runtime import (
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    RawObjectReader,
    deserialize_raw_capture_message,
    raw_broker_message_bytes_v3,
)

from .client import NotionAcquisitionError
from .coverage import NotionUnsupportedCoverage, validate_notion_property_declarations_v1
from .data_source_inventory import (
    NotionDataSourceCaptureInventoryV1,
    NotionDataSourcePropertyCaptureInventoryV1,
    NotionDataSourceRowCaptureInventoryV1,
    NotionPreparedDataSourceCaptureV1,
    NotionPreparedDataSourcePropertyCaptureV1,
    _decode,
    _identifier,
    _property_resource,
    _row,
    _validate_property_page,
    bind_notion_data_source_resource_delivery_v1,
    build_notion_data_source_property_capture_inventory_v1,
    build_notion_data_source_row_capture_inventory_v1,
    prepare_notion_data_source_capture_v1,
    prepare_notion_data_source_property_capture_v1,
)
from .governed import NotionResourcePageV1, notion_resource_kind_v1, notion_row_parent_changed_v1
from .inventory import (
    NotionAttachmentInventoryV1,
    NotionCaptureWindowChanged,
    NotionDocumentCaptureInventoryV1,
    bind_notion_resource_delivery_v1,
    build_notion_attachment_inventory_v1,
    build_notion_document_capture_inventory_v1,
)
from .managed_types import ManagedNotionAuthorityV2
from .row_attachments import (
    NotionDataSourceAttachmentInventoryV1,
    build_notion_data_source_attachment_inventory_v1,
)
from .types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    canonical_notion_object_id,
)
from .visibility import NotionAccessObservationV1

_PREPARED_DOCUMENT_CAPTURE_TOKEN = object()
_PREPARED_DATA_SOURCE_CAPTURE_TOKEN = object()


def load_notion_v3_capture_receipts(
    receipts: tuple[RawCustodyReceiptV3, ...],
    *,
    objects: RawObjectReader,
) -> tuple[tuple[RawDeliveryV1, bytes], ...]:
    """Rehydrate exact ordered Notion captures from durable V3 receipts and raw objects."""
    if type(receipts) is not tuple:
        raise TypeError("Notion V3 custody receipts must be an exact tuple")
    if not receipts:
        raise ValueError("Notion V3 custody receipts are empty")
    verified = tuple(
        RawCustodyReceiptV3.model_validate(receipt.model_dump(mode="python"), strict=True)
        for receipt in receipts
    )
    partitions = {receipt.broker_receipt.partition for receipt in verified}
    if len(partitions) != 1:
        raise ValueError("Notion V3 custody receipts must remain on one partition")
    ordered = tuple(sorted(verified, key=lambda receipt: receipt.broker_receipt.offset))
    offsets = [receipt.broker_receipt.offset for receipt in ordered]
    capture_ids = [receipt.capture_id for receipt in ordered]
    if len(offsets) != len(set(offsets)) or len(capture_ids) != len(set(capture_ids)):
        raise ValueError("Notion V3 custody receipts are duplicated")

    captures: list[tuple[RawDeliveryV1, bytes]] = []
    for receipt in ordered:
        if receipt.stream_name != "fyralis.v1.raw.notion":
            raise ValueError("Notion V3 custody receipt stream does not match")
        raw_response = objects.read(receipt.object_receipt.object_key)
        if (
            hashlib.sha256(raw_response).hexdigest() != receipt.object_receipt.content_digest
            or len(raw_response) != receipt.object_receipt.content_length
        ):
            raise ValueError("Notion V3 custody receipt raw object failed digest verification")
        captures.append(
            (
                RawDeliveryV1(
                    stream_name=receipt.stream_name,
                    partition=receipt.broker_receipt.partition,
                    offset=receipt.broker_receipt.offset,
                    message=raw_broker_message_bytes_v3(receipt),
                ),
                raw_response,
            )
        )
    return tuple(captures)


def prepare_notion_document_capture_from_v3_receipts(
    receipts: tuple[RawCustodyReceiptV3, ...],
    *,
    objects: RawObjectReader,
    authority: NotionInstallationAuthorityV1,
    page_id: str,
    max_depth: int = 32,
) -> NotionPreparedDocumentCaptureV1:
    """Select the newest metadata-bounded page window and verify it completely."""
    if type(receipts) is not tuple:
        raise TypeError("Notion V3 page-family receipts must be an exact tuple")
    if type(authority) is not NotionInstallationAuthorityV1:
        raise TypeError("Notion V3 page-family selection requires exact trusted authority")
    trusted = NotionInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    canonical_page_id = canonical_notion_object_id(page_id)
    family_prefix = f"page/{canonical_page_id}/"
    verified = tuple(
        sorted(
            (
                RawCustodyReceiptV3.model_validate(receipt.model_dump(mode="python"), strict=True)
                for receipt in receipts
            ),
            key=lambda receipt: receipt.broker_receipt.offset,
        )
    )
    if not verified or any(
        not receipt.resource_id.startswith(family_prefix) for receipt in verified
    ):
        raise ValueError("Notion V3 custody receipts must contain exactly one page family")
    if not trusted.enabled or canonical_page_id not in {
        page.page_id for page in trusted.selected_pages
    }:
        raise ValueError("Notion V3 page family is outside current trusted authority")
    expected_authority = (
        trusted.tenant_id,
        trusted.source_instance_id,
        trusted.connector_installation_id,
        trusted.installation_generation,
    )
    if any(
        (
            receipt.tenant_id,
            receipt.source_instance_id,
            receipt.connector_installation_id,
            receipt.installation_generation,
        )
        != expected_authority
        for receipt in verified
    ):
        raise ValueError("Notion V3 custody receipt authority does not match")
    metadata_resource = f"{family_prefix}metadata"
    fences = tuple(
        index
        for index, receipt in enumerate(verified)
        if receipt.resource_kind == "notion_page_metadata"
        and receipt.resource_id == metadata_resource
    )
    if len(fences) < 2:
        raise ValueError("Notion V3 page family lacks two metadata fences")
    selected = verified[fences[-2] : fences[-1] + 1]
    captures = load_notion_v3_capture_receipts(selected, objects=objects)
    return prepare_notion_document_capture_from_v3(
        captures,
        authority=trusted,
        page_id=canonical_page_id,
        max_depth=max_depth,
    )


class NotionUnsupportedDocumentCapture(NotionUnsupportedCoverage):
    """Verified closed raw graph, explicitly NOT a complete supported attachment inventory."""

    def __init__(
        self,
        error: NotionUnsupportedCoverage,
        *,
        inventory: NotionDocumentCaptureInventoryV1,
        blocks: tuple[NotionResourcePageV1, ...],
        _token: object,
    ) -> None:
        if _token is not _PREPARED_DOCUMENT_CAPTURE_TOKEN:
            raise TypeError("unsupported Notion capture must be created by its verifier")
        super().__init__(error.surface, error.provider_type)
        self.inventory = inventory
        self.block_pages = blocks


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class NotionPreparedDocumentCaptureV1:
    """Process-local pages from one verified V3 document-capture window."""

    inventory: NotionDocumentCaptureInventoryV1
    attachment_inventory: NotionAttachmentInventoryV1
    _opening_metadata: NotionResourcePageV1
    _block_pages: tuple[NotionResourcePageV1, ...]
    _attachment_pages: tuple[NotionResourcePageV1, ...]
    _closing_metadata: NotionResourcePageV1
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _PREPARED_DOCUMENT_CAPTURE_TOKEN:
            raise TypeError("prepared Notion document capture must be created by its verifier")

    def document_pages(
        self,
    ) -> tuple[
        NotionResourcePageV1,
        tuple[NotionResourcePageV1, ...],
        NotionResourcePageV1,
    ]:
        return self._opening_metadata, self._block_pages, self._closing_metadata

    def attachment_pages(self) -> tuple[NotionResourcePageV1, ...]:
        return self._attachment_pages


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class NotionPreparedDataSourceRowV1:
    inventory: NotionDataSourceRowCaptureInventoryV1
    block_pages: tuple[NotionResourcePageV1, ...]
    closing_metadata: NotionResourcePageV1
    property_inventory: NotionDataSourcePropertyCaptureInventoryV1 | None
    property_capture: NotionPreparedDataSourcePropertyCaptureV1 | None
    property_pages: tuple[NotionResourcePageV1, ...]
    attachment_inventory: NotionDataSourceAttachmentInventoryV1 | None = None
    attachment_pages: tuple[NotionResourcePageV1, ...] = ()


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class NotionPreparedDataSourceWindowV1:
    """Process-local rows from one verified V3 data-source query window."""

    inventory: NotionDataSourceCaptureInventoryV1
    query: NotionPreparedDataSourceCaptureV1
    _rows: Mapping[str, NotionPreparedDataSourceRowV1]
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _PREPARED_DATA_SOURCE_CAPTURE_TOKEN:
            raise TypeError("prepared Notion data-source window must be created by its verifier")
        object.__setattr__(self, "_rows", MappingProxyType(dict(self._rows)))

    def row_capture(self, row_page_id: str) -> NotionPreparedDataSourceRowV1:
        try:
            return self._rows[canonical_notion_object_id(row_page_id)]
        except KeyError as error:
            raise ValueError("row is outside the complete Notion data-source window") from error


def prepare_notion_document_capture_from_v3(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
    *,
    authority: NotionInstallationAuthorityV1,
    page_id: str,
    max_depth: int = 32,
) -> NotionPreparedDocumentCaptureV1:
    """Reconstruct cursor metadata and verify one ordered V3 page-capture window."""
    if type(captures) is not tuple:
        raise TypeError("Notion V3 document captures must be an exact tuple")
    if len(captures) < 3:
        raise ValueError("Notion V3 document capture lacks a complete page window")

    canonical_page_id = canonical_notion_object_id(page_id)
    expected_metadata_resource = f"page/{canonical_page_id}/metadata"
    partition = captures[0][0].partition
    previous_offset = -1
    capture_ids: set[str] = set()
    pages: list[NotionResourcePageV1] = []
    next_cursor_by_resource: dict[str, str | None] = {}
    completed_resources: set[str] = set()

    for delivery, raw_response in captures:
        if delivery.partition != partition:
            raise ValueError("Notion V3 document capture must remain on one partition")
        if delivery.offset <= previous_offset:
            raise ValueError("Notion V3 document deliveries must be strictly ordered")
        previous_offset = delivery.offset
        try:
            message = deserialize_raw_capture_message(delivery.message)
        except ValueError as error:
            raise ValueError("Notion V3 document delivery message is invalid") from error
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Notion document reconstruction accepts only V3 custody")
        if message.capture_id in capture_ids:
            raise ValueError("Notion V3 document capture identity is duplicated")
        capture_ids.add(message.capture_id)
        if (
            hashlib.sha256(raw_response).hexdigest() != message.object_content_digest
            or len(raw_response) != message.object_content_length
        ):
            raise ValueError("Notion V3 document raw object failed digest verification")

        if message.resource_kind == "notion_page_metadata":
            if message.resource_id != expected_metadata_resource:
                raise ValueError("Notion V3 document metadata resource does not match")
            request_cursor = None
            next_cursor = None
            complete = True
        elif message.resource_kind == "notion_block_children":
            if message.resource_id in completed_resources:
                raise ValueError("Notion V3 document capture contains more than one page cycle")
            request_cursor = next_cursor_by_resource.get(message.resource_id)
            next_cursor, complete = _pagination(raw_response)
            next_cursor_by_resource[message.resource_id] = next_cursor
            if complete:
                completed_resources.add(message.resource_id)
        elif message.resource_kind == "notion_block_attachment":
            request_cursor = None
            next_cursor = None
            complete = True
        else:
            raise ValueError("Notion V3 document capture contains an unsupported resource")

        page = NotionResourcePageV1(
            installation_generation=message.installation_generation,
            resource_kind=message.resource_kind,
            resource_id=message.resource_id,
            request_cursor=request_cursor,
            next_cursor=next_cursor,
            complete=complete,
            raw_response=raw_response,
            raw_digest=message.object_content_digest,
        )
        pages.append(bind_notion_resource_delivery_v1(page, delivery, authority=authority))

    opening = pages[0]
    closing = pages[-1]
    middle = pages[1:-1]
    blocks = tuple(page for page in middle if page.resource_kind == "notion_block_children")
    attachments = tuple(page for page in middle if page.resource_kind == "notion_block_attachment")
    if (
        opening.resource_kind != "notion_page_metadata"
        or closing.resource_kind != "notion_page_metadata"
        or len(blocks) + len(attachments) != len(middle)
    ):
        raise ValueError("Notion V3 document capture window must be metadata-bounded")

    inventory = build_notion_document_capture_inventory_v1(
        opening,
        blocks,
        closing,
        installation_generation=authority.installation_generation,
        page_id=canonical_page_id,
        max_depth=max_depth,
    )
    try:
        attachment_inventory = build_notion_attachment_inventory_v1(
            inventory,
            blocks,
            attachments,
        )
    except NotionUnsupportedCoverage as error:
        raise NotionUnsupportedDocumentCapture(
            error,
            inventory=inventory,
            blocks=blocks,
            _token=_PREPARED_DOCUMENT_CAPTURE_TOKEN,
        ) from error
    return NotionPreparedDocumentCaptureV1(
        inventory,
        attachment_inventory,
        opening,
        blocks,
        attachments,
        closing,
        _token=_PREPARED_DOCUMENT_CAPTURE_TOKEN,
    )


@dataclass(frozen=True, slots=True)
class _NotionUnavailableRowPoint:
    row_id: str
    capture_id: str
    captured_at: datetime


@dataclass(frozen=True, slots=True)
class _NotionUnsupportedRowPoint:
    row_id: str
    error: NotionUnsupportedCoverage
    capture_id: str
    captured_at: datetime
    block_pages: tuple[NotionResourcePageV1, ...]


@dataclass(frozen=True, slots=True)
class _NotionPreparedDataSourceRows:
    query: NotionPreparedDataSourceCaptureV1
    rows: Mapping[str, NotionPreparedDataSourceRowV1]
    unavailable_points: tuple[_NotionUnavailableRowPoint, ...]
    unsupported_points: tuple[_NotionUnsupportedRowPoint, ...] = ()
    schema_coverage: tuple[NotionUnsupportedCoverage, ...] = ()


def prepare_notion_data_source_capture_from_v3(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
    *,
    authority: NotionDataSourceAuthorityV1,
    data_source_id: str,
    max_depth: int = 32,
) -> NotionPreparedDataSourceWindowV1:
    prepared = _prepare_data_source_rows_from_v3(
        captures,
        authority=authority,
        data_source_id=data_source_id,
        max_depth=max_depth,
        managed_authority=None,
    )
    return NotionPreparedDataSourceWindowV1(
        prepared.query.inventory,
        prepared.query,
        prepared.rows,
        _token=_PREPARED_DATA_SOURCE_CAPTURE_TOKEN,
    )


def _prepare_data_source_rows_from_v3(
    captures: tuple[tuple[RawDeliveryV1, bytes], ...],
    *,
    authority: NotionDataSourceAuthorityV1,
    data_source_id: str,
    max_depth: int = 32,
    managed_authority: ManagedNotionAuthorityV2 | None,
    observed_row_ids: frozenset[str] | None = None,
) -> _NotionPreparedDataSourceRows:
    """Reconstruct one complete V3 query and every returned row capture."""
    if type(captures) is not tuple:
        raise TypeError("Notion V3 data-source captures must be an exact tuple")
    if not captures:
        raise ValueError("Notion V3 data-source capture is empty")
    canonical_data_source_id = canonical_notion_object_id(data_source_id)
    expected_query = f"data_source/{canonical_data_source_id}/query"
    scope_unknown = managed_authority is not None and any(
        isinstance(
            (message := deserialize_raw_capture_message(delivery.message)), RawCaptureMessageV3
        )
        and message.resource_kind == "notion_resource_access_observation"
        and message.resource_id
        in {expected_query, f"data_source/{canonical_data_source_id}/schema"}
        for delivery, _raw in captures
    )
    partition = captures[0][0].partition
    previous_offset = -1
    capture_ids: set[str] = set()
    next_cursor_by_resource: dict[str, str | None] = {}
    completed_resources: set[str] = set()
    pages: list[NotionResourcePageV1] = []
    unavailable: dict[str, _NotionUnavailableRowPoint] = {}
    messages_by_order: dict[int, RawCaptureMessageV3] = {}
    schema_coverage: list[NotionUnsupportedCoverage] = []

    paginated_kinds = frozenset(
        {
            "notion_data_source_query",
            "notion_data_source_block_children",
            "notion_data_source_property_items",
        }
    )
    for delivery, raw_response in captures:
        if delivery.partition != partition:
            raise ValueError("Notion V3 data-source capture must remain on one partition")
        if delivery.offset <= previous_offset:
            raise ValueError("Notion V3 data-source deliveries must be strictly ordered")
        previous_offset = delivery.offset
        try:
            message = deserialize_raw_capture_message(delivery.message)
        except ValueError as error:
            raise ValueError("Notion V3 data-source delivery message is invalid") from error
        if not isinstance(message, RawCaptureMessageV3):
            raise ValueError("Notion data-source reconstruction accepts only V3 custody")
        if message.capture_id in capture_ids:
            raise ValueError("Notion V3 data-source capture identity is duplicated")
        capture_ids.add(message.capture_id)
        messages_by_order[delivery.offset] = message
        if (
            hashlib.sha256(raw_response).hexdigest() != message.object_content_digest
            or len(raw_response) != message.object_content_length
        ):
            raise ValueError("Notion V3 data-source raw object failed digest verification")
        if message.resource_kind in paginated_kinds:
            if message.resource_id in completed_resources and not scope_unknown:
                raise ValueError("Notion V3 data-source capture contains more than one page cycle")
            request_cursor = next_cursor_by_resource.get(message.resource_id)
            next_cursor, complete = _pagination(raw_response)
            next_cursor_by_resource[message.resource_id] = next_cursor
            if complete:
                completed_resources.add(message.resource_id)
        elif (
            message.resource_kind == "notion_resource_access_observation"
            and managed_authority is not None
        ):
            fact = NotionAccessObservationV1.model_validate_json(raw_response, strict=True)
            if (
                fact.resource_id != message.resource_id
                or fact.requested_resource_kind != notion_resource_kind_v1(message.resource_id)
            ):
                raise ValueError("Notion managed access fact differs from its requested resource")
            request_cursor = None
            next_cursor = None
            complete = True
        elif message.resource_kind == "notion_data_source_block_attachment":
            parts = message.resource_id.split("/")
            if (
                len(parts) != 6
                or parts[:3] != ["data_source", canonical_data_source_id, "page"]
                or parts[4] != "attachment"
            ):
                raise ValueError("Notion row attachment resource identity is malformed")
            request_cursor = next_cursor = None
            complete = True
        elif message.resource_kind == "notion_data_source_schema":
            if message.resource_id != f"data_source/{canonical_data_source_id}/schema":
                raise ValueError("Notion V3 data-source schema has a different resource identity")
            _validate_data_source_schema(raw_response, canonical_data_source_id)
            if managed_authority is not None:
                try:
                    validate_notion_property_declarations_v1(_decode(raw_response)["properties"])
                except NotionUnsupportedCoverage as error:
                    schema_coverage.append(error)
            request_cursor = None
            next_cursor = None
            complete = True
        elif (
            message.resource_kind == "notion_data_source_parent_observation"
            and managed_authority is not None
        ) or message.resource_kind == "notion_data_source_page_metadata":
            request_cursor = None
            next_cursor = None
            complete = True
        else:
            raise ValueError("Notion V3 data-source capture contains an unsupported resource")
        page = NotionResourcePageV1(
            installation_generation=message.installation_generation,
            resource_kind=message.resource_kind,
            resource_id=message.resource_id,
            request_cursor=request_cursor,
            next_cursor=next_cursor,
            complete=complete,
            raw_response=raw_response,
            raw_digest=message.object_content_digest,
        )
        pages.append(
            bind_notion_data_source_resource_delivery_v1(page, delivery, authority=authority)
        )

    if scope_unknown:
        for page in pages:
            if page.resource_kind in {
                "notion_data_source_page_metadata",
                "notion_data_source_parent_observation",
                "notion_data_source_block_children",
                "notion_data_source_property_items",
                "notion_data_source_block_attachment",
            }:
                _validate_managed_row_transport(
                    page,
                    _data_source_row_id(page.resource_id, canonical_data_source_id),
                    canonical_data_source_id,
                )
            elif page.resource_kind == "notion_data_source_query":
                for row in json.loads(page.raw_response)["results"]:
                    _row(row, canonical_data_source_id)
        raise NotionCaptureWindowChanged(
            "Notion data-source access became unknown inside its capture window"
        )
    query_pages = tuple(
        page
        for page in pages
        if page.resource_id == expected_query and page.resource_kind == "notion_data_source_query"
    )
    prepared_query = prepare_notion_data_source_capture_v1(
        query_pages,
        authority=authority,
        data_source_id=canonical_data_source_id,
    )
    metadata_by_row: dict[str, NotionResourcePageV1] = {}
    blocks_by_row: dict[str, list[NotionResourcePageV1]] = {}
    properties_by_row: dict[str, list[NotionResourcePageV1]] = {}
    attachments_by_row: dict[str, list[NotionResourcePageV1]] = {}
    for page in pages:
        if page.resource_kind == "notion_resource_access_observation":
            if page.resource_id in {
                expected_query,
                f"data_source/{canonical_data_source_id}/schema",
            }:
                raise NotionCaptureWindowChanged(
                    "Notion data-source access became unknown inside its capture window"
                )
            row_id = _data_source_row_id(page.resource_id, canonical_data_source_id)
            message = messages_by_order[cast(int, page.delivery_order)]
            unavailable[row_id] = _NotionUnavailableRowPoint(
                row_id, message.capture_id, message.captured_at
            )
            continue
        if page.resource_id == expected_query or page.resource_kind == "notion_data_source_schema":
            continue
        row_id = _data_source_row_id(page.resource_id, canonical_data_source_id)
        if managed_authority is not None:
            _validate_managed_row_transport(page, row_id, canonical_data_source_id)
            if page.resource_kind in {
                "notion_data_source_page_metadata",
                "notion_data_source_parent_observation",
            }:
                metadata = _decode(page.raw_response)
                if (
                    page.resource_kind == "notion_data_source_parent_observation"
                    or metadata["archived"]
                    or metadata["in_trash"]
                ):
                    message = messages_by_order[cast(int, page.delivery_order)]
                    unavailable[row_id] = _NotionUnavailableRowPoint(
                        row_id, message.capture_id, message.captured_at
                    )
        if page.resource_kind in {
            "notion_data_source_page_metadata",
            "notion_data_source_parent_observation",
        }:
            if row_id in metadata_by_row:
                raise ValueError("Notion V3 data-source row closing metadata is duplicated")
            metadata_by_row[row_id] = page
        elif page.resource_kind == "notion_data_source_block_children":
            blocks_by_row.setdefault(row_id, []).append(page)
        elif page.resource_kind == "notion_data_source_block_attachment":
            attachments_by_row.setdefault(row_id, []).append(page)
        else:
            properties_by_row.setdefault(row_id, []).append(page)
    expected_rows = set(prepared_query.inventory.row_page_ids)
    if observed_row_ids is not None:
        if managed_authority is None or len(observed_row_ids) != 1:
            raise ValueError("Notion row observation requires one managed row")
        if not observed_row_ids <= expected_rows:
            raise NotionCaptureWindowChanged(
                "Notion row is absent from current complete membership"
            )
    supplied_rows = (
        set(metadata_by_row) | set(blocks_by_row) | set(properties_by_row) | set(attachments_by_row)
    )
    if managed_authority is not None:
        if len(expected_rows) > managed_authority.maximum_rows_per_data_source:
            raise ValueError("Notion complete query exceeds its reviewed row bound")
        for row_id in sorted(expected_rows):
            opening, order = prepared_query.opening_row(row_id)
            if (
                type(opening.get("archived")) is not bool
                or type(opening.get("in_trash")) is not bool
            ):
                raise ValueError("Notion query row lifecycle flags are malformed")
            if opening.get("archived") is True or opening.get("in_trash") is True:
                message = messages_by_order[order]
                unavailable[row_id] = _NotionUnavailableRowPoint(
                    row_id, message.capture_id, message.captured_at
                )
        # Outside-inventory child resources remain durable; verified query membership alone
        # owns positive row coverage. Every excluded capture was validated above, never rewritten.
        if observed_row_ids is not None:
            unavailable = {
                key: point for key, point in unavailable.items() if key in observed_row_ids
            }
        available_rows = (expected_rows if observed_row_ids is None else observed_row_ids) - set(
            unavailable
        )
    else:
        available_rows = expected_rows
        if supplied_rows - expected_rows:
            raise ValueError("Notion V3 row is outside the complete data-source inventory")
    if not available_rows <= set(metadata_by_row):
        raise ValueError("Notion V3 data-source row closing metadata is incomplete")

    rows: dict[str, NotionPreparedDataSourceRowV1] = {}
    unsupported_points: list[_NotionUnsupportedRowPoint] = []
    for row_id in sorted(available_rows):
        block_pages = tuple(blocks_by_row.get(row_id, ()))
        closing = metadata_by_row[row_id]
        inventory = build_notion_data_source_row_capture_inventory_v1(
            prepared_query.inventory,
            prepared_query,
            block_pages,
            closing,
            authority=authority,
            row_page_id=row_id,
            max_depth=max_depth,
        )
        coverage_error: NotionUnsupportedCoverage | None = None
        attachment_pages = tuple(attachments_by_row.get(row_id, ()))
        attachment_inventory = None
        if attachment_pages or any(
            any(
                type(block) is dict and block.get("type") == "file"
                for block in cast(list[object], _decode(page.raw_response)["results"])
            )
            for page in block_pages
        ):
            try:
                attachment_inventory = build_notion_data_source_attachment_inventory_v1(
                    inventory, block_pages, attachment_pages
                )
            except NotionUnsupportedCoverage as error:
                coverage_error = error
        property_pages = tuple(properties_by_row.get(row_id, ()))
        opening, _opening_order = prepared_query.opening_row(row_id)
        property_inventory: NotionDataSourcePropertyCaptureInventoryV1 | None = None
        property_capture: NotionPreparedDataSourcePropertyCaptureV1 | None = None
        if _has_paginated_properties(opening):
            property_inventory = build_notion_data_source_property_capture_inventory_v1(
                prepared_query.inventory,
                prepared_query,
                property_pages,
                closing,
                authority=authority,
                row_page_id=row_id,
            )
            try:
                property_capture = prepare_notion_data_source_property_capture_v1(
                    property_inventory,
                    prepared_query.inventory,
                    prepared_query,
                    property_pages,
                    closing,
                    authority=authority,
                )
            except NotionUnsupportedCoverage as error:
                if managed_authority is None:
                    raise
                coverage_error = coverage_error or error
        elif property_pages:
            raise ValueError("Notion V3 row has undeclared property-item custody")
        if coverage_error is not None:
            if managed_authority is None:
                raise coverage_error
            message = messages_by_order[cast(int, closing.delivery_order)]
            unsupported_points.append(
                _NotionUnsupportedRowPoint(
                    row_id, coverage_error, message.capture_id, message.captured_at, block_pages
                )
            )
            continue
        rows[row_id] = NotionPreparedDataSourceRowV1(
            inventory,
            block_pages,
            closing,
            property_inventory,
            property_capture,
            property_pages,
            attachment_inventory,
            attachment_pages,
        )
    return _NotionPreparedDataSourceRows(
        prepared_query,
        MappingProxyType(rows),
        tuple(unavailable[key] for key in sorted(unavailable)),
        tuple(unsupported_points),
        tuple(schema_coverage),
    )


def _validate_managed_row_transport(
    page: NotionResourcePageV1, row_id: str, data_source_id: str
) -> None:
    if page.resource_kind in {
        "notion_data_source_page_metadata",
        "notion_data_source_parent_observation",
    }:
        payload = _decode(page.raw_response)
        if (
            type(payload) is not dict
            or payload.get("object") != "page"
            or type(payload.get("id")) is not str
            or canonical_notion_object_id(cast(str, payload["id"])) != row_id
            or type(payload.get("archived")) is not bool
            or type(payload.get("in_trash")) is not bool
        ):
            raise ValueError("Notion managed row metadata identity or parent is malformed")
        try:
            changed = notion_row_parent_changed_v1(payload, data_source_id)
        except NotionAcquisitionError as error:
            raise ValueError("Notion managed row parent is malformed") from error
        if changed != (page.resource_kind == "notion_data_source_parent_observation"):
            raise ValueError("Notion managed row metadata identity or parent is malformed")
        return
    if page.resource_kind == "notion_data_source_block_attachment":
        parts = page.resource_id.split("/")
        if (
            len(parts) != 6
            or parts[:4] != ["data_source", data_source_id, "page", row_id]
            or parts[4] != "attachment"
        ):
            raise ValueError("Notion row attachment transport identity is malformed")
        canonical_notion_object_id(parts[5])
        return  # Exact binary SHA/length and typed custody were verified before this branch.
    if page.resource_kind == "notion_data_source_property_items":
        _ds, _row_id, property_type, property_id = _property_resource(page.resource_id)
        _validate_property_page(page.raw_response, property_id, property_type)
        return
    _pagination(page.raw_response)  # Validates bounded list shape and duplicate JSON fields.
    payload = json.loads(page.raw_response)
    for item in payload["results"]:
        if type(item) is not dict:
            raise ValueError("Notion managed child response has a malformed item")
        if page.resource_kind == "notion_data_source_block_children":
            if (
                item.get("object") != "block"
                or type(item.get("id")) is not str
                or type(item.get("type")) is not str
                or type(item.get("has_children")) is not bool
            ):
                raise ValueError("Notion managed block response is malformed")
            _identifier(item.get("id"), "block ID")
        else:
            raise ValueError("Notion managed child response has an unsupported kind")


def _data_source_row_id(resource_id: str, data_source_id: str) -> str:
    parts = resource_id.split("/")
    if (
        len(parts) < 5
        or parts[0] != "data_source"
        or parts[1] != data_source_id
        or parts[2] != "page"
    ):
        raise ValueError("Notion V3 data-source row resource is malformed")
    return canonical_notion_object_id(parts[3])


def _has_paginated_properties(row: dict[str, object]) -> bool:
    properties = row.get("properties")
    if type(properties) is not dict:
        raise ValueError("Notion V3 row properties are malformed")
    return any(
        type(value) is dict
        and value.get("type") in {"people", "relation", "rich_text", "rollup", "title"}
        for value in properties.values()
    )


def _validate_data_source_schema(raw_response: bytes, data_source_id: str) -> None:
    def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Notion V3 schema contains duplicate fields")
            result[key] = value
        return result

    try:
        payload = json.loads(raw_response, object_pairs_hook=unique_fields)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Notion V3 schema is invalid UTF-8 JSON") from error
    if (
        type(payload) is not dict
        or payload.get("object") != "data_source"
        or type(payload.get("id")) is not str
        or canonical_notion_object_id(payload["id"]) != data_source_id
        or type(payload.get("properties")) is not dict
    ):
        raise ValueError("Notion V3 schema does not match its selected data source")


def _pagination(raw_response: bytes) -> tuple[str | None, bool]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        payload = json.loads(raw_response, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("Notion V3 block page is invalid UTF-8 JSON") from error
    if type(payload) is not dict or payload.get("object") != "list":
        raise ValueError("Notion V3 block page is malformed")
    if type(payload.get("results")) is not list or type(payload.get("has_more")) is not bool:
        raise ValueError("Notion V3 block page is malformed")
    has_more = payload["has_more"]
    next_cursor = payload.get("next_cursor")
    if has_more:
        if type(next_cursor) is not str or not next_cursor.strip() or len(next_cursor) > 4096:
            raise ValueError("Notion V3 block page cursor is malformed")
        return next_cursor, False
    if next_cursor is not None:
        raise ValueError("Notion V3 terminal block page cursor is malformed")
    return None, True


__all__ = [
    "NotionPreparedDataSourceRowV1",
    "NotionPreparedDataSourceWindowV1",
    "NotionPreparedDocumentCaptureV1",
    "load_notion_v3_capture_receipts",
    "prepare_notion_data_source_capture_from_v3",
    "prepare_notion_document_capture_from_v3",
    "prepare_notion_document_capture_from_v3_receipts",
]
