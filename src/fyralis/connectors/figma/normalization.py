from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import cast
from urllib.parse import quote

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionReceiptV1
from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel

from .planning import FigmaScope, figma_tool_arguments_v1
from .types import (
    FIGMA_MCP_ENDPOINT,
    FigmaKnownFileCoverageV1,
    FigmaMcpError,
    FigmaMcpInstallationAuthorityV1,
    FigmaMcpSnapshotV1,
    FigmaReadTool,
)

_METADATA_TAGS = {
    "boolean-operation",
    "canvas",
    "code-block",
    "component",
    "component-set",
    "connector",
    "ellipse",
    "embed",
    "figma",
    "frame",
    "group",
    "instance",
    "line",
    "link-preview",
    "media",
    "page",
    "pages",
    "polygon",
    "rectangle",
    "section",
    "shape-with-text",
    "slice",
    "stamp",
    "star",
    "stickynote",
    "table",
    "text",
    "vector",
    "widget",
}
_NODE_ID = re.compile(r"^[0-9]{1,20}:[0-9]{1,20}$")
_MOTION_SIGNAL = re.compile(r"\b(animation|animated|keyframe|motion|transition)\b", re.IGNORECASE)


@dataclass(frozen=True)
class FigmaMetadataOutlineV1:
    root_node_id: str | None
    page_ids: tuple[str, ...]
    subtree_ids: tuple[str, ...]
    instance_subtree_ids: frozenset[str]
    node_count: int


def normalize_figma_mcp_exchange_v1(
    authority: FigmaMcpInstallationAuthorityV1,
    exchange: McpCapturedExchangeV1,
    receipt: McpIngestionReceiptV1,
    *,
    file_key: str,
    node_id: str | None,
    scope: FigmaScope,
) -> FigmaMcpSnapshotV1:
    if not authority.enabled:
        raise FigmaMcpError("Figma MCP installation is disabled")
    known_file = authority.known_file(file_key)
    tool_name = exchange.tool_definition.name
    if tool_name not in authority.mcp.allowed_tool_names:
        raise FigmaMcpError("Figma MCP result used a forbidden tool")
    expected_arguments = figma_tool_arguments_v1(
        authority,
        file_key=file_key,
        node_id=node_id,
        tool_name=tool_name,  # type: ignore[arg-type]
    )
    expected_resource = (
        f"file/{file_key}/node/{'root' if node_id is None else node_id}/tool/{tool_name}"
    )
    serialized_digest = hashlib.sha256(exchange.serialize()).hexdigest()
    if (
        exchange.tenant_id != authority.tenant_id
        or exchange.source_instance_id != authority.source_instance_id
        or exchange.connector_installation_id != authority.connector_installation_id
        or exchange.installation_generation != authority.installation_generation
        or exchange.source_type != "figma"
        or exchange.server_url != FIGMA_MCP_ENDPOINT
        or exchange.arguments != expected_arguments
        or exchange.resource_kind != "figma_mcp_known_file_snapshot"
        or exchange.resource_id != expected_resource
    ):
        raise FigmaMcpError("Figma MCP result escaped known-file authority")
    if (
        receipt.capture_id != receipt.custody.capture_id
        or receipt.tool_name != tool_name
        or receipt.resource_kind != exchange.resource_kind
        or receipt.resource_id != expected_resource
        or receipt.catalog_digest != exchange.tool_catalog_digest
        or receipt.profile_digest != exchange.tool_profile_digest
        or receipt.profile_digest != authority.mcp.expected_tool_profile_digest
        or receipt.exchange_digest != serialized_digest
        or receipt.observed_at != exchange.observed_at
        or receipt.custody.page_digest != serialized_digest
        or receipt.custody.object_receipt.content_digest != serialized_digest
        or receipt.custody.captured_at != exchange.observed_at
        or receipt.custody.tenant_id != authority.tenant_id
        or receipt.custody.source_instance_id != authority.source_instance_id
        or receipt.custody.connector_installation_id != authority.connector_installation_id
        or receipt.custody.installation_generation != authority.installation_generation
        or receipt.custody.ingress_kind != "mcp_tool_call"
        or receipt.custody.resource_kind != exchange.resource_kind
        or receipt.custody.resource_id != expected_resource
        or receipt.custody.stream_name != "fyralis.v1.raw.figma"
    ):
        raise FigmaMcpError("Figma MCP result lacks exact V3 custody")
    content = figma_text_content_v1(exchange)
    content_digest = hashlib.sha256(content.encode()).hexdigest()
    item_node = "root" if node_id is None else node_id
    return FigmaMcpSnapshotV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        file_key=file_key,
        node_id=node_id,
        surface=known_file.surface,
        scope=scope,
        tool_name=cast(FigmaReadTool, tool_name),
        source_item_key=f"figma:file:{file_key}:node:{item_node}:tool:{tool_name}",
        content=content,
        content_digest=content_digest,
        exchange_digest=receipt.exchange_digest,
        raw_object_key=receipt.custody.object_receipt.object_key,
        observed_at=exchange.observed_at,
        required_compartments=known_file.required_compartments,
    )


