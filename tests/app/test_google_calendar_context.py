from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.google_calendar_context import (
    GoogleCalendarContextCandidateV1,
    GoogleCalendarContextLimitsV1,
    GoogleCalendarOccurrenceWindowV1,
    materialize_google_calendar_occurrences_v1,
    select_google_calendar_context_v1,
)
from fyralis.connectors.google_calendar import (
    GoogleCalendarAttendeeAssertionV1,
    GoogleCalendarAttendeeResponseV1,
    GoogleCalendarEventRelationV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarTimeBoundaryV1,
    GoogleCalendarTimeKindV1,
    normalize_google_calendar_event_page_v1,
)
from tests.connectors.test_google_calendar_normalization import _bundle, _configuration


def _master():  # type: ignore[no-untyped-def]
    dossier = normalize_google_calendar_event_page_v1(_bundle(), _configuration())
    return next(item for item in dossier.events if item.event_id == "event-series-1")


def test_bounded_recurrence_materializes_rules_and_exact_exception_overrides() -> None:
    master = _master()
    original = GoogleCalendarTimeBoundaryV1(
        kind=GoogleCalendarTimeKindV1.TIMED,
        original_value="2026-11-06T09:00:00+05:45",
        time_zone="Asia/Kathmandu",
        utc_instant="2026-11-06T03:15:00.000000Z",
    )
    changed = master.model_copy(
        update={
            "event_id": "event-exception-changed",
            "relation": GoogleCalendarEventRelationV1.CHANGED_EXCEPTION,
            "recurrence": (),
            "recurring_event_id": master.event_id,
            "original_start": original,
            "start": original.model_copy(
                update={
                    "original_value": "2026-11-06T10:00:00+05:45",
                    "utc_instant": "2026-11-06T04:15:00.000000Z",
                }
            ),
            "end": original.model_copy(
                update={
                    "original_value": "2026-11-06T11:00:00+05:45",
                    "utc_instant": "2026-11-06T05:15:00.000000Z",
                }
            ),
        }
    )
    cancelled = master.model_copy(
        update={
            "event_id": "event-exception-cancelled",
            "status": GoogleCalendarEventStatusV1.CANCELLED,
            "relation": GoogleCalendarEventRelationV1.CANCELLED_EXCEPTION,
            "recurrence": (),
            "recurring_event_id": master.event_id,
            "original_start": original.model_copy(
                update={
                    "original_value": "2026-11-13T09:00:00+05:45",
                    "utc_instant": "2026-11-13T03:15:00.000000Z",
                }
            ),
            "start": None,
            "end": None,
        }
    )
    window = GoogleCalendarOccurrenceWindowV1(
        starts_at=datetime(2026, 10, 29, tzinfo=UTC),
        ends_at=datetime(2026, 11, 20, tzinfo=UTC),
        max_occurrences=10,
    )

    result = materialize_google_calendar_occurrences_v1(master, (changed, cancelled), window)

    assert result.persisted is False
    assert [(item.derivation, item.source_event_id) for item in result.occurrences] == [
        ("rule", "event-series-1"),
        ("changed_exception", "event-exception-changed"),
        ("cancelled_exception", "event-exception-cancelled"),
    ]
    assert result.occurrences[1].starts_at == datetime(2026, 11, 6, 4, 15, tzinfo=UTC)
    assert result.occurrences[2].starts_at == datetime(2026, 11, 13, 3, 15, tzinfo=UTC)


def test_recurrence_window_and_output_are_hard_bounded() -> None:
    master = _master().model_copy(update={"recurrence": ("RRULE:FREQ=DAILY",)})
    with pytest.raises(ValueError, match="window exceeds"):
        GoogleCalendarOccurrenceWindowV1(
            starts_at=datetime(2026, 1, 1, tzinfo=UTC),
            ends_at=datetime(2028, 1, 1, tzinfo=UTC),
            max_occurrences=10,
        )
    with pytest.raises(ValueError, match="occurrence bound"):
        materialize_google_calendar_occurrences_v1(
            master,
            (),
            GoogleCalendarOccurrenceWindowV1(
                starts_at=datetime(2026, 10, 29, tzinfo=UTC),
                ends_at=datetime(2026, 12, 1, tzinfo=UTC),
                max_occurrences=2,
            ),
        )


