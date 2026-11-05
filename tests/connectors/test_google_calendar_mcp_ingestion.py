from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue

from fyralis.connectors.google_calendar import (
    GOOGLE_CALENDAR_MCP_TOOLS,
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GoogleCalendarAcquisitionLimitsV1,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarEventTypeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarMcpIngestionV1,
    GoogleCalendarMcpInstallationAuthorityV1,
    GoogleCalendarMcpRunResultV1,
    GoogleCalendarMcpShapeError,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpRateLimitError,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId

NOW = datetime(2026, 11, 4, 12, tzinfo=UTC)
SUBJECT = "operator@example.invalid"
TEAM_CALENDAR = "team-calendar@example.invalid"
FIXTURES = Path(__file__).parent / "fixtures" / "google_calendar" / "mcp_v1"


def _fixture(name: str) -> dict[str, JsonValue]:
    value = json.loads((FIXTURES / name).read_bytes())
    assert isinstance(value, dict)
    return cast(dict[str, JsonValue], value)


def _tool(
    name: str,
    properties: dict[str, JsonValue],
    required: tuple[str, ...] = (),
) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
        annotations={
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
        },
    )


def _catalog(*, event_required: tuple[str, ...] = ("eventId",)) -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="google-calendar",
        server_version="fixture-1",
        tools=(
            _tool(
                "get_event",
                {"eventId": {"type": "string"}, "calendarId": {"type": "string"}},
                event_required,
            ),
            _tool(
                "list_calendars",
                {},
            ),
            _tool(
                "list_events",
                {
                    "calendarId": {"type": "string"},
                    "pageSize": {"type": "integer"},
                    "pageToken": {"type": "string"},
                    "eventType": {"type": "array"},
                    "eventTypeFilter": {"type": "array"},
                    "startTime": {"type": "string"},
                    "endTime": {"type": "string"},
                    "timeZone": {"type": "string"},
                    "orderBy": {"type": "string"},
                    "fullText": {"type": "string"},
                },
            ),
            _tool(
                "search_events",
                {
                    "query": {"type": "string"},
                    "pageSize": {"type": "integer"},
                    "pageToken": {"type": "string"},
                },
                ("query",),
            ),
        ),
    )


def _source(
    *,
    generation: int = 7,
    enabled: bool = True,
    authorization_mode: GoogleCalendarAuthorizationModeV1 = (
        GoogleCalendarAuthorizationModeV1.USER_OAUTH
    ),
    limits: GoogleCalendarAcquisitionLimitsV1 | None = None,
) -> GoogleCalendarInstallationConfigV1:
    return GoogleCalendarInstallationConfigV1(
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id=SourceInstanceId("google-calendar:synthetic"),
        connector_installation_id="google-calendar-installation-synthetic",
        installation_generation=generation,
        enabled=enabled,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN"
        ),
        authorization_mode=authorization_mode,
        granted_scopes=GOOGLE_CALENDAR_READONLY_SCOPES,
        selected_subjects=(
            GoogleCalendarSubjectV1(
                email_address=SUBJECT,
                owner_principal_id=PrincipalId(f"principal:{SUBJECT}"),
                selected_calendars=(
                    GoogleCalendarSelectedCalendarV1(calendar_id=SUBJECT),
                    GoogleCalendarSelectedCalendarV1(calendar_id=TEAM_CALENDAR),
                ),
            ),
        ),
        limits=limits or GoogleCalendarAcquisitionLimitsV1(page_size=2),
    )


def _authority(
    *,
    catalog: McpToolCatalogV1 | None = None,
    source: GoogleCalendarInstallationConfigV1 | None = None,
    principal: str = SUBJECT,
) -> GoogleCalendarMcpInstallationAuthorityV1:
    catalog = catalog or _catalog()
    source = source or _source()
    mcp = McpInstallationAuthorityV1(
        enabled=source.enabled,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="google_calendar",
        protocol_mode="modern",
        server_url="https://calendarmcp.googleapis.com/mcp/v1",
        credential_reference="secret://google/calendar/oauth",
        allowed_tool_names=GOOGLE_CALENDAR_MCP_TOOLS,
        expected_tool_profile_digest=catalog.profile_digest(GOOGLE_CALENDAR_MCP_TOOLS),
        max_result_bytes=1_048_576,
    )
    return GoogleCalendarMcpInstallationAuthorityV1(
        source=source,
        mcp=mcp,
        verified_principal_email=principal,
    )