def figma_text_content_v1(exchange: McpCapturedExchangeV1) -> str:
    if set(exchange.result) != {"content", "isError"}:
        raise FigmaMcpError("Figma MCP result envelope changed shape")
    if exchange.result.get("isError") is not False:
        raise FigmaMcpError("Figma MCP result reported inaccessible content")
    blocks = exchange.result.get("content")
    if type(blocks) is not list or not blocks:
        raise FigmaMcpError("Figma MCP result omitted content blocks")
    texts: list[str] = []
    for block in blocks:
        if type(block) is not dict or "type" not in block:
            raise FigmaMcpError("Figma MCP result contains a malformed content block")
        if block.get("type") == "text":
            raw_text = block.get("text")
            if set(block) != {"type", "text"} or type(raw_text) is not str:
                raise FigmaMcpError("Figma MCP text block changed shape")
            text = raw_text
            if "\x00" in text:
                raise FigmaMcpError("Figma MCP text contains a forbidden NUL")
            texts.append(text)
        elif block.get("type") == "image":
            if exchange.tool_definition.name != "get_figjam":
                raise FigmaMcpError("Figma MCP non-FigJam result contains binary content")
        else:
            raise FigmaMcpError("Figma MCP result contains an unsupported content block")
    if exchange.derived_structured_content is not None:
        raise FigmaMcpError("Figma MCP textual result unexpectedly derived structured content")
    content = "\n\n".join(text for text in texts if text.strip())
    if not content:
        raise FigmaMcpError("Figma MCP textual result is empty")
    return content


def parse_figma_metadata_outline_v1(
    text: str,
    *,
    expected_node_id: str | None,
    maximum_items: int,
    maximum_subtrees: int,
    maximum_depth: int,
) -> FigmaMetadataOutlineV1:
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise FigmaMcpError("Figma metadata XML contains a forbidden declaration")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise FigmaMcpError("Figma metadata result is not well-formed XML") from error
    seen: set[str] = set()
    pages: list[str] = []
    subtrees: list[str] = []
    instance_subtrees: set[str] = set()
    count = 0
    expected_depth: int | None = None

    def walk(
        element: ET.Element,
        depth: int,
        active_subtree: str | None,
        identified_ancestor: bool,
    ) -> None:
        nonlocal count, expected_depth
        if depth > maximum_depth:
            raise FigmaMcpError("Figma metadata exceeded the traversal depth ceiling")
        if element.tag not in _METADATA_TAGS:
            raise FigmaMcpError("Figma metadata XML contains an unknown node type")
        raw_id = element.attrib.get("id")
        if raw_id is not None:
            if _NODE_ID.fullmatch(raw_id) is None:
                raise FigmaMcpError("Figma metadata XML contains malformed node identity")
            if raw_id in seen:
                raise FigmaMcpError("Figma metadata XML repeated a node identity")
            seen.add(raw_id)
            count += 1
            if count > maximum_items:
                raise FigmaMcpError("Figma metadata exceeded the item ceiling")
        elif element.tag not in {"figma", "pages"}:
            raise FigmaMcpError("Figma metadata XML omitted stable node identity")
        if raw_id == expected_node_id:
            expected_depth = depth
        if (
            expected_node_id is None
            and not identified_ancestor
            and element.tag in {"canvas", "page"}
        ):
            assert raw_id is not None
            pages.append(raw_id)
        next_subtree = active_subtree
        if (
            expected_node_id is not None
            and expected_depth is not None
            and depth == expected_depth + 1
            and raw_id is not None
        ):
            assert raw_id is not None
            subtrees.append(raw_id)
            next_subtree = raw_id
            if len(subtrees) > maximum_subtrees:
                raise FigmaMcpError("Figma page exceeded the subtree ceiling")
        if element.tag == "instance" and next_subtree is not None:
            instance_subtrees.add(next_subtree)
        for child in element:
            walk(child, depth + 1, next_subtree, identified_ancestor or raw_id is not None)

    walk(root, 0, None, False)
    if expected_node_id is not None:
        if expected_node_id not in seen:
            raise FigmaMcpError("Figma metadata did not identify the requested page")
        if not subtrees:
            subtrees.append(expected_node_id)
    elif not pages:
        raise FigmaMcpError("Figma file metadata did not disclose any top-level pages")
    return FigmaMetadataOutlineV1(
        root_node_id=expected_node_id,
        page_ids=tuple(pages),
        subtree_ids=tuple(subtrees),
        instance_subtree_ids=frozenset(instance_subtrees),
        node_count=count,
    )


