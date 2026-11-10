from __future__ import annotations

import base64
import binascii
import hashlib
import json
import unicodedata
from datetime import UTC, date, datetime
from typing import Literal, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from .errors import GoogleCalendarNormalizationError
from .types import (
    GoogleCalendarAccessRoleV1,
    GoogleCalendarActorAssertionV1,
    GoogleCalendarAttachmentReferenceV1,
    GoogleCalendarAttendeeAssertionV1,
    GoogleCalendarAttendeeResponseV1,
    GoogleCalendarConferenceMetadataV1,
    GoogleCalendarEventPageDossierV1,
    GoogleCalendarEventRelationV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarEventTypeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarNormalizationLimitsV1,
    GoogleCalendarNormalizedEventV1,
    GoogleCalendarTimeBoundaryV1,
    GoogleCalendarTimeKindV1,
    _email_address,
    google_calendar_authority_digest_v1,
)

_BUNDLE_FIELDS = frozenset(
    {
        "authority_digest",
        "calendar_id",
        "collection",
        "credential_subject",
        "installation_generation",
        "next_page_token",
        "next_sync_token",
        "provider_response_base64",
        "provider_response_sha256",
        "requested_page_token",
        "requested_sync_token",
        "schema_version",
    }
)
_EVENT_OPTIONAL_FIELDS = frozenset(
    {
        "attachments",
        "attendees",
        "attendeesOmitted",
        "conferenceData",
        "created",
        "creator",
        "description",
        "end",
        "etag",
        "eventType",
        "iCalUID",
        "location",
        "organizer",
        "originalStartTime",
        "recurrence",
        "recurringEventId",
        "sequence",
        "start",
        "summary",
        "transparency",
        "updated",
        "visibility",
    }
)
_ACTOR_FIELDS = frozenset({"displayName", "email", "id", "self"})
_ATTENDEE_FIELDS = _ACTOR_FIELDS | frozenset(
    {
        "additionalGuests",
        "comment",
        "optional",
        "organizer",
        "resource",
        "responseStatus",
    }
)
_ATTACHMENT_FIELDS = frozenset({"fileId", "fileUrl", "iconLink", "mimeType", "title"})
_CONFERENCE_FIELDS = frozenset(
    {"conferenceId", "conferenceSolution", "createRequest", "entryPoints", "notes", "signature"}
)
_ENTRY_POINT_FIELDS = frozenset(
    {
        "accessCode",
        "entryPointType",
        "label",
        "meetingCode",
        "passcode",
        "password",
        "pin",
        "regionCode",
        "uri",
    }
)
_RRULE_KEYS = frozenset(
    {
        "BYDAY",
        "BYHOUR",
        "BYMINUTE",
        "BYMONTH",
        "BYMONTHDAY",
        "BYSECOND",
        "BYSETPOS",
        "BYWEEKNO",
        "BYYEARDAY",
        "COUNT",
        "FREQ",
        "INTERVAL",
        "UNTIL",
        "WKST",
    }
)
_FREQUENCIES = frozenset({"SECONDLY", "MINUTELY", "HOURLY", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"})


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _closed_json(raw: bytes, *, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GoogleCalendarNormalizationError(f"invalid {label} JSON") from error
    if type(value) is not dict:
        raise GoogleCalendarNormalizationError(f"invalid {label} object")
    return value


def _exact(
    value: object,
    *,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
    label: str,
) -> dict[str, object]:
    if (
        type(value) is not dict
        or not required <= value.keys()
        or not value.keys() <= required | optional
    ):
        raise GoogleCalendarNormalizationError(f"invalid {label} fields")
    return cast(dict[str, object], value)


def _text(
    value: object,
    *,
    label: str,
    maximum: int = 4096,
    blank: bool = False,
) -> str:
    if type(value) is not str or len(value) > maximum or (not blank and not value.strip()):
        raise GoogleCalendarNormalizationError(f"invalid {label}")
    normalized = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")
    if any(ord(character) < 32 and character not in {"\n", "\t"} for character in normalized):
        raise GoogleCalendarNormalizationError(f"invalid {label}")
    return normalized


def _optional_text(
    value: object,
    *,
    label: str,
    maximum: int,
    blank: bool = True,
) -> str | None:
    if value is None:
        return None
    return _text(value, label=label, maximum=maximum, blank=blank)


def _boolean(value: object, *, label: str) -> bool:
    if type(value) is not bool:
        raise GoogleCalendarNormalizationError(f"invalid {label}")
    return value


def _integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise GoogleCalendarNormalizationError(f"invalid {label}")
    return value


def _decode_base64(value: object, *, maximum: int) -> bytes:
    encoded = _text(value, label="provider response base64", maximum=maximum * 2 + 16)
    try:
        decoded = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise GoogleCalendarNormalizationError("invalid provider response base64") from error
    if len(decoded) > maximum:
        raise GoogleCalendarNormalizationError("provider response byte bound exceeded")
    return decoded


def _zone(value: object, *, label: str) -> str:
    name = _text(value, label=label, maximum=512)
    try:
        ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise GoogleCalendarNormalizationError(f"invalid {label}") from error
    return name


def _utc_instant(value: object, *, label: str, time_zone: str | None = None) -> str:
    text = _text(value, label=label, maximum=128)
    try:
        parsed = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
    except ValueError as error:
        raise GoogleCalendarNormalizationError(f"invalid {label}") from error
    if parsed.tzinfo is None:
        if time_zone is None:
            raise GoogleCalendarNormalizationError(f"invalid {label} without time zone")
        zone = ZoneInfo(time_zone)
        first = parsed.replace(tzinfo=zone, fold=0)
        second = parsed.replace(tzinfo=zone, fold=1)
        candidates = tuple(
            candidate
            for candidate in (first, second)
            if candidate.astimezone(UTC).astimezone(zone).replace(tzinfo=None) == parsed
        )
        if not candidates:
            raise GoogleCalendarNormalizationError(f"nonexistent {label}")
        if len({candidate.utcoffset() for candidate in candidates}) > 1:
            raise GoogleCalendarNormalizationError(f"ambiguous {label}")
        parsed = candidates[0]
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _boundary(value: object, *, label: str) -> GoogleCalendarTimeBoundaryV1:
    item = _exact(
        value,
        required=frozenset(),
        optional=frozenset({"date", "dateTime", "timeZone"}),
        label=label,
    )
    has_date = "date" in item
    has_datetime = "dateTime" in item
    if has_date == has_datetime:
        raise GoogleCalendarNormalizationError(
            f"invalid {label}; exactly one time representation is required"
        )
    time_zone = None if item.get("timeZone") is None else _zone(item["timeZone"], label="time zone")
    if has_date:
        raw_date = _text(item["date"], label=f"{label} date", maximum=32)
        try:
            parsed_date = date.fromisoformat(raw_date)
        except ValueError as error:
            raise GoogleCalendarNormalizationError(f"invalid {label} date") from error
        canonical_date = parsed_date.isoformat()
        return GoogleCalendarTimeBoundaryV1(
            kind=GoogleCalendarTimeKindV1.ALL_DAY,
            original_value=raw_date,
            time_zone=time_zone,
            local_date=canonical_date,
        )
    raw_datetime = _text(item["dateTime"], label=f"{label} datetime", maximum=128)
    return GoogleCalendarTimeBoundaryV1(
        kind=GoogleCalendarTimeKindV1.TIMED,
        original_value=raw_datetime,
        time_zone=time_zone,
        utc_instant=_utc_instant(raw_datetime, label=f"{label} datetime", time_zone=time_zone),
    )


def _boundary_semantic(value: GoogleCalendarTimeBoundaryV1 | None) -> object:
    if value is None:
        return None
    return {
        "kind": value.kind,
        "local_date": value.local_date,
        "time_zone": value.time_zone,
        "utc_instant": value.utc_instant,
    }


def _recurrence(value: object, limits: GoogleCalendarNormalizationLimitsV1) -> tuple[str, ...]:
    if value is None:
        return ()
    if type(value) is not list or len(value) > limits.max_recurrence_lines:
        raise GoogleCalendarNormalizationError("invalid recurrence line bound")
    result: list[str] = []
    for raw in value:
        line = _text(raw, label="recurrence line", maximum=4096)
        property_part, separator, body = line.partition(":")
        if not separator or not body:
            raise GoogleCalendarNormalizationError("invalid recurrence line")
        property_name, *parameters = property_part.split(";")
        if property_name not in {"RRULE", "RDATE", "EXDATE"}:
            raise GoogleCalendarNormalizationError("unsupported recurrence line")
        for parameter in parameters:
            name, equals, parameter_value = parameter.partition("=")
            if not equals or not name or not parameter_value:
                raise GoogleCalendarNormalizationError("invalid recurrence parameter")
            if name == "TZID":
                _zone(parameter_value, label="recurrence time zone")
        if property_name == "RRULE":
            if parameters:
                raise GoogleCalendarNormalizationError("invalid recurrence rule")
            pairs: dict[str, str] = {}
            for component in body.split(";"):
                name, equals, component_value = component.partition("=")
                if not equals or name not in _RRULE_KEYS or not component_value or name in pairs:
                    raise GoogleCalendarNormalizationError("invalid recurrence rule")
                pairs[name] = component_value
            if pairs.get("FREQ") not in _FREQUENCIES or {"COUNT", "UNTIL"} <= pairs.keys():
                raise GoogleCalendarNormalizationError("invalid recurrence rule")
            for integer_name in ("COUNT", "INTERVAL"):
                if integer_name in pairs and (
                    not pairs[integer_name].isdigit() or int(pairs[integer_name]) < 1
                ):
                    raise GoogleCalendarNormalizationError("invalid recurrence rule")
        result.append(line)
    if len(result) != len(set(result)):
        raise GoogleCalendarNormalizationError("duplicate recurrence line")
    return tuple(sorted(result))


def _actor(
    value: object,
    *,
    label: str,
    limits: GoogleCalendarNormalizationLimitsV1,
) -> GoogleCalendarActorAssertionV1:
    item = _exact(value, required=frozenset({"email"}), optional=_ACTOR_FIELDS, label=label)
    try:
        email = _email_address(_text(item["email"], label=f"{label} email", maximum=320))
    except ValueError as error:
        raise GoogleCalendarNormalizationError(f"invalid {label} email") from error
    return GoogleCalendarActorAssertionV1(
        email_address=email,
        display_name=_optional_text(
            item.get("displayName"),
            label=f"{label} display name",
            maximum=min(limits.max_text_characters, 10_000),
        ),
        provider_id=_optional_text(
            item.get("id"), label=f"{label} provider identity", maximum=4096, blank=False
        ),
        self_asserted=_boolean(item.get("self", False), label=f"{label} self flag"),
    )


def _attendees(
    value: object,
    limits: GoogleCalendarNormalizationLimitsV1,
) -> tuple[GoogleCalendarAttendeeAssertionV1, ...]:
    if value is None:
        return ()
    if type(value) is not list or len(value) > limits.max_attendees_per_event:
        raise GoogleCalendarNormalizationError("attendee bound exceeded")
    result: list[GoogleCalendarAttendeeAssertionV1] = []
    identities: set[tuple[str, str]] = set()
    for raw in value:
        item = _exact(
            raw,
            required=frozenset({"email", "responseStatus"}),
            optional=_ATTENDEE_FIELDS,
            label="attendee",
        )
        actor = _actor(
            {name: item[name] for name in _ACTOR_FIELDS if name in item},
            label="attendee",
            limits=limits,
        )
        identity = (actor.provider_id or "", actor.email_address)
        if identity in identities:
            raise GoogleCalendarNormalizationError("duplicate attendee identity")
        identities.add(identity)
        try:
            response = GoogleCalendarAttendeeResponseV1(
                _text(item["responseStatus"], label="attendee response", maximum=64)
            )
        except ValueError as error:
            raise GoogleCalendarNormalizationError("unsupported attendee response") from error
        result.append(
            GoogleCalendarAttendeeAssertionV1(
                **actor.model_dump(mode="python"),
                response_status=response,
                organizer=_boolean(item.get("organizer", False), label="attendee organizer flag"),
                optional=_boolean(item.get("optional", False), label="attendee optional flag"),
                resource=_boolean(item.get("resource", False), label="attendee resource flag"),
                additional_guests=_integer(
                    item.get("additionalGuests", 0), label="attendee additional guests"
                ),
                comment=_optional_text(
                    item.get("comment"),
                    label="attendee comment",
                    maximum=limits.max_text_characters,
                ),
            )
        )
    return tuple(sorted(result, key=lambda item: (item.provider_id or "", item.email_address)))


def _attachments(
    value: object,
    limits: GoogleCalendarNormalizationLimitsV1,
) -> tuple[GoogleCalendarAttachmentReferenceV1, ...]:
    if value is None:
        return ()
    if type(value) is not list or len(value) > limits.max_attachments_per_event:
        raise GoogleCalendarNormalizationError("attachment bound exceeded")
    result: list[GoogleCalendarAttachmentReferenceV1] = []
    seen: set[str] = set()
    for raw in value:
        item = _exact(
            raw,
            required=frozenset({"fileId", "fileUrl", "mimeType", "title"}),
            optional=_ATTACHMENT_FIELDS,
            label="attachment",
        )
        file_id = _text(item["fileId"], label="attachment file identity", maximum=4096)
        if file_id in seen:
            raise GoogleCalendarNormalizationError("duplicate attachment identity")
        seen.add(file_id)
        _text(item["fileUrl"], label="attachment URL", maximum=100_000)
        if item.get("iconLink") is not None:
            _text(item["iconLink"], label="attachment icon URL", maximum=100_000)
        result.append(
            GoogleCalendarAttachmentReferenceV1(
                file_id=file_id,
                title=_text(
                    item["title"],
                    label="attachment title",
                    maximum=limits.max_text_characters,
                    blank=True,
                ),
                mime_type=_text(item["mimeType"], label="attachment MIME type", maximum=4096),
            )
        )
    return tuple(sorted(result, key=lambda item: item.file_id))


def _conference(
    value: object,
    limits: GoogleCalendarNormalizationLimitsV1,
) -> GoogleCalendarConferenceMetadataV1 | None:
    if value is None:
        return None
    item = _exact(value, required=frozenset(), optional=_CONFERENCE_FIELDS, label="conference data")
    for name in ("conferenceId", "notes", "signature"):
        if item.get(name) is not None:
            _text(item[name], label=f"conference {name}", maximum=100_000, blank=True)
    if item.get("createRequest") is not None:
        request = _exact(
            item["createRequest"],
            required=frozenset({"conferenceSolutionKey", "requestId"}),
            optional=frozenset({"status"}),
            label="conference create request",
        )
        request_key = _exact(
            request["conferenceSolutionKey"],
            required=frozenset({"type"}),
            label="conference create-request key",
        )
        _text(request_key["type"], label="conference create-request type", maximum=4096)
        _text(request["requestId"], label="conference request identity", maximum=4096)
        if request.get("status") is not None:
            status = _exact(
                request["status"],
                required=frozenset({"statusCode"}),
                label="conference create-request status",
            )
            _text(status["statusCode"], label="conference request status", maximum=4096)
    entry_points = item.get("entryPoints", [])
    if type(entry_points) is not list or len(entry_points) > limits.max_conference_entry_points:
        raise GoogleCalendarNormalizationError("conference entry-point bound exceeded")
    for raw_entry in entry_points:
        entry = _exact(
            raw_entry,
            required=frozenset({"entryPointType", "uri"}),
            optional=_ENTRY_POINT_FIELDS,
            label="conference entry point",
        )
        for name, raw_value in entry.items():
            _text(raw_value, label=f"conference {name}", maximum=100_000, blank=True)
    if item.get("conferenceSolution") is None:
        return None
    solution = _exact(
        item["conferenceSolution"],
        required=frozenset({"key"}),
        optional=frozenset({"iconUri", "name"}),
        label="conference solution",
    )
    key = _exact(solution["key"], required=frozenset({"type"}), label="conference solution key")
    if solution.get("iconUri") is not None:
        _text(solution["iconUri"], label="conference solution icon", maximum=100_000)
    return GoogleCalendarConferenceMetadataV1(
        solution_type=_text(key["type"], label="conference solution type", maximum=4096),
        solution_name=_optional_text(
            solution.get("name"), label="conference solution name", maximum=10_000
        ),
    )


def _relation(
    *,
    status: GoogleCalendarEventStatusV1,
    recurrence: tuple[str, ...],
    recurring_event_id: str | None,
    original_start: GoogleCalendarTimeBoundaryV1 | None,
) -> GoogleCalendarEventRelationV1:
    if (recurring_event_id is None) != (original_start is None):
        raise GoogleCalendarNormalizationError("recurring exception lineage is incomplete")
    if recurrence and recurring_event_id is not None:
        raise GoogleCalendarNormalizationError("recurring master cannot also be an exception")
    if recurring_event_id is not None:
        return (
            GoogleCalendarEventRelationV1.CANCELLED_EXCEPTION
            if status is GoogleCalendarEventStatusV1.CANCELLED
            else GoogleCalendarEventRelationV1.CHANGED_EXCEPTION
        )
    if recurrence:
        return GoogleCalendarEventRelationV1.RECURRING_MASTER
    return GoogleCalendarEventRelationV1.STANDALONE


def _normalize_event(
    raw: object,
    *,
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    calendar_id: str,
    limits: GoogleCalendarNormalizationLimitsV1,
) -> GoogleCalendarNormalizedEventV1:
    item = _exact(
        raw,
        required=frozenset({"id", "status"}),
        optional=_EVENT_OPTIONAL_FIELDS,
        label="event",
    )
    event_id = _text(item["id"], label="event identity", maximum=4096)
    try:
        status = GoogleCalendarEventStatusV1(
            _text(item["status"], label="event status", maximum=64)
        )
    except ValueError as error:
        raise GoogleCalendarNormalizationError("unsupported event status") from error
    event_type: GoogleCalendarEventTypeV1 | None = None
    if item.get("eventType") is not None:
        try:
            event_type = GoogleCalendarEventTypeV1(
                _text(item["eventType"], label="event type", maximum=128)
            )
        except ValueError as error:
            raise GoogleCalendarNormalizationError("unsupported event type") from error
        if event_type not in configuration.selected_event_types:
            raise GoogleCalendarNormalizationError("event type is not selected")
    if status is not GoogleCalendarEventStatusV1.CANCELLED:
        required_active = {
            "end",
            "etag",
            "eventType",
            "iCalUID",
            "sequence",
            "start",
            "updated",
        }
        if not required_active <= item.keys():
            raise GoogleCalendarNormalizationError("active event is incomplete")
    start = None if item.get("start") is None else _boundary(item["start"], label="event start")
    end = None if item.get("end") is None else _boundary(item["end"], label="event end")
    if (start is None) != (end is None):
        raise GoogleCalendarNormalizationError("event start and end must be complete")
    end_is_exclusive = False
    if start is not None and end is not None:
        if start.kind is not end.kind:
            raise GoogleCalendarNormalizationError("event start and end kinds differ")
        if start.kind is GoogleCalendarTimeKindV1.ALL_DAY:
            assert start.local_date is not None and end.local_date is not None
            if end.local_date <= start.local_date:
                raise GoogleCalendarNormalizationError("all-day end must be exclusive and later")
            end_is_exclusive = True
        else:
            assert start.utc_instant is not None and end.utc_instant is not None
            if end.utc_instant <= start.utc_instant:
                raise GoogleCalendarNormalizationError("timed event end must be later")
    original_start = (
        None
        if item.get("originalStartTime") is None
        else _boundary(item["originalStartTime"], label="original event start")
    )
    recurrence = _recurrence(item.get("recurrence"), limits)
    recurring_event_id = _optional_text(
        item.get("recurringEventId"),
        label="recurring event identity",
        maximum=4096,
        blank=False,
    )
    relation = _relation(
        status=status,
        recurrence=recurrence,
        recurring_event_id=recurring_event_id,
        original_start=original_start,
    )
    organizer = (
        None
        if item.get("organizer") is None
        else _actor(item["organizer"], label="organizer", limits=limits)
    )
    creator = (
        None
        if item.get("creator") is None
        else _actor(item["creator"], label="creator", limits=limits)
    )
    attendees = _attendees(item.get("attendees"), limits)
    attendees_omitted = _boolean(
        item.get("attendeesOmitted", False), label="attendees omitted flag"
    )
    raw_transparency = _optional_text(
        item.get("transparency"), label="event transparency", maximum=64, blank=False
    )
    if raw_transparency not in {None, "opaque", "transparent"}:
        raise GoogleCalendarNormalizationError("unsupported event transparency")
    transparency = cast(Literal["opaque", "transparent"] | None, raw_transparency)
    raw_visibility = _optional_text(
        item.get("visibility"), label="event visibility", maximum=64, blank=False
    )
    if raw_visibility not in {None, "confidential", "default", "private", "public"}:
        raise GoogleCalendarNormalizationError("unsupported event visibility")
    visibility = cast(
        Literal["confidential", "default", "private", "public"] | None, raw_visibility
    )
    source_created = (
        None
        if item.get("created") is None
        else _utc_instant(item["created"], label="event created time")
    )
    source_updated = (
        None
        if item.get("updated") is None
        else _utc_instant(item["updated"], label="event updated time")
    )
    attachments = _attachments(item.get("attachments"), limits)
    conference = _conference(item.get("conferenceData"), limits)
    description = _optional_text(
        item.get("description"),
        label="event description",
        maximum=limits.max_text_characters,
    )
    location = _optional_text(
        item.get("location"), label="event location", maximum=limits.max_text_characters
    )
    summary = _optional_text(
        item.get("summary"), label="event summary", maximum=limits.max_text_characters
    )
    content = {
        "attachments": [entry.model_dump(mode="json") for entry in attachments],
        "conference": None if conference is None else conference.model_dump(mode="json"),
        "description": description,
        "event_type": event_type,
        "location": location,
        "summary": summary,
    }
    i_cal_uid = _optional_text(
        item.get("iCalUID"), label="iCalendar identity", maximum=4096, blank=False
    )
    sequence = (
        None if item.get("sequence") is None else _integer(item["sequence"], label="sequence")
    )
    schedule = {
        "end": _boundary_semantic(end),
        "end_is_exclusive": end_is_exclusive,
        "i_cal_uid": i_cal_uid,
        "original_start": _boundary_semantic(original_start),
        "recurrence": recurrence,
        "recurring_event_id": recurring_event_id,
        "relation": relation,
        "sequence": sequence,
        "start": _boundary_semantic(start),
        "status": status,
        "transparency": transparency,
    }
    participant = {
        "attendees": [entry.model_dump(mode="json") for entry in attendees],
        "attendees_omitted": attendees_omitted,
        "creator": None if creator is None else creator.model_dump(mode="json"),
        "organizer": None if organizer is None else organizer.model_dump(mode="json"),
        "visibility": visibility,
    }
    content_digest = _digest(content)
    schedule_digest = _digest(schedule)
    participant_digest = _digest(participant)
    identity = {
        "calendar_id": calendar_id,
        "credential_subject": credential_subject,
        "event_id": event_id,
        "installation_generation": configuration.installation_generation,
    }
    try:
        return GoogleCalendarNormalizedEventV1(
            installation_generation=configuration.installation_generation,
            credential_subject=credential_subject,
            calendar_id=calendar_id,
            event_id=event_id,
            etag=_optional_text(item.get("etag"), label="event etag", maximum=4096, blank=False),
            status=status,
            event_type=event_type,
            relation=relation,
            source_created_at=source_created,
            source_updated_at=source_updated,
            sequence=sequence,
            i_cal_uid=i_cal_uid,
            recurring_event_id=recurring_event_id,
            summary=summary,
            description=description,
            location=location,
            start=start,
            end=end,
            original_start=original_start,
            end_is_exclusive=end_is_exclusive,
            recurrence=recurrence,
            organizer=organizer,
            creator=creator,
            attendees=attendees,
            attendees_omitted=attendees_omitted,
            transparency=transparency,
            visibility=visibility,
            conference=conference,
            attachments=attachments,
            provider_event_sha256=_digest(item),
            content_revision_sha256=content_digest,
            schedule_revision_sha256=schedule_digest,
            participant_revision_sha256=participant_digest,
            semantic_revision_sha256=_digest(
                {
                    **identity,
                    "content_revision_sha256": content_digest,
                    "participant_revision_sha256": participant_digest,
                    "schedule_revision_sha256": schedule_digest,
                }
            ),
        )
    except ValidationError as error:
        raise GoogleCalendarNormalizationError("normalized event contract is invalid") from error


def normalize_google_calendar_event_page_v1(
    raw_bundle: bytes,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    limits: GoogleCalendarNormalizationLimitsV1 | None = None,
) -> GoogleCalendarEventPageDossierV1:
    selected_limits = limits or GoogleCalendarNormalizationLimitsV1()
    if len(raw_bundle) > selected_limits.max_raw_bundle_bytes:
        raise GoogleCalendarNormalizationError("raw bundle byte bound exceeded")
    bundle = _exact(
        _closed_json(raw_bundle, label="raw bundle"),
        required=_BUNDLE_FIELDS,
        label="raw bundle",
    )
    if bundle["schema_version"] != "google-calendar-raw-page-v1":
        raise GoogleCalendarNormalizationError("invalid raw bundle schema version")
    if bundle["collection"] != "events":
        raise GoogleCalendarNormalizationError("raw bundle collection is not events")
    generation = _integer(bundle["installation_generation"], label="installation generation")
    if generation != configuration.installation_generation:
        raise GoogleCalendarNormalizationError("raw bundle generation does not match authority")
    authority_digest = _text(bundle["authority_digest"], label="authority digest", maximum=64)
    if authority_digest != google_calendar_authority_digest_v1(configuration):
        raise GoogleCalendarNormalizationError("raw bundle authority does not match configuration")
    try:
        subject = _email_address(
            _text(bundle["credential_subject"], label="credential subject", maximum=320)
        )
    except ValueError as error:
        raise GoogleCalendarNormalizationError("invalid credential subject") from error
    selected_subject = next(
        (entry for entry in configuration.selected_subjects if entry.email_address == subject), None
    )
    if selected_subject is None:
        raise GoogleCalendarNormalizationError("raw bundle subject is not selected")
    calendar_id = _text(bundle["calendar_id"], label="calendar identity", maximum=2048)
    if all(entry.calendar_id != calendar_id for entry in selected_subject.selected_calendars):
        raise GoogleCalendarNormalizationError("raw bundle calendar is not selected")
    request_page = _optional_text(
        bundle["requested_page_token"], label="requested page token", maximum=2048, blank=False
    )
    request_sync = _optional_text(
        bundle["requested_sync_token"], label="requested sync token", maximum=2048, blank=False
    )
    if request_page is not None and request_sync is not None:
        raise GoogleCalendarNormalizationError("raw bundle has conflicting request cursors")
    provider_raw = _decode_base64(
        bundle["provider_response_base64"], maximum=selected_limits.max_provider_response_bytes
    )
    provider_digest = _text(
        bundle["provider_response_sha256"], label="provider response digest", maximum=64
    )
    if hashlib.sha256(provider_raw).hexdigest() != provider_digest:
        raise GoogleCalendarNormalizationError("provider response digest does not match bytes")
    provider = _exact(
        _closed_json(provider_raw, label="provider response"),
        required=frozenset({"accessRole", "timeZone", "updated"}),
        optional=frozenset({"items", "nextPageToken", "nextSyncToken"}),
        label="provider response",
    )
    next_page = _optional_text(
        provider.get("nextPageToken"), label="next page token", maximum=2048, blank=False
    )
    next_sync = _optional_text(
        provider.get("nextSyncToken"), label="next sync token", maximum=2048, blank=False
    )
    if (next_page is None) == (next_sync is None):
        raise GoogleCalendarNormalizationError("provider continuation is invalid")
    if bundle["next_page_token"] != next_page or bundle["next_sync_token"] != next_sync:
        raise GoogleCalendarNormalizationError("provider continuation does not match custody")
    raw_events = provider.get("items", [])
    if type(raw_events) is not list or len(raw_events) > selected_limits.max_events_per_page:
        raise GoogleCalendarNormalizationError("event bound exceeded")
    events = tuple(
        sorted(
            (
                _normalize_event(
                    raw,
                    configuration=configuration,
                    credential_subject=subject,
                    calendar_id=calendar_id,
                    limits=selected_limits,
                )
                for raw in raw_events
            ),
            key=lambda item: item.event_id,
        )
    )
    if len({item.event_id for item in events}) != len(events):
        raise GoogleCalendarNormalizationError("duplicate event identity")
    try:
        access_role = GoogleCalendarAccessRoleV1(
            _text(provider["accessRole"], label="calendar access role", maximum=64)
        )
    except ValueError as error:
        raise GoogleCalendarNormalizationError("unsupported calendar access role") from error
    collection_zone = _zone(provider["timeZone"], label="collection time zone")
    collection_updated = _utc_instant(provider["updated"], label="collection updated time")
    event_revisions = [
        {"event_id": item.event_id, "semantic_revision_sha256": item.semantic_revision_sha256}
        for item in events
    ]
    return GoogleCalendarEventPageDossierV1(
        installation_generation=generation,
        authority_digest=authority_digest,
        credential_subject=subject,
        calendar_id=calendar_id,
        access_role=access_role,
        collection_time_zone=collection_zone,
        collection_updated_at=collection_updated,
        requested_page_token=request_page,
        requested_sync_token=request_sync,
        next_page_token=next_page,
        next_sync_token=next_sync,
        events=events,
        provider_response_sha256=provider_digest,
        semantic_revision_sha256=_digest(
            {
                "calendar_id": calendar_id,
                "credential_subject": subject,
                "events": event_revisions,
                "installation_generation": generation,
            }
        ),
        raw_bundle_sha256=hashlib.sha256(raw_bundle).hexdigest(),
    )
