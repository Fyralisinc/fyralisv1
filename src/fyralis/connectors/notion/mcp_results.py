from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Literal, cast
from urllib.parse import urlsplit

from pydantic import JsonValue

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionError

from .mcp_types import (
    NotionMcpIdentityV1,
    NotionMcpResourceKind,
    NotionMcpResourceReferenceV1,
)
from .types import canonical_notion_object_id

_UUID_IN_TEXT = re.compile(
    r"(?<![0-9A-Fa-f])([0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}|"
    r"[0-9A-Fa-f]{32})(?![0-9A-Fa-f])"
)
_NOTION_SCHEME = re.compile(r"\b(collection|view|block)://([A-Za-z0-9_-]{1,128})")


def notion_result_object_v1(
    exchange: McpCapturedExchangeV1, *, expected_tool: str | None = None
) -> dict[str, JsonValue]:
    if (
        exchange.source_type != "notion"
        or exchange.server_url != "https://mcp.notion.com/mcp"
    ):
        raise McpIngestionError("Notion MCP result has the wrong source authority")
    if expected_tool is not None and exchange.tool_definition.name != expected_tool:
        raise McpIngestionError("Notion MCP result came from an unexpected tool")
    if exchange.result.get("isError") is True:
        raise McpIngestionError("Notion MCP result is an error")
    structured = exchange.result.get("structuredContent")
    if type(structured) is dict:
        return structured
    if type(exchange.derived_structured_content) is dict:
        return exchange.derived_structured_content
    content = exchange.result.get("content")
    if type(content) is not list:
        raise McpIngestionError("Notion MCP result has no structured object")
    text_blocks: list[str] = []
    for block in content:
        if type(block) is not dict or block.get("type") != "text":
            continue
        text = block.get("text")
        if type(text) is not str:
            raise McpIngestionError("Notion MCP result contains malformed text")
        text_blocks.append(text)
    if len(text_blocks) != 1:
        raise McpIngestionError("Notion MCP result has an ambiguous text payload")
    return _json_object(text_blocks[0])


def notion_identity_v1(exchange: McpCapturedExchangeV1) -> NotionMcpIdentityV1:
    value = notion_result_object_v1(exchange, expected_tool="notion-get-self")
    workspace = _object(value.get("workspace"), "workspace")
    user = _object(value.get("user"), "user")
    user_type = _text(user.get("type"), "user type")
    if user_type not in {"person", "bot"}:
        raise McpIngestionError("Notion MCP identity has an unknown user type")
    email = user.get("email")
    if email is not None and type(email) is not str:
        raise McpIngestionError("Notion MCP identity has a malformed email")
    return NotionMcpIdentityV1(
        workspace_id=_text(workspace.get("id"), "workspace ID"),
        workspace_name=_possibly_empty_text(workspace.get("name"), "workspace name"),
        user_type=cast(Literal["person", "bot"], user_type),
        user_id=_text(user.get("id"), "user ID"),
        user_name=_possibly_empty_text(user.get("name"), "user name"),
        user_email=email,
    )


def notion_tool_access_v1(exchange: McpCapturedExchangeV1) -> dict[str, dict[str, JsonValue]]:
    value = notion_result_object_v1(exchange, expected_tool="notion-get-tool-access")
    access = _object(value.get("current_tool_access"), "tool access")
    result: dict[str, dict[str, JsonValue]] = {}
    for name, raw in access.items():
        if type(name) is not str or type(raw) is not dict:
            raise McpIngestionError("Notion MCP tool access is malformed")
        status = raw.get("status")
        if status not in {
            "available",
            "available_with_limit",
            "plan_required",
            "upgrade_required",
            "full_version_required",
            "not_enabled",
        }:
            raise McpIngestionError("Notion MCP tool access has an unknown status")
        result[name] = raw
    return result


def notion_paginated_results_v1(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[dict[str, JsonValue], ...], str | None]:
    value = notion_result_object_v1(exchange)
    raw_results = value.get("results")
    if type(raw_results) is not list:
        raise McpIngestionError("Notion MCP paginated result omitted results")
    results: list[dict[str, JsonValue]] = []
    for raw in raw_results:
        if type(raw) is not dict:
            raise McpIngestionError("Notion MCP paginated result contains a non-object")
        results.append(raw)
    camel = value.get("nextCursor")
    snake = value.get("next_cursor")
    if camel is not None and snake is not None and camel != snake:
        raise McpIngestionError("Notion MCP result has conflicting cursors")
    cursor = camel if camel is not None else snake
    if cursor is not None and (type(cursor) is not str or not cursor):
        raise McpIngestionError("Notion MCP result has a malformed cursor")
    return tuple(results), cursor


def notion_resource_reference_v1(
    raw: dict[str, JsonValue], *, parent_id: str | None = None
) -> NotionMcpResourceReferenceV1:
    raw_type = raw.get("type")
    if type(raw_type) is not str or raw_type not in {
        "page",
        "database",
        "folder",
        "data_source",
        "view",
        "block",
    }:
        raise McpIngestionError("Notion MCP resource has an unknown type")
    resource_id = raw.get("id")
    url = raw.get("url")
    if resource_id is None and type(url) is str:
        resource_id = notion_id_from_target_v1(url)
    if type(resource_id) is not str or not resource_id:
        raise McpIngestionError("Notion MCP resource omitted stable identity")
    if url is not None and type(url) is not str:
        raise McpIngestionError("Notion MCP resource URL is malformed")
    return NotionMcpResourceReferenceV1(
        kind=NotionMcpResourceKind(raw_type),
        resource_id=resource_id,
        url=url,
        parent_id=parent_id,
    )


