from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from dateutil.rrule import rrulestr  # type: ignore[import-untyped]
from pydantic import Field, field_validator, model_validator

from fyralis.connectors import (
    GoogleCalendarEventRelationV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarNormalizedEventV1,
    GoogleCalendarTimeKindV1,
)
from fyralis.foundation import Contract


class GoogleCalendarOccurrenceWindowV1(Contract):
    starts_at: datetime
    ends_at: datetime
    max_occurrences: Annotated[int, Field(ge=1, le=1_000)] = 100

    @model_validator(mode="after")
    def window_is_bounded(self) -> GoogleCalendarOccurrenceWindowV1:
        for value in (self.starts_at, self.ends_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Google Calendar occurrence window must be timezone-aware")
        if self.starts_at >= self.ends_at:
            raise ValueError("Google Calendar occurrence window must increase")
        if self.ends_at - self.starts_at > timedelta(days=366):
            raise ValueError("Google Calendar occurrence window exceeds 366 days")
        return self


class GoogleCalendarDerivedOccurrenceV1(Contract):
    series_event_id: str
    source_event_id: str
    time_kind: GoogleCalendarTimeKindV1
    starts_at: datetime
    ends_at: datetime
    derivation: Literal["rule", "changed_exception", "cancelled_exception"]
    status: GoogleCalendarEventStatusV1

    @model_validator(mode="after")
    def occurrence_is_coherent(self) -> GoogleCalendarDerivedOccurrenceV1:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("derived Calendar occurrence must be timezone-aware")
        if self.starts_at >= self.ends_at:
            raise ValueError("derived Calendar occurrence must increase")
        if (self.derivation == "cancelled_exception") != (
            self.status is GoogleCalendarEventStatusV1.CANCELLED
        ):
            raise ValueError("derived Calendar cancellation does not match status")
        return self


class GoogleCalendarOccurrenceViewV1(Contract):
    series_event_id: str
    window: GoogleCalendarOccurrenceWindowV1
    occurrences: tuple[GoogleCalendarDerivedOccurrenceV1, ...]
    persisted: Literal[False] = False


class GoogleCalendarContextLimitsV1(Contract):
    max_candidates: Annotated[int, Field(ge=1, le=10_000)] = 500
    max_results: Annotated[int, Field(ge=1, le=100)] = 20
    meeting_start_tolerance_seconds: Annotated[int, Field(ge=0, le=86_400)] = 900
    minimum_participant_matches: Annotated[int, Field(ge=2, le=100)] = 2


class GoogleCalendarContextCandidateV1(Contract):
    source_kind: Literal["calendar", "drive", "fireflies", "gmail"]
    source_instance_id: Annotated[str, Field(min_length=1, max_length=4_096)]
    document_key: Annotated[str, Field(min_length=1, max_length=4_096)]
    reference_namespace: Annotated[str, Field(min_length=1, max_length=4_096)]
    reference_value: Annotated[str, Field(min_length=1, max_length=16_384)]
    starts_at: datetime | None = None
    participant_assertions: tuple[Annotated[str, Field(min_length=3, max_length=320)], ...] = ()

    @field_validator("participant_assertions")
    @classmethod
    def participants_are_canonical(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(sorted(set(value.casefold() for value in values)))
        if normalized != values:
            raise ValueError("context participant assertions must be unique and sorted")
        return values

    @field_validator("starts_at")
    @classmethod
    def start_is_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("context candidate start must be timezone-aware")
        return value


class GoogleCalendarContextItemV1(Contract):
    source_kind: Literal["calendar", "drive", "fireflies", "gmail"]
    source_instance_id: str
    document_key: str
    relationship: Literal[
        "exact_series",
        "exact_drive_attachment",
        "qualified_meeting_hypothesis",
    ]
    relationship_strength: Literal["exact", "hypothesis"]


class GoogleCalendarContextSelectionV1(Contract):
    event_id: str
    items: tuple[GoogleCalendarContextItemV1, ...]
    considered_candidates: Annotated[int, Field(ge=0)]


def materialize_google_calendar_occurrences_v1(
    master: GoogleCalendarNormalizedEventV1,
    exceptions: tuple[GoogleCalendarNormalizedEventV1, ...],
    window: GoogleCalendarOccurrenceWindowV1,
) -> GoogleCalendarOccurrenceViewV1:
    master = _exact_event(master)
    exceptions = tuple(_exact_event(item) for item in exceptions)
    window = GoogleCalendarOccurrenceWindowV1.model_validate(
        window.model_dump(mode="python"), strict=True
    )
    if master.relation is not GoogleCalendarEventRelationV1.RECURRING_MASTER:
        raise ValueError("Calendar occurrence materialization requires a recurring master")
    if master.start is None or master.end is None:
        raise ValueError("Calendar recurring master requires exact boundaries")
    start = _boundary_instant(master.start)
    end = _boundary_instant(master.end)
    duration = end - start
    if duration <= timedelta(0):
        raise ValueError("Calendar recurring master duration is invalid")
    try:
        rule = rrulestr("\n".join(master.recurrence), dtstart=start, forceset=True)
        starts = tuple(
            value.astimezone(UTC)
            for value in rule.xafter(window.starts_at, count=window.max_occurrences + 1, inc=True)
            if value < window.ends_at
        )
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Calendar recurrence could not be materialized safely") from error
    if len(starts) > window.max_occurrences:
        raise ValueError("Google Calendar occurrence bound exceeded")
    by_original: dict[datetime, GoogleCalendarNormalizedEventV1] = {}
    for exception_item in exceptions:
        if (
            exception_item.recurring_event_id != master.event_id
            or exception_item.original_start is None
            or exception_item.relation
            not in {
                GoogleCalendarEventRelationV1.CHANGED_EXCEPTION,
                GoogleCalendarEventRelationV1.CANCELLED_EXCEPTION,
            }
        ):
            raise ValueError("Calendar exception does not belong to the recurring master")
        original = _boundary_instant(exception_item.original_start)
        if original in by_original:
            raise ValueError("Calendar recurrence contains duplicate exception identity")
        by_original[original] = exception_item
    occurrences: list[GoogleCalendarDerivedOccurrenceV1] = []
    consumed_exceptions: set[datetime] = set()
    for scheduled in starts:
        exception = by_original.get(scheduled)
        if exception is None:
            occurrences.append(_derived(master, master, scheduled, scheduled + duration, "rule"))
        elif exception.status is GoogleCalendarEventStatusV1.CANCELLED:
            consumed_exceptions.add(scheduled)
            occurrences.append(
                _derived(
                    master,
                    exception,
                    scheduled,
                    scheduled + duration,
                    "cancelled_exception",
                )
            )
        else:
            consumed_exceptions.add(scheduled)
            if exception.start is None or exception.end is None:
                raise ValueError("changed Calendar exception requires exact boundaries")
            exception_start = _boundary_instant(exception.start)
            if window.starts_at <= exception_start < window.ends_at:
                occurrences.append(
                    _derived(
                        master,
                        exception,
                        exception_start,
                        _boundary_instant(exception.end),
                        "changed_exception",
                    )
                )
    for original, exception in by_original.items():
        if (
            original in consumed_exceptions
            or exception.status is GoogleCalendarEventStatusV1.CANCELLED
        ):
            continue
        if exception.start is None or exception.end is None:
            raise ValueError("changed Calendar exception requires exact boundaries")
        exception_start = _boundary_instant(exception.start)
        if window.starts_at <= exception_start < window.ends_at:
            occurrences.append(
                _derived(
                    master,
                    exception,
                    exception_start,
                    _boundary_instant(exception.end),
                    "changed_exception",
                )
            )
    if len(occurrences) > window.max_occurrences:
        raise ValueError("Google Calendar occurrence bound exceeded")
    return GoogleCalendarOccurrenceViewV1(
        series_event_id=master.event_id,
        window=window,
        occurrences=tuple(sorted(occurrences, key=lambda item: item.starts_at)),
    )


def select_google_calendar_context_v1(
    event: GoogleCalendarNormalizedEventV1,
    candidates: tuple[GoogleCalendarContextCandidateV1, ...],
    *,
    visible_documents: frozenset[tuple[str, str]],
    limits: GoogleCalendarContextLimitsV1 | None = None,
) -> GoogleCalendarContextSelectionV1:
    """Select only candidates already visibility-filtered by the existing retrieval authority."""

    event = _exact_event(event)
    candidates = tuple(
        GoogleCalendarContextCandidateV1.model_validate(item.model_dump(mode="python"), strict=True)
        for item in candidates
    )
    limits = GoogleCalendarContextLimitsV1.model_validate(
        (limits or GoogleCalendarContextLimitsV1()).model_dump(mode="python"), strict=True
    )
    if len(candidates) > limits.max_candidates:
        raise ValueError("Google Calendar context candidate bound exceeded")
    if len({(item.source_instance_id, item.document_key) for item in candidates}) != len(
        candidates
    ):
        raise ValueError("Google Calendar context candidates repeat a source document key")
    attachment_ids = {item.file_id for item in event.attachments}
    actor_assertions = {
        *(item.email_address for item in event.attendees if not item.resource),
        *(() if event.organizer is None else (event.organizer.email_address,)),
        *(() if event.creator is None else (event.creator.email_address,)),
    }
    event_start = None if event.start is None else _boundary_instant(event.start)
    series_id = (
        event.event_id
        if event.relation is GoogleCalendarEventRelationV1.RECURRING_MASTER
        else event.recurring_event_id
    )
    series_reference = (
        None
        if series_id is None
        else json.dumps(
            [
                event.installation_generation,
                event.credential_subject,
                event.calendar_id,
                series_id,
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    items: list[GoogleCalendarContextItemV1] = []
    for candidate in candidates:
        if (candidate.source_instance_id, candidate.document_key) not in visible_documents:
            continue
        relationship: str | None = None
        strength: Literal["exact", "hypothesis"] = "exact"
        if (
            candidate.source_kind == "drive"
            and candidate.reference_namespace == "google_drive.file.id"
            and candidate.reference_value in attachment_ids
        ):
            relationship = "exact_drive_attachment"
        elif (
            candidate.source_kind == "calendar"
            and series_reference is not None
            and candidate.reference_namespace == "google_calendar.series.identity.v1"
            and candidate.reference_value == series_reference
        ):
            relationship = "exact_series"
        elif (
            candidate.source_kind == "fireflies"
            and event_start is not None
            and candidate.starts_at is not None
            and abs((candidate.starts_at - event_start).total_seconds())
            <= limits.meeting_start_tolerance_seconds
            and len(actor_assertions.intersection(candidate.participant_assertions))
            >= limits.minimum_participant_matches
        ):
            relationship = "qualified_meeting_hypothesis"
            strength = "hypothesis"
        if relationship is not None:
            items.append(
                GoogleCalendarContextItemV1(
                    source_kind=candidate.source_kind,
                    source_instance_id=candidate.source_instance_id,
                    document_key=candidate.document_key,
                    relationship=relationship,  # type: ignore[arg-type]
                    relationship_strength=strength,
                )
            )
    ordered = tuple(sorted(items, key=lambda item: (item.relationship, item.document_key)))
    return GoogleCalendarContextSelectionV1(
        event_id=event.event_id,
        items=ordered[: limits.max_results],
        considered_candidates=len(candidates),
    )


def _exact_event(value: GoogleCalendarNormalizedEventV1) -> GoogleCalendarNormalizedEventV1:
    if type(value) is not GoogleCalendarNormalizedEventV1:
        raise TypeError("Google Calendar context requires an exact normalized event")
    return GoogleCalendarNormalizedEventV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _boundary_instant(value) -> datetime:  # type: ignore[no-untyped-def]
    if value.kind is GoogleCalendarTimeKindV1.ALL_DAY:
        assert value.local_date is not None
        return datetime.fromisoformat(value.local_date).replace(tzinfo=UTC)
    assert value.utc_instant is not None
    return datetime.fromisoformat(value.utc_instant.removesuffix("Z") + "+00:00").astimezone(UTC)


def _derived(
    master: GoogleCalendarNormalizedEventV1,
    source: GoogleCalendarNormalizedEventV1,
    starts_at: datetime,
    ends_at: datetime,
    derivation: Literal["rule", "changed_exception", "cancelled_exception"],
) -> GoogleCalendarDerivedOccurrenceV1:
    assert master.start is not None
    return GoogleCalendarDerivedOccurrenceV1(
        series_event_id=master.event_id,
        source_event_id=source.event_id,
        time_kind=master.start.kind,
        starts_at=starts_at,
        ends_at=ends_at,
        derivation=derivation,
        status=source.status,
    )
