from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterable
from typing import Annotated, Literal, cast

from pydantic import Field, JsonValue, TypeAdapter

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpIngestionError
from fyralis.foundation import Contract

from .types import MiroId, MiroResourceKind, MiroResourceSnapshotV2


class _Page(Contract):
    team_id: MiroId
    items: list[dict[str, JsonValue]]
    next_cursor: str | None = None


class _Board(Contract):
    id: MiroId
    name: Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]


class _BoardPage(Contract):
    team_id: MiroId
    boards: list[_Board]
    next_cursor: str | None = None


class _Space(Contract):
    id: MiroId
    name: Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]


class _SpacePage(Contract):
    team_id: MiroId
    spaces: list[_Space]
    next_cursor: str | None = None


class _Child(Contract):
    id: MiroId
    kind: Literal["board", "section"]
    name: Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]


class _ChildrenPage(Contract):
    team_id: MiroId
    parent_id: MiroId
    children: list[_Child]
    next_cursor: str | None = None


class _Identity(Contract):
    team_id: MiroId
    user_id: MiroId
    display_name: Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]


class _BoardSpace(Contract):
    team_id: MiroId
    board_id: MiroId
    space_id: MiroId | None = None
    section_id: MiroId | None = None


class _CanvasSearch(Contract):
    team_id: MiroId
    board_id: MiroId
    result_mode: Literal["overview"]
    items: list[dict[str, JsonValue]]
    next_cursor: str | None = None


class _CanvasSvg(Contract):
    team_id: MiroId
    board_id: MiroId
    svg: Annotated[str, Field(min_length=1, max_length=100_000_000)]


def structured_result_v2(exchange: McpCapturedExchangeV1) -> dict[str, JsonValue]:
    structured = exchange.result.get("structuredContent")
    if structured is None:
        structured = exchange.derived_structured_content
    if not isinstance(structured, dict) or any(not isinstance(key, str) for key in structured):
        raise McpIngestionError("Miro MCP result omitted qualified structured content")
    return structured


def _parse[T](model: type[T], exchange: McpCapturedExchangeV1) -> T:
    try:
        return TypeAdapter(model).validate_python(structured_result_v2(exchange), strict=True)
    except ValueError as error:
        raise McpIngestionError("Miro MCP result changed from the qualified shape") from error


def parse_identity_v2(exchange: McpCapturedExchangeV1, team_id: str) -> MiroResourceSnapshotV2:
    identity = _parse(_Identity, exchange)
    _team(identity.team_id, team_id)
    return _snapshot(
        team_id,
        "identity",
        identity.user_id,
        {"user_id": identity.user_id, "display_name": identity.display_name},
    )


def parse_space_page_v2(
    exchange: McpCapturedExchangeV1, team_id: str
) -> tuple[tuple[MiroResourceSnapshotV2, ...], str | None]:
    page = _parse(_SpacePage, exchange)
    _team(page.team_id, team_id)
    _unique_ids((item.id for item in page.spaces), "space page")
    return (
        tuple(
            _snapshot(team_id, "space", item.id, {"id": item.id, "name": item.name})
            for item in page.spaces
        ),
        page.next_cursor,
    )


def parse_board_page_v2(
    exchange: McpCapturedExchangeV1, team_id: str, *, parent_id: str | None = None
) -> tuple[tuple[MiroResourceSnapshotV2, ...], str | None]:
    page = _parse(_BoardPage, exchange)
    _team(page.team_id, team_id)
    _unique_ids((item.id for item in page.boards), "board page")
    return (
        tuple(
            _snapshot(
                team_id,
                "board",
                item.id,
                {"id": item.id, "name": item.name},
                board_id=item.id,
                parent_id=parent_id,
            )
            for item in page.boards
        ),
        page.next_cursor,
    )


def parse_children_page_v2(
    exchange: McpCapturedExchangeV1, team_id: str, parent_id: str
) -> tuple[tuple[MiroResourceSnapshotV2, ...], str | None]:
    page = _parse(_ChildrenPage, exchange)
    _team(page.team_id, team_id)
    if page.parent_id != parent_id:
        raise McpIngestionError("Miro space traversal escaped the requested parent")
    _unique_ids((item.id for item in page.children), "children page")
    records = tuple(
        _snapshot(
            team_id,
            item.kind,
            item.id,
            {"id": item.id, "kind": item.kind, "name": item.name},
            board_id=item.id if item.kind == "board" else None,
            parent_id=parent_id,
        )
        for item in page.children
    )
    return records, page.next_cursor


def parse_board_space_v2(
    exchange: McpCapturedExchangeV1, team_id: str, board_id: str
) -> MiroResourceSnapshotV2:
    value = _parse(_BoardSpace, exchange)
    _board(value.team_id, value.board_id, team_id, board_id)
    payload: dict[str, JsonValue] = {"board_id": board_id}
    if value.space_id is not None:
        payload["space_id"] = value.space_id
    if value.section_id is not None:
        payload["section_id"] = value.section_id
    return _snapshot(team_id, "board_space", board_id, payload, board_id=board_id)


