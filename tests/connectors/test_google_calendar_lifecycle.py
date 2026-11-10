from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from fyralis.connectors.google_calendar import (
    GoogleCalendarAclPageV1,
    GoogleCalendarAclRoleV1,
    GoogleCalendarAclRuleV1,
    GoogleCalendarAclScopeTypeV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarLifecycleCollectionV1,
    GoogleCalendarLifecycleMutationV1,
    GoogleCalendarLifecycleStateV1,
    GoogleCalendarListEntryV1,
    GoogleCalendarListPageV1,
    PostgresGoogleCalendarLifecycleState,
    classify_google_calendar_acl_page_v1,
    classify_google_calendar_event_dossier_v1,
    classify_google_calendar_list_page_v1,
    google_calendar_acl_unavailable_mutation_v1,
    google_calendar_acquisition_installation_v1,
    google_calendar_live_resources_v1,
    normalize_google_calendar_event_page_v1,
    reset_google_calendar_expired_sync_v1,
)
from fyralis.connectors.google_calendar.errors import (
    GoogleCalendarAcquisitionError,
    GoogleCalendarSyncExpired,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from tests.connectors.test_google_calendar_normalization import (
    CALENDAR,
    SUBJECT,
    _bundle,
    _configuration,
)

NOW = datetime(2026, 10, 29, 17, 0, tzinfo=UTC)


def test_three_collection_resources_have_independent_stable_identities() -> None:
    configuration = _configuration()

    resources = google_calendar_live_resources_v1(configuration)

    assert len(resources) == 5
    assert len({item.resource_id for item in resources}) == 5
    assert {item.resource_id.split(":", 1)[0] for item in resources} == {
        "calendar-list",
        "events",
        "acl",
    }
    assert all(item.installation_generation == 7 for item in resources)


def test_calendar_list_only_classifies_exact_selected_entries_and_not_absence() -> None:
    configuration = _configuration()
    page = GoogleCalendarListPageV1(
        installation_generation=7,
        credential_subject=SUBJECT,
        raw_response=b"exact-calendar-list",
        entries=(
            GoogleCalendarListEntryV1(calendar_id=CALENDAR, etag='"active"'),
            GoogleCalendarListEntryV1(calendar_id=SUBJECT, etag='"removed"', deleted=True),
            GoogleCalendarListEntryV1(
                calendar_id="not-selected@example.invalid", etag='"ignored"', deleted=True
            ),
        ),
        next_sync_token="calendar-list-sync-2",
    )

    mutations = classify_google_calendar_list_page_v1(
        page, configuration, collection_version=4, custody_digest="a" * 64
    )

    assert [(item.item_id, item.lifecycle_state) for item in mutations] == [
        (SUBJECT, "removed"),
        (CALENDAR, "active"),
    ]
    assert all(item.collection_version == 4 for item in mutations)
    assert not any(item.item_id == "absent-calendar" for item in mutations)


def test_event_move_is_two_independent_exact_copy_facts() -> None:
    configuration = _configuration()
    original = normalize_google_calendar_event_page_v1(_bundle(), configuration)
    cancelled = original.model_copy(
        update={
            "events": (
                original.events[1].model_copy(
                    update={"status": GoogleCalendarEventStatusV1.CANCELLED}
                ),
            )
        }
    )
    destination = original.model_copy(
        update={
            "calendar_id": SUBJECT,
            "events": (original.events[1].model_copy(update={"event_id": "moved-copy"}),),
        }
    )

    source_fact = classify_google_calendar_event_dossier_v1(
        cancelled, configuration, collection_version=8
    )
    destination_fact = classify_google_calendar_event_dossier_v1(
        destination, configuration, collection_version=2
    )

    assert [(item.calendar_id, item.item_id, item.lifecycle_state) for item in source_fact] == [
        (CALENDAR, "event-series-1", "cancelled")
    ]
    assert [
        (item.calendar_id, item.item_id, item.lifecycle_state) for item in destination_fact
    ] == [(SUBJECT, "moved-copy", "active")]


def test_acl_none_and_unavailable_are_restrictive_exact_facts() -> None:
    configuration = _configuration()
    page = GoogleCalendarAclPageV1(
        installation_generation=7,
        credential_subject=SUBJECT,
        raw_response=b"exact-acl-page",
        calendar_id=CALENDAR,
        rules=(
            GoogleCalendarAclRuleV1(
                rule_id="user:reader@example.invalid",
                etag='"reader"',
                scope_type=GoogleCalendarAclScopeTypeV1.USER,
                scope_value="reader@example.invalid",
                role=GoogleCalendarAclRoleV1.READER,
            ),
            GoogleCalendarAclRuleV1(
                rule_id="group:former@example.invalid",
                etag='"none"',
                scope_type=GoogleCalendarAclScopeTypeV1.GROUP,
                scope_value="former@example.invalid",
                role=GoogleCalendarAclRoleV1.NONE,
            ),
        ),
        next_sync_token="acl-sync-2",
    )

    mutations = classify_google_calendar_acl_page_v1(
        page, configuration, collection_version=5, custody_digest="b" * 64
    )
    unavailable = google_calendar_acl_unavailable_mutation_v1(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        collection_version=6,
    )

    assert [(item.item_id, item.lifecycle_state) for item in mutations] == [
        ("@collection", "active"),
        ("group:former@example.invalid", "removed"),
        ("user:reader@example.invalid", "active"),
    ]
    assert unavailable.item_id == "@collection"
    assert unavailable.lifecycle_state == "unavailable"


def _event_mutation(version: int, *, digest: str = "c" * 64) -> GoogleCalendarLifecycleMutationV1:
    return GoogleCalendarLifecycleMutationV1(
        credential_subject=SUBJECT,
        collection=GoogleCalendarLifecycleCollectionV1.EVENTS,
        calendar_id=CALENDAR,
        item_id="event-series-1",
        collection_version=version,
        lifecycle_state="active",
        basis="custodied_page",
        content_digest=digest,
    )


def test_lifecycle_state_is_monotonic_idempotent_and_generation_fenced(
    connection_factory,
) -> None:
    configuration = _configuration()
    store = PostgresGoogleCalendarLifecycleState(connection_factory)
    store.register_configuration(configuration, now=NOW)

    first = store.apply(configuration, _event_mutation(3), observed_at=NOW)
    replay = store.apply(configuration, _event_mutation(3), observed_at=NOW)
    stale = store.apply(configuration, _event_mutation(2), observed_at=NOW)

    assert first.changed is True
    assert replay.changed is False
    assert stale.changed is False
    assert stale.current == first.current
    with pytest.raises(GoogleCalendarAcquisitionError, match="same collection version"):
        store.apply(
            configuration,
            _event_mutation(3, digest="d" * 64),
            observed_at=NOW,
        )

    replacement = configuration.model_copy(update={"installation_generation": 8})
    store.register_configuration(replacement, now=NOW)
    with pytest.raises(GoogleCalendarAcquisitionError, match="authority is not current"):
        store.apply(configuration, _event_mutation(4), observed_at=NOW)
    with pytest.raises(GoogleCalendarAcquisitionError, match="authority is not current"):
        store.event_access_snapshot(
            configuration,
            credential_subject=SUBJECT,
            calendar_id=CALENDAR,
            event_id="event-series-1",
        )


def test_lifecycle_mutations_become_durable_before_cursor_can_move(connection_factory) -> None:
    configuration = _configuration()
    store = PostgresGoogleCalendarLifecycleState(connection_factory)
    store.register_configuration(configuration, now=NOW)
    authority = google_calendar_acquisition_installation_v1(configuration)
    resource = next(
        item
        for item in google_calendar_live_resources_v1(configuration)
        if item.resource_id.startswith("events:")
    )
    acquisition = PostgresAcquisitionState(connection_factory)
    acquisition.register_resource(resource, now=NOW)

    store.apply(configuration, _event_mutation(0), observed_at=NOW)

    assert (
        store.current(
            configuration,
            collection=GoogleCalendarLifecycleCollectionV1.EVENTS,
            credential_subject=SUBJECT,
            calendar_id=CALENDAR,
            item_id="event-series-1",
        )
        is not None
    )
    assert acquisition.cursor(authority, resource).cursor_version == 0


def test_typed_sync_expiry_resets_only_the_matching_collection(connection_factory) -> None:
    configuration = _configuration()
    store = PostgresGoogleCalendarLifecycleState(connection_factory)
    store.register_configuration(configuration, now=NOW)
    authority = google_calendar_acquisition_installation_v1(configuration)
    acquisition = PostgresAcquisitionState(connection_factory)
    resources = google_calendar_live_resources_v1(configuration)
    for resource in resources:
        acquisition.register_resource(resource, now=NOW)
    event_resource = next(item for item in resources if item.resource_id.startswith("events:"))
    acl_resource = next(item for item in resources if item.resource_id.startswith("acl:"))
    acquisition.set_paused(
        authority,
        paused=True,
        operator_id="calendar-test",
        reason="seed opaque cursor for isolated expiry proof",
        now=NOW,
    )
    for resource in (event_resource, acl_resource):
        acquisition.reset_cursor(
            authority,
            resource,
            expected_cursor_version=0,
            cursor_value=f"opaque-{resource.resource_id[:3]}",
            operator_id="calendar-test",
            reason="seed isolated expiry proof",
            now=NOW,
        )
    acquisition.set_paused(
        authority,
        paused=False,
        operator_id="calendar-test",
        reason="run isolated expiry proof",
        now=NOW,
    )
    lease = acquisition.acquire_next_lease(
        authority,
        owner_id="calendar-worker",
        resource_id=event_resource.resource_id,
        now=NOW,
        ttl=timedelta(minutes=5),
    )

    reset = reset_google_calendar_expired_sync_v1(
        configuration,
        event_resource,
        lease,
        GoogleCalendarSyncExpired("events"),
        acquisition,
        now=NOW,
    )

    assert reset.cursor_value is None
    assert reset.cursor_version == 2
    assert reset.cycle_complete is False
    assert acquisition.cursor(authority, acl_resource).cursor_value == "opaque-acl"
    with pytest.raises(GoogleCalendarAcquisitionError, match="does not match"):
        reset_google_calendar_expired_sync_v1(
            configuration,
            event_resource,
            lease,
            GoogleCalendarSyncExpired("acl"),
            acquisition,
            now=NOW,
        )


def test_access_snapshot_requires_active_calendar_event_and_readable_acl(
    connection_factory,
) -> None:
    configuration = _configuration()
    store = PostgresGoogleCalendarLifecycleState(connection_factory)
    store.register_configuration(configuration, now=NOW)
    active = _event_mutation(1)
    store.apply(configuration, active, observed_at=NOW)
    store.apply(
        configuration,
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST,
            calendar_id=CALENDAR,
            item_id=CALENDAR,
            collection_version=1,
            lifecycle_state="active",
            basis="custodied_page",
            content_digest="e" * 64,
        ),
        observed_at=NOW,
    )
    store.apply(
        configuration,
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.ACL,
            calendar_id=CALENDAR,
            item_id="@collection",
            collection_version=1,
            lifecycle_state="active",
            basis="custodied_page",
            content_digest="f" * 64,
        ),
        observed_at=NOW,
    )

    active_snapshot = store.event_access_snapshot(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        event_id="event-series-1",
    )
    assert active_snapshot.access_state == "active"

    store.apply(
        configuration,
        google_calendar_acl_unavailable_mutation_v1(
            configuration,
            credential_subject=SUBJECT,
            calendar_id=CALENDAR,
            collection_version=2,
        ),
        observed_at=NOW,
    )
    restricted = store.event_access_snapshot(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        event_id="event-series-1",
    )
    assert restricted.access_state == "restricted"
    assert restricted.acl_collection_state == "unavailable"

    store.apply(
        configuration,
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.ACL,
            calendar_id=CALENDAR,
            item_id="@collection",
            collection_version=3,
            lifecycle_state="active",
            basis="custodied_page",
            content_digest="1" * 64,
        ),
        observed_at=NOW,
    )
    store.apply(
        configuration,
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST,
            calendar_id=CALENDAR,
            item_id=CALENDAR,
            collection_version=2,
            lifecycle_state="removed",
            basis="custodied_page",
            content_digest="2" * 64,
        ),
        observed_at=NOW,
    )
    removed = store.event_access_snapshot(
        configuration,
        credential_subject=SUBJECT,
        calendar_id=CALENDAR,
        event_id="event-series-1",
    )
    assert removed.access_state == "restricted"
    assert removed.calendar_state == "removed"


def test_mutation_contract_rejects_cross_collection_state_substitution() -> None:
    with pytest.raises(ValueError, match="Calendar-list lifecycle"):
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.CALENDAR_LIST,
            calendar_id=CALENDAR,
            item_id=CALENDAR,
            collection_version=1,
            lifecycle_state="cancelled",
            basis="custodied_page",
            content_digest="a" * 64,
        )

    with pytest.raises(ValueError, match="ACL unavailable"):
        GoogleCalendarLifecycleMutationV1(
            credential_subject=SUBJECT,
            collection=GoogleCalendarLifecycleCollectionV1.ACL,
            calendar_id=CALENDAR,
            item_id="rule-1",
            collection_version=1,
            lifecycle_state="unavailable",
            basis="acl_unavailable",
            content_digest="a" * 64,
        )


def test_state_contract_rejects_naive_observation_clock() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        GoogleCalendarLifecycleStateV1(
            tenant_id="tenant-synthetic",
            source_instance_id="google-calendar:synthetic",
            connector_installation_id="installation",
            installation_generation=1,
            **_event_mutation(1).model_dump(mode="python"),
            revision_digest="a" * 64,
            observed_at=datetime(2026, 10, 29),
        )
