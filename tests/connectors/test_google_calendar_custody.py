from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.google_calendar import (
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GoogleCalendarAcquisitionError,
    GoogleCalendarAcquisitionLimitsV1,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarEventTypeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarReadOnlyClientV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
    capture_google_calendar_acl_page_v1,
    capture_google_calendar_event_page_v1,
    capture_google_calendar_list_page_v1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
    ingestion_topic_v1,
)
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "google_calendar" / "contracts_v1"
SUBJECT = "operator@example.invalid"
CALENDAR = "team-calendar@example.invalid"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _configuration(base_url: str, *, generation: int = 7) -> GoogleCalendarInstallationConfigV1:
    return GoogleCalendarInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="google-calendar:synthetic",
        connector_installation_id="google-calendar-installation-synthetic",
        installation_generation=generation,
        enabled=True,
        api_url=base_url,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN"
        ),
        authorization_mode=GoogleCalendarAuthorizationModeV1.USER_OAUTH,
        granted_scopes=GOOGLE_CALENDAR_READONLY_SCOPES,
        selected_subjects=(
            GoogleCalendarSubjectV1(
                email_address=SUBJECT,
                owner_principal_id=f"principal:{SUBJECT}",
                selected_calendars=(
                    GoogleCalendarSelectedCalendarV1(calendar_id=SUBJECT),
                    GoogleCalendarSelectedCalendarV1(calendar_id=CALENDAR),
                ),
            ),
        ),
        selected_event_types=(
            GoogleCalendarEventTypeV1.DEFAULT,
            GoogleCalendarEventTypeV1.FROM_GMAIL,
        ),
        limits=GoogleCalendarAcquisitionLimitsV1(page_size=3),
        http_limits=SourceHttpLimitsV1(max_attempts=1),
    )


def _client(configuration: GoogleCalendarInstallationConfigV1) -> GoogleCalendarReadOnlyClientV1:
    return GoogleCalendarReadOnlyClientV1(
        configuration,
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic-never-log")),
        credential_subject=SUBJECT,
    )


def _decode(objects: InMemoryRawObjectStore, object_key: str) -> dict[str, object]:
    return json.loads(objects.read(object_key))


