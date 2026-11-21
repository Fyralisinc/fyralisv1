from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import InitVar, dataclass
from datetime import UTC, datetime
from itertools import pairwise
from types import MappingProxyType
from typing import Annotated, Literal, cast

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.runtime import (
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.foundation import Contract

from .coverage import NotionUnsupportedCoverage
from .governed import NotionResourcePageV1
from .inventory import NotionCaptureWindowChanged, notion_metadata_comparison_bytes_v1
from .rich_values import (
    notion_file_column_value_v1,
    notion_relation_reference_v1,
    notion_rollup_item_v1,
    notion_rollup_value_v1,
)
from .types import NotionDataSourceAuthorityV1, canonical_notion_object_id

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NotionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
NotionPropertyId = Annotated[
    str, Field(min_length=1, max_length=256, pattern=r"^(?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2})+$")
]
NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PaginatedPropertyType = Literal["people", "relation", "rich_text", "rollup", "title"]
_PAGINATED_PROPERTY_TYPES = frozenset({"people", "relation", "rich_text", "rollup", "title"})


class NotionDataSourceCaptureInventoryV1(Contract):
    schema_version: Literal["notion-data-source-capture-inventory-v1"] = (
        "notion-data-source-capture-inventory-v1"
    )
    installation_generation: int = Field(ge=1)
    data_source_id: NotionId
    complete: Literal[True] = True
    capture_authority_digest: Sha256Hex
    delivery_partition: int = Field(ge=0)
    query_page_digests: Annotated[tuple[tuple[str, int, Sha256Hex], ...], Field(min_length=1)]
    row_page_ids: tuple[NotionId, ...]
    inventory_digest: Sha256Hex

    @field_validator("query_page_digests")
    @classmethod
    def query_pages_are_unique(
        cls, values: tuple[tuple[str, int, str], ...]
    ) -> tuple[tuple[str, int, str], ...]:
        cursors = [value[0] for value in values]
        orders = [value[1] for value in values]
        if (
            not values
            or values[0][0] != ""
            or orders != sorted(orders)
            or len(cursors) != len(set(cursors))
            or len(orders) != len(set(orders))
        ):
            raise ValueError("Notion data-source query pages must be unique")
        return values

    @field_validator("row_page_ids")
    @classmethod
    def rows_are_unique_and_sorted(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Notion data-source rows must be unique and sorted")
        return values

    @model_validator(mode="after")
    def digest_is_valid(self) -> NotionDataSourceCaptureInventoryV1:
        if self.inventory_digest != _digest(self, "inventory_digest"):
            raise ValueError("Notion data-source inventory digest does not match its content")
        return self


class NotionDataSourceRowCaptureInventoryV1(Contract):
    schema_version: Literal["notion-data-source-row-capture-inventory-v1"] = (
        "notion-data-source-row-capture-inventory-v1"
    )
    installation_generation: int = Field(ge=1)
    data_source_id: NotionId
    row_page_id: NotionId
    revision_key: NonBlank
    max_depth: Annotated[int, Field(ge=1, le=100)]
    complete: Literal[True] = True
    data_source_inventory_digest: Sha256Hex
    capture_authority_digest: Sha256Hex
    delivery_partition: int = Field(ge=0)
    opening_query_delivery_order: int = Field(ge=0)
    query_terminal_delivery_order: int = Field(ge=0)
    opening_row_digest: Sha256Hex
    closing_metadata_delivery_order: int = Field(ge=0)
    closing_metadata_digest: Sha256Hex
    block_topology: tuple[tuple[NotionId, str, int], ...]
    block_page_digests: Annotated[
        tuple[tuple[NonBlank, str, int, Sha256Hex], ...], Field(min_length=1)
    ]
    inventory_digest: Sha256Hex

    @field_validator("block_topology")
    @classmethod
    def topology_is_unique_and_sorted(
        cls, values: tuple[tuple[str, str, int], ...]
    ) -> tuple[tuple[str, str, int], ...]:
        if tuple(sorted(values)) != values:
            raise ValueError("Notion row topology must be sorted")
        identifiers = [value[0] for value in values]
        if len(identifiers) != len(set(identifiers)) or any(depth < 1 for _, _, depth in values):
            raise ValueError("Notion row topology must have unique positive-depth blocks")
        return values

    @field_validator("block_page_digests")
    @classmethod
    def block_pages_are_unique_and_sorted(
        cls, values: tuple[tuple[str, str, int, str], ...]
    ) -> tuple[tuple[str, str, int, str], ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Notion row block pages must be unique and sorted")
        return values

    @model_validator(mode="after")
    def content_is_valid(self) -> NotionDataSourceRowCaptureInventoryV1:
        parsed = _instant(self.revision_key, "revision")
        if parsed.isoformat(timespec="microseconds") != self.revision_key:
            raise ValueError("Notion row revision must use canonical UTC microseconds")
        orders = [value[2] for value in self.block_page_digests]
        if (
            self.opening_query_delivery_order > self.query_terminal_delivery_order
            or self.query_terminal_delivery_order >= self.closing_metadata_delivery_order
            or len(orders) != len(set(orders))
            or any(
                order <= self.query_terminal_delivery_order
                or order >= self.closing_metadata_delivery_order
                for order in orders
            )
        ):
            raise ValueError("Notion row inventory delivery order is inconsistent")
        depths = {block_id: depth for block_id, _, depth in self.block_topology}
        if any(depth > self.max_depth for depth in depths.values()):
            raise ValueError("Notion row topology exceeds its depth bound")
        for _block_id, parent_id, depth in self.block_topology:
            if depth == 1:
                if parent_id:
                    raise ValueError("Notion row root block cannot have a block parent")
            elif depths.get(parent_id) != depth - 1:
                raise ValueError("Notion row parent topology is inconsistent")
        if self.inventory_digest != _digest(self, "inventory_digest"):
            raise ValueError("Notion row inventory digest does not match its content")
        return self


class NotionDataSourcePropertyCaptureInventoryV1(Contract):
    schema_version: Literal["notion-data-source-property-capture-inventory-v1"] = (
        "notion-data-source-property-capture-inventory-v1"
    )
    installation_generation: int = Field(ge=1)
    data_source_id: NotionId
    row_page_id: NotionId
    revision_key: NonBlank
    complete: Literal[True] = True
    data_source_inventory_digest: Sha256Hex
    capture_authority_digest: Sha256Hex
    delivery_partition: int = Field(ge=0)
    opening_query_delivery_order: int = Field(ge=0)
    query_terminal_delivery_order: int = Field(ge=0)
    opening_row_digest: Sha256Hex
    closing_metadata_delivery_order: int = Field(ge=0)
    closing_metadata_digest: Sha256Hex
    property_declarations: Annotated[
        tuple[tuple[NotionPropertyId, PaginatedPropertyType], ...], Field(min_length=1)
    ]
    property_page_digests: Annotated[
        tuple[tuple[NotionPropertyId, PaginatedPropertyType, int, str, int, Sha256Hex], ...],
        Field(min_length=1),
    ]
    inventory_digest: Sha256Hex

    @model_validator(mode="after")
    def content_is_valid(self) -> NotionDataSourcePropertyCaptureInventoryV1:
        if tuple(sorted(self.property_declarations)) != self.property_declarations:
            raise ValueError("Notion row property declarations must be sorted")
        declared_ids = [value[0] for value in self.property_declarations]
        if len(declared_ids) != len(set(declared_ids)):
            raise ValueError("Notion row property declarations must be unique")
        if tuple(sorted(self.property_page_digests)) != self.property_page_digests:
            raise ValueError("Notion row property pages must be sorted")
        orders = [value[4] for value in self.property_page_digests]
        if (
            self.opening_query_delivery_order > self.query_terminal_delivery_order
            or self.query_terminal_delivery_order >= self.closing_metadata_delivery_order
            or len(orders) != len(set(orders))
            or any(
                order <= self.query_terminal_delivery_order
                or order >= self.closing_metadata_delivery_order
                for order in orders
            )
        ):
            raise ValueError("Notion row property inventory delivery order is inconsistent")
        paged = {(value[0], value[1]) for value in self.property_page_digests}
        if paged != set(self.property_declarations):
            raise ValueError("Notion row property pages do not match declarations")
        chains: dict[tuple[str, str], list[tuple[int, str, int]]] = {}
        for (
            property_id,
            property_type,
            index,
            cursor,
            order,
            _digest_value,
        ) in self.property_page_digests:
            chains.setdefault((property_id, property_type), []).append((index, cursor, order))
        if any(
            [value[0] for value in values] != list(range(len(values))) for values in chains.values()
        ):
            raise ValueError("Notion row property page chain positions are inconsistent")
        if any(
            values[0][1] != "" or len({value[1] for value in values}) != len(values)
            for values in chains.values()
        ):
            raise ValueError("Notion row property page cursors are inconsistent")
        if any(
            any(current[2] >= following[2] for current, following in pairwise(values))
            for values in chains.values()
        ):
            raise ValueError("Notion row property page delivery order is inconsistent")
        if (
            _instant(self.revision_key, "revision").isoformat(timespec="microseconds")
            != self.revision_key
        ):
            raise ValueError("Notion row revision must use canonical UTC microseconds")
        if self.inventory_digest != _digest(self, "inventory_digest"):
            raise ValueError("Notion row property inventory digest does not match its content")
        return self


_PREPARED_CAPTURE_TOKEN = object()
_PREPARED_PROPERTY_CAPTURE_TOKEN = object()


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class NotionPreparedDataSourceCaptureV1:
    """Process-local result of verifying one complete data-source query custody chain."""

    inventory: NotionDataSourceCaptureInventoryV1
    _rows: Mapping[str, tuple[bytes, int]]
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _PREPARED_CAPTURE_TOKEN:
            raise TypeError("prepared Notion data-source capture must be created by its verifier")
        object.__setattr__(self, "_rows", MappingProxyType(dict(self._rows)))

    def opening_row(self, row_page_id: str) -> tuple[dict[str, object], int]:
        try:
            raw, delivery_order = self._rows[row_page_id]
        except KeyError as error:
            raise ValueError("Notion row is outside the complete data-source inventory") from error
        return _decode(raw), delivery_order


@dataclass(frozen=True, slots=True, repr=False, eq=False)
class NotionPreparedDataSourcePropertyCaptureV1:
    """Process-local stable values from one verified property-capture inventory."""

    inventory: NotionDataSourcePropertyCaptureInventoryV1
    _values: Mapping[tuple[str, str], bytes]
    _token: InitVar[object]

    def __post_init__(self, _token: object) -> None:
        if _token is not _PREPARED_PROPERTY_CAPTURE_TOKEN:
            raise TypeError("prepared Notion property capture must be created by its verifier")
        object.__setattr__(self, "_values", MappingProxyType(dict(self._values)))

    def property_value(self, property_id: str, property_type: str) -> tuple[dict[str, object], ...]:
        try:
            raw = self._values[(property_id, property_type)]
        except KeyError as error:
            raise ValueError(
                "Notion property is outside the verified property inventory"
            ) from error
        value = json.loads(raw, object_pairs_hook=_reject_duplicates)
        if type(value) is not list or any(type(item) is not dict for item in value):
            raise AssertionError("verified Notion property value is internally malformed")
        return tuple(cast(dict[str, object], item) for item in value)


def bind_notion_data_source_resource_delivery_v1(
    page: NotionResourcePageV1,
    delivery: RawDeliveryV1,
    *,
    authority: NotionDataSourceAuthorityV1,
) -> NotionResourcePageV1:
    if (
        page.delivery_partition is not None
        or page.delivery_order is not None
        or page.delivery_authority_digest is not None
    ):
        raise ValueError("Notion data-source resource page is already bound")
    if delivery.stream_name != "fyralis.v1.raw.notion":
        raise ValueError("Notion data-source delivery stream does not match")
    try:
        message = deserialize_raw_capture_message(delivery.message)
    except ValueError as error:
        raise ValueError("Notion data-source delivery message is invalid") from error
    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)):
        raise ValueError("Notion data-source delivery message is invalid")
    if (
        message.tenant_id != authority.tenant_id
        or message.source_instance_id != authority.source_instance_id
        or message.connector_installation_id != authority.connector_installation_id
        or message.installation_generation != authority.installation_generation
        or message.stream_name != delivery.stream_name
        or message.ingress_kind != "notion_poll"
        or message.installation_generation != page.installation_generation
        or message.resource_kind != page.resource_kind
        or message.resource_id != page.resource_id
        or message.object_content_digest != page.raw_digest
        or message.object_content_length != len(page.raw_response)
    ):
        raise ValueError("Notion data-source delivery does not match its captured page")
    data_source_id, _row_id, _depth, _block_id = _resource(page.resource_id)
    if data_source_id not in {
        selected.data_source_id for selected in authority.selected_data_sources
    }:
        raise ValueError("Notion resource delivery is outside trusted data-source authority")
    return page.model_copy(
        update={
            "delivery_partition": delivery.partition,
            "delivery_order": delivery.offset,
            "delivery_authority_digest": _authority_digest(authority),
        }
    )


def prepare_notion_data_source_capture_v1(
    query_pages: tuple[NotionResourcePageV1, ...],
    *,
    authority: NotionDataSourceAuthorityV1,
    data_source_id: str,
) -> NotionPreparedDataSourceCaptureV1:
    if type(query_pages) is not tuple:
        raise TypeError("Notion data-source query pages must be an exact tuple")
    trusted = _trusted(authority, data_source_id)
    canonical_id = canonical_notion_object_id(data_source_id)
    resource_id = f"data_source/{canonical_id}/query"
    chain = _complete_chain(list(query_pages), resource_kind="notion_data_source_query")
    expected_digest = _authority_digest(trusted)
    partition: int | None = None
    page_digests: list[tuple[str, int, str]] = []
    rows: set[str] = set()
    row_records: dict[str, tuple[bytes, int]] = {}
    for page in chain:
        if (
            page.installation_generation != trusted.installation_generation
            or page.resource_id != resource_id
            or page.delivery_authority_digest != expected_digest
            or page.delivery_partition is None
            or page.delivery_order is None
            or hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest
        ):
            raise ValueError("Notion data-source query custody is inconsistent")
        if partition is None:
            partition = page.delivery_partition
        elif page.delivery_partition != partition:
            raise ValueError("Notion data-source query spans delivery partitions")
        payload = _decode(page.raw_response)
        results = payload.get("results")
        assert isinstance(results, list)
        for raw in results:
            row = _row(raw, canonical_id)
            row_id = _identifier(row.get("id"), "row page ID")
            if row_id in rows:
                raise ValueError("Notion data-source query duplicated a row")
            rows.add(row_id)
            row_records[row_id] = (_canonical(row), page.delivery_order)
        page_digests.append((page.request_cursor or "", page.delivery_order, page.raw_digest))
    assert partition is not None
    values = {
        "schema_version": "notion-data-source-capture-inventory-v1",
        "installation_generation": trusted.installation_generation,
        "data_source_id": canonical_id,
        "complete": True,
        "capture_authority_digest": expected_digest,
        "delivery_partition": partition,
        "query_page_digests": tuple(page_digests),
        "row_page_ids": tuple(sorted(rows)),
    }
    inventory = NotionDataSourceCaptureInventoryV1(
        installation_generation=trusted.installation_generation,
        data_source_id=canonical_id,
        capture_authority_digest=expected_digest,
        delivery_partition=partition,
        query_page_digests=tuple(page_digests),
        row_page_ids=tuple(sorted(rows)),
        inventory_digest=hashlib.sha256(_canonical(values)).hexdigest(),
    )
    return NotionPreparedDataSourceCaptureV1(
        inventory,
        row_records,
        _token=_PREPARED_CAPTURE_TOKEN,
    )


def build_notion_data_source_capture_inventory_v1(
    query_pages: tuple[NotionResourcePageV1, ...],
    *,
    authority: NotionDataSourceAuthorityV1,
    data_source_id: str,
) -> NotionDataSourceCaptureInventoryV1:
    return prepare_notion_data_source_capture_v1(
        query_pages,
        authority=authority,
        data_source_id=data_source_id,
    ).inventory


def build_notion_data_source_row_capture_inventory_v1(
    data_source_inventory: NotionDataSourceCaptureInventoryV1,
    query_pages: tuple[NotionResourcePageV1, ...] | NotionPreparedDataSourceCaptureV1,
    block_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    authority: NotionDataSourceAuthorityV1,
    row_page_id: str,
    max_depth: int = 32,
) -> NotionDataSourceRowCaptureInventoryV1:
    if (
        type(query_pages) not in (tuple, NotionPreparedDataSourceCaptureV1)
        or type(block_pages) is not tuple
    ):
        raise TypeError("Notion row inventory pages must be exact tuples")
    supplied_prepared = (
        query_pages if type(query_pages) is NotionPreparedDataSourceCaptureV1 else None
    )
    if supplied_prepared is not None:
        if data_source_inventory is not supplied_prepared.inventory:
            raise ValueError("prepared Notion custody requires its exact verified inventory")
        verified = supplied_prepared.inventory
    else:
        verified = NotionDataSourceCaptureInventoryV1.model_validate(
            data_source_inventory.model_dump(mode="python"), strict=True
        )
    trusted = _trusted(authority, verified.data_source_id)
    prepared: NotionPreparedDataSourceCaptureV1
    if supplied_prepared is None:
        query_page_tuple = cast(tuple[NotionResourcePageV1, ...], query_pages)
        prepared = prepare_notion_data_source_capture_v1(
            query_page_tuple, authority=trusted, data_source_id=verified.data_source_id
        )
    else:
        prepared = supplied_prepared
        if (
            verified.installation_generation != trusted.installation_generation
            or verified.capture_authority_digest != _authority_digest(trusted)
        ):
            raise ValueError("Notion data-source inventory does not match supplied query custody")
    if supplied_prepared is None and prepared.inventory != verified:
        raise ValueError("Notion data-source inventory does not match supplied query custody")
    canonical_row_id = canonical_notion_object_id(row_page_id)
    if not 1 <= max_depth <= 100:
        raise ValueError("Notion row is outside the complete data-source inventory")
    opening, opening_delivery_order = prepared.opening_row(canonical_row_id)
    if opening.get("archived") is not False or opening.get("in_trash") is not False:
        raise ValueError("Notion row inventory cannot complete an archived or trashed row")
    expected_metadata = f"data_source/{verified.data_source_id}/page/{canonical_row_id}/metadata"
    if (
        closing_metadata.installation_generation != trusted.installation_generation
        or closing_metadata.resource_kind != "notion_data_source_page_metadata"
        or closing_metadata.resource_id != expected_metadata
        or closing_metadata.request_cursor is not None
        or closing_metadata.next_cursor is not None
        or not closing_metadata.complete
        or closing_metadata.delivery_authority_digest != verified.capture_authority_digest
        or closing_metadata.delivery_partition != verified.delivery_partition
        or closing_metadata.delivery_order is None
        or hashlib.sha256(closing_metadata.raw_response).hexdigest() != closing_metadata.raw_digest
    ):
        raise ValueError("Notion row closing metadata custody is inconsistent")
    closing = _decode(closing_metadata.raw_response)
    _row(closing, verified.data_source_id)
    if _identifier(closing.get("id"), "row page ID") != canonical_row_id:
        raise ValueError("Notion row closing metadata identity does not match")
    opening_semantics = _row_metadata_comparison_bytes_v2(opening)
    closing_semantics = _row_metadata_comparison_bytes_v2(closing)
    opening_revision = _revision(opening)
    if _revision(closing) != opening_revision:
        raise NotionCaptureWindowChanged("Notion row revision changed during capture")
    if opening_semantics != closing_semantics:
        raise ValueError("Notion same-revision row conflict")

    query_orders = [value[1] for value in verified.query_page_digests]
    query_terminal_order = max(query_orders)
    assert closing_metadata.delivery_order is not None
    if closing_metadata.delivery_order <= query_terminal_order:
        raise ValueError("Notion row closing metadata delivery order is invalid")

    grouped: dict[str, list[NotionResourcePageV1]] = {}
    for page in block_pages:
        data_source_id, parsed_row_id, _depth, _block_id = _resource(page.resource_id)
        if data_source_id != verified.data_source_id or parsed_row_id != canonical_row_id:
            raise ValueError("Notion row inventory contains an unrelated block resource")
        if (
            page.installation_generation != trusted.installation_generation
            or page.resource_kind != "notion_data_source_block_children"
            or page.delivery_authority_digest != verified.capture_authority_digest
            or page.delivery_partition != verified.delivery_partition
            or page.delivery_order is None
            or page.delivery_order <= query_terminal_order
            or page.delivery_order >= closing_metadata.delivery_order
            or hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest
        ):
            raise ValueError("Notion row block delivery order or custody is inconsistent")
        grouped.setdefault(page.resource_id, []).append(page)

    root = (
        f"data_source/{verified.data_source_id}/page/{canonical_row_id}"
        f"/depth/1/block/{canonical_row_id}"
    )
    pending = [root]
    consumed: set[str] = set()
    topology: list[tuple[str, str, int]] = []
    block_ids: set[str] = set()
    page_digests: list[tuple[str, str, int, str]] = []
    while pending:
        resource_id = pending.pop(0)
        _data_source_id, _row_id, depth, parent_block_id = _resource(resource_id)
        assert depth is not None and parent_block_id is not None
        chain = _complete_chain(
            grouped.get(resource_id), resource_kind="notion_data_source_block_children"
        )
        consumed.add(resource_id)
        for page in chain:
            assert page.delivery_order is not None
            page_digests.append(
                (resource_id, page.request_cursor or "", page.delivery_order, page.raw_digest)
            )
            payload = _decode(page.raw_response)
            results = payload.get("results")
            assert isinstance(results, list)
            for raw in results:
                if type(raw) is not dict:
                    raise ValueError("Notion row block is malformed")
                block_id = _identifier(raw.get("id"), "block ID")
                if block_id in block_ids:
                    raise ValueError("Notion row block identity is duplicated")
                block_ids.add(block_id)
                topology.append((block_id, "" if depth == 1 else parent_block_id, depth))
                if type(raw.get("has_children")) is not bool:
                    raise ValueError("Notion row child marker is malformed")
                if raw.get("has_children") is True:
                    if depth >= max_depth:
                        raise ValueError("Notion row block depth bound exceeded")
                    pending.append(
                        f"data_source/{verified.data_source_id}/page/{canonical_row_id}"
                        f"/depth/{depth + 1}/block/{block_id}"
                    )
    if set(grouped) != consumed:
        raise ValueError("Notion row inventory contains an unrelated block resource")
    values = {
        "schema_version": "notion-data-source-row-capture-inventory-v1",
        "installation_generation": trusted.installation_generation,
        "data_source_id": verified.data_source_id,
        "row_page_id": canonical_row_id,
        "revision_key": opening_revision,
        "max_depth": max_depth,
        "complete": True,
        "data_source_inventory_digest": verified.inventory_digest,
        "capture_authority_digest": verified.capture_authority_digest,
        "delivery_partition": verified.delivery_partition,
        "opening_query_delivery_order": opening_delivery_order,
        "query_terminal_delivery_order": query_terminal_order,
        "opening_row_digest": hashlib.sha256(_canonical(opening)).hexdigest(),
        "closing_metadata_delivery_order": closing_metadata.delivery_order,
        "closing_metadata_digest": closing_metadata.raw_digest,
        "block_topology": tuple(sorted(topology)),
        "block_page_digests": tuple(sorted(page_digests)),
    }
    return NotionDataSourceRowCaptureInventoryV1(
        installation_generation=trusted.installation_generation,
        data_source_id=verified.data_source_id,
        row_page_id=canonical_row_id,
        revision_key=opening_revision,
        max_depth=max_depth,
        data_source_inventory_digest=verified.inventory_digest,
        capture_authority_digest=verified.capture_authority_digest,
        delivery_partition=verified.delivery_partition,
        opening_query_delivery_order=opening_delivery_order,
        query_terminal_delivery_order=query_terminal_order,
        opening_row_digest=hashlib.sha256(_canonical(opening)).hexdigest(),
        closing_metadata_delivery_order=closing_metadata.delivery_order,
        closing_metadata_digest=closing_metadata.raw_digest,
        block_topology=tuple(sorted(topology)),
        block_page_digests=tuple(sorted(page_digests)),
        inventory_digest=hashlib.sha256(_canonical(values)).hexdigest(),
    )


def build_notion_data_source_property_capture_inventory_v1(
    data_source_inventory: NotionDataSourceCaptureInventoryV1,
    query_pages: tuple[NotionResourcePageV1, ...] | NotionPreparedDataSourceCaptureV1,
    property_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    authority: NotionDataSourceAuthorityV1,
    row_page_id: str,
) -> NotionDataSourcePropertyCaptureInventoryV1:
    if (
        type(query_pages) not in (tuple, NotionPreparedDataSourceCaptureV1)
        or type(property_pages) is not tuple
    ):
        raise TypeError("Notion row property inventory pages must be exact tuples")
    supplied_prepared = (
        query_pages if type(query_pages) is NotionPreparedDataSourceCaptureV1 else None
    )
    if supplied_prepared is not None:
        if data_source_inventory is not supplied_prepared.inventory:
            raise ValueError("prepared Notion custody requires its exact verified inventory")
        verified = supplied_prepared.inventory
    else:
        verified = NotionDataSourceCaptureInventoryV1.model_validate(
            data_source_inventory.model_dump(mode="python"), strict=True
        )
    trusted = _trusted(authority, verified.data_source_id)
    if supplied_prepared is None:
        prepared = prepare_notion_data_source_capture_v1(
            cast(tuple[NotionResourcePageV1, ...], query_pages),
            authority=trusted,
            data_source_id=verified.data_source_id,
        )
        if prepared.inventory != verified:
            raise ValueError("Notion data-source inventory does not match supplied query custody")
    else:
        prepared = supplied_prepared
        if (
            verified.installation_generation != trusted.installation_generation
            or verified.capture_authority_digest != _authority_digest(trusted)
        ):
            raise ValueError("Notion data-source inventory does not match supplied query custody")

    canonical_row_id = canonical_notion_object_id(row_page_id)
    opening, opening_delivery_order = prepared.opening_row(canonical_row_id)
    if opening.get("archived") is not False or opening.get("in_trash") is not False:
        raise ValueError("Notion row property inventory cannot complete an archived or trashed row")
    declarations = _property_declarations(opening)
    if not declarations:
        raise ValueError("Notion row has no paginated property declarations")
    expected_metadata = f"data_source/{verified.data_source_id}/page/{canonical_row_id}/metadata"
    if (
        closing_metadata.installation_generation != trusted.installation_generation
        or closing_metadata.resource_kind != "notion_data_source_page_metadata"
        or closing_metadata.resource_id != expected_metadata
        or closing_metadata.request_cursor is not None
        or closing_metadata.next_cursor is not None
        or not closing_metadata.complete
        or closing_metadata.delivery_authority_digest != verified.capture_authority_digest
        or closing_metadata.delivery_partition != verified.delivery_partition
        or closing_metadata.delivery_order is None
        or hashlib.sha256(closing_metadata.raw_response).hexdigest() != closing_metadata.raw_digest
    ):
        raise ValueError("Notion row closing metadata custody is inconsistent")
    closing = _decode(closing_metadata.raw_response)
    _row(closing, verified.data_source_id)
    if _identifier(closing.get("id"), "row page ID") != canonical_row_id:
        raise ValueError("Notion row closing metadata identity does not match")
    opening_semantics = _row_metadata_comparison_bytes_v2(opening)
    closing_semantics = _row_metadata_comparison_bytes_v2(closing)
    opening_revision = _revision(opening)
    if _revision(closing) != opening_revision:
        raise NotionCaptureWindowChanged("Notion row revision changed during property capture")
    if opening_semantics != closing_semantics:
        raise ValueError("Notion same-revision row conflict")

    query_terminal_order = max(value[1] for value in verified.query_page_digests)
    assert closing_metadata.delivery_order is not None
    if closing_metadata.delivery_order <= query_terminal_order:
        raise ValueError("Notion row closing metadata delivery order is invalid")
    expected_resources: dict[str, tuple[str, PaginatedPropertyType]] = {
        (
            f"data_source/{verified.data_source_id}/page/{canonical_row_id}/item/"
            f"{property_type}/{property_id}"
        ): (property_id, property_type)
        for property_id, property_type in declarations
    }
    grouped: dict[str, list[NotionResourcePageV1]] = {}
    for page in property_pages:
        try:
            data_source_id, parsed_row_id, property_type, property_id = _property_resource(
                page.resource_id
            )
        except ValueError as error:
            raise ValueError(
                "Notion row inventory contains an unrelated property resource"
            ) from error
        if (
            data_source_id != verified.data_source_id
            or parsed_row_id != canonical_row_id
            or expected_resources.get(page.resource_id) != (property_id, property_type)
        ):
            raise ValueError("Notion row inventory contains an unrelated property resource")
        if (
            page.installation_generation != trusted.installation_generation
            or page.resource_kind != "notion_data_source_property_items"
            or page.delivery_authority_digest != verified.capture_authority_digest
            or page.delivery_partition != verified.delivery_partition
            or page.delivery_order is None
            or page.delivery_order <= query_terminal_order
            or page.delivery_order >= closing_metadata.delivery_order
            or hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest
        ):
            raise ValueError("Notion row property delivery order or custody is inconsistent")
        grouped.setdefault(page.resource_id, []).append(page)

    if set(grouped) != set(expected_resources):
        raise ValueError("Notion row property inventory lacks a declared property resource")
    page_digests: list[tuple[str, PaginatedPropertyType, int, str, int, str]] = []
    for resource_id, (property_id, property_type) in sorted(expected_resources.items()):
        chain = _complete_chain(
            grouped.get(resource_id), resource_kind="notion_data_source_property_items"
        )
        previous_order = query_terminal_order
        for chain_index, page in enumerate(chain):
            assert page.delivery_order is not None
            if page.delivery_order <= previous_order:
                raise ValueError("Notion row property delivery order or custody is inconsistent")
            previous_order = page.delivery_order
            _validate_property_page(page.raw_response, property_id, property_type)
            page_digests.append(
                (
                    property_id,
                    property_type,
                    chain_index,
                    page.request_cursor or "",
                    page.delivery_order,
                    page.raw_digest,
                )
            )

    values = {
        "schema_version": "notion-data-source-property-capture-inventory-v1",
        "installation_generation": trusted.installation_generation,
        "data_source_id": verified.data_source_id,
        "row_page_id": canonical_row_id,
        "revision_key": opening_revision,
        "complete": True,
        "data_source_inventory_digest": verified.inventory_digest,
        "capture_authority_digest": verified.capture_authority_digest,
        "delivery_partition": verified.delivery_partition,
        "opening_query_delivery_order": opening_delivery_order,
        "query_terminal_delivery_order": query_terminal_order,
        "opening_row_digest": hashlib.sha256(_canonical(opening)).hexdigest(),
        "closing_metadata_delivery_order": closing_metadata.delivery_order,
        "closing_metadata_digest": closing_metadata.raw_digest,
        "property_declarations": declarations,
        "property_page_digests": tuple(sorted(page_digests)),
    }
    return NotionDataSourcePropertyCaptureInventoryV1(
        installation_generation=trusted.installation_generation,
        data_source_id=verified.data_source_id,
        row_page_id=canonical_row_id,
        revision_key=opening_revision,
        data_source_inventory_digest=verified.inventory_digest,
        capture_authority_digest=verified.capture_authority_digest,
        delivery_partition=verified.delivery_partition,
        opening_query_delivery_order=opening_delivery_order,
        query_terminal_delivery_order=query_terminal_order,
        opening_row_digest=hashlib.sha256(_canonical(opening)).hexdigest(),
        closing_metadata_delivery_order=closing_metadata.delivery_order,
        closing_metadata_digest=closing_metadata.raw_digest,
        property_declarations=declarations,
        property_page_digests=tuple(sorted(page_digests)),
        inventory_digest=hashlib.sha256(_canonical(values)).hexdigest(),
    )


def prepare_notion_data_source_property_capture_v1(
    inventory: NotionDataSourcePropertyCaptureInventoryV1,
    data_source_inventory: NotionDataSourceCaptureInventoryV1,
    query_pages: tuple[NotionResourcePageV1, ...] | NotionPreparedDataSourceCaptureV1,
    property_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    authority: NotionDataSourceAuthorityV1,
) -> NotionPreparedDataSourcePropertyCaptureV1:
    verified = NotionDataSourcePropertyCaptureInventoryV1.model_validate(
        inventory.model_dump(mode="python"), strict=True
    )
    rebuilt = build_notion_data_source_property_capture_inventory_v1(
        data_source_inventory,
        query_pages,
        property_pages,
        closing_metadata,
        authority=authority,
        row_page_id=verified.row_page_id,
    )
    if rebuilt != verified:
        raise ValueError("Notion property inventory does not match supplied custody")

    grouped: dict[str, list[NotionResourcePageV1]] = {}
    for page in property_pages:
        grouped.setdefault(page.resource_id, []).append(page)
    values: dict[tuple[str, str], bytes] = {}
    unsupported: list[NotionUnsupportedCoverage] = []
    for property_id, property_type in verified.property_declarations:
        resource_id = (
            f"data_source/{verified.data_source_id}/page/{verified.row_page_id}/item/"
            f"{property_type}/{property_id}"
        )
        items: list[dict[str, object]] = []
        final_rollup: object = None
        rollup_function: str | None = None
        chain = _complete_chain(
            grouped.get(resource_id), resource_kind="notion_data_source_property_items"
        )
        for page in chain:
            payload = _decode(page.raw_response)
            if property_type == "rollup":
                property_metadata = payload.get("property_item")
                if type(property_metadata) is not dict:
                    raise ValueError("Notion rollup property metadata is malformed")
                metadata = property_metadata.get("rollup")
                if type(metadata) is not dict or type(metadata.get("function")) is not str:
                    raise ValueError("Notion rollup metadata is malformed")
                if rollup_function is not None and rollup_function != metadata["function"]:
                    raise ValueError("Notion rollup function changed during pagination")
                rollup_function = metadata["function"]
                # Validate each metadata shape, but never consume an intermediate aggregate.
                with suppress(NotionUnsupportedCoverage):
                    notion_rollup_value_v1(metadata, [])
                final_rollup = metadata
            raw_items = payload.get("results")
            if type(raw_items) is not list:
                raise AssertionError("verified Notion property page is internally malformed")
            for raw_item in raw_items:
                if property_type == "rollup":
                    try:
                        items.append(notion_rollup_item_v1(raw_item))
                    except NotionUnsupportedCoverage as error:
                        unsupported.append(error)
                    continue
                if type(raw_item) is not dict or type(raw_item.get(property_type)) is not dict:
                    raise ValueError("Notion property item value is malformed")
                if property_type == "relation":
                    items.append(notion_relation_reference_v1(raw_item[property_type]))
                    continue
                if (
                    property_type in {"title", "rich_text"}
                    and type(raw_item[property_type].get("plain_text")) is not str
                ):
                    raise ValueError("Notion property rich text is malformed")
                items.append(
                    cast(dict[str, object], _without_transport_volatility(raw_item[property_type]))
                )
        if property_type == "rollup":
            try:
                items = [notion_rollup_value_v1(final_rollup, items)]
            except NotionUnsupportedCoverage as error:
                unsupported.append(error)
        values[(property_id, property_type)] = _canonical(items)
    if unsupported:
        raise unsupported[0]
    return NotionPreparedDataSourcePropertyCaptureV1(
        inventory=verified,
        _values=values,
        _token=_PREPARED_PROPERTY_CAPTURE_TOKEN,
    )


def _trusted(
    authority: NotionDataSourceAuthorityV1, data_source_id: str
) -> NotionDataSourceAuthorityV1:
    trusted = NotionDataSourceAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    canonical_id = canonical_notion_object_id(data_source_id)
    if not trusted.enabled:
        raise ValueError("Notion data-source installation is disabled")
    if canonical_id not in {item.data_source_id for item in trusted.selected_data_sources}:
        raise ValueError("Notion data source is outside current authority")
    return trusted


def _complete_chain(
    pages: list[NotionResourcePageV1] | None, *, resource_kind: str
) -> tuple[NotionResourcePageV1, ...]:
    if not pages:
        raise ValueError("Notion resource lacks a terminal page chain")
    by_cursor: dict[str | None, NotionResourcePageV1] = {}
    for page in pages:
        if page.resource_kind != resource_kind or page.request_cursor in by_cursor:
            raise ValueError("Notion resource page chain is ambiguous")
        by_cursor[page.request_cursor] = page
    ordered: list[NotionResourcePageV1] = []
    cursor: str | None = None
    while cursor in by_cursor:
        page = by_cursor.pop(cursor)
        ordered.append(page)
        payload = _decode(page.raw_response)
        next_cursor, complete = _pagination(payload)
        if next_cursor != page.next_cursor or complete != page.complete:
            raise ValueError("Notion resource cursor metadata is inconsistent")
        if next_cursor is None:
            break
        cursor = next_cursor
    if by_cursor or not ordered[-1].complete:
        raise ValueError("Notion resource lacks a terminal page chain")
    return tuple(ordered)


def _row(value: object, data_source_id: str) -> dict[str, object]:
    if type(value) is not dict or value.get("object") != "page":
        raise ValueError("Notion data-source row is malformed")
    parent = value.get("parent")
    if (
        type(parent) is not dict
        or parent.get("type") != "data_source_id"
        or _identifier(parent.get("data_source_id"), "row data-source ID") != data_source_id
    ):
        raise ValueError("Notion row belongs to a different data source")
    return value


def _property_declarations(
    row: dict[str, object],
) -> tuple[tuple[str, PaginatedPropertyType], ...]:
    properties = row.get("properties")
    if type(properties) is not dict:
        raise ValueError("Notion row properties are malformed")
    discovered: dict[str, PaginatedPropertyType] = {}
    for raw in properties.values():
        if type(raw) is not dict or type(raw.get("type")) is not str:
            raise ValueError("Notion row property is malformed")
        property_type = raw["type"]
        if property_type not in _PAGINATED_PROPERTY_TYPES:
            continue
        typed_property = cast(PaginatedPropertyType, property_type)
        property_id = _property_identifier(raw.get("id"), "row property ID")
        previous = discovered.setdefault(property_id, typed_property)
        if previous != typed_property:
            raise ValueError("Notion row property identity is conflicting")
    return tuple(sorted(discovered.items()))


def _validate_property_page(
    raw: bytes, property_id: str, property_type: PaginatedPropertyType
) -> None:
    payload = _decode(raw)
    if payload.get("object") != "list" or type(payload.get("results")) is not list:
        raise ValueError("Notion property-item page is malformed")
    metadata = payload.get("property_item")
    if (
        type(metadata) is not dict
        or _property_identifier(metadata.get("id"), "property metadata ID") != property_id
        or metadata.get("type") != property_type
    ):
        raise ValueError("Notion property-item metadata is inconsistent")
    next_cursor, _complete = _pagination(payload)
    next_url = metadata.get("next_url")
    if (next_cursor is None and next_url is not None) or (
        next_cursor is not None and (type(next_url) is not str or not next_url)
    ):
        raise ValueError("Notion property-item pagination is inconsistent")
    results = cast(list[object], payload["results"])
    for raw_item in results:
        if type(raw_item) is not dict or raw_item.get("object") != "property_item":
            raise ValueError("Notion property item is malformed")
        item_id = _property_identifier(raw_item.get("id"), "property-item ID")
        item_type = raw_item.get("type")
        if property_type != "rollup" and (item_id != property_id or item_type != property_type):
            raise ValueError("Notion property item is inconsistent")


def _property_resource(value: str) -> tuple[str, str, PaginatedPropertyType, str]:
    parts = value.split("/")
    if (
        len(parts) != 7
        or parts[0] != "data_source"
        or parts[2] != "page"
        or parts[4] != "item"
        or parts[5] not in _PAGINATED_PROPERTY_TYPES
    ):
        raise ValueError("Notion property resource identity is malformed")
    return (
        _identifier(parts[1], "data-source ID"),
        _identifier(parts[3], "row page ID"),
        cast(PaginatedPropertyType, parts[5]),
        _property_identifier(parts[6], "property ID"),
    )


def _resource(value: str) -> tuple[str, str | None, int | None, str | None]:
    parts = value.split("/")
    if len(parts) == 3 and parts[0] == "data_source" and parts[2] in {"query", "schema"}:
        return _identifier(parts[1], "data-source ID"), None, None, None
    if (
        len(parts) == 6
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "attachment"
    ):
        return (
            _identifier(parts[1], "data-source ID"),
            _identifier(parts[3], "row page ID"),
            0,
            _identifier(parts[5], "attachment block ID"),
        )
    if (
        len(parts) == 5
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "metadata"
    ):
        return (
            _identifier(parts[1], "data-source ID"),
            _identifier(parts[3], "row page ID"),
            None,
            None,
        )
    if (
        len(parts) == 7
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "item"
        and parts[5] in _PAGINATED_PROPERTY_TYPES
    ):
        return (
            _identifier(parts[1], "data-source ID"),
            _identifier(parts[3], "row page ID"),
            None,
            None,
        )
    if (
        len(parts) == 8
        and parts[0] == "data_source"
        and parts[2] == "page"
        and parts[4] == "depth"
        and parts[6] == "block"
        and parts[5].isascii()
        and parts[5].isdigit()
        and not parts[5].startswith("0")
    ):
        return (
            _identifier(parts[1], "data-source ID"),
            _identifier(parts[3], "row page ID"),
            int(parts[5]),
            _identifier(parts[7], "block ID"),
        )
    raise ValueError("Notion data-source resource identity is malformed")


def _authority_digest(authority: NotionDataSourceAuthorityV1) -> str:
    return hashlib.sha256(_canonical(authority.model_dump(mode="json"))).hexdigest()


def _revision(row: dict[str, object]) -> str:
    return _instant(row.get("last_edited_time"), "last edited time").isoformat(
        timespec="microseconds"
    )


def _instant(value: object, label: str) -> datetime:
    if type(value) is not str:
        raise ValueError(f"Notion row {label} is malformed")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Notion row {label} is malformed") from error
    if parsed.tzinfo is None:
        raise ValueError(f"Notion row {label} is timezone-naive")
    return parsed.astimezone(UTC)


def _pagination(payload: dict[str, object]) -> tuple[str | None, bool]:
    has_more = payload.get("has_more")
    cursor = payload.get("next_cursor")
    if type(has_more) is not bool or (cursor is not None and type(cursor) is not str):
        raise ValueError("Notion resource pagination is malformed")
    if has_more != (cursor is not None):
        raise ValueError("Notion resource pagination is inconsistent")
    return cursor, not has_more


def _decode(raw: bytes) -> dict[str, object]:
    try:
        value = json.loads(raw, object_pairs_hook=_reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("Notion data-source page is malformed") from error
    if type(value) is not dict:
        raise ValueError("Notion data-source page is malformed")
    return value


def _identifier(value: object, label: str) -> str:
    if type(value) is not str:
        raise ValueError(f"Notion {label} is malformed")
    canonical = canonical_notion_object_id(value)
    if (
        not 1 <= len(canonical) <= 128
        or not canonical.isascii()
        or not all(character.isalnum() or character in "_-" for character in canonical)
    ):
        raise ValueError(f"Notion {label} is malformed")
    return canonical


def _property_identifier(value: object, label: str) -> str:
    if type(value) is not str or not 1 <= len(value) <= 256 or not value.isascii():
        raise ValueError(f"Notion {label} is malformed")
    index = 0
    while index < len(value):
        character = value[index]
        if character.isalnum() or character in "._~-":
            index += 1
            continue
        if (
            character != "%"
            or index + 2 >= len(value)
            or any(item not in "0123456789abcdefABCDEF" for item in value[index + 1 : index + 3])
        ):
            raise ValueError(f"Notion {label} is malformed")
        index += 3
    return value


def _without_transport_volatility(value: object) -> object:
    if type(value) is dict:
        return {
            key: _without_transport_volatility(item)
            for key, item in sorted(value.items())
            if key != "avatar_url"
        }
    if type(value) is list:
        return [_without_transport_volatility(item) for item in value]
    return value


def _digest(value: Contract, excluded: str) -> str:
    return hashlib.sha256(_canonical(value.model_dump(mode="json", exclude={excluded}))).hexdigest()


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate Notion data-source field")
        result[key] = value
    return result


def _row_metadata_comparison_bytes_v2(row: dict[str, object]) -> bytes:
    """Compare validated reference-only files semantically, retaining all original raw digests.

    Source URLs/expiry identify neither canonical file identity nor fetched bytes in this policy.
    All other metadata continues through the existing strict comparison unchanged.
    """
    projected = json.loads(_canonical(row))
    properties = projected.get("properties")
    if type(properties) is not dict:
        raise ValueError("Notion row properties are malformed")
    for raw in properties.values():
        if type(raw) is dict and raw.get("type") == "files":
            if set(raw) != {"id", "type", "files"} or type(raw["id"]) is not str:
                raise ValueError("Notion files property envelope is malformed")
            raw["files"] = notion_file_column_value_v1(
                raw["files"], row_id=projected["id"], property_id=raw["id"]
            )
    return notion_metadata_comparison_bytes_v1(projected)
