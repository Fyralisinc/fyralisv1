from __future__ import annotations

import hashlib
import ipaddress
import json
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.foundation import Contract, PrincipalId, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]

GOOGLE_CALENDAR_EVENTS_READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"
GOOGLE_CALENDAR_LIST_READONLY_SCOPE = (
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly"
)
GOOGLE_CALENDAR_ACLS_READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.acls.readonly"
GOOGLE_CALENDAR_READONLY_SCOPES = (
    GOOGLE_CALENDAR_ACLS_READONLY_SCOPE,
    GOOGLE_CALENDAR_LIST_READONLY_SCOPE,
    GOOGLE_CALENDAR_EVENTS_READONLY_SCOPE,
)


def _email_address(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value).casefold()
    if (
        len(normalized) > 320
        or normalized.count("@") != 1
        or normalized.startswith("@")
        or normalized.endswith("@")
        or any(character.isspace() or ord(character) < 32 for character in normalized)
    ):
        raise ValueError("Google Calendar subject address is malformed")
    return normalized


def _provider_id(value: str, *, label: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    if (
        len(normalized) > 2048
        or not normalized.strip()
        or any(ord(character) < 32 for character in normalized)
    ):
        raise ValueError(f"Google Calendar {label} is malformed")
    return normalized


def validate_google_calendar_api_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Google Calendar API URL must be an unambiguous origin")
    normalized = value.rstrip("/")
    if normalized == "https://www.googleapis.com":
        return normalized
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError(
            "Google Calendar provider-free API URL must use literal loopback HTTP"
        ) from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("Google Calendar provider-free API URL must use literal loopback HTTP")
    return normalized


class GoogleCalendarAuthorizationModeV1(StrEnum):
    USER_OAUTH = "user_oauth"
    DOMAIN_WIDE_DELEGATION = "domain_wide_delegation"


class GoogleCalendarEventTypeV1(StrEnum):
    DEFAULT = "default"
    FOCUS_TIME = "focusTime"
    FROM_GMAIL = "fromGmail"
    OUT_OF_OFFICE = "outOfOffice"


class GoogleCalendarEventStatusV1(StrEnum):
    CANCELLED = "cancelled"
    CONFIRMED = "confirmed"
    TENTATIVE = "tentative"


class GoogleCalendarAccessRoleV1(StrEnum):
    FREE_BUSY_READER = "freeBusyReader"
    OWNER = "owner"
    READER = "reader"
    WRITER = "writer"
    WRITER_WITHOUT_PRIVATE_ACCESS = "writerWithoutPrivateAccess"


class GoogleCalendarAclRoleV1(StrEnum):
    FREE_BUSY_READER = "freeBusyReader"
    NONE = "none"
    OWNER = "owner"
    READER = "reader"
    WRITER = "writer"
    WRITER_WITHOUT_PRIVATE_ACCESS = "writerWithoutPrivateAccess"


class GoogleCalendarAclScopeTypeV1(StrEnum):
    DEFAULT = "default"
    DOMAIN = "domain"
    GROUP = "group"
    USER = "user"


class GoogleCalendarSelectedCalendarV1(Contract):
    calendar_id: Annotated[str, Field(min_length=1, max_length=2048)]

    @field_validator("calendar_id")
    @classmethod
    def calendar_identity_is_opaque(cls, value: str) -> str:
        return _provider_id(value, label="calendar ID")


class GoogleCalendarSubjectV1(Contract):
    email_address: Annotated[str, Field(min_length=3, max_length=320)]
    owner_principal_id: PrincipalId
    selected_calendars: Annotated[
        tuple[GoogleCalendarSelectedCalendarV1, ...], Field(min_length=1, max_length=100_000)
    ]

    @field_validator("email_address")
    @classmethod
    def normalize_email_address(cls, value: str) -> str:
        return _email_address(value)

    @field_validator("owner_principal_id")
    @classmethod
    def normalize_owner_principal(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Calendar owner principal cannot be blank")
        return normalized

    @field_validator("selected_calendars")
    @classmethod
    def calendars_are_unique_and_sorted(
        cls, values: tuple[GoogleCalendarSelectedCalendarV1, ...]
    ) -> tuple[GoogleCalendarSelectedCalendarV1, ...]:
        identities = [item.calendar_id for item in values]
        if len(identities) != len(set(identities)):
            raise ValueError("selected Google Calendar calendars must be unique")
        return tuple(sorted(values, key=lambda item: item.calendar_id))


class GoogleCalendarAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=250)] = 250
    max_pages_per_lease: Annotated[int, Field(ge=1, le=10_000)] = 100
    max_events_per_lease: Annotated[int, Field(ge=1, le=1_000_000)] = 25_000
    max_requests_per_lease: Annotated[int, Field(ge=1, le=1_000_000)] = 25_500


class GoogleCalendarInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    api_url: NonBlank = "https://www.googleapis.com"
    credential_reference: EnvironmentSecretReferenceV1
    authorization_mode: GoogleCalendarAuthorizationModeV1
    granted_scopes: Annotated[tuple[NonBlank, ...], Field(min_length=1, max_length=8)]
    selected_subjects: Annotated[
        tuple[GoogleCalendarSubjectV1, ...], Field(min_length=1, max_length=100_000)
    ]
    selected_event_types: Annotated[
        tuple[GoogleCalendarEventTypeV1, ...], Field(min_length=1, max_length=4)
    ] = (
        GoogleCalendarEventTypeV1.DEFAULT,
        GoogleCalendarEventTypeV1.FROM_GMAIL,
    )
    limits: GoogleCalendarAcquisitionLimitsV1 = GoogleCalendarAcquisitionLimitsV1()
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1()

    @field_validator("api_url")
    @classmethod
    def api_origin_is_exact(cls, value: str) -> str:
        return validate_google_calendar_api_url(value)

    @field_validator("tenant_id", "source_instance_id", "connector_installation_id")
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Google Calendar installation identity cannot be blank")
        return normalized

    @field_validator("granted_scopes")
    @classmethod
    def scopes_are_exactly_readonly(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if values != GOOGLE_CALENDAR_READONLY_SCOPES:
            raise ValueError("Google Calendar installation must use the exact read-only scopes")
        return values

    @field_validator("selected_subjects")
    @classmethod
    def subjects_are_unique_and_sorted(
        cls, values: tuple[GoogleCalendarSubjectV1, ...]
    ) -> tuple[GoogleCalendarSubjectV1, ...]:
        addresses = [item.email_address for item in values]
        if len(addresses) != len(set(addresses)):
            raise ValueError("selected Google Calendar subjects must be unique")
        return tuple(sorted(values, key=lambda item: item.email_address))

    @field_validator("selected_event_types")
    @classmethod
    def event_types_are_unique_and_sorted(
        cls, values: tuple[GoogleCalendarEventTypeV1, ...]
    ) -> tuple[GoogleCalendarEventTypeV1, ...]:
        if len(values) != len(set(values)):
            raise ValueError("selected Google Calendar event types must be unique")
        return tuple(sorted(values, key=lambda item: item.value))

    @model_validator(mode="after")
    def user_oauth_selects_one_subject(self) -> GoogleCalendarInstallationConfigV1:
        if (
            self.authorization_mode is GoogleCalendarAuthorizationModeV1.USER_OAUTH
            and len(self.selected_subjects) != 1
        ):
            raise ValueError("Google Calendar user OAuth must select exactly one subject")
        return self


def google_calendar_authority_digest_v1(
    configuration: GoogleCalendarInstallationConfigV1,
) -> str:
    basis = {
        "authorization_mode": configuration.authorization_mode,
        "connector_installation_id": configuration.connector_installation_id,
        "granted_scopes": configuration.granted_scopes,
        "installation_generation": configuration.installation_generation,
        "selected_event_types": configuration.selected_event_types,
        "selected_subjects": [
            {
                "email_address": subject.email_address,
                "owner_principal_id": subject.owner_principal_id,
                "selected_calendars": [item.calendar_id for item in subject.selected_calendars],
            }
            for subject in configuration.selected_subjects
        ],
        "source_instance_id": configuration.source_instance_id,
        "tenant_id": configuration.tenant_id,
    }
    raw = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class GoogleCalendarListEntryV1(Contract):
    calendar_id: NonBlank
    etag: NonBlank
    summary: str | None = None
    time_zone: NonBlank | None = None
    access_role: GoogleCalendarAccessRoleV1 | None = None
    primary: bool = False
    deleted: bool = False
    hidden: bool = False


class _GoogleCalendarBoundPageV1(Contract):
    installation_generation: PositiveInteger
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]

    @field_validator("credential_subject")
    @classmethod
    def normalize_credential_subject(cls, value: str) -> str:
        return _email_address(value)


class GoogleCalendarListPageV1(_GoogleCalendarBoundPageV1):
    raw_response: bytes
    entries: tuple[GoogleCalendarListEntryV1, ...]
    next_page_token: NonBlank | None = None
    next_sync_token: NonBlank | None = None


class GoogleCalendarEventReferenceV1(Contract):
    event_id: NonBlank
    etag: NonBlank | None = None
    status: GoogleCalendarEventStatusV1
    event_type: GoogleCalendarEventTypeV1 | None = None
    updated: NonBlank | None = None
    sequence: Annotated[int, Field(ge=0)] | None = None
    i_cal_uid: NonBlank | None = None
    recurring_event_id: NonBlank | None = None


