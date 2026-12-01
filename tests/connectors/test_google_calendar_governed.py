from __future__ import annotations

import json
import resource
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pytest
from pydantic import SecretStr

from fyralis.connectors.google_calendar.client import GoogleCalendarReadOnlyClientV1
from fyralis.connectors.google_calendar.errors import (
    GoogleCalendarAclUnavailable,
    GoogleCalendarAcquisitionError,
)
from fyralis.connectors.google_calendar.governed import (
    GoogleCalendarGovernedAcquisitionWorker,
    GoogleCalendarLoadReceiptV1,
    GoogleCalendarWatchBindingV1,
    GoogleCalendarWatchNotificationV1,
    process_google_calendar_subject_cycle_v1,
    wake_google_calendar_resource_v1,
)
from fyralis.connectors.google_calendar.lifecycle import (
    GoogleCalendarLifecycleCollectionV1,
    PostgresGoogleCalendarLifecycleState,
    google_calendar_acquisition_installation_v1,
    google_calendar_live_resources_v1,
)
from fyralis.connectors.google_calendar.types import (
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.connectors.test_google_calendar_custody import (
    CALENDAR,
    SUBJECT,
    _configuration,
    _fixture,
)
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 29, 19, 0, tzinfo=UTC)


def _terminal_calendar_list_page() -> bytes:
    return json.dumps(
        {"items": [], "nextSyncToken": "calendar-sync-2"},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _worker(connection_factory, base_url: str, *, after_stage=None, limits=None):
    base = _configuration(base_url)
    selected = base.selected_subjects[0].model_copy(
        update={"selected_calendars": (GoogleCalendarSelectedCalendarV1(calendar_id=CALENDAR),)}
    )
    changes: dict[str, object] = {"selected_subjects": (selected,)}
    if limits is not None:
        changes["limits"] = limits
    configuration = base.model_copy(update=changes)
    installation = google_calendar_acquisition_installation_v1(configuration)
    acquisition = PostgresAcquisitionState(connection_factory)
    lifecycle = PostgresGoogleCalendarLifecycleState(connection_factory)
    lifecycle.register_configuration(configuration, now=NOW)
    for acquisition_resource in google_calendar_live_resources_v1(configuration):
        acquisition.register_resource(acquisition_resource, now=NOW)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    worker = GoogleCalendarGovernedAcquisitionWorker(
        state=acquisition,
        lifecycle_state=lifecycle,
        installation=installation,
        configuration=configuration,
        client=GoogleCalendarReadOnlyClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-never-log")),
            credential_subject=SUBJECT,
            current_configuration=lambda: configuration,
        ),
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
        owner_id="calendar-provider-free",
        after_stage=after_stage,
    )
    return worker, acquisition, lifecycle, configuration, installation, objects, broker


def test_subject_cycle_processes_independent_collections_and_reaches_active_event(
    connection_factory,
) -> None:
    responses = [
        (200, {}, _fixture("acl_page.json")),
        (200, {}, _fixture("calendar_list_page.json")),
        (200, {}, _fixture("events_page.json")),
        (200, {}, _terminal_calendar_list_page()),
    ]
    with mock_source(responses) as (base_url, requests):
        worker, _, lifecycle, configuration, _, objects, broker = _worker(
            connection_factory, base_url
        )
        receipts = [
            process_google_calendar_subject_cycle_v1((worker,), now=NOW, max_subjects=1),
            process_google_calendar_subject_cycle_v1(
                (worker,), now=NOW + timedelta(microseconds=1), max_subjects=1
            ),
            process_google_calendar_subject_cycle_v1(
                (worker,), now=NOW + timedelta(microseconds=2), max_subjects=1
            ),
            process_google_calendar_subject_cycle_v1(
                (worker,), now=NOW + timedelta(microseconds=3), max_subjects=1
            ),
        ]

    assert [item.processed for item in receipts] == [1, 1, 1, 1]
    assert [path.split("?", 1)[0] for path, _ in requests] == [
        f"/calendar/v3/calendars/{quote(CALENDAR, safe='')}/acl",
        "/calendar/v3/users/me/calendarList",
        f"/calendar/v3/calendars/{quote(CALENDAR, safe='')}/events",
        "/calendar/v3/users/me/calendarList",
    ]
    assert len(broker.messages) == 4
    assert objects.write_count == 4
    snapshot = lifecycle.event_access_snapshot(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        event_id="event-series-1",
    )
    assert snapshot.access_state == "active"
    assert snapshot.calendar_state == snapshot.event_state == snapshot.acl_collection_state


