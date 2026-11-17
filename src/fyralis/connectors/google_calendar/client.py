from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from urllib.parse import quote

from pydantic import ValidationError

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceResourceGone,
    SourceRuntimeCredentialV1,
)

from .errors import (
    GoogleCalendarAccessOrExistenceUnknown,
    GoogleCalendarAclUnavailable,
    GoogleCalendarAcquisitionError,
    GoogleCalendarAcquisitionUnavailable,
    GoogleCalendarMalformedResponse,
    GoogleCalendarSyncExpired,
)
from .types import (
    GoogleCalendarAccessRoleV1,
    GoogleCalendarAclPageV1,
    GoogleCalendarAclRoleV1,
    GoogleCalendarAclRuleV1,
    GoogleCalendarAclScopeTypeV1,
    GoogleCalendarEventPageV1,
    GoogleCalendarEventReferenceV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarEventTypeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarListEntryV1,
    GoogleCalendarListPageV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
    _email_address,
)

_CALENDAR_LIST_FIELDS = (
    "items(id,etag,summary,timeZone,accessRole,primary,deleted,hidden),nextPageToken,nextSyncToken"
)
_EVENT_FIELDS = (
    "items(id,etag,status,eventType,created,updated,summary,description,location,start,end,"
    "recurrence,recurringEventId,originalStartTime,iCalUID,sequence,organizer,creator,attendees,"
    "attendeesOmitted,transparency,visibility,conferenceData,attachments),"
    "nextPageToken,nextSyncToken,accessRole,timeZone,updated"
)
_ACL_FIELDS = "items(id,etag,scope(type,value),role),nextPageToken,nextSyncToken"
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


def _exact_fields(
    value: object,
    *,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
    label: str,
) -> dict[str, object]:
    if type(value) is not dict:
        raise GoogleCalendarMalformedResponse(f"Google Calendar returned malformed {label}")
    keys = frozenset(value)
    if not required <= keys or not keys <= required | optional:
        raise GoogleCalendarMalformedResponse(f"Google Calendar returned malformed {label} fields")
    return value


def _string(value: object, *, label: str, maximum: int = 4096) -> str:
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise GoogleCalendarMalformedResponse(f"Google Calendar returned malformed {label}")
    return value


def _optional_string(value: object, *, label: str, maximum: int = 4096) -> str | None:
    if value is None:
        return None
    return _string(value, label=label, maximum=maximum)


def _boolean(value: object, *, label: str) -> bool:
    if type(value) is not bool:
        raise GoogleCalendarMalformedResponse(f"Google Calendar returned malformed {label}")
    return value


def _nonnegative_integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise GoogleCalendarMalformedResponse(f"Google Calendar returned malformed {label}")
    return value


def _continuation(
    payload: Mapping[str, object], *, allow_terminal: bool = False
) -> tuple[str | None, str | None]:
    next_page = _optional_string(payload.get("nextPageToken"), label="next page token")
    next_sync = _optional_string(payload.get("nextSyncToken"), label="next sync token")
    if next_page is not None and next_sync is not None:
        raise GoogleCalendarMalformedResponse(
            "Google Calendar page must contain exactly one continuation token"
        )
    if not allow_terminal and next_page is None and next_sync is None:
        raise GoogleCalendarMalformedResponse(
            "Google Calendar page must contain exactly one continuation token"
        )
    return next_page, next_sync


