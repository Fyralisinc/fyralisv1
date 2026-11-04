from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime
from typing import cast

from pydantic import JsonValue, ValidationError

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    GoogleCalendarMcpCalendarSnapshotV1,
    GoogleCalendarMcpCalendarV1,
    GoogleCalendarMcpCycleManifestV1,
    GoogleCalendarMcpInstallationAuthorityV1,
    GoogleCalendarMcpLookupResultV1,
    GoogleCalendarMcpRunResultV1,
    google_calendar_mcp_exchange_digest_v1,
)
from .types import (
    GoogleCalendarEventReferenceV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarEventTypeV1,
)

_EVENT_FIELDS = frozenset(
    {
        "attachments",
        "attendees",
        "availability",
        "colorId",
        "conferenceUrl",
        "created",
        "creator",
        "description",
        "end",
        "eventType",
        "guestPermissions",
        "htmlLink",
        "id",
        "location",
        "organizer",
        "originalStartTime",
        "overrideReminders",
        "recurrence",
        "recurringEventId",
        "start",
        "status",
        "summary",
        "transparency",
        "updated",
        "visibility",
        "workingLocationProperties",
    }
)
_EVENT_PAGE_FIELDS = frozenset(
    {
        "accessRole",
        "defaultReminders",
        "description",
        "events",
        "nextPageToken",
        "summary",
        "timeZone",
        "updated",
    }
)
_MCP_EVENT_TYPES = {
    "DEFAULT": GoogleCalendarEventTypeV1.DEFAULT,
    "FOCUS_TIME": GoogleCalendarEventTypeV1.FOCUS_TIME,
    "FROM_GMAIL": GoogleCalendarEventTypeV1.FROM_GMAIL,
    "OUT_OF_OFFICE": GoogleCalendarEventTypeV1.OUT_OF_OFFICE,
}
_SOURCE_EVENT_TYPES = {
    GoogleCalendarEventTypeV1.DEFAULT: "DEFAULT",
    GoogleCalendarEventTypeV1.FOCUS_TIME: "FOCUS_TIME",
    GoogleCalendarEventTypeV1.FROM_GMAIL: "FROM_GMAIL",
    GoogleCalendarEventTypeV1.OUT_OF_OFFICE: "OUT_OF_OFFICE",
}


class GoogleCalendarMcpShapeError(McpIngestionError):
    """The exact custodied Calendar MCP result is not a qualified structured result."""