def test_restart_replays_durable_event_page_without_provider_refetch(connection_factory) -> None:
    custody_stages = 0

    def stop_once(stage: str) -> None:
        nonlocal custody_stages
        if stage == "calendar_custody_recorded":
            custody_stages += 1
        if custody_stages == 3:
            raise RuntimeError("synthetic post-custody crash")

    responses = [
        (200, {}, _fixture("acl_page.json")),
        (200, {}, _fixture("calendar_list_page.json")),
        (200, {}, _fixture("events_page.json")),
        (200, {}, _terminal_calendar_list_page()),
    ]
    with mock_source(responses) as (base_url, requests):
        worker, acquisition, lifecycle, configuration, installation, objects, broker = _worker(
            connection_factory, base_url, after_stage=stop_once
        )
        assert worker.process_one(now=NOW) is not None
        assert worker.process_one(now=NOW + timedelta(microseconds=1)) is not None
        with pytest.raises(RuntimeError, match="post-custody"):
            worker.process_one(now=NOW + timedelta(microseconds=2))
        custody_stages += 1
        resumed = worker.process_one(now=NOW + timedelta(microseconds=3))

    assert resumed is not None
    assert len(requests) == 3
    assert objects.write_count == 3
    assert broker.publish_count == 3
    event_resource = next(
        item
        for item in google_calendar_live_resources_v1(configuration)
        if item.resource_id.startswith("events:")
    )
    assert acquisition.cursor(installation, event_resource).cursor_version == 1
    current = lifecycle.current(
        configuration,
        collection=GoogleCalendarLifecycleCollectionV1.EVENTS,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        item_id="event-series-1",
    )
    assert current is not None and current.lifecycle_state == "active"


def test_authenticated_watch_wake_preserves_cursor_and_rejects_binding_substitution(
    connection_factory,
) -> None:
    with mock_source([(200, {}, _fixture("acl_page.json"))]) as (base_url, _):
        worker, acquisition, _, configuration, installation, _, _ = _worker(
            connection_factory, base_url
        )
        result = worker.process_one(now=NOW)
    assert result is not None
    resource = result.attempt
    acquisition_resource = next(
        item
        for item in google_calendar_live_resources_v1(configuration)
        if item.resource_id == resource.resource_id
    )
    before = acquisition.cursor(installation, acquisition_resource)
    binding = GoogleCalendarWatchBindingV1(
        channel_id="channel-synthetic",
        provider_resource_id="provider-resource-synthetic",
        acquisition_resource_id=acquisition_resource.resource_id,
    )
    notification = GoogleCalendarWatchNotificationV1(
        channel_id="channel-synthetic",
        provider_resource_id="provider-resource-synthetic",
        message_number=9,
        resource_state="exists",
    )

    receipt = wake_google_calendar_resource_v1(
        notification,
        binding,
        configuration,
        acquisition,
        now=NOW + timedelta(seconds=1),
    )

    assert receipt.cursor_value == before.cursor_value
    assert receipt.cursor_version == before.cursor_version
    assert receipt.changed_eligibility is True
    duplicate = wake_google_calendar_resource_v1(
        notification.model_copy(update={"message_number": 10, "resource_state": "not_exists"}),
        binding,
        configuration,
        acquisition,
        now=NOW + timedelta(seconds=2),
    )
    assert duplicate.changed_eligibility is False
    assert (duplicate.cursor_value, duplicate.cursor_version) == (
        before.cursor_value,
        before.cursor_version,
    )
    with pytest.raises(GoogleCalendarAcquisitionError, match="binding mismatch"):
        wake_google_calendar_resource_v1(
            notification.model_copy(update={"provider_resource_id": "substituted"}),
            binding,
            configuration,
            acquisition,
            now=NOW + timedelta(seconds=3),
        )