def test_context_selection_requires_visibility_and_strong_source_specific_basis() -> None:
    master = _master()
    attendees = (
        *master.attendees,
        GoogleCalendarAttendeeAssertionV1(
            email_address="second@example.invalid",
            response_status=GoogleCalendarAttendeeResponseV1.ACCEPTED,
        ),
    )
    event = master.model_copy(update={"attendees": attendees})
    candidates = (
        GoogleCalendarContextCandidateV1(
            source_kind="calendar",
            source_instance_id="google-calendar:synthetic",
            document_key="series-visible",
            reference_namespace="google_calendar.series.identity.v1",
            reference_value=(
                '[7,"operator@example.invalid","team-calendar@example.invalid","event-series-1"]'
            ),
        ),
        GoogleCalendarContextCandidateV1(
            source_kind="drive",
            source_instance_id="drive:synthetic",
            document_key="drive-visible",
            reference_namespace="google_drive.file.id",
            reference_value="drive-file-synthetic",
        ),
        GoogleCalendarContextCandidateV1(
            source_kind="drive",
            source_instance_id="drive:other-source",
            document_key="drive-visible",
            reference_namespace="google_drive.file.id",
            reference_value="drive-file-synthetic",
        ),
        GoogleCalendarContextCandidateV1(
            source_kind="drive",
            source_instance_id="drive:synthetic",
            document_key="drive-hidden",
            reference_namespace="google_drive.file.id",
            reference_value="drive-file-synthetic",
        ),
        GoogleCalendarContextCandidateV1(
            source_kind="fireflies",
            source_instance_id="fireflies:synthetic",
            document_key="meeting-visible",
            reference_namespace="fireflies.transcript.id",
            reference_value="transcript-1",
            starts_at=datetime(2026, 10, 30, 3, 15, tzinfo=UTC),
            participant_assertions=(
                "guest@example.invalid",
                "second@example.invalid",
            ),
        ),
        GoogleCalendarContextCandidateV1(
            source_kind="fireflies",
            source_instance_id="fireflies:synthetic",
            document_key="meeting-address-only",
            reference_namespace="fireflies.transcript.id",
            reference_value="transcript-2",
            participant_assertions=("guest@example.invalid",),
        ),
    )

    selection = select_google_calendar_context_v1(
        event,
        candidates,
        visible_documents=frozenset(
            {
                ("google-calendar:synthetic", "series-visible"),
                ("drive:synthetic", "drive-visible"),
                ("fireflies:synthetic", "meeting-visible"),
            }
        ),
        limits=GoogleCalendarContextLimitsV1(max_results=3),
    )

    assert [(item.document_key, item.relationship) for item in selection.items] == [
        ("drive-visible", "exact_drive_attachment"),
        ("series-visible", "exact_series"),
        ("meeting-visible", "qualified_meeting_hypothesis"),
    ]
    assert selection.items[2].relationship_strength == "hypothesis"


def test_context_budget_is_deterministic_and_never_uses_address_alone() -> None:
    master = _master()
    candidate = GoogleCalendarContextCandidateV1(
        source_kind="fireflies",
        source_instance_id="fireflies:synthetic",
        document_key="address-only",
        reference_namespace="fireflies.transcript.id",
        reference_value="transcript-1",
        starts_at=datetime(2026, 10, 30, 3, 15, tzinfo=UTC),
        participant_assertions=("guest@example.invalid",),
    )
    selection = select_google_calendar_context_v1(
        master,
        (candidate,),
        visible_documents=frozenset({("fireflies:synthetic", "address-only")}),
        limits=GoogleCalendarContextLimitsV1(max_results=1),
    )
    assert selection.items == ()
