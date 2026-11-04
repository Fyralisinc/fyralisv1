from __future__ import annotations

from collections import deque
from collections.abc import Callable
from datetime import datetime

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .parsing import (
    parse_blog_page_v2,
    parse_board_item_page_v2,
    parse_board_page_v2,
    parse_board_space_v2,
    parse_canvas_search_v2,
    parse_canvas_svg_v2,
    parse_children_page_v2,
    parse_identity_v2,
    parse_single_board_resource_v2,
    parse_space_page_v2,
)
from .types import (
    MIRO_COVERAGE_GAPS,
    MIRO_READ_TOOLS,
    MiroCoverageReceiptV2,
    MiroDiscoveryGapV2,
    MiroMcpAuthorityV2,
    MiroMcpRunV2,
    MiroResourceSnapshotV2,
    miro_observation_capture_id_v2,
)


def build_miro_mcp_connector_v2[ClientT: McpProtocolClient](
    authority: MiroMcpAuthorityV2,
    client_factory: Callable[[], ClientT],
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> MiroMcpConnectorV2:
    if not authority.enabled:
        raise McpIngestionError("Miro MCP installation is disabled")
    return MiroMcpConnectorV2(authority, client_factory(), objects=objects, broker=broker)


class MiroMcpConnectorV2:
    def __init__(
        self,
        authority: MiroMcpAuthorityV2,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.enabled:
            raise McpIngestionError("Miro MCP installation is disabled")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker

    async def ingest_team(self, *, observed_at: datetime) -> MiroMcpRunV2:
        self._validate_time(observed_at)
        catalog = await self._validate_catalog()
        session = _CustodiedSession(
            self._authority, self._client, self._objects, self._broker, observed_at
        )
        records: list[MiroResourceSnapshotV2] = []
        board_records: dict[str, MiroResourceSnapshotV2] = {}

        identity_exchange = await session.call(
            "user_who_am_i",
            {},
            resource_kind="miro_identity",
            resource_id=f"team/{self._authority.team_id}/identity",
        )
        records.append(parse_identity_v2(identity_exchange, self._authority.team_id))

        spaces = await self._read_spaces(session)
        records.extend(spaces)
        traversed_board_ids: set[str] = set()
        for space in spaces:
            if space.resource_id in self._authority.excluded_space_ids:
                continue
            records.extend(await self._read_blog_posts(session, space.resource_id))
            listed = await self._read_space_boards(session, space.resource_id)
            for board in listed:
                self._reconcile_board(board_records, board)
                traversed_board_ids.add(board.resource_id)
            child_records = await self._walk_space(session, space.resource_id)
            for record in child_records:
                records.append(record)
                if record.resource_kind == "board":
                    self._reconcile_board(board_records, record)
                    traversed_board_ids.add(record.resource_id)

        search_used = _supports_empty_board_search(catalog)
        searched_board_ids: set[str] = set()
        if search_used:
            for board in await self._search_all_boards(session):
                self._reconcile_board(board_records, board)
                searched_board_ids.add(board.resource_id)

        discovered = set(board_records)
        excluded = discovered.intersection(self._authority.excluded_board_ids)
        observed: list[str] = []
        inaccessible: list[str] = []
        for board_id in sorted(discovered - excluded):
            board = board_records[board_id]
            try:
                space_record = await self._read_board_space(session, board_id)
            except _MiroBoardInaccessible:
                inaccessible.append(board_id)
                continue
            parent_ids = {
                value
                for value in (
                    space_record.payload.get("space_id"),
                    space_record.payload.get("section_id"),
                )
                if isinstance(value, str)
            }
            if parent_ids.intersection(
                (*self._authority.excluded_space_ids, *self._authority.excluded_section_ids)
            ):
                excluded.add(board_id)
                continue
            try:
                board_context = await self._read_board(session, board_id)
            except _MiroBoardInaccessible:
                inaccessible.append(board_id)
                continue
            records.extend((board, space_record))
            records.extend(board_context)
            observed.append(board_id)

        methods: list[str] = ["space_traversal"]
        if search_used:
            methods.append("team_board_search")
        coverage_gaps = list(MIRO_COVERAGE_GAPS)
        coverage_gaps.append("MCP discovery is not a provider-certified complete team inventory")
        if not search_used:
            coverage_gaps.append(
                "negotiated board_search_boards schema required a query and could not "
                "enumerate boards"
            )
        return MiroMcpRunV2(
            tenant_id=self._authority.tenant_id,
            source_instance_id=self._authority.source_instance_id,
            connector_installation_id=self._authority.connector_installation_id,
            installation_generation=self._authority.installation_generation,
            team_id=self._authority.team_id,
            observed_at=observed_at,
            coverage=MiroCoverageReceiptV2(
                team_id=self._authority.team_id,
                discovery_methods=tuple(methods),  # type: ignore[arg-type]
                discovered_board_ids=tuple(sorted(discovered)),
                excluded_board_ids=tuple(sorted(excluded)),
                observed_board_ids=tuple(observed),
                inaccessible_board_ids=tuple(inaccessible),
                unassigned_board_ids=tuple(sorted(searched_board_ids - traversed_board_ids)),
                unsearchable_board_ids=tuple(sorted(traversed_board_ids - searched_board_ids)),
                discovery_gaps=tuple(
                    MiroDiscoveryGapV2(
                        board_id=board_id,
                        disposition="inaccessible",
                        detail="discovered board could not be read through current MCP authority",
                    )
                    for board_id in inaccessible
                )
                + tuple(
                    MiroDiscoveryGapV2(
                        board_id=board_id,
                        disposition="unsearchable",
                        detail=(
                            "space traversal disclosed the board but queryless team search did "
                            "not enumerate it"
                        ),
                    )
                    for board_id in sorted(traversed_board_ids - searched_board_ids)
                ),
                coverage_gaps=tuple(coverage_gaps),
                board_search_enumeration_available=search_used,
                mcp_discoverable_coverage_complete=search_used,
                board_capture_complete=not inaccessible,
            ),
            exchanges=tuple(session.exchanges),
            receipts=tuple(session.receipts),
            records=tuple(records),
        )

    async def _validate_catalog(self) -> McpToolCatalogV1:
        catalog = await self._client.discover()
        expected = self._authority.mcp.expected_tool_profile_digest
        try:
            actual = catalog.profile_digest(MIRO_READ_TOOLS)
        except ValueError as error:
            raise McpIngestionError("Miro MCP catalog omitted a qualified read tool") from error
        if actual != expected:
            raise McpIngestionError("Miro MCP selected-tool profile changed")
        selected = tuple(tool for tool in catalog.tools if tool.name in MIRO_READ_TOOLS)
        if any(
            tool.annotations is None or tool.annotations.get("readOnlyHint") is not True
            for tool in selected
        ):
            raise McpIngestionError("Miro MCP selected tool is not qualified read-only")
        return catalog

    async def _read_spaces(self, session: _CustodiedSession) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            exchange = await session.call(
                "space_list",
                _cursor_arguments({"team_id": self._authority.team_id}, cursor),
                resource_kind="miro_space_inventory",
                resource_id=f"team/{self._authority.team_id}/spaces",
            )
            page, next_cursor = parse_space_page_v2(exchange, self._authority.team_id)
            session.count_items(len(page))
            records.extend(page)
            cursor = _advance_cursor(next_cursor, seen)
            if cursor is None:
                return records

    async def _read_space_boards(
        self, session: _CustodiedSession, space_id: str
    ) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            exchange = await session.call(
                "space_list_boards",
                _cursor_arguments(
                    {"team_id": self._authority.team_id, "space_id": space_id}, cursor
                ),
                resource_kind="miro_space_boards",
                resource_id=f"space/{space_id}/boards",
            )
            page, next_cursor = parse_board_page_v2(
                exchange, self._authority.team_id, parent_id=space_id
            )
            session.count_items(len(page))
            records.extend(page)
            cursor = _advance_cursor(next_cursor, seen)
            if cursor is None:
                return records

    async def _walk_space(
        self, session: _CustodiedSession, space_id: str
    ) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        queue: deque[tuple[str, int]] = deque([(space_id, 0)])
        visited: set[str] = set()
        while queue:
            parent_id, depth = queue.popleft()
            if parent_id in visited:
                raise McpIngestionError("Miro space traversal repeated a parent")
            visited.add(parent_id)
            if depth > self._authority.maximum_space_depth:
                raise McpIngestionError("Miro MCP space-depth ceiling exceeded")
            cursor: str | None = None
            cursors: set[str] = set()
            while True:
                exchange = await session.call(
                    "space_list_children",
                    _cursor_arguments(
                        {"team_id": self._authority.team_id, "parent_id": parent_id}, cursor
                    ),
                    resource_kind="miro_space_children",
                    resource_id=f"space-or-section/{parent_id}/children",
                )
                page, next_cursor = parse_children_page_v2(
                    exchange, self._authority.team_id, parent_id
                )
                session.count_items(len(page))
                for record in page:
                    if record.resource_kind == "section":
                        if record.resource_id not in self._authority.excluded_section_ids:
                            queue.append((record.resource_id, depth + 1))
                        else:
                            continue
                    records.append(record)
                cursor = _advance_cursor(next_cursor, cursors)
                if cursor is None:
                    break
        return records

    async def _search_all_boards(self, session: _CustodiedSession) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            exchange = await session.call(
                "board_search_boards",
                _cursor_arguments({"team_id": self._authority.team_id}, cursor),
                resource_kind="miro_board_discovery",
                resource_id=f"team/{self._authority.team_id}/boards",
            )
            page, next_cursor = parse_board_page_v2(exchange, self._authority.team_id)
            session.count_items(len(page))
            records.extend(page)
            cursor = _advance_cursor(next_cursor, seen)
            if cursor is None:
                return records

    async def _read_blog_posts(
        self, session: _CustodiedSession, space_id: str
    ) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            exchange = await session.call(
                "blog_post_list",
                _cursor_arguments(
                    {"team_id": self._authority.team_id, "space_id": space_id}, cursor
                ),
                resource_kind="miro_space_blog_posts",
                resource_id=f"space/{space_id}/blog-posts",
            )
            page, next_cursor = parse_blog_page_v2(exchange, self._authority.team_id, space_id)
            session.count_items(len(page))
            records.extend(page)
            cursor = _advance_cursor(next_cursor, seen)
            if cursor is None:
                return records

    async def _read_board_space(
        self, session: _CustodiedSession, board_id: str
    ) -> MiroResourceSnapshotV2:
        exchange = await session.call(
            "board_get_space",
            {"team_id": self._authority.team_id, "board_id": board_id},
            resource_kind="miro_board_space",
            resource_id=f"board/{board_id}/space",
        )
        _require_board_result(exchange)
        return parse_board_space_v2(exchange, self._authority.team_id, board_id)

    async def _read_board(
        self, session: _CustodiedSession, board_id: str
    ) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        records.extend(
            await self._read_board_page(
                session,
                board_id,
                tool_name="content_item_list_roles",
                resource_kind="access_role",
                id_key="principal_id",
            )
        )

        cursor: str | None = None
        seen: set[str] = set()
        while True:
            exchange = await session.call(
                "canvas_search",
                _cursor_arguments(
                    {
                        "team_id": self._authority.team_id,
                        "board_id": board_id,
                        "result_mode": "overview",
                    },
                    cursor,
                ),
                resource_kind="miro_canvas_search",
                resource_id=f"board/{board_id}/canvas-search",
            )
            _require_board_result(exchange)
            record, next_cursor, item_count = parse_canvas_search_v2(
                exchange, self._authority.team_id, board_id
            )
            session.count_items(item_count)
            records.append(record)
            cursor = _advance_cursor(next_cursor, seen)
            if cursor is None:
                break

        svg_exchange = await session.call(
            "canvas_read_as_svg",
            {"team_id": self._authority.team_id, "board_id": board_id},
            resource_kind="miro_canvas_svg",
            resource_id=f"board/{board_id}/canvas-svg",
        )
        _require_board_result(svg_exchange)
        svg_record, dedicated = parse_canvas_svg_v2(svg_exchange, self._authority.team_id, board_id)
        records.append(svg_record)
        records.extend(
            await self._read_board_page(
                session,
                board_id,
                tool_name="comment_list_comments",
                resource_kind="comment",
                id_key="id",
            )
        )
        for table_id in dedicated["table"]:
            records.extend(
                await self._read_board_page(
                    session,
                    board_id,
                    tool_name="table_list_rows",
                    resource_kind="table",
                    id_key="row_id",
                    resource_id=table_id,
                )
            )
        for resource_kind, tool_name in (
            ("image", "image_get_data"),
            ("prototype", "prototype_read"),
        ):
            for resource_id in dedicated[resource_kind]:
                exchange = await session.call(
                    tool_name,
                    {
                        "team_id": self._authority.team_id,
                        "board_id": board_id,
                        "item_id": resource_id,
                    },
                    resource_kind=f"miro_{resource_kind}",
                    resource_id=f"board/{board_id}/{resource_kind}/{resource_id}",
                )
                _require_board_result(exchange)
                records.append(
                    parse_single_board_resource_v2(
                        exchange,
                        self._authority.team_id,
                        board_id,
                        resource_id,
                        resource_kind,  # type: ignore[arg-type]
                    )
                )
                session.count_items(1)
        return records

    async def _read_board_page(
        self,
        session: _CustodiedSession,
        board_id: str,
        *,
        tool_name: str,
        resource_kind: str,
        id_key: str,
        resource_id: str | None = None,
    ) -> list[MiroResourceSnapshotV2]:
        records: list[MiroResourceSnapshotV2] = []
        cursor: str | None = None
        seen: set[str] = set()
        while True:
            arguments: dict[str, JsonValue] = {
                "team_id": self._authority.team_id,
                "board_id": board_id,
            }
            if resource_id is not None:
                arguments["item_id"] = resource_id
            exchange = await session.call(
                tool_name,
                _cursor_arguments(arguments, cursor),
                resource_kind=f"miro_board_{resource_kind}",
                resource_id=f"board/{board_id}/{resource_kind}/{resource_id or 'all'}",
            )
            _require_board_result(exchange)
            page, next_cursor = parse_board_item_page_v2(
                exchange,
                self._authority.team_id,
                board_id,
                resource_kind=resource_kind,  # type: ignore[arg-type]
                id_key=id_key,
            )
            session.count_items(len(page))
            records.extend(page)
            cursor = _advance_cursor(next_cursor, seen)
            if cursor is None:
                return records

    @staticmethod
    def _reconcile_board(
        records: dict[str, MiroResourceSnapshotV2], candidate: MiroResourceSnapshotV2
    ) -> None:
        existing = records.get(candidate.resource_id)
        if existing is not None and existing.payload.get("name") != candidate.payload.get("name"):
            raise McpIngestionError("Miro discovery returned conflicting board identity")
        if existing is None or (existing.parent_id is None and candidate.parent_id is not None):
            records[candidate.resource_id] = candidate

    @staticmethod
    def _validate_time(observed_at: datetime) -> None:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Miro MCP observation time must be timezone-aware")


class _CustodiedSession:
    def __init__(
        self,
        authority: MiroMcpAuthorityV2,
        client: McpProtocolClient,
        objects: RawObjectStore,
        broker: RawBroker,
        observed_at: datetime,
    ) -> None:
        self.authority = authority
        self.client = client
        self.objects = objects
        self.broker = broker
        self.observed_at = observed_at
        self.exchanges: list[McpCapturedExchangeV1] = []
        self.receipts: list[McpIngestionReceiptV1] = []
        self.calls = 0
        self.items = 0
        self.result_bytes = 0

    async def call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
    ) -> McpCapturedExchangeV1:
        if tool_name not in MIRO_READ_TOOLS:
            raise McpIngestionError("Miro MCP write or unknown tool is forbidden")
        if self.calls >= self.authority.maximum_calls:
            raise McpIngestionError("Miro MCP call ceiling exceeded")
        ordinal = self.calls
        self.calls += 1
        plan = McpToolCallPlanV1(
            capture_id=miro_observation_capture_id_v2(
                self.authority,
                tool_name=tool_name,
                resource_id=resource_id,
                arguments=arguments,
                observed_at=self.observed_at,
                call_ordinal=ordinal,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.miro",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=self.observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self.authority.mcp, plan, self.client)
        receipt = capture_mcp_exchange_v1(
            self.authority.mcp, plan, exchange, objects=self.objects, broker=self.broker
        )
        self.result_bytes += len(exchange.serialize())
        if self.result_bytes > self.authority.maximum_total_result_bytes:
            raise McpIngestionError("Miro MCP total-result byte ceiling exceeded")
        self.exchanges.append(exchange)
        self.receipts.append(receipt)
        return exchange

    def count_items(self, count: int) -> None:
        self.items += count
        if self.items > self.authority.maximum_items:
            raise McpIngestionError("Miro MCP item ceiling exceeded")


def _cursor_arguments(arguments: dict[str, JsonValue], cursor: str | None) -> dict[str, JsonValue]:
    if cursor is not None:
        return {**arguments, "cursor": cursor}
    return arguments


def _advance_cursor(next_cursor: str | None, seen: set[str]) -> str | None:
    if next_cursor is None:
        return None
    if (
        not next_cursor
        or len(next_cursor) > 2048
        or next_cursor != next_cursor.strip()
        or next_cursor in seen
    ):
        raise McpIngestionError("Miro MCP pagination repeated or malformed a cursor")
    seen.add(next_cursor)
    return next_cursor


def _supports_empty_board_search(catalog: McpToolCatalogV1) -> bool:
    tool = next(tool for tool in catalog.tools if tool.name == "board_search_boards")
    required = tool.input_schema.get("required", [])
    return isinstance(required, list) and "query" not in required


class _MiroBoardInaccessible(Exception):
    pass


def _require_board_result(exchange: McpCapturedExchangeV1) -> None:
    if exchange.result.get("isError") is True:
        raise _MiroBoardInaccessible