class GoogleCalendarEventPageV1(_GoogleCalendarBoundPageV1):
    raw_response: bytes
    calendar_id: NonBlank
    access_role: GoogleCalendarAccessRoleV1
    time_zone: NonBlank
    collection_updated: NonBlank
    events: tuple[GoogleCalendarEventReferenceV1, ...]
    next_page_token: NonBlank | None = None
    next_sync_token: NonBlank | None = None


class GoogleCalendarAclRuleV1(Contract):
    rule_id: NonBlank
    etag: NonBlank
    scope_type: GoogleCalendarAclScopeTypeV1
    scope_value: NonBlank | None = None
    role: GoogleCalendarAclRoleV1

    @model_validator(mode="after")
    def scope_value_matches_type(self) -> GoogleCalendarAclRuleV1:
        if self.scope_type is GoogleCalendarAclScopeTypeV1.DEFAULT:
            if self.scope_value is not None:
                raise ValueError("Google Calendar default ACL scope cannot have a value")
        elif self.scope_value is None:
            raise ValueError("Google Calendar non-default ACL scope requires a value")
        return self


class GoogleCalendarAclPageV1(_GoogleCalendarBoundPageV1):
    raw_response: bytes
    calendar_id: NonBlank
    rules: tuple[GoogleCalendarAclRuleV1, ...]
    next_page_token: NonBlank | None = None
    next_sync_token: NonBlank | None = None


class GoogleCalendarTimeKindV1(StrEnum):
    ALL_DAY = "all_day"
    TIMED = "timed"


class GoogleCalendarEventRelationV1(StrEnum):
    STANDALONE = "standalone"
    RECURRING_MASTER = "recurring_master"
    CHANGED_EXCEPTION = "changed_exception"
    CANCELLED_EXCEPTION = "cancelled_exception"


class GoogleCalendarAttendeeResponseV1(StrEnum):
    ACCEPTED = "accepted"
    DECLINED = "declined"
    NEEDS_ACTION = "needsAction"
    TENTATIVE = "tentative"


class GoogleCalendarNormalizationLimitsV1(Contract):
    max_raw_bundle_bytes: Annotated[int, Field(ge=1, le=268_435_456)] = 33_554_432
    max_provider_response_bytes: Annotated[int, Field(ge=1, le=268_435_456)] = 25_165_824
    max_events_per_page: Annotated[int, Field(ge=1, le=10_000)] = 250
    max_text_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_attendees_per_event: Annotated[int, Field(ge=1, le=100_000)] = 20_000
    max_recurrence_lines: Annotated[int, Field(ge=1, le=10_000)] = 1_024
    max_attachments_per_event: Annotated[int, Field(ge=1, le=100_000)] = 1_024
    max_conference_entry_points: Annotated[int, Field(ge=1, le=10_000)] = 128


class GoogleCalendarTimeBoundaryV1(Contract):
    kind: GoogleCalendarTimeKindV1
    original_value: NonBlank
    time_zone: NonBlank | None = None
    local_date: NonBlank | None = None
    utc_instant: NonBlank | None = None

    @model_validator(mode="after")
    def representation_is_coherent(self) -> GoogleCalendarTimeBoundaryV1:
        if self.kind is GoogleCalendarTimeKindV1.ALL_DAY:
            if self.local_date is None or self.utc_instant is not None:
                raise ValueError("all-day Calendar boundary must remain a date")
        elif self.utc_instant is None or self.local_date is not None:
            raise ValueError("timed Calendar boundary must have a UTC instant")
        return self


class GoogleCalendarActorAssertionV1(Contract):
    email_address: Annotated[str, Field(min_length=3, max_length=320)]
    display_name: Annotated[str, Field(max_length=10_000)] | None = None
    provider_id: NonBlank | None = None
    self_asserted: bool = False

    @model_validator(mode="after")
    def email_is_canonical(self) -> GoogleCalendarActorAssertionV1:
        if self.email_address != _email_address(self.email_address):
            raise ValueError("Calendar actor email must be canonical")
        return self


class GoogleCalendarAttendeeAssertionV1(GoogleCalendarActorAssertionV1):
    response_status: GoogleCalendarAttendeeResponseV1
    organizer: bool = False
    optional: bool = False
    resource: bool = False
    additional_guests: Annotated[int, Field(ge=0)] = 0
    comment: Annotated[str, Field(max_length=1_000_000)] | None = None


class GoogleCalendarAttachmentReferenceV1(Contract):
    file_id: NonBlank
    title: Annotated[str, Field(max_length=1_000_000)]
    mime_type: NonBlank