def figma_content_has_motion_v1(content: str) -> bool:
    return _MOTION_SIGNAL.search(content) is not None


def figma_snapshot_evidence_candidate_v1(
    authority: FigmaMcpInstallationAuthorityV1,
    snapshot: FigmaMcpSnapshotV1,
    coverage: FigmaKnownFileCoverageV1,
) -> EvidenceCandidate:
    if not authority.enabled:
        raise FigmaMcpError("Figma MCP installation is disabled")
    known_file = authority.known_file(snapshot.file_key)
    if (
        snapshot.tenant_id != authority.tenant_id
        or snapshot.source_instance_id != authority.source_instance_id
        or snapshot.connector_installation_id != authority.connector_installation_id
        or snapshot.installation_generation != authority.installation_generation
        or snapshot.surface != known_file.surface
        or snapshot.required_compartments != known_file.required_compartments
        or snapshot.node_id in known_file.excluded_node_ids
    ):
        raise FigmaMcpError("Figma snapshot escaped current known-file authority")
    if (
        coverage.file_key != snapshot.file_key
        or coverage.surface != snapshot.surface
        or not coverage.capture_complete
        or snapshot.source_item_key not in coverage.captured_source_item_keys
        or snapshot.node_id in coverage.explicitly_excluded_node_ids
        or any(
            target.startswith(f"{snapshot.node_id or 'root'}:")
            for target in coverage.inaccessible_targets
        )
    ):
        raise FigmaMcpError("Figma snapshot lacks complete current-run coverage")
    node_query = (
        ""
        if snapshot.node_id is None
        else (f"?node-id={quote(snapshot.node_id.replace(':', '-'), safe='-')}")
    )
    return EvidenceCandidate(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        source_item_key=snapshot.source_item_key,
        revision_key=f"sha256:{snapshot.content_digest}",
        kind=EvidenceKind.DOCUMENT,
        content=snapshot.content,
        source_locator=(
            f"https://www.figma.com/file/{quote(snapshot.file_key, safe='')}{node_query}"
        ),
        access=AccessLabel(
            tenant_id=authority.tenant_id,
            required_compartments=known_file.required_compartments,
        ),
        attributes=tuple(
            sorted(
                (
                    ("figma_file_key", snapshot.file_key),
                    ("figma_node_id", snapshot.node_id or "root"),
                    ("figma_surface", snapshot.surface),
                    ("figma_tool", snapshot.tool_name),
                    ("mcp_exchange_digest", snapshot.exchange_digest),
                    ("raw_object_key", snapshot.raw_object_key),
                )
            )
        ),
    )