class GoogleCalendarReadOnlyClientV1:
    """Strict bounded Calendar read boundary for provider-free CAL1 qualification."""

    def __init__(
        self,
        configuration: GoogleCalendarInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_subject: str,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        current_configuration: Callable[[], GoogleCalendarInstallationConfigV1] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._current_configuration = current_configuration or (lambda: configuration)
        try:
            self._credential_subject = _email_address(credential_subject)
        except ValueError as error:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar credential subject binding is malformed"
            ) from error
        self._http = SourceHttpClient(
            base_url=configuration.api_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
            request_budget=configuration.limits.max_requests_per_lease,
            sleep=sleep,
        )

    def __repr__(self) -> str:
        return (
            "GoogleCalendarReadOnlyClientV1("
            f"api_url={self._configuration.api_url!r}, credential=**********)"
        )

    @property
    def configuration(self) -> GoogleCalendarInstallationConfigV1:
        return self._configuration

    @property
    def credential_subject(self) -> str:
        return self._credential_subject

    def list_calendar_list_page(
        self,
        subject_email: str,
        *,
        page_token: str | None = None,
        sync_token: str | None = None,
    ) -> GoogleCalendarListPageV1:
        subject = self._selected_subject(subject_email)
        query: dict[str, str | int | tuple[str, ...]] = {
            "maxResults": self._configuration.limits.page_size,
            "showDeleted": "true",
            "showHidden": "true",
        }
        self._add_tokens(query, page_token=page_token, sync_token=sync_token)
        query["fields"] = _CALENDAR_LIST_FIELDS
        response = self._get(
            "/calendar/v3/users/me/calendarList",
            query=query,
            collection="calendar_list",
            access_error="calendar list access or existence is unknown",
        )
        payload = _exact_fields(
            response.payload,
            required=frozenset(),
            optional=frozenset({"kind", "etag", "items", "nextPageToken", "nextSyncToken"}),
            label="calendar-list page",
        )
        if "kind" in payload and payload["kind"] != "calendar#calendarList":
            raise GoogleCalendarMalformedResponse(
                "Google Calendar returned malformed calendar-list kind"
            )
        if "etag" in payload:
            _string(payload["etag"], label="calendar-list etag")
        raw_items = payload.get("items", [])
        if type(raw_items) is not list:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar returned malformed calendar-list entries"
            )
        if len(raw_items) > self._configuration.limits.page_size:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar calendar-list page exceeded configured page size"
            )
        entries: list[GoogleCalendarListEntryV1] = []
        seen: set[str] = set()
        primary_count = 0
        for raw in raw_items:
            item = _exact_fields(
                raw,
                required=frozenset({"id", "etag"}),
                optional=frozenset(
                    {
                        "kind",
                        "summary",
                        "timeZone",
                        "colorId",
                        "accessRole",
                        "primary",
                        "selected",
                        "deleted",
                        "hidden",
                    }
                ),
                label="calendar-list entry",
            )
            if "kind" in item and item["kind"] != "calendar#calendarListEntry":
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned malformed calendar-list entry kind"
                )
            if "colorId" in item:
                _string(item["colorId"], label="calendar-list color ID")
            if "selected" in item:
                _boolean(item["selected"], label="calendar selected flag")
            calendar_id = _string(item["id"], label="calendar ID")
            if calendar_id in seen:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned duplicate calendar identity"
                )
            seen.add(calendar_id)
            deleted = _boolean(item.get("deleted", False), label="calendar deleted flag")
            if not deleted and not {"summary", "timeZone", "accessRole"} <= item.keys():
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar active calendar entry is incomplete"
                )
            primary = _boolean(item.get("primary", False), label="calendar primary flag")
            if primary:
                primary_count += 1
                if calendar_id.casefold() != subject.email_address:
                    raise GoogleCalendarMalformedResponse(
                        "Google Calendar primary calendar does not match credential subject"
                    )
            try:
                entries.append(
                    GoogleCalendarListEntryV1(
                        calendar_id=calendar_id,
                        etag=_string(item["etag"], label="calendar etag"),
                        summary=_optional_string(item.get("summary"), label="calendar summary"),
                        time_zone=_optional_string(
                            item.get("timeZone"), label="calendar time zone"
                        ),
                        access_role=(
                            None
                            if item.get("accessRole") is None
                            else GoogleCalendarAccessRoleV1(
                                _string(item["accessRole"], label="calendar access role")
                            )
                        ),
                        primary=primary,
                        deleted=deleted,
                        hidden=_boolean(item.get("hidden", False), label="calendar hidden flag"),
                    )
                )
            except (ValueError, ValidationError) as error:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned malformed calendar-list entry"
                ) from error
        if primary_count > 1:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar returned more than one primary calendar"
            )
        next_page, next_sync = _continuation(payload, allow_terminal=True)
        self._assert_current()
        return GoogleCalendarListPageV1(
            installation_generation=self._configuration.installation_generation,
            credential_subject=subject.email_address,
            raw_response=response.raw,
            entries=tuple(entries),
            next_page_token=next_page,
            next_sync_token=next_sync,
        )

    def list_events_page(
        self,
        subject_email: str,
        calendar_id: str,
        *,
        page_token: str | None = None,
        sync_token: str | None = None,
    ) -> GoogleCalendarEventPageV1:
        calendar = self._selected_calendar(subject_email, calendar_id)
        query: dict[str, str | int | tuple[str, ...]] = {
            "maxResults": self._configuration.limits.page_size,
            "showDeleted": "true",
            "singleEvents": "false",
            "eventTypes": tuple(item.value for item in self._configuration.selected_event_types),
        }
        self._add_tokens(query, page_token=page_token, sync_token=sync_token)
        query["fields"] = _EVENT_FIELDS
        response = self._get(
            f"/calendar/v3/calendars/{quote(calendar.calendar_id, safe='')}/events",
            query=query,
            collection="events",
            access_error="event access or existence is unknown",
        )
        payload = _exact_fields(
            response.payload,
            required=frozenset({"accessRole", "timeZone", "updated"}),
            optional=frozenset({"items", "nextPageToken", "nextSyncToken"}),
            label="event-page",
        )
        raw_items = payload.get("items", [])
        if type(raw_items) is not list:
            raise GoogleCalendarMalformedResponse("Google Calendar returned malformed events")
        if len(raw_items) > self._configuration.limits.page_size:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar event page exceeded configured page size"
            )
        events: list[GoogleCalendarEventReferenceV1] = []
        seen: set[str] = set()
        for raw in raw_items:
            item = _exact_fields(
                raw,
                required=frozenset({"id", "status"}),
                optional=_EVENT_OPTIONAL_FIELDS,
                label="event",
            )
            event_id = _string(item["id"], label="event ID")
            if event_id in seen:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned duplicate event identity"
                )
            seen.add(event_id)
            try:
                status = GoogleCalendarEventStatusV1(_string(item["status"], label="event status"))
            except ValueError as error:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned unsupported event status"
                ) from error
            if status is not GoogleCalendarEventStatusV1.CANCELLED:
                required_active = {
                    "etag",
                    "eventType",
                    "updated",
                    "sequence",
                    "iCalUID",
                    "start",
                    "end",
                }
                if not required_active <= item.keys():
                    raise GoogleCalendarMalformedResponse(
                        "Google Calendar active event is incomplete"
                    )
            for boundary in ("start", "end", "originalStartTime"):
                if boundary in item:
                    self._validate_time_boundary(item[boundary], label=boundary)
            try:
                event_type = (
                    None
                    if item.get("eventType") is None
                    else GoogleCalendarEventTypeV1(_string(item["eventType"], label="event type"))
                )
                events.append(
                    GoogleCalendarEventReferenceV1(
                        event_id=event_id,
                        etag=_optional_string(item.get("etag"), label="event etag"),
                        status=status,
                        event_type=event_type,
                        updated=_optional_string(item.get("updated"), label="event update time"),
                        sequence=(
                            None
                            if item.get("sequence") is None
                            else _nonnegative_integer(item["sequence"], label="event sequence")
                        ),
                        i_cal_uid=_optional_string(item.get("iCalUID"), label="event iCalUID"),
                        recurring_event_id=_optional_string(
                            item.get("recurringEventId"), label="recurring event ID"
                        ),
                    )
                )
            except (ValueError, ValidationError) as error:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned malformed event"
                ) from error
        next_page, next_sync = _continuation(payload)
        try:
            access_role = GoogleCalendarAccessRoleV1(
                _string(payload["accessRole"], label="event collection access role")
            )
        except ValueError as error:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar returned unsupported event collection access role"
            ) from error
        self._assert_current()
        return GoogleCalendarEventPageV1(
            installation_generation=self._configuration.installation_generation,
            credential_subject=self._credential_subject,
            raw_response=response.raw,
            calendar_id=calendar.calendar_id,
            access_role=access_role,
            time_zone=_string(payload["timeZone"], label="event collection time zone"),
            collection_updated=_string(payload["updated"], label="event collection update time"),
            events=tuple(events),
            next_page_token=next_page,
            next_sync_token=next_sync,
        )

    def list_acl_page(
        self,
        subject_email: str,
        calendar_id: str,
        *,
        page_token: str | None = None,
        sync_token: str | None = None,
    ) -> GoogleCalendarAclPageV1:
        calendar = self._selected_calendar(subject_email, calendar_id)
        query: dict[str, str | int | tuple[str, ...]] = {
            "maxResults": self._configuration.limits.page_size,
            "showDeleted": "true",
        }
        self._add_tokens(query, page_token=page_token, sync_token=sync_token)
        query["fields"] = _ACL_FIELDS
        try:
            response = self._get(
                f"/calendar/v3/calendars/{quote(calendar.calendar_id, safe='')}/acl",
                query=query,
                collection="acl",
                access_error="ACL access or existence is unknown",
            )
        except GoogleCalendarAccessOrExistenceUnknown as error:
            raise GoogleCalendarAclUnavailable(
                "Google Calendar ACL is unavailable for the credential subject"
            ) from error
        payload = _exact_fields(
            response.payload,
            required=frozenset(),
            optional=frozenset({"items", "nextPageToken", "nextSyncToken"}),
            label="ACL page",
        )
        raw_items = payload.get("items", [])
        if type(raw_items) is not list:
            raise GoogleCalendarMalformedResponse("Google Calendar returned malformed ACL rules")
        if len(raw_items) > self._configuration.limits.page_size:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar ACL page exceeded configured page size"
            )
        rules: list[GoogleCalendarAclRuleV1] = []
        seen: set[str] = set()
        for raw in raw_items:
            item = _exact_fields(
                raw,
                required=frozenset({"id", "etag", "scope", "role"}),
                label="ACL rule",
            )
            rule_id = _string(item["id"], label="ACL rule ID")
            if rule_id in seen:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned duplicate ACL rule identity"
                )
            seen.add(rule_id)
            scope = _exact_fields(
                item["scope"],
                required=frozenset({"type"}),
                optional=frozenset({"value"}),
                label="ACL scope",
            )
            try:
                rules.append(
                    GoogleCalendarAclRuleV1(
                        rule_id=rule_id,
                        etag=_string(item["etag"], label="ACL etag"),
                        scope_type=GoogleCalendarAclScopeTypeV1(
                            _string(scope["type"], label="ACL scope type")
                        ),
                        scope_value=_optional_string(scope.get("value"), label="ACL scope value"),
                        role=GoogleCalendarAclRoleV1(_string(item["role"], label="ACL role")),
                    )
                )
            except (ValueError, ValidationError) as error:
                raise GoogleCalendarMalformedResponse(
                    "Google Calendar returned malformed ACL rule"
                ) from error
        next_page, next_sync = _continuation(payload)
        self._assert_current()
        return GoogleCalendarAclPageV1(
            installation_generation=self._configuration.installation_generation,
            credential_subject=self._credential_subject,
            raw_response=response.raw,
            calendar_id=calendar.calendar_id,
            rules=tuple(rules),
            next_page_token=next_page,
            next_sync_token=next_sync,
        )

    def _selected_subject(self, subject_email: str) -> GoogleCalendarSubjectV1:
        self._assert_current()
        if not self._configuration.enabled:
            raise GoogleCalendarAcquisitionError("Google Calendar connector is disabled")
        try:
            normalized = _email_address(subject_email)
        except ValueError as error:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar subject address is malformed"
            ) from error
        subject = next(
            (
                item
                for item in self._configuration.selected_subjects
                if item.email_address == normalized
            ),
            None,
        )
        if subject is None:
            raise GoogleCalendarAcquisitionError("Google Calendar subject is not selected")
        if subject.email_address != self._credential_subject:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar credential is not bound to requested subject"
            )
        return subject

    def _selected_calendar(
        self, subject_email: str, calendar_id: str
    ) -> GoogleCalendarSelectedCalendarV1:
        subject = self._selected_subject(subject_email)
        try:
            normalized = GoogleCalendarSelectedCalendarV1(calendar_id=calendar_id).calendar_id
        except ValidationError as error:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar calendar ID is malformed"
            ) from error
        calendar = next(
            (item for item in subject.selected_calendars if item.calendar_id == normalized), None
        )
        if calendar is None:
            raise GoogleCalendarAcquisitionError("Google Calendar calendar is not selected")
        return calendar

    def _get(
        self,
        path: str,
        *,
        query: Mapping[str, str | int | tuple[str, ...]],
        collection: str,
        access_error: str,
    ) -> SourceJsonResponseV1:
        try:
            return self._http.get(path, query=query)
        except SourceResourceGone as error:
            raise GoogleCalendarSyncExpired(collection) from error
        except SourceAccessOrExistenceUnknown as error:
            raise GoogleCalendarAccessOrExistenceUnknown(
                f"Google Calendar {access_error}"
            ) from error
        except SourceAuthenticationError as error:
            raise GoogleCalendarAcquisitionError("Google Calendar authentication failed") from error
        except SourceMalformedResponse as error:
            raise GoogleCalendarMalformedResponse(
                "Google Calendar returned malformed JSON"
            ) from error
        except SourceHttpUnavailable as error:
            raise GoogleCalendarAcquisitionUnavailable(
                "GoogleCalendar provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except SourceHttpError as error:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar provider request failed"
            ) from error

    def _assert_current(self) -> None:
        if self._current_configuration() != self._configuration:
            raise GoogleCalendarAcquisitionError(
                "Google Calendar installation authority changed during acquisition"
            )

    @staticmethod
    def _add_tokens(
        query: dict[str, str | int | tuple[str, ...]],
        *,
        page_token: str | None,
        sync_token: str | None,
    ) -> None:
        if page_token is not None and sync_token is not None:
            raise ValueError("Google Calendar accepts at most one request cursor")
        if page_token is not None:
            query["pageToken"] = GoogleCalendarReadOnlyClientV1._token(page_token, label="page")
        if sync_token is not None:
            query["syncToken"] = GoogleCalendarReadOnlyClientV1._token(sync_token, label="sync")

    @staticmethod
    def _token(value: str, *, label: str) -> str:
        if not value or len(value) > 2048 or any(character.isspace() for character in value):
            raise ValueError(f"Google Calendar {label} token is malformed")
        return value

    @staticmethod
    def _validate_time_boundary(value: object, *, label: str) -> None:
        boundary = _exact_fields(
            value,
            required=frozenset(),
            optional=frozenset({"date", "dateTime", "timeZone"}),
            label=f"event {label}",
        )
        has_date = "date" in boundary
        has_datetime = "dateTime" in boundary
        if has_date == has_datetime:
            raise GoogleCalendarMalformedResponse(
                f"Google Calendar event {label} must have exactly one time representation"
            )
        _string(
            boundary["date"] if has_date else boundary["dateTime"],
            label=f"event {label}",
        )
        if "timeZone" in boundary:
            _string(boundary["timeZone"], label=f"event {label} time zone")