class _Client:
    def __init__(self, catalog: McpToolCatalogV1) -> None:
        self.catalog = catalog
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.repeat_calendar_cursor = False
        self.malformed_calendars = False
        self.malformed_events = False
        self.event_id = "event-team-1"
        self.event_type_override: str | None = None

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        if tool_name == "list_calendars":
            first = _fixture("calendars_page_1.json")
            second = _fixture("calendars_page_2.json")
            structured = {"calendars": [*first["calendars"], *second["calendars"]]}
            if self.repeat_calendar_cursor:
                structured["nextPageToken"] = "page-2"
            if self.malformed_calendars:
                structured = {"nextPageToken": "page-2"}
        elif tool_name == "list_events":
            structured = _fixture(
                "subject_events.json" if arguments["calendarId"] == SUBJECT else "team_events.json"
            )
            if self.malformed_events:
                structured = {"items": []}
        elif tool_name == "get_event":
            structured = {**_fixture("event.json"), "id": self.event_id}
        elif tool_name == "search_events":
            structured = _fixture("search_events.json")
        else:  # pragma: no cover - exact authority prevents this path
            raise AssertionError(tool_name)
        if self.event_type_override is not None:
            if tool_name == "get_event":
                structured["eventType"] = self.event_type_override
            elif tool_name in {"list_events", "search_events"}:
                events = structured["events"]
                assert isinstance(events, list) and isinstance(events[0], dict)
                events[0]["eventType"] = self.event_type_override
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "content": [{"type": "text", "text": "sanitized Calendar fixture"}],
                "structuredContent": structured,
                "isError": False,
            },
            derived_structured_content=structured,
        )


def _run(
    authority: GoogleCalendarMcpInstallationAuthorityV1,
    client: _Client,
    *,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
) -> tuple[GoogleCalendarMcpRunResultV1, InMemoryRawObjectStore, InMemoryRawBroker]:
    objects = objects or InMemoryRawObjectStore()
    broker = broker or InMemoryRawBroker()
    result = asyncio.run(
        GoogleCalendarMcpIngestionV1(
            authority,
            client,
            objects=objects,
            broker=broker,
        ).snapshot(observed_at=NOW)
    )
    return result, objects, broker


def test_calendar_mcp_custodies_bounded_snapshot_without_claiming_lifecycle_completeness() -> None:
    catalog = _catalog()
    result, objects, broker = _run(_authority(catalog=catalog), _Client(catalog))

    assert result.manifest.complete is False
    assert result.manifest.coverage == "bounded_snapshot"
    assert result.manifest.principal_email == SUBJECT
    assert result.manifest.calendar_ids == (SUBJECT, TEAM_CALENDAR)
    assert result.manifest.event_ids == (
        f"{SUBJECT}:event-subject-1",
        f"{TEAM_CALENDAR}:event-team-1",
    )
    assert objects.write_count == 3
    assert broker.publish_count == 3
    assert [name for name, _ in result.call_receipts] == [
        "list_calendars",
        "list_events",
        "list_events",
    ]
    raw = objects.read(result.call_receipts[-1][1].custody.object_receipt.object_key)
    assert deserialize_mcp_exchange_v1(raw).tool_definition.name == "list_events"


def test_calendar_mcp_snapshots_selected_group_calendar_without_expanding_to_primary() -> None:
    catalog = _catalog()
    source = _source()
    subject = source.selected_subjects[0].model_copy(
        update={
            "selected_calendars": (
                GoogleCalendarSelectedCalendarV1(calendar_id=TEAM_CALENDAR),
            )
        }
    )
    source = source.model_copy(update={"selected_subjects": (subject,)})
    authority = _authority(catalog=catalog, source=source)
    client = _Client(catalog)

    result, _, _ = _run(authority, client)

    assert result.manifest.calendar_ids == (TEAM_CALENDAR,)
    assert [call for call in client.calls if call[0] == "list_events"] == [
        (
            "list_events",
            {
                "calendarId": TEAM_CALENDAR,
                "pageSize": 2,
                "eventType": ["DEFAULT", "FROM_GMAIL"],
            },
        )
    ]
    with pytest.raises(McpIngestionError, match="primary calendar is outside source authority"):
        asyncio.run(
            GoogleCalendarMcpIngestionV1(
                authority,
                _Client(catalog),
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
            ).search_primary("launch", observed_at=NOW)
        )