def test_no_routes_or_model_calls_are_emitted_by_governed_calendar_path(
    connection_factory,
) -> None:
    with mock_source([(200, {}, _fixture("acl_page.json"))]) as (base_url, _):
        worker, _, _, _, _, _, broker = _worker(connection_factory, base_url)
        assert worker.process_one(now=NOW) is not None

    assert len(broker.messages) == 1
    assert all(b"READY_FOR_THINK" not in item for item in broker.messages)
    assert all(b"model" not in item.lower() for item in broker.messages)


def test_event_ceiling_fails_before_custody_or_cursor_advancement(connection_factory) -> None:
    base_limits = _configuration("http://127.0.0.1:1").limits
    limits = base_limits.model_copy(update={"max_events_per_lease": 1})
    responses = [
        (200, {}, _fixture("acl_page.json")),
        (200, {}, _fixture("calendar_list_page.json")),
        (200, {}, _fixture("events_page.json")),
    ]
    with mock_source(responses) as (base_url, _):
        worker, acquisition, _, configuration, installation, objects, _ = _worker(
            connection_factory, base_url, limits=limits
        )
        for step in range(2):
            assert worker.process_one(now=NOW + timedelta(microseconds=step)) is not None
        with pytest.raises(GoogleCalendarAcquisitionError, match="event bound exhausted"):
            worker.process_one(now=NOW + timedelta(microseconds=2))

    event_resource = next(
        item
        for item in google_calendar_live_resources_v1(configuration)
        if item.resource_id.startswith("events:")
    )
    assert acquisition.cursor(installation, event_resource).cursor_version == 0
    assert objects.write_count == 2


def test_acl_unavailable_is_restrictive_without_guessing_deletion(connection_factory) -> None:
    with mock_source([(403, {}, b'{"error":{"message":"forbidden"}}')]) as (base_url, _):
        worker, acquisition, lifecycle, configuration, installation, _, _ = _worker(
            connection_factory, base_url
        )
        with pytest.raises(GoogleCalendarAclUnavailable):
            worker.process_one(now=NOW)

    acl_resource = next(
        item
        for item in google_calendar_live_resources_v1(configuration)
        if item.resource_id.startswith("acl:")
    )
    assert acquisition.cursor(installation, acl_resource).cursor_version == 0
    current = lifecycle.current(
        configuration,
        collection=GoogleCalendarLifecycleCollectionV1.ACL,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        item_id="@collection",
    )
    assert current is not None and current.lifecycle_state == "unavailable"


