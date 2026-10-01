from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.runtime import (
    RawDeliveryV1,
    deserialize_raw_capture_message_v2,
)
from fyralis.foundation import Contract

from .governed import NotionResourcePageV1
from .types import NotionInstallationAuthorityV1, canonical_notion_object_id

Positive = Annotated[int, Field(ge=1, le=100)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
NotionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]


class NotionDocumentCaptureInventoryV1(Contract):
    """Complete raw-page inventory for one stable Notion page revision."""

    schema_version: Literal["notion-document-capture-inventory-v1"] = (
        "notion-document-capture-inventory-v1"
    )
    installation_generation: int = Field(ge=1)
    page_id: NotionId
    revision_key: NonBlank
    max_depth: Positive
    complete: Literal[True] = True
    capture_authority_digest: Sha256Hex
    delivery_partition: int = Field(ge=0)
    opening_delivery_order: int = Field(ge=0)
    closing_delivery_order: int = Field(ge=0)
    opening_metadata_digest: Sha256Hex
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
            raise ValueError("Notion inventory topology must be sorted")
        identifiers = [value[0] for value in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Notion inventory block identities must be unique")
        if any(depth < 1 for _, _, depth in values):
            raise ValueError("Notion inventory block depth must be positive")
        return values

    @field_validator("block_page_digests")
    @classmethod
    def page_digests_are_unique_and_sorted(
        cls, values: tuple[tuple[str, str, int, str], ...]
    ) -> tuple[tuple[str, str, int, str], ...]:
        if tuple(sorted(values)) != values or len(values) != len(set(values)):
            raise ValueError("Notion inventory page digests must be unique and sorted")
        return values

    @model_validator(mode="after")
    def digest_and_topology_are_valid(self) -> NotionDocumentCaptureInventoryV1:
        revision = _instant(self.revision_key, "revision")
        if revision.isoformat(timespec="microseconds") != self.revision_key:
            raise ValueError("Notion inventory revision must use canonical UTC microseconds")
        if any(depth > self.max_depth for _, _, depth in self.block_topology):
            raise ValueError("Notion inventory topology exceeds its depth bound")
        orders = [value[2] for value in self.block_page_digests]
        if (
            self.opening_delivery_order >= self.closing_delivery_order
            or len(orders) != len(set(orders))
            or any(
                order <= self.opening_delivery_order or order >= self.closing_delivery_order
                for order in orders
            )
        ):
            raise ValueError("Notion inventory delivery order is inconsistent")
        depths = {block_id: depth for block_id, _, depth in self.block_topology}
        for _block_id, parent_id, depth in self.block_topology:
            if depth == 1:
                if parent_id:
                    raise ValueError("Notion inventory root block cannot have a block parent")
            elif not _valid_id(parent_id) or depths.get(parent_id) != depth - 1:
                raise ValueError("Notion inventory parent topology is inconsistent")
        if self.inventory_digest != _inventory_digest(self):
            raise ValueError("Notion inventory digest does not match its content")
        return self


def bind_notion_resource_delivery_v1(
    page: NotionResourcePageV1,
    delivery: RawDeliveryV1,
    *,
    authority: NotionInstallationAuthorityV1,
) -> NotionResourcePageV1:
    """Bind a verified governed page to its durable raw-stream position."""
    if (
        page.delivery_partition is not None
        or page.delivery_order is not None
        or page.delivery_authority_digest is not None
    ):
        raise ValueError("Notion resource page is already bound to a delivery")
    if delivery.stream_name != "fyralis.v1.raw.notion":
        raise ValueError("Notion resource delivery stream does not match")
    try:
        message = deserialize_raw_capture_message_v2(delivery.message)
    except ValueError as error:
        raise ValueError("Notion resource delivery message is invalid") from error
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
        raise ValueError("Notion resource delivery does not match its captured page")
    page_id = _resource_page_id(page.resource_id)
    if page_id not in {item.page_id for item in authority.selected_pages}:
        raise ValueError("Notion resource delivery is outside trusted page authority")
    return page.model_copy(
        update={
            "delivery_partition": delivery.partition,
            "delivery_order": delivery.offset,
            "delivery_authority_digest": _authority_digest(authority),
        }
    )


def build_notion_document_capture_inventory_v1(
    opening_metadata: NotionResourcePageV1,
    block_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    installation_generation: int,
    page_id: str,
    max_depth: int = 32,
) -> NotionDocumentCaptureInventoryV1:
    """Earn completeness only when descendants fit between equal metadata revisions."""
    if type(block_pages) is not tuple:
        raise TypeError("Notion inventory block pages must be an exact tuple")
    canonical_page_id = canonical_notion_object_id(page_id)
    if not _valid_id(canonical_page_id) or not 1 <= max_depth <= 100:
        raise ValueError("Notion inventory page identity or depth bound is invalid")
    expected_metadata_resource = f"page/{canonical_page_id}/metadata"
    opening = _metadata(
        opening_metadata,
        installation_generation=installation_generation,
        resource_id=expected_metadata_resource,
        page_id=canonical_page_id,
    )
    closing = _metadata(
        closing_metadata,
        installation_generation=installation_generation,
        resource_id=expected_metadata_resource,
        page_id=canonical_page_id,
    )
    opening_revision = _revision(opening)
    closing_revision = _revision(closing)
    if opening_revision != closing_revision:
        raise ValueError("Notion page revision changed during capture")
    if _canonical(opening) != _canonical(closing):
        raise ValueError("Notion same-revision metadata conflict")
    if opening.get("archived") is not False or opening.get("in_trash") is not False:
        raise ValueError("Notion inventory cannot complete an archived or trashed page")

    if (
        opening_metadata.delivery_authority_digest is None
        or opening_metadata.delivery_partition is None
        or opening_metadata.delivery_order is None
        or closing_metadata.delivery_authority_digest != opening_metadata.delivery_authority_digest
        or closing_metadata.delivery_partition != opening_metadata.delivery_partition
        or closing_metadata.delivery_order is None
        or closing_metadata.delivery_order <= opening_metadata.delivery_order
    ):
        raise ValueError("Notion inventory metadata delivery order is invalid")

    grouped: dict[str, list[NotionResourcePageV1]] = {}
    for page in block_pages:
        if page.installation_generation != installation_generation:
            raise ValueError("Notion inventory page generation drift")
        if page.resource_kind != "notion_block_children":
            raise ValueError("Notion inventory accepts only block-child pages")
        if hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest:
            raise ValueError("Notion inventory page failed digest verification")
        if (
            page.delivery_authority_digest != opening_metadata.delivery_authority_digest
            or page.delivery_partition != opening_metadata.delivery_partition
            or page.delivery_order is None
            or page.delivery_order <= opening_metadata.delivery_order
            or page.delivery_order >= closing_metadata.delivery_order
        ):
            raise ValueError("Notion inventory block delivery order is invalid")
        parsed_page, _depth, _block = _block_resource(page.resource_id)
        if parsed_page != canonical_page_id:
            raise ValueError("Notion inventory contains an unrelated block resource")
        grouped.setdefault(page.resource_id, []).append(page)

    root = f"page/{canonical_page_id}/depth/1/block/{canonical_page_id}"
    pending = [root]
    expected = {root}
    consumed: set[str] = set()
    topology: list[tuple[str, str, int]] = []
    block_ids: set[str] = set()
    page_digests: list[tuple[str, str, int, str]] = []
    while pending:
        resource_id = pending.pop(0)
        parsed_page, depth, parent_block_id = _block_resource(resource_id)
        assert parsed_page == canonical_page_id
        chain = _complete_chain(grouped.get(resource_id))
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
                    raise ValueError("Notion inventory block is malformed")
                block_id = _identifier(raw.get("id"), "block ID")
                if block_id in block_ids:
                    raise ValueError("Notion inventory block identity is duplicated")
                block_ids.add(block_id)
                topology.append((block_id, "" if depth == 1 else parent_block_id, depth))
                has_children = raw.get("has_children")
                if type(has_children) is not bool:
                    raise ValueError("Notion inventory child marker is malformed")
                if has_children:
                    if depth >= max_depth:
                        raise ValueError("Notion inventory block depth bound exceeded")
                    child = f"page/{canonical_page_id}/depth/{depth + 1}/block/{block_id}"
                    if child not in expected:
                        expected.add(child)
                        pending.append(child)
    if set(grouped) != consumed:
        raise ValueError("Notion inventory contains an unrelated block resource")

    values = {
        "schema_version": "notion-document-capture-inventory-v1",
        "installation_generation": installation_generation,
        "page_id": canonical_page_id,
        "revision_key": opening_revision,
        "max_depth": max_depth,
        "complete": True,
        "capture_authority_digest": opening_metadata.delivery_authority_digest,
        "delivery_partition": opening_metadata.delivery_partition,
        "opening_delivery_order": opening_metadata.delivery_order,
        "closing_delivery_order": closing_metadata.delivery_order,
        "opening_metadata_digest": opening_metadata.raw_digest,
        "closing_metadata_digest": closing_metadata.raw_digest,
        "block_topology": tuple(sorted(topology)),
        "block_page_digests": tuple(sorted(page_digests)),
    }
    digest = hashlib.sha256(_canonical(values)).hexdigest()
    return NotionDocumentCaptureInventoryV1(
        installation_generation=installation_generation,
        page_id=canonical_page_id,
        revision_key=opening_revision,
        max_depth=max_depth,
        capture_authority_digest=opening_metadata.delivery_authority_digest,
        delivery_partition=opening_metadata.delivery_partition,
        opening_delivery_order=opening_metadata.delivery_order,
        closing_delivery_order=closing_metadata.delivery_order,
        opening_metadata_digest=opening_metadata.raw_digest,
        closing_metadata_digest=closing_metadata.raw_digest,
        block_topology=tuple(sorted(topology)),
        block_page_digests=tuple(sorted(page_digests)),
        inventory_digest=digest,
    )


def _metadata(
    page: NotionResourcePageV1,
    *,
    installation_generation: int,
    resource_id: str,
    page_id: str,
) -> dict[str, object]:
    if page.installation_generation != installation_generation:
        raise ValueError("Notion inventory metadata generation drift")
    if (
        page.resource_kind != "notion_page_metadata"
        or page.resource_id != resource_id
        or page.request_cursor is not None
        or page.next_cursor is not None
        or not page.complete
    ):
        raise ValueError("Notion inventory page metadata is incomplete")
    if hashlib.sha256(page.raw_response).hexdigest() != page.raw_digest:
        raise ValueError("Notion inventory metadata failed digest verification")
    value = _decode(page.raw_response)
    if value.get("object") != "page" or _identifier(value.get("id"), "page ID") != page_id:
        raise ValueError("Notion inventory metadata page identity does not match")
    return value


def _complete_chain(
    pages: list[NotionResourcePageV1] | None,
) -> tuple[NotionResourcePageV1, ...]:
    if not pages:
        raise ValueError("Notion block resource lacks a terminal page chain")
    by_cursor: dict[str | None, NotionResourcePageV1] = {}
    for page in pages:
        if page.request_cursor in by_cursor:
            raise ValueError("Notion block page chain is ambiguous")
        by_cursor[page.request_cursor] = page
    ordered: list[NotionResourcePageV1] = []
    cursor: str | None = None
    while cursor in by_cursor:
        page = by_cursor.pop(cursor)
        ordered.append(page)
        payload = _decode(page.raw_response)
        decoded_cursor, complete = _pagination(payload)
        if decoded_cursor != page.next_cursor:
            raise ValueError("Notion inventory cursor disagrees with captured metadata")
        if page.complete != complete:
            raise ValueError("Notion inventory page completion is inconsistent")
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    if by_cursor or not ordered[-1].complete:
        raise ValueError("Notion block resource lacks a terminal page chain")
    return tuple(ordered)


def _block_resource(value: str) -> tuple[str, int, str]:
    parts = value.split("/")
    if (
        len(parts) != 6
        or parts[0] != "page"
        or parts[2] != "depth"
        or parts[4] != "block"
        or not parts[3].isascii()
        or not parts[3].isdigit()
        or parts[3].startswith("0")
    ):
        raise ValueError("Notion inventory block resource is malformed")
    return (
        _identifier(parts[1], "page ID"),
        int(parts[3]),
        _identifier(parts[5], "parent block ID"),
    )


def _resource_page_id(value: str) -> str:
    parts = value.split("/")
    if len(parts) == 3 and parts[0] == "page" and parts[2] == "metadata":
        return _identifier(parts[1], "page ID")
    return _block_resource(value)[0]


def _authority_digest(authority: NotionInstallationAuthorityV1) -> str:
    return hashlib.sha256(_canonical(authority.model_dump(mode="json"))).hexdigest()


def _revision(page: dict[str, object]) -> str:
    return _instant(page.get("last_edited_time"), "last edited time").isoformat(
        timespec="microseconds"
    )


def _instant(value: object, label: str) -> datetime:
    if type(value) is not str:
        raise ValueError(f"Notion inventory {label} is malformed")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Notion inventory {label} is malformed") from error
    if parsed.tzinfo is None:
        raise ValueError(f"Notion inventory {label} is timezone-naive")
    return parsed.astimezone(UTC)


def _pagination(payload: dict[str, object]) -> tuple[str | None, bool]:
    has_more = payload.get("has_more")
    cursor = payload.get("next_cursor")
    if type(has_more) is not bool or (cursor is not None and type(cursor) is not str):
        raise ValueError("Notion inventory pagination is malformed")
    if has_more != (cursor is not None):
        raise ValueError("Notion inventory pagination is inconsistent")
    return cursor, not has_more


def _decode(raw: bytes) -> dict[str, object]:
    try:
        value = json.loads(raw, object_pairs_hook=_reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("Notion inventory page is malformed") from error
    if type(value) is not dict:
        raise ValueError("Notion inventory page is malformed")
    return value


def _identifier(value: object, label: str) -> str:
    if type(value) is not str:
        raise ValueError(f"Notion inventory {label} is malformed")
    canonical = canonical_notion_object_id(value)
    if not _valid_id(canonical):
        raise ValueError(f"Notion inventory {label} is malformed")
    return canonical


def _valid_id(value: str) -> bool:
    return (
        1 <= len(value) <= 128
        and value.isascii()
        and all(character.isalnum() or character in "_-" for character in value)
    )


def _inventory_digest(value: NotionDocumentCaptureInventoryV1) -> str:
    return hashlib.sha256(
        _canonical(value.model_dump(mode="json", exclude={"inventory_digest"}))
    ).hexdigest()


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate Notion inventory field")
        result[key] = value
    return result