def test_calendar_mcp_supports_exact_get_and_primary_search_as_separate_bounded_lookups() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    ingestion = GoogleCalendarMcpIngestionV1(
        authority,
        _Client(catalog),
        objects=objects,
        broker=broker,
    )

    exact = asyncio.run(
        ingestion.get_event(
            calendar_id=TEAM_CALENDAR,
            event_id="event-team-1",
            observed_at=NOW,
        )
    )
    searched = asyncio.run(ingestion.search_primary("authorization review", observed_at=NOW))

    assert exact.events[0].event_id == "event-team-1"
    assert exact.events[0].status is GoogleCalendarEventStatusV1.CONFIRMED
    assert searched.calendar_id == SUBJECT
    assert searched.events[0].event_id == "event-subject-1"
    assert objects.write_count == 2
    assert broker.publish_count == 2


def test_calendar_mcp_rejects_authority_principal_generation_endpoint_and_write_tools() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)

    with pytest.raises(ValueError, match="verified principal"):
        _authority(catalog=catalog, principal="other@example.invalid")
    with pytest.raises(ValueError, match="generic MCP authority"):
        GoogleCalendarMcpInstallationAuthorityV1(
            source=authority.source,
            mcp=authority.mcp.model_copy(update={"installation_generation": 8}),
            verified_principal_email=SUBJECT,
        )
    with pytest.raises(ValueError, match="official hosted endpoint"):
        GoogleCalendarMcpInstallationAuthorityV1(
            source=authority.source,
            mcp=authority.mcp.model_copy(update={"server_url": "https://example.invalid/mcp"}),
            verified_principal_email=SUBJECT,
        )
    with pytest.raises(ValueError, match="exact read-only tool set"):
        GoogleCalendarMcpInstallationAuthorityV1(
            source=authority.source,
            mcp=authority.mcp.model_copy(
                update={"allowed_tool_names": (*GOOGLE_CALENDAR_MCP_TOOLS, "update_event")}
            ),
            verified_principal_email=SUBJECT,
        )


def test_calendar_mcp_requires_user_oauth_enabled_authority_and_pinned_schema() -> None:
    catalog = _catalog()
    with pytest.raises(ValueError, match="user OAuth"):
        _authority(
            catalog=catalog,
            source=_source(
                authorization_mode=GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION
            ),
        )
    with pytest.raises(ValueError, match="enabled authority"):
        GoogleCalendarMcpIngestionV1(
            _authority(catalog=catalog, source=_source(enabled=False)),
            _Client(catalog),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )

    changed = _catalog(event_required=())
    with pytest.raises(McpIngestionError, match="selected tool profile changed"):
        _run(_authority(catalog=catalog), _Client(changed))


def test_calendar_mcp_rejects_repeated_cursor_after_preserving_both_exact_pages() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.repeat_calendar_cursor = True
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GoogleCalendarMcpShapeError, match="unusable continuation"):
        _run(_authority(catalog=catalog), client, objects=objects, broker=broker)

    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_calendar_mcp_rejects_malformed_shape_only_after_exact_custody() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.malformed_events = True
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GoogleCalendarMcpShapeError, match="event page"):
        _run(_authority(catalog=catalog), client, objects=objects, broker=broker)

    assert objects.write_count == 2
    assert broker.publish_count == 2


def test_calendar_mcp_rejects_calendar_page_missing_required_items_after_custody() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.malformed_calendars = True
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GoogleCalendarMcpShapeError, match="calendar page"):
        _run(_authority(catalog=catalog), client, objects=objects, broker=broker)

    assert objects.write_count == 1
    assert broker.publish_count == 1


@pytest.mark.parametrize("operation", ("snapshot", "get_event", "search"))
def test_calendar_mcp_rejects_unselected_event_types_on_every_read_path(
    operation: str,
) -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.event_type_override = "FOCUS_TIME"
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    ingestion = GoogleCalendarMcpIngestionV1(
        _authority(catalog=catalog), client, objects=objects, broker=broker
    )

    with pytest.raises(GoogleCalendarMcpShapeError, match="outside selected event types"):
        if operation == "snapshot":
            asyncio.run(ingestion.snapshot(observed_at=NOW))
        elif operation == "get_event":
            asyncio.run(
                ingestion.get_event(
                    calendar_id=TEAM_CALENDAR,
                    event_id="event-team-1",
                    observed_at=NOW,
                )
            )
        else:
            asyncio.run(ingestion.search_primary("authorization review", observed_at=NOW))

    assert objects.write_count > 0
    assert broker.publish_count == objects.write_count