def notion_content_references_v1(
    markdown: str, *, parent_id: str
) -> tuple[NotionMcpResourceReferenceV1, ...]:
    parser = _NotionTagParser(parent_id)
    try:
        parser.feed(markdown)
        parser.close()
    except ValueError as error:
        raise McpIngestionError(
            "Notion MCP content contains a malformed resource reference"
        ) from error
    references = list(parser.references)
    for match in _NOTION_SCHEME.finditer(markdown):
        kind = {
            "collection": NotionMcpResourceKind.DATA_SOURCE,
            "view": NotionMcpResourceKind.VIEW,
            "block": NotionMcpResourceKind.BLOCK,
        }[match.group(1)]
        references.append(
            NotionMcpResourceReferenceV1(
                kind=kind,
                resource_id=match.group(2),
                url=match.group(0),
                parent_id=parent_id,
            )
        )
    by_key: dict[tuple[NotionMcpResourceKind, str], NotionMcpResourceReferenceV1] = {}
    for reference in references:
        key = (reference.kind, reference.resource_id)
        current = by_key.get(key)
        if current is not None and current.url != reference.url:
            raise McpIngestionError("Notion MCP content aliases one resource to multiple URLs")
        by_key[key] = reference
    return tuple(sorted(by_key.values(), key=lambda item: (item.kind.value, item.resource_id)))


def notion_id_from_target_v1(target: str) -> str:
    target = _normalized_notion_target(target)
    scheme = _NOTION_SCHEME.fullmatch(target)
    if scheme is not None:
        return canonical_notion_object_id(scheme.group(2))
    bare_id = _UUID_IN_TEXT.fullmatch(target)
    if bare_id is not None:
        return canonical_notion_object_id(bare_id.group(1))
    parsed = urlsplit(target)
    relative_id = _UUID_IN_TEXT.search(target)
    if (
        parsed.scheme == ""
        and parsed.netloc == ""
        and "/" not in target
        and relative_id is not None
        and relative_id.end() == len(target)
    ):
        return canonical_notion_object_id(relative_id.group(1))
    if parsed.scheme != "https" or parsed.hostname not in {
        "app.notion.com",
        "notion.so",
        "www.notion.so",
        "notion.site",
    }:
        raise ValueError(
            "Notion target is not an approved URL "
            f"(scheme={parsed.scheme!r}, hostname={parsed.hostname!r}, "
            f"length={len(target)}, leading_slash={target.startswith('/')}, "
            f"contains_space={any(item.isspace() for item in target)}, "
            f"slashes={target.count('/')}, colons={target.count(':')}, "
            f"dots={target.count('.')}, hyphens={target.count('-')}, "
            f"underscores={target.count('_')})"
        )
    matches = _UUID_IN_TEXT.findall(parsed.path)
    if not matches:
        raise ValueError("Notion target URL has no stable object ID")
    return canonical_notion_object_id(matches[-1])


def _normalized_notion_target(target: str) -> str:
    if target.startswith("{{") and target.endswith("}}"):
        return target[2:-2]
    return target


class _NotionTagParser(HTMLParser):
    def __init__(self, parent_id: str) -> None:
        super().__init__(convert_charrefs=True)
        self._parent_id = parent_id
        self.references: list[NotionMcpResourceReferenceV1] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        kinds = {
            "page": NotionMcpResourceKind.PAGE,
            "folder": NotionMcpResourceKind.FOLDER,
            "database": NotionMcpResourceKind.DATABASE,
            "mention-page": NotionMcpResourceKind.PAGE,
            "mention-database": NotionMcpResourceKind.DATABASE,
            "synced-block": NotionMcpResourceKind.BLOCK,
        }
        kind = kinds.get(tag)
        attributes = dict(attrs)
        if kind is not None:
            attribute_name = "url" if attributes.get("url") else "href"
            target = attributes.get(attribute_name)
            if target is not None:
                target = _normalized_notion_target(target)
                try:
                    self.references.append(
                        NotionMcpResourceReferenceV1(
                            kind=kind,
                            resource_id=notion_id_from_target_v1(target),
                            url=target,
                            parent_id=self._parent_id,
                        )
                    )
                except ValueError as error:
                    raise ValueError(
                        f"Notion {tag} {attribute_name} reference is malformed: {error}"
                    ) from error
        data_source = attributes.get("data-source-url")
        if data_source is not None:
            data_source = _normalized_notion_target(data_source)
            try:
                self.references.append(
                    NotionMcpResourceReferenceV1(
                        kind=NotionMcpResourceKind.DATA_SOURCE,
                        resource_id=notion_id_from_target_v1(data_source),
                        url=data_source,
                        parent_id=self._parent_id,
                    )
                )
            except ValueError as error:
                raise ValueError(
                    f"Notion {tag} data-source-url reference is malformed: {error}"
                ) from error


def _json_object(raw: str) -> dict[str, JsonValue]:
    def reject_duplicates(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
        result: dict[str, JsonValue] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
        raise McpIngestionError("Notion MCP result text is not strict JSON") from error
    if type(value) is not dict:
        raise McpIngestionError("Notion MCP result text is not an object")
    return value


def _object(value: JsonValue | None, name: str) -> dict[str, JsonValue]:
    if type(value) is not dict:
        raise McpIngestionError(f"Notion MCP {name} is malformed")
    return value


def _text(value: JsonValue | None, name: str) -> str:
    if type(value) is not str or not value:
        raise McpIngestionError(f"Notion MCP {name} is malformed")
    return value


def _possibly_empty_text(value: JsonValue | None, name: str) -> str:
    if type(value) is not str:
        raise McpIngestionError(f"Notion MCP {name} is malformed")
    return value