class GoogleCalendarMcpIngestionV1:
    def __init__(
        self,
        authority: GoogleCalendarMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.source.enabled:
            raise ValueError("Google Calendar MCP ingestion requires enabled authority")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        self._calls = 0

    async def snapshot(self, *, observed_at: datetime) -> GoogleCalendarMcpRunResultV1:
        self._calls = 0
        self._validate_time(observed_at)
        catalog = await self._qualified_catalog()
        exchanges: list[McpCapturedExchangeV1] = []
        receipts: list[tuple[str, McpIngestionReceiptV1]] = []

        discovered = await self._list_calendars(
            observed_at,
            exchanges=exchanges,
            receipts=receipts,
        )
        selected = self._authority.source.selected_subjects[0].selected_calendars
        missing = [item.calendar_id for item in selected if item.calendar_id not in discovered]
        if missing:
            raise GoogleCalendarMcpShapeError(
                "Google Calendar MCP omitted an explicitly selected calendar"
            )

        snapshots: list[GoogleCalendarMcpCalendarSnapshotV1] = []
        event_identities: list[str] = []
        for selection in selected:
            events = await self._list_events(
                selection.calendar_id,
                observed_at,
                exchanges=exchanges,
                receipts=receipts,
            )
            snapshots.append(
                GoogleCalendarMcpCalendarSnapshotV1(
                    calendar=discovered[selection.calendar_id],
                    events=events,
                )
            )
            event_identities.extend(
                f"{selection.calendar_id}:{event.event_id}" for event in events
            )

        manifest = GoogleCalendarMcpCycleManifestV1(
            installation_generation=self._authority.source.installation_generation,
            principal_email=self._authority.verified_principal_email,
            tool_catalog_digest=catalog.digest,
            tool_profile_digest=catalog.profile_digest(
                self._authority.mcp.allowed_tool_names
            ),
            exchange_digests=tuple(
                google_calendar_mcp_exchange_digest_v1(exchange) for exchange in exchanges
            ),
            calendar_ids=tuple(item.calendar.calendar_id for item in snapshots),
            event_ids=tuple(event_identities),
        )
        return GoogleCalendarMcpRunResultV1(
            catalog=catalog,
            manifest=manifest,
            calendars=tuple(snapshots),
            exchanges=tuple(exchanges),
            call_receipts=tuple(receipts),
        )

    async def get_event(
        self,
        *,
        calendar_id: str,
        event_id: str,
        observed_at: datetime,
    ) -> GoogleCalendarMcpLookupResultV1:
        self._calls = 0
        self._validate_time(observed_at)
        selected_calendar = self._selected_calendar(calendar_id)
        event_id = _bounded_text(event_id, label="requested event ID", maximum=2048)
        await self._qualified_catalog()
        exchange, receipt = await self._call(
            "get_event",
            {"calendarId": selected_calendar, "eventId": event_id},
            resource_kind="google_calendar_mcp_event",
            resource_id=_custody_resource_id("event", selected_calendar, event_id),
            observed_at=observed_at,
        )
        event = _event_reference(_structured(exchange, label="event"))
        self._validate_selected_event_types((event,))
        if event.event_id != event_id:
            raise GoogleCalendarMcpShapeError(
                "Google Calendar MCP returned a different requested event"
            )
        return GoogleCalendarMcpLookupResultV1(
            calendar_id=selected_calendar,
            events=(event,),
            exchanges=(exchange,),
            call_receipts=(("get_event", receipt),),
        )

    async def search_primary(
        self,
        query: str,
        *,
        observed_at: datetime,
    ) -> GoogleCalendarMcpLookupResultV1:
        self._calls = 0
        self._validate_time(observed_at)
        query = _bounded_text(query, label="search query", maximum=1024)
        await self._qualified_catalog()
        primary_calendar = self._authority.verified_principal_email
        exchanges: list[McpCapturedExchangeV1] = []
        receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        events: dict[str, GoogleCalendarEventReferenceV1] = {}
        cursor: str | None = None
        seen_cursors: set[str] = set()
        pages = 0
        while True:
            pages += 1
            if pages > self._authority.source.limits.max_pages_per_lease:
                raise McpIngestionError("Google Calendar MCP search page bound exceeded")
            arguments: dict[str, JsonValue] = {
                "query": query,
                "pageSize": self._authority.source.limits.page_size,
            }
            if cursor is not None:
                arguments["pageToken"] = cursor
            exchange, receipt = await self._call(
                "search_events",
                arguments,
                resource_kind="google_calendar_mcp_search_page",
                resource_id=_custody_resource_id("search-page", query, cursor),
                observed_at=observed_at,
            )
            exchanges.append(exchange)
            receipts.append(("search_events", receipt))
            page, next_cursor = _search_page(exchange)
            self._validate_page_size(page, label="search")
            self._validate_selected_event_types(page)
            _merge_events(events, page)
            if len(events) > self._authority.source.limits.max_events_per_lease:
                raise McpIngestionError("Google Calendar MCP search event bound exceeded")
            if next_cursor is None:
                break
            if next_cursor in seen_cursors:
                raise GoogleCalendarMcpShapeError(
                    "Google Calendar MCP repeated a search cursor"
                )
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        return GoogleCalendarMcpLookupResultV1(
            calendar_id=primary_calendar,
            events=tuple(sorted(events.values(), key=lambda item: item.event_id)),
            exchanges=tuple(exchanges),
            call_receipts=tuple(receipts),
        )

    async def _qualified_catalog(self) -> McpToolCatalogV1:
        catalog = await self._client.discover()
        try:
            profile = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError(
                "Google Calendar MCP catalog omitted a required tool"
            ) from error
        if profile != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Google Calendar MCP selected tool profile changed")
        return catalog

    async def _list_calendars(
        self,
        observed_at: datetime,
        *,
        exchanges: list[McpCapturedExchangeV1],
        receipts: list[tuple[str, McpIngestionReceiptV1]],
    ) -> dict[str, GoogleCalendarMcpCalendarV1]:
        calendars: dict[str, GoogleCalendarMcpCalendarV1] = {}
        cursor: str | None = None
        seen_cursors: set[str] = set()
        pages = 0
        while True:
            pages += 1
            if pages > self._authority.source.limits.max_pages_per_lease:
                raise McpIngestionError("Google Calendar MCP calendar page bound exceeded")
            arguments: dict[str, JsonValue] = {
                "pageSize": self._authority.source.limits.page_size
            }
            if cursor is not None:
                arguments["pageToken"] = cursor
            exchange, receipt = await self._call(
                "list_calendars",
                arguments,
                resource_kind="google_calendar_mcp_calendar_page",
                resource_id=_custody_resource_id("calendar-page", cursor),
                observed_at=observed_at,
            )
            exchanges.append(exchange)
            receipts.append(("list_calendars", receipt))
            page, next_cursor = _calendar_page(exchange)
            self._validate_page_size(page, label="calendar")
            for calendar in page:
                previous = calendars.get(calendar.calendar_id)
                if previous is not None and previous != calendar:
                    raise GoogleCalendarMcpShapeError(
                        "Google Calendar MCP repeated a calendar with conflicting metadata"
                    )
                calendars[calendar.calendar_id] = calendar
            if next_cursor is None:
                return calendars
            if next_cursor in seen_cursors:
                raise GoogleCalendarMcpShapeError(
                    "Google Calendar MCP repeated a calendar cursor"
                )
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    async def _list_events(
        self,
        calendar_id: str,
        observed_at: datetime,
        *,
        exchanges: list[McpCapturedExchangeV1],
        receipts: list[tuple[str, McpIngestionReceiptV1]],
    ) -> tuple[GoogleCalendarEventReferenceV1, ...]:
        events: dict[str, GoogleCalendarEventReferenceV1] = {}
        cursor: str | None = None
        seen_cursors: set[str] = set()
        pages = 0
        while True:
            pages += 1
            if pages > self._authority.source.limits.max_pages_per_lease:
                raise McpIngestionError("Google Calendar MCP event page bound exceeded")
            arguments: dict[str, JsonValue] = {
                "calendarId": calendar_id,
                "pageSize": self._authority.source.limits.page_size,
                "eventType": [
                    _SOURCE_EVENT_TYPES[event_type]
                    for event_type in self._authority.source.selected_event_types
                ],
            }
            if cursor is not None:
                arguments["pageToken"] = cursor
            exchange, receipt = await self._call(
                "list_events",
                arguments,
                resource_kind="google_calendar_mcp_event_page",
                resource_id=_custody_resource_id("event-page", calendar_id, cursor),
                observed_at=observed_at,
            )
            exchanges.append(exchange)
            receipts.append(("list_events", receipt))
            page, next_cursor = _event_page(exchange)
            self._validate_page_size(page, label="event")
            self._validate_selected_event_types(page)
            _merge_events(events, page)
            if len(events) > self._authority.source.limits.max_events_per_lease:
                raise McpIngestionError("Google Calendar MCP event bound exceeded")
            if next_cursor is None:
                return tuple(sorted(events.values(), key=lambda item: item.event_id))
            if next_cursor in seen_cursors:
                raise GoogleCalendarMcpShapeError(
                    "Google Calendar MCP repeated an event cursor"
                )
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    async def _call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
        observed_at: datetime,
    ) -> tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]:
        self._calls += 1
        if self._calls > self._authority.source.limits.max_requests_per_lease:
            raise McpIngestionError("Google Calendar MCP request bound exceeded")
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority.mcp,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.google_calendar",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority.mcp, plan, self._client)
        receipt = capture_mcp_exchange_v1(
            self._authority.mcp,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        return exchange, receipt

    def _selected_calendar(self, calendar_id: str) -> str:
        calendar_id = _bounded_text(calendar_id, label="calendar ID", maximum=2048)
        selected = self._authority.source.selected_subjects[0].selected_calendars
        if all(item.calendar_id != calendar_id for item in selected):
            raise McpIngestionError("Google Calendar MCP calendar is outside source authority")
        return calendar_id

    def _validate_page_size(self, page: tuple[object, ...], *, label: str) -> None:
        if len(page) > self._authority.source.limits.page_size:
            raise GoogleCalendarMcpShapeError(
                f"Google Calendar MCP {label} page exceeded the requested size"
            )

    def _validate_selected_event_types(
        self, events: tuple[GoogleCalendarEventReferenceV1, ...]
    ) -> None:
        selected = frozenset(self._authority.source.selected_event_types)
        if any(event.event_type not in selected for event in events):
            raise GoogleCalendarMcpShapeError(
                "Google Calendar MCP returned an event outside selected event types"
            )

    @staticmethod
    def _validate_time(observed_at: datetime) -> None:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Google Calendar MCP observation time must be timezone-aware")


def _structured(exchange: McpCapturedExchangeV1, *, label: str) -> dict[str, object]:
    value = exchange.derived_structured_content
    if type(value) is not dict:
        raise GoogleCalendarMcpShapeError(
            f"Google Calendar MCP {label} is not a qualified object"
        )
    exact = exchange.result.get("structuredContent")
    if exact is not None and exact != value:
        raise GoogleCalendarMcpShapeError(
            f"Google Calendar MCP {label} derived content disagrees with exact result"
        )
    return cast(dict[str, object], value)


def _calendar_page(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[GoogleCalendarMcpCalendarV1, ...], str | None]:
    value = _structured(exchange, label="calendar page")
    if not set(value) <= {"calendars", "nextPageToken"} or "calendars" not in value:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP calendar page has invalid fields")
    raw_calendars = value["calendars"]
    if type(raw_calendars) is not list:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP calendar page is malformed")
    calendars: list[GoogleCalendarMcpCalendarV1] = []
    for raw in raw_calendars:
        if type(raw) is not dict or set(raw) != {"id", "summary", "description", "timeZone"}:
            raise GoogleCalendarMcpShapeError("Google Calendar MCP calendar has invalid fields")
        item = cast(dict[str, object], raw)
        try:
            calendars.append(
                GoogleCalendarMcpCalendarV1(
                    calendar_id=_bounded_text(item["id"], label="calendar ID", maximum=2048),
                    summary=_text(item["summary"], label="calendar summary", maximum=8192),
                    description=_text(
                        item["description"], label="calendar description", maximum=65_536
                    ),
                    time_zone=_bounded_text(
                        item["timeZone"], label="calendar time zone", maximum=1024
                    ),
                )
            )
        except (ValueError, ValidationError) as error:
            raise GoogleCalendarMcpShapeError(
                "Google Calendar MCP calendar has invalid values"
            ) from error
    return tuple(calendars), _cursor(value.get("nextPageToken"))


def _event_page(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[GoogleCalendarEventReferenceV1, ...], str | None]:
    value = _structured(exchange, label="event page")
    if not set(value) <= _EVENT_PAGE_FIELDS or "events" not in value:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP event page has invalid fields")
    raw_events = value["events"]
    if type(raw_events) is not list:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP event page is malformed")
    return tuple(_event_reference(raw) for raw in raw_events), _cursor(
        value.get("nextPageToken")
    )


def _search_page(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[GoogleCalendarEventReferenceV1, ...], str | None]:
    value = _structured(exchange, label="search page")
    if not set(value) <= {"events", "nextPageToken"} or "events" not in value:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP search page has invalid fields")
    raw_events = value["events"]
    if type(raw_events) is not list:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP search page is malformed")
    return tuple(_event_reference(raw) for raw in raw_events), _cursor(
        value.get("nextPageToken")
    )


def _event_reference(raw: object) -> GoogleCalendarEventReferenceV1:
    if type(raw) is not dict or not {"id"} <= set(raw) <= _EVENT_FIELDS:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP event has invalid fields")
    item = cast(dict[str, object], raw)
    event_type_raw = item.get("eventType", "DEFAULT")
    if type(event_type_raw) is not str or event_type_raw not in _MCP_EVENT_TYPES:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP event type is not selected")
    status_raw = item.get("status", "confirmed")
    try:
        return GoogleCalendarEventReferenceV1(
            event_id=_bounded_text(item["id"], label="event ID", maximum=2048),
            status=GoogleCalendarEventStatusV1(
                _bounded_text(status_raw, label="event status", maximum=32)
            ),
            event_type=_MCP_EVENT_TYPES[event_type_raw],
            updated=(
                None
                if item.get("updated") is None
                else _bounded_text(item["updated"], label="event updated time", maximum=128)
            ),
            recurring_event_id=(
                None
                if item.get("recurringEventId") is None
                else _bounded_text(
                    item["recurringEventId"], label="recurring event ID", maximum=2048
                )
            ),
        )
    except (ValueError, ValidationError) as error:
        raise GoogleCalendarMcpShapeError("Google Calendar MCP event has invalid values") from error


def _merge_events(
    destination: dict[str, GoogleCalendarEventReferenceV1],
    page: tuple[GoogleCalendarEventReferenceV1, ...],
) -> None:
    for event in page:
        previous = destination.get(event.event_id)
        if previous is not None and previous != event:
            raise GoogleCalendarMcpShapeError(
                "Google Calendar MCP repeated an event with conflicting metadata"
            )
        destination[event.event_id] = event


def _cursor(value: object) -> str | None:
    if value is None:
        return None
    return _bounded_text(value, label="page cursor", maximum=2048)


def _custody_resource_id(label: str, *values: str | None) -> str:
    basis = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    return f"{label}/{hashlib.sha256(basis).hexdigest()}"


def _bounded_text(value: object, *, label: str, maximum: int) -> str:
    text = _text(value, label=label, maximum=maximum)
    if not text.strip():
        raise GoogleCalendarMcpShapeError(f"Google Calendar MCP {label} is malformed")
    return text


def _text(value: object, *, label: str, maximum: int) -> str:
    if (
        type(value) is not str
        or len(value) > maximum
        or any(ord(char) < 32 and char not in "\t\n\r" for char in value)
    ):
        raise GoogleCalendarMcpShapeError(f"Google Calendar MCP {label} is malformed")
    return unicodedata.normalize("NFC", value)


__all__ = [
    "GoogleCalendarMcpIngestionV1",
    "GoogleCalendarMcpShapeError",
]