def test_calendar_mcp_custody_identity_bounds_exact_maximum_provider_ids() -> None:
    catalog = _catalog()
    long_calendar_id = "c" * 2048
    long_event_id = "e" * 2048
    base = _source()
    source = base.model_copy(
        update={
            "selected_subjects": (
                base.selected_subjects[0].model_copy(
                    update={
                        "selected_calendars": (
                            GoogleCalendarSelectedCalendarV1(calendar_id=SUBJECT),
                            GoogleCalendarSelectedCalendarV1(calendar_id=long_calendar_id),
                        )
                    }
                ),
            )
        }
    )
    authority = _authority(catalog=catalog, source=source)
    client = _Client(catalog)
    client.event_id = long_event_id
    ingestion = GoogleCalendarMcpIngestionV1(
        authority,
        client,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )

    result = asyncio.run(
        ingestion.get_event(
            calendar_id=long_calendar_id,
            event_id=long_event_id,
            observed_at=NOW,
        )
    )

    exchange = result.exchanges[0]
    assert exchange.arguments == {
        "calendarId": long_calendar_id,
        "eventId": long_event_id,
    }
    assert len(result.call_receipts[0][1].resource_id) <= 512


def test_calendar_mcp_request_ceiling_is_scoped_to_each_public_operation() -> None:
    catalog = _catalog()
    limits = GoogleCalendarAcquisitionLimitsV1(
        page_size=2,
        max_requests_per_lease=1,
    )
    authority = _authority(catalog=catalog, source=_source(limits=limits))
    ingestion = GoogleCalendarMcpIngestionV1(
        authority,
        _Client(catalog),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )

    for _ in range(2):
        result = asyncio.run(
            ingestion.get_event(
                calendar_id=TEAM_CALENDAR,
                event_id="event-team-1",
                observed_at=NOW,
            )
        )
        assert result.events[0].event_type is GoogleCalendarEventTypeV1.DEFAULT


def test_calendar_mcp_rejects_out_of_scope_exact_event_after_custody() -> None:
    catalog = _catalog()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    client = _Client(catalog)
    client.event_id = "different-event"
    ingestion = GoogleCalendarMcpIngestionV1(
        _authority(catalog=catalog), client, objects=objects, broker=broker
    )

    with pytest.raises(GoogleCalendarMcpShapeError, match="requested event"):
        asyncio.run(
            ingestion.get_event(
                calendar_id=TEAM_CALENDAR,
                event_id="event-team-1",
                observed_at=NOW,
            )
        )

    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_calendar_mcp_same_snapshot_replays_and_changed_content_conflicts() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    first, _, _ = _run(authority, _Client(catalog), objects=objects, broker=broker)
    second, _, _ = _run(authority, _Client(catalog), objects=objects, broker=broker)

    assert first.manifest == second.manifest
    assert objects.write_count == 3
    assert broker.publish_count == 3

    changed = _Client(catalog)
    original = changed.execute

    async def changed_content(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original(tool_name, arguments)
        if tool_name == "list_events" and arguments["calendarId"] == TEAM_CALENDAR:
            structured = _fixture("team_events.json")
            events = structured["events"]
            assert isinstance(events, list) and isinstance(events[0], dict)
            events[0]["summary"] = "Conflicting content"
            return execution.model_copy(
                update={
                    "result": {**execution.result, "structuredContent": structured},
                    "derived_structured_content": structured,
                }
            )
        return execution

    changed.execute = changed_content  # type: ignore[method-assign]
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        _run(authority, changed, objects=objects, broker=broker)


@pytest.mark.parametrize(
    ("error", "message"),
    (
        (McpIngestionError("MCP authentication failed"), "authentication failed"),
        (McpIngestionError("MCP permission denied"), "permission denied"),
        (McpIngestionError("MCP request timed out"), "request timed out"),
        (McpRateLimitError(1), "rate limited"),
    ),
)
def test_calendar_mcp_propagates_transport_failures_without_custody(
    error: McpIngestionError, message: str
) -> None:
    catalog = _catalog()

    class FailingClient(_Client):
        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            raise error

    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(McpIngestionError, match=message):
        _run(
            _authority(catalog=catalog),
            FailingClient(catalog),
            objects=objects,
            broker=broker,
        )

    assert objects.write_count == 0
    assert broker.publish_count == 0


def test_calendar_mcp_rejects_oversize_exact_result_before_custody() -> None:
    catalog = _catalog()

    class OversizeClient(_Client):
        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            execution = await super().execute(tool_name, arguments)
            return execution.model_copy(
                update={
                    "result": {
                        **execution.result,
                        "content": [{"type": "text", "text": "x" * 2_000}],
                    }
                }
            )

    source = _source()
    authority = _authority(catalog=catalog, source=source)
    authority = authority.model_copy(
        update={"mcp": authority.mcp.model_copy(update={"max_result_bytes": 1024})}
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(McpIngestionError, match="result exceeded"):
        _run(authority, OversizeClient(catalog), objects=objects, broker=broker)

    assert objects.write_count == 0
    assert broker.publish_count == 0