def parse_board_item_page_v2(
    exchange: McpCapturedExchangeV1,
    team_id: str,
    board_id: str,
    *,
    resource_kind: Literal["access_role", "comment", "table"],
    id_key: str,
) -> tuple[tuple[MiroResourceSnapshotV2, ...], str | None]:
    page = _parse(_Page, exchange)
    _team(page.team_id, team_id)
    records: list[MiroResourceSnapshotV2] = []
    seen_ids: set[str] = set()
    for item in page.items:
        item_id = item.get(id_key)
        if not isinstance(item_id, str) or not item_id or any(char.isspace() for char in item_id):
            raise McpIngestionError("Miro MCP item omitted a stable provider identity")
        if item.get("board_id") != board_id:
            raise McpIngestionError("Miro MCP item escaped the requested board")
        if item_id in seen_ids:
            raise McpIngestionError("Miro MCP item page repeated a provider identity")
        seen_ids.add(item_id)
        records.append(_snapshot(team_id, resource_kind, item_id, item, board_id=board_id))
    return tuple(records), page.next_cursor


def parse_canvas_search_v2(
    exchange: McpCapturedExchangeV1, team_id: str, board_id: str
) -> tuple[MiroResourceSnapshotV2, str | None, int]:
    value = _parse(_CanvasSearch, exchange)
    _board(value.team_id, value.board_id, team_id, board_id)
    return (
        _snapshot(
            team_id,
            "canvas_search",
            board_id,
            {"result_mode": value.result_mode, "items": cast(JsonValue, value.items)},
            board_id=board_id,
        ),
        value.next_cursor,
        len(value.items),
    )


def parse_canvas_svg_v2(
    exchange: McpCapturedExchangeV1, team_id: str, board_id: str
) -> tuple[MiroResourceSnapshotV2, dict[str, tuple[str, ...]]]:
    value = _parse(_CanvasSvg, exchange)
    _board(value.team_id, value.board_id, team_id, board_id)
    found: dict[str, list[str]] = {"table": [], "image": [], "prototype": []}
    upper_svg = value.svg.upper()
    if "<!DOCTYPE" in upper_svg or "<!ENTITY" in upper_svg:
        raise McpIngestionError("Miro canvas SVG contains a forbidden declaration")
    try:
        root = ET.fromstring(value.svg)
    except ET.ParseError as error:
        raise McpIngestionError("Miro canvas SVG is malformed") from error
    all_ids: set[str] = set()
    for element in root.iter():
        item_id = element.attrib.get("data-miro-id")
        item_type = element.attrib.get("data-miro-type")
        if item_id is not None:
            if not item_id or any(char.isspace() for char in item_id) or item_id in all_ids:
                raise McpIngestionError(
                    "Miro canvas SVG has malformed or repeated provider identity"
                )
            all_ids.add(item_id)
        if item_type in found and item_id is None:
            raise McpIngestionError("Miro canvas SVG known item omitted provider identity")
        if item_type in found and item_id is not None:
            found[item_type].append(item_id)
    frozen = {kind: tuple(dict.fromkeys(ids)) for kind, ids in found.items()}
    return (
        _snapshot(team_id, "canvas_svg", board_id, {"svg": value.svg}, board_id=board_id),
        frozen,
    )


def parse_single_board_resource_v2(
    exchange: McpCapturedExchangeV1,
    team_id: str,
    board_id: str,
    resource_id: str,
    resource_kind: Literal["image", "prototype"],
) -> MiroResourceSnapshotV2:
    payload = structured_result_v2(exchange)
    if payload.get("team_id") != team_id or payload.get("board_id") != board_id:
        raise McpIngestionError("Miro result escaped selected team or discovered board")
    if payload.get("id") != resource_id:
        raise McpIngestionError("Miro result escaped the requested resource")
    return _snapshot(team_id, resource_kind, resource_id, payload, board_id=board_id)


def parse_blog_page_v2(
    exchange: McpCapturedExchangeV1, team_id: str, space_id: str
) -> tuple[tuple[MiroResourceSnapshotV2, ...], str | None]:
    page = _parse(_Page, exchange)
    _team(page.team_id, team_id)
    records: list[MiroResourceSnapshotV2] = []
    for item in page.items:
        item_id = item.get("id")
        if not isinstance(item_id, str) or item.get("space_id") != space_id:
            raise McpIngestionError("Miro blog post escaped the requested space")
        records.append(_snapshot(team_id, "blog_post", item_id, item, parent_id=space_id))
    return tuple(records), page.next_cursor


def _snapshot(
    team_id: str,
    resource_kind: MiroResourceKind,
    resource_id: str,
    payload: dict[str, JsonValue],
    *,
    board_id: str | None = None,
    parent_id: str | None = None,
) -> MiroResourceSnapshotV2:
    return MiroResourceSnapshotV2(
        team_id=team_id,
        resource_kind=resource_kind,
        resource_id=resource_id,
        board_id=board_id,
        parent_id=parent_id,
        payload=payload,
    )


def _team(actual: str, expected: str) -> None:
    if actual != expected:
        raise McpIngestionError("Miro result escaped selected team authority")


def _board(actual_team: str, actual_board: str, team_id: str, board_id: str) -> None:
    _team(actual_team, team_id)
    if actual_board != board_id:
        raise McpIngestionError("Miro result escaped discovered board authority")


def _unique_ids(values: Iterable[str], page_name: str) -> None:
    ids = tuple(values)
    if len(ids) != len(set(ids)):
        raise McpIngestionError(f"Miro {page_name} repeated a provider identity")