def test_calendar_list_page_custody_preserves_exact_bytes_and_cursor_lineage() -> None:
    with mock_source([(200, {}, _fixture("calendar_list_page.json"))]) as (base_url, _):
        configuration = _configuration(base_url)
        page = _client(configuration).list_calendar_list_page(SUBJECT, sync_token="calendar-sync-1")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    receipt = capture_google_calendar_list_page_v1(
        configuration,
        SUBJECT,
        page,
        requested_sync_token="calendar-sync-1",
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert receipt.resource_kind == "google_calendar_calendar_list_page"
    assert receipt.stream_name == "fyralis.v1.raw.google_calendar"
    bundle = _decode(objects, receipt.object_receipt.object_key)
    assert bundle["schema_version"] == "google-calendar-raw-page-v1"
    assert bundle["collection"] == "calendar_list"
    assert bundle["credential_subject"] == SUBJECT
    assert bundle["calendar_id"] is None
    assert bundle["requested_page_token"] is None
    assert bundle["requested_sync_token"] == "calendar-sync-1"
    assert bundle["next_page_token"] == "calendar-page-2"
    assert bundle["next_sync_token"] is None
    assert base64.b64decode(str(bundle["provider_response_base64"])) == _fixture(
        "calendar_list_page.json"
    )
    assert "synthetic-never-log" not in json.dumps(bundle)


def test_event_and_acl_pages_have_independent_calendar_collection_identity() -> None:
    with mock_source(
        [
            (200, {}, _fixture("events_page.json")),
            (200, {}, _fixture("acl_page.json")),
        ]
    ) as (base_url, _):
        configuration = _configuration(base_url)
        client = _client(configuration)
        event_page = client.list_events_page(SUBJECT, CALENDAR, page_token="events-page-1")
        acl_page = client.list_acl_page(SUBJECT, CALENDAR, sync_token="acl-sync-1")
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    event_receipt = capture_google_calendar_event_page_v1(
        configuration,
        SUBJECT,
        event_page,
        requested_page_token="events-page-1",
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    acl_receipt = capture_google_calendar_acl_page_v1(
        configuration,
        SUBJECT,
        acl_page,
        requested_sync_token="acl-sync-1",
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert event_receipt.resource_kind == "google_calendar_event_page"
    assert acl_receipt.resource_kind == "google_calendar_acl_page"
    assert event_receipt.capture_id != acl_receipt.capture_id
    assert event_receipt.resource_id != acl_receipt.resource_id
    event_bundle = _decode(objects, event_receipt.object_receipt.object_key)
    acl_bundle = _decode(objects, acl_receipt.object_receipt.object_key)
    assert event_bundle["calendar_id"] == CALENDAR
    assert event_bundle["requested_page_token"] == "events-page-1"
    assert event_bundle["next_sync_token"] == "events-sync-2"
    assert acl_bundle["calendar_id"] == CALENDAR
    assert acl_bundle["requested_sync_token"] == "acl-sync-1"
    assert acl_bundle["next_sync_token"] == "acl-sync-2"

    with pytest.raises(TypeError, match="requires an event page"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            acl_page,  # type: ignore[arg-type]
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )


def test_exact_duplicate_and_partial_publish_resume_without_provider_refetch() -> None:
    with mock_source([(200, {}, _fixture("events_page.json"))]) as (base_url, requests):
        configuration = _configuration(base_url)
        page = _client(configuration).list_events_page(SUBJECT, CALENDAR)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)

    with pytest.raises(RawCustodyError, match="broker publish"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            page,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
    broker.fail_publishes = False
    first = capture_google_calendar_event_page_v1(
        configuration,
        SUBJECT,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    duplicate = capture_google_calendar_event_page_v1(
        configuration,
        SUBJECT,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert len(requests) == 1
    assert objects.write_count == 1
    assert broker.publish_count == 1
    assert duplicate == first


def test_same_page_identity_with_different_provider_bytes_conflicts() -> None:
    with mock_source([(200, {}, _fixture("events_page.json"))]) as (base_url, _):
        configuration = _configuration(base_url)
        page = _client(configuration).list_events_page(SUBJECT, CALENDAR)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    capture_google_calendar_event_page_v1(
        configuration,
        SUBJECT,
        page,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    changed = page.model_copy(update={"raw_response": page.raw_response + b" "})

    with pytest.raises(RawCustodyConflict, match="different bytes"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            changed,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )


def test_capture_rejects_mixed_cursor_forms_wrong_calendar_and_generation_change() -> None:
    with mock_source([(200, {}, _fixture("events_page.json"))]) as (base_url, _):
        configuration = _configuration(base_url)
        page = _client(configuration).list_events_page(SUBJECT, CALENDAR)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(ValueError, match="at most one request cursor"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            page,
            requested_page_token="page-1",
            requested_sync_token="sync-1",
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    substituted = page.model_copy(update={"calendar_id": "other@example.invalid"})
    with pytest.raises(GoogleCalendarAcquisitionError, match="calendar is not selected"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            substituted,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    cross_subject = page.model_copy(update={"credential_subject": "other@example.invalid"})
    with pytest.raises(GoogleCalendarAcquisitionError, match="credential subject"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            cross_subject,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    old_generation = page.model_copy(update={"installation_generation": 6})
    with pytest.raises(GoogleCalendarAcquisitionError, match="generation"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            old_generation,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    changed = _configuration(base_url, generation=8)
    configurations = iter((configuration, changed))
    with pytest.raises(GoogleCalendarAcquisitionError, match="authority changed"):
        capture_google_calendar_event_page_v1(
            configuration,
            SUBJECT,
            page,
            current_configuration=lambda: next(configurations),
            objects=objects,
            broker=broker,
        )
    assert objects.write_count == 0
    assert broker.publish_count == 0


def test_provider_request_rejects_mixed_cursor_forms_before_http() -> None:
    with mock_source([]) as (base_url, requests):
        configuration = _configuration(base_url)
        with pytest.raises(ValueError, match="at most one request cursor"):
            _client(configuration).list_events_page(
                SUBJECT,
                CALENDAR,
                page_token="page-1",
                sync_token="sync-1",
            )
    assert requests == []


def test_google_calendar_topic_catalog_activates_only_raw() -> None:
    assert ingestion_topic_v1("raw", "google_calendar") == "fyralis.v1.raw.google_calendar"
    for stage in ("normalized", "control", "dlq"):
        with pytest.raises(ValueError, match="not active"):
            ingestion_topic_v1(stage, "google_calendar")