def test_expired_sync_resets_only_the_exact_collection_and_resumes_full(
    connection_factory,
) -> None:
    initial = [
        (200, {}, _fixture("acl_page.json")),
        (200, {}, _fixture("calendar_list_page.json")),
        (200, {}, _fixture("events_page.json")),
        (200, {}, _terminal_calendar_list_page()),
    ]
    with mock_source(initial) as (base_url, _):
        worker, acquisition, _, configuration, installation, _, _ = _worker(
            connection_factory, base_url
        )
        for step in range(4):
            assert worker.process_one(now=NOW + timedelta(microseconds=step)) is not None

    resources = google_calendar_live_resources_v1(configuration)
    event_resource = next(item for item in resources if item.resource_id.startswith("events:"))
    before_event = acquisition.cursor(installation, event_resource)
    other_cursors = {
        item.resource_id: acquisition.cursor(installation, item)
        for item in resources
        if item != event_resource
    }
    later = NOW + timedelta(minutes=6)
    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE connector_runtime.ingestion_resources
            SET next_eligible_at = %s
            WHERE tenant_id=%s AND source_instance_id=%s
              AND connector_installation_id=%s AND installation_generation=%s
              AND resource_id <> %s
            """,
            (
                later + timedelta(hours=1),
                configuration.tenant_id,
                configuration.source_instance_id,
                configuration.connector_installation_id,
                configuration.installation_generation,
                event_resource.resource_id,
            ),
        )
    with mock_source(
        [
            (410, {}, b'{"error":{"message":"sync expired"}}'),
            (200, {}, _fixture("events_page.json")),
        ]
    ) as (replacement_url, requests):
        replacement = configuration.model_copy(update={"api_url": replacement_url})
        worker.configuration = replacement
        worker.client = GoogleCalendarReadOnlyClientV1(
            replacement,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-never-log")),
            credential_subject=SUBJECT,
            current_configuration=lambda: replacement,
        )
        worker.current_configuration = lambda: replacement
        worker.installation = google_calendar_acquisition_installation_v1(replacement)
        result = worker.process_one(now=later)

    assert result is not None
    assert len(requests) == 2
    after_event = acquisition.cursor(installation, event_resource)
    assert before_event.cursor_value is not None
    assert after_event.cursor_version == before_event.cursor_version + 2
    assert all(
        (
            acquisition.cursor(installation, item).cursor_value,
            acquisition.cursor(installation, item).cursor_version,
        )
        == (
            other_cursors[item.resource_id].cursor_value,
            other_cursors[item.resource_id].cursor_version,
        )
        for item in resources
        if item != event_resource
    )


def test_representative_subject_cycle_emits_content_free_zero_think_telemetry(
    connection_factory,
) -> None:
    subject_count = 32
    subjects = tuple(
        GoogleCalendarSubjectV1(
            email_address=f"operator-{index:03d}@example.invalid",
            owner_principal_id=f"principal:operator-{index:03d}@example.invalid",
            selected_calendars=(GoogleCalendarSelectedCalendarV1(calendar_id=CALENDAR),),
        )
        for index in range(subject_count)
    )
    responses = [(200, {}, _fixture("acl_page.json")) for _ in subjects]
    with mock_source(responses) as (base_url, requests):
        configuration = _configuration(base_url).model_copy(
            update={
                "authorization_mode": GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
                "selected_subjects": subjects,
            }
        )
        installation = google_calendar_acquisition_installation_v1(configuration)
        acquisition = PostgresAcquisitionState(connection_factory)
        lifecycle = PostgresGoogleCalendarLifecycleState(connection_factory)
        lifecycle.register_configuration(configuration, now=NOW)
        resources = google_calendar_live_resources_v1(configuration)
        for acquisition_resource in resources:
            acquisition.register_resource(acquisition_resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        workers = tuple(
            GoogleCalendarGovernedAcquisitionWorker(
                state=acquisition,
                lifecycle_state=lifecycle,
                installation=installation,
                configuration=configuration,
                client=GoogleCalendarReadOnlyClientV1(
                    configuration,
                    SourceRuntimeCredentialV1(secret=SecretStr("synthetic-never-log")),
                    credential_subject=subject.email_address,
                    current_configuration=lambda: configuration,
                ),
                current_configuration=lambda: configuration,
                objects=objects,
                broker=broker,
                owner_id=f"calendar-load-{index:03d}",
            )
            for index, subject in enumerate(subjects)
        )
        started = time.perf_counter()
        cycle = process_google_calendar_subject_cycle_v1(
            workers, now=NOW, max_subjects=subject_count
        )
        duration_ms = int((time.perf_counter() - started) * 1_000)

    receipt = GoogleCalendarLoadReceiptV1(
        subjects=subject_count,
        resources=len(resources),
        pages=len(broker.messages),
        provider_bytes=len(_fixture("acl_page.json")) * len(requests),
        lifecycle_mutations=4 * subject_count,
        duration_milliseconds=duration_ms,
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        retries=0,
        maximum_cursor_lag_seconds=0,
    )
    assert cycle.processed == subject_count and cycle.failed == 0
    assert objects.write_count == subject_count
    assert receipt.model_calls == receipt.ready_routes == 0
    assert "operator-000" not in receipt.model_dump_json()