class GoogleCalendarConferenceMetadataV1(Contract):
    solution_type: NonBlank
    solution_name: Annotated[str, Field(max_length=10_000)] | None = None


class GoogleCalendarNormalizedEventV1(Contract):
    installation_generation: PositiveInteger
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]
    calendar_id: NonBlank
    event_id: NonBlank
    etag: NonBlank | None = None
    status: GoogleCalendarEventStatusV1
    event_type: GoogleCalendarEventTypeV1 | None = None
    relation: GoogleCalendarEventRelationV1
    source_created_at: NonBlank | None = None
    source_updated_at: NonBlank | None = None
    sequence: Annotated[int, Field(ge=0)] | None = None
    i_cal_uid: NonBlank | None = None
    recurring_event_id: NonBlank | None = None
    summary: Annotated[str, Field(max_length=1_000_000)] | None = None
    description: Annotated[str, Field(max_length=1_000_000)] | None = None
    location: Annotated[str, Field(max_length=1_000_000)] | None = None
    start: GoogleCalendarTimeBoundaryV1 | None = None
    end: GoogleCalendarTimeBoundaryV1 | None = None
    original_start: GoogleCalendarTimeBoundaryV1 | None = None
    end_is_exclusive: bool = False
    recurrence: tuple[NonBlank, ...] = ()
    organizer: GoogleCalendarActorAssertionV1 | None = None
    creator: GoogleCalendarActorAssertionV1 | None = None
    attendees: tuple[GoogleCalendarAttendeeAssertionV1, ...] = ()
    attendees_omitted: bool = False
    transparency: Literal["opaque", "transparent"] | None = None
    visibility: Literal["confidential", "default", "private", "public"] | None = None
    conference: GoogleCalendarConferenceMetadataV1 | None = None
    attachments: tuple[GoogleCalendarAttachmentReferenceV1, ...] = ()
    provider_event_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    content_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    schedule_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    participant_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def source_graph_and_sets_are_coherent(self) -> GoogleCalendarNormalizedEventV1:
        if self.credential_subject != _email_address(self.credential_subject):
            raise ValueError("Calendar event subject must be canonical")
        attendee_keys = tuple(
            (item.provider_id or "", item.email_address) for item in self.attendees
        )
        if attendee_keys != tuple(sorted(set(attendee_keys))):
            raise ValueError("Calendar event attendees must be unique and sorted")
        attachment_ids = tuple(item.file_id for item in self.attachments)
        if attachment_ids != tuple(sorted(set(attachment_ids))):
            raise ValueError("Calendar event attachments must be unique and sorted")
        if self.recurrence != tuple(sorted(set(self.recurrence))):
            raise ValueError("Calendar recurrence lines must be unique and sorted")
        is_exception = self.relation in {
            GoogleCalendarEventRelationV1.CANCELLED_EXCEPTION,
            GoogleCalendarEventRelationV1.CHANGED_EXCEPTION,
        }
        has_exception_lineage = (
            self.recurring_event_id is not None and self.original_start is not None
        )
        if is_exception != has_exception_lineage:
            raise ValueError("Calendar exception lineage does not match relation")
        if (self.relation is GoogleCalendarEventRelationV1.RECURRING_MASTER) != bool(
            self.recurrence
        ):
            raise ValueError("Calendar recurring-master relation does not match recurrence")
        return self


class GoogleCalendarEventPageDossierV1(Contract):
    schema_version: Literal["google-calendar-event-page-dossier-v1"] = (
        "google-calendar-event-page-dossier-v1"
    )
    installation_generation: PositiveInteger
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    credential_subject: Annotated[str, Field(min_length=3, max_length=320)]
    calendar_id: NonBlank
    access_role: GoogleCalendarAccessRoleV1
    collection_time_zone: NonBlank
    collection_updated_at: NonBlank
    requested_page_token: NonBlank | None = None
    requested_sync_token: NonBlank | None = None
    next_page_token: NonBlank | None = None
    next_sync_token: NonBlank | None = None
    events: tuple[GoogleCalendarNormalizedEventV1, ...]
    provider_response_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_bundle_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def page_lineage_is_coherent(self) -> GoogleCalendarEventPageDossierV1:
        if self.credential_subject != _email_address(self.credential_subject):
            raise ValueError("Calendar dossier subject must be canonical")
        event_ids = tuple(item.event_id for item in self.events)
        if event_ids != tuple(sorted(set(event_ids))):
            raise ValueError("Calendar dossier events must be unique and sorted")
        if self.requested_page_token is not None and self.requested_sync_token is not None:
            raise ValueError("Calendar dossier request cursor is ambiguous")
        if (self.next_page_token is None) == (self.next_sync_token is None):
            raise ValueError("Calendar dossier continuation is ambiguous")
        return self
