from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.google_calendar import (
    GOOGLE_CALENDAR_READONLY_SCOPES,
    GoogleCalendarAccessOrExistenceUnknown,
    GoogleCalendarAccessRoleV1,
    GoogleCalendarAclUnavailable,
    GoogleCalendarAcquisitionError,
    GoogleCalendarAcquisitionLimitsV1,
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarEventStatusV1,
    GoogleCalendarEventTypeV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarMalformedResponse,
    GoogleCalendarReadOnlyClientV1,
    GoogleCalendarSelectedCalendarV1,
    GoogleCalendarSubjectV1,
    GoogleCalendarSyncExpired,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import PrincipalId, SourceInstanceId, TenantId
from tests.connectors.test_source_http import mock_source

FIXTURES = Path(__file__).parent / "fixtures" / "google_calendar" / "contracts_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _calendar(calendar_id: str) -> GoogleCalendarSelectedCalendarV1:
    return GoogleCalendarSelectedCalendarV1(calendar_id=calendar_id)


def _subject(
    email: str = "operator@example.invalid",
    *calendar_ids: str,
) -> GoogleCalendarSubjectV1:
    selected = calendar_ids or (email, "team-calendar@example.invalid")
    return GoogleCalendarSubjectV1(
        email_address=email,
        owner_principal_id=PrincipalId(f"principal:{email.casefold()}"),
        selected_calendars=tuple(_calendar(item) for item in selected),
    )


def _configuration(base_url: str, **changes: object) -> GoogleCalendarInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "google-calendar:synthetic",
        "connector_installation_id": "google-calendar-installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "api_url": base_url,
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN"
        ),
        "authorization_mode": GoogleCalendarAuthorizationModeV1.USER_OAUTH,
        "granted_scopes": GOOGLE_CALENDAR_READONLY_SCOPES,
        "selected_subjects": (_subject(),),
        "selected_event_types": (
            GoogleCalendarEventTypeV1.DEFAULT,
            GoogleCalendarEventTypeV1.FROM_GMAIL,
        ),
        "limits": GoogleCalendarAcquisitionLimitsV1(page_size=3),
        "http_limits": SourceHttpLimitsV1(max_attempts=1),
    }
    values.update(changes)
    return GoogleCalendarInstallationConfigV1.model_validate(values, strict=True)


def _client(
    configuration: GoogleCalendarInstallationConfigV1,
    credential: SourceRuntimeCredentialV1 | None = None,
    **kwargs: object,
) -> GoogleCalendarReadOnlyClientV1:
    return GoogleCalendarReadOnlyClientV1(
        configuration,
        credential or SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        credential_subject="operator@example.invalid",
        **kwargs,  # type: ignore[arg-type]
    )


def test_installation_is_disabled_by_default_closed_and_least_privilege() -> None:
    configuration = GoogleCalendarInstallationConfigV1(
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id=SourceInstanceId("google-calendar:synthetic"),
        connector_installation_id="google-calendar-installation-synthetic",
        installation_generation=7,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GOOGLE_CALENDAR_ACCESS_TOKEN"
        ),
        authorization_mode=GoogleCalendarAuthorizationModeV1.USER_OAUTH,
        granted_scopes=GOOGLE_CALENDAR_READONLY_SCOPES,
        selected_subjects=(_subject(),),
    )

    assert configuration.enabled is False
    assert configuration.api_url == "https://www.googleapis.com"
    assert configuration.granted_scopes == GOOGLE_CALENDAR_READONLY_SCOPES
    assert configuration.selected_event_types == (
        GoogleCalendarEventTypeV1.DEFAULT,
        GoogleCalendarEventTypeV1.FROM_GMAIL,
    )
    assert not hasattr(configuration, "credential")

    values = configuration.model_dump(mode="python")
    values["unexpected"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        GoogleCalendarInstallationConfigV1.model_validate(values, strict=True)

    for scopes in (
        ("https://www.googleapis.com/auth/calendar",),
        GOOGLE_CALENDAR_READONLY_SCOPES[:-1],
        (*GOOGLE_CALENDAR_READONLY_SCOPES, "https://www.googleapis.com/auth/calendar.events"),
    ):
        with pytest.raises(ValidationError, match="exact read-only scopes"):
            _configuration("http://127.0.0.1:43123", granted_scopes=scopes)


def test_subjects_and_calendars_are_normalized_unique_sorted_and_mode_bound() -> None:
    configuration = _configuration(
        "http://127.0.0.1:43123",
        authorization_mode=GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        selected_subjects=(
            _subject("Second@Example.Invalid", "z@example.invalid", "a@example.invalid"),
            _subject("first@example.invalid", "primary"),
        ),
    )

    assert [item.email_address for item in configuration.selected_subjects] == [
        "first@example.invalid",
        "second@example.invalid",
    ]
    assert [item.calendar_id for item in configuration.selected_subjects[1].selected_calendars] == [
        "a@example.invalid",
        "z@example.invalid",
    ]

    with pytest.raises(ValidationError, match="subjects must be unique"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_subjects=(_subject(), _subject("OPERATOR@example.invalid")),
        )
    with pytest.raises(ValidationError, match="calendars must be unique"):
        _subject("operator@example.invalid", "team@example.invalid", "team@example.invalid")
    with pytest.raises(ValidationError, match="exactly one subject"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_subjects=(_subject(), _subject("second@example.invalid")),
        )


def test_event_type_policy_is_closed_unique_and_does_not_admit_sensitive_types() -> None:
    configuration = _configuration(
        "http://127.0.0.1:43123",
        selected_event_types=(
            GoogleCalendarEventTypeV1.OUT_OF_OFFICE,
            GoogleCalendarEventTypeV1.DEFAULT,
            GoogleCalendarEventTypeV1.FOCUS_TIME,
        ),
    )
    assert configuration.selected_event_types == (
        GoogleCalendarEventTypeV1.DEFAULT,
        GoogleCalendarEventTypeV1.FOCUS_TIME,
        GoogleCalendarEventTypeV1.OUT_OF_OFFICE,
    )

    with pytest.raises(ValidationError, match="unique"):
        _configuration(
            "http://127.0.0.1:43123",
            selected_event_types=(
                GoogleCalendarEventTypeV1.DEFAULT,
                GoogleCalendarEventTypeV1.DEFAULT,
            ),
        )
    for excluded in ("workingLocation", "birthday", "unknownFutureType"):
        with pytest.raises(ValidationError):
            _configuration(
                "http://127.0.0.1:43123",
                selected_event_types=(excluded,),
            )


@pytest.mark.parametrize(
    "api_url",
    [
        "https://calendar.googleapis.com",
        "https://example.invalid",
        "http://10.0.0.5:8080",
        "http://localhost:8080",
        "http://user:secret@127.0.0.1:8080",
        "http://127.0.0.1:8080/calendar/v3",
        "https://www.googleapis.com?token=secret",
    ],
)
def test_api_origin_is_exact_production_or_literal_loopback(api_url: str) -> None:
    with pytest.raises(ValidationError, match=r"Calendar API|loopback"):
        _configuration(api_url)


def test_disabled_connector_and_cross_subject_access_reject_before_http() -> None:
    token = "synthetic-calendar-token-never-log"
    credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
    with mock_source([]) as (base_url, requests):
        client = _client(_configuration(base_url, enabled=False), credential)
        with pytest.raises(GoogleCalendarAcquisitionError, match="disabled"):
            client.list_calendar_list_page("operator@example.invalid")
    assert requests == []
    assert token not in repr(client)
    assert token not in credential.model_dump_json()

    with mock_source([]) as (base_url, requests):
        client = _client(
            _configuration(
                base_url,
                authorization_mode=GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
                selected_subjects=(_subject(), _subject("other@example.invalid")),
            )
        )
        with pytest.raises(GoogleCalendarAcquisitionError, match="credential is not bound"):
            client.list_calendar_list_page("other@example.invalid")
    assert requests == []


def test_calendar_list_page_is_exact_bounded_and_preserves_raw_response() -> None:
    with mock_source([(200, {}, _fixture("calendar_list_page.json"))]) as (
        base_url,
        requests,
    ):
        page = _client(_configuration(base_url)).list_calendar_list_page(
            "operator@example.invalid",
            page_token="calendar-page-1",
        )

    assert page.raw_response == _fixture("calendar_list_page.json")
    assert page.next_page_token == "calendar-page-2"
    assert page.next_sync_token is None
    assert [item.calendar_id for item in page.entries] == [
        "operator@example.invalid",
        "team-calendar@example.invalid",
    ]
    assert page.entries[0].primary is True
    assert page.entries[0].access_role is GoogleCalendarAccessRoleV1.OWNER
    assert requests[0][0].startswith(
        "/calendar/v3/users/me/calendarList?maxResults=3&showDeleted=true&showHidden=true"
        "&pageToken=calendar-page-1&fields="
    )
    assert requests[0][1] == "Bearer synthetic"


def test_terminal_calendar_list_page_requires_no_continuation_token() -> None:
    terminal = _fixture("calendar_list_page_standard_metadata.json")
    with mock_source([(200, {}, terminal)]) as (base_url, _):
        page = _client(_configuration(base_url)).list_calendar_list_page("operator@example.invalid")

    assert page.next_page_token is None
    assert page.next_sync_token is None


def test_primary_calendar_identity_must_match_credential_subject() -> None:
    substituted = _fixture("calendar_list_page.json").replace(
        b'"operator@example.invalid"', b'"other@example.invalid"', 1
    )
    with (
        mock_source([(200, {}, substituted)]) as (base_url, _),
        pytest.raises(GoogleCalendarMalformedResponse, match="primary calendar"),
    ):
        _client(_configuration(base_url)).list_calendar_list_page("operator@example.invalid")


@pytest.mark.parametrize(
    ("field", "replacement", "message"),
    [
        (b'"calendar#calendarList"', b'"calendar#event"', "calendar-list kind"),
        (b'"\\"calendar-list-v1\\""', b'""', "calendar-list etag"),
    ],
)
def test_calendar_list_page_rejects_malformed_response_identity(
    field: bytes,
    replacement: bytes,
    message: str,
) -> None:
    malformed = _fixture("calendar_list_page_standard_metadata.json").replace(field, replacement, 1)
    with (
        mock_source([(200, {}, malformed)]) as (base_url, _),
        pytest.raises(GoogleCalendarMalformedResponse, match=message),
    ):
        _client(_configuration(base_url)).list_calendar_list_page("operator@example.invalid")


@pytest.mark.parametrize(
    ("field", "replacement", "message"),
    [
        (b'"calendar#calendarListEntry"', b'"calendar#event"', "calendar-list entry kind"),
        (b'"colorId":"1"', b'"colorId":""', "calendar-list color ID"),
        (b'"selected":true', b'"selected":"true"', "calendar selected flag"),
    ],
)
def test_calendar_list_entry_rejects_malformed_standard_metadata(
    field: bytes,
    replacement: bytes,
    message: str,
) -> None:
    malformed = _fixture("calendar_list_page_standard_metadata.json").replace(field, replacement, 1)
    with (
        mock_source([(200, {}, malformed)]) as (base_url, _),
        pytest.raises(GoogleCalendarMalformedResponse, match=message),
    ):
        _client(_configuration(base_url)).list_calendar_list_page("operator@example.invalid")


def test_events_page_uses_complete_sync_shape_without_time_or_query_filters() -> None:
    with mock_source([(200, {}, _fixture("events_page.json"))]) as (base_url, requests):
        page = _client(_configuration(base_url)).list_events_page(
            "operator@example.invalid",
            "team-calendar@example.invalid",
            sync_token="events-sync-1",
        )

    assert page.raw_response == _fixture("events_page.json")
    assert page.calendar_id == "team-calendar@example.invalid"
    assert page.access_role is GoogleCalendarAccessRoleV1.READER
    assert page.next_sync_token == "events-sync-2"
    assert page.next_page_token is None
    assert [(item.event_id, item.status, item.event_type) for item in page.events] == [
        (
            "event-series-1",
            GoogleCalendarEventStatusV1.CONFIRMED,
            GoogleCalendarEventTypeV1.DEFAULT,
        ),
        (
            "event-exception-1",
            GoogleCalendarEventStatusV1.CANCELLED,
            GoogleCalendarEventTypeV1.DEFAULT,
        ),
    ]
    request_path = requests[0][0]
    assert request_path.startswith(
        "/calendar/v3/calendars/team-calendar%40example.invalid/events?maxResults=3"
        "&showDeleted=true&singleEvents=false"
    )
    assert "eventTypes=default&eventTypes=fromGmail" in request_path
    assert "syncToken=events-sync-1" in request_path
    for forbidden in ("timeMin=", "timeMax=", "q=", "updatedMin=", "orderBy="):
        assert forbidden not in request_path


def test_acl_page_is_exact_and_acl_denial_is_typed_without_provider_body() -> None:
    with mock_source([(200, {}, _fixture("acl_page.json"))]) as (base_url, requests):
        page = _client(_configuration(base_url)).list_acl_page(
            "operator@example.invalid",
            "team-calendar@example.invalid",
        )

    assert page.raw_response == _fixture("acl_page.json")
    assert page.next_sync_token == "acl-sync-2"
    assert [(item.scope_type.value, item.scope_value, item.role.value) for item in page.rules] == [
        ("user", "operator@example.invalid", "owner"),
        ("group", "atlas-team@example.invalid", "reader"),
        ("domain", "example.invalid", "none"),
    ]
    assert requests[0][0].startswith(
        "/calendar/v3/calendars/team-calendar%40example.invalid/acl?maxResults=3"
        "&showDeleted=true&fields="
    )

    with mock_source([(403, {}, b'{"error":{"message":"private policy"}}')]) as (
        base_url,
        _,
    ):
        with pytest.raises(GoogleCalendarAclUnavailable, match="ACL is unavailable") as caught:
            _client(_configuration(base_url)).list_acl_page(
                "operator@example.invalid", "team-calendar@example.invalid"
            )
        assert "private policy" not in str(caught.value)


def test_unselected_calendar_and_ambiguous_event_access_never_imply_deletion() -> None:
    with (
        mock_source([]) as (base_url, requests),
        pytest.raises(GoogleCalendarAcquisitionError, match="calendar is not selected"),
    ):
        _client(_configuration(base_url)).list_events_page(
            "operator@example.invalid", "other@example.invalid"
        )
    assert requests == []

    with mock_source([(404, {}, b'{"error":{"message":"private"}}')]) as (base_url, _):
        with pytest.raises(
            GoogleCalendarAccessOrExistenceUnknown,
            match="access or existence is unknown",
        ) as caught:
            _client(_configuration(base_url)).list_events_page(
                "operator@example.invalid", "team-calendar@example.invalid"
            )
        assert "private" not in str(caught.value)


@pytest.mark.parametrize("collection", ["calendar_list", "events", "acl"])
def test_each_collection_has_a_typed_independent_expired_sync_token(collection: str) -> None:
    with mock_source([(410, {}, b'{"error":{"message":"expired private token"}}')]) as (
        base_url,
        _,
    ):
        client = _client(_configuration(base_url))
        with pytest.raises(GoogleCalendarSyncExpired, match=collection) as caught:
            if collection == "calendar_list":
                client.list_calendar_list_page(
                    "operator@example.invalid", sync_token="calendar-sync-1"
                )
            elif collection == "events":
                client.list_events_page(
                    "operator@example.invalid",
                    "team-calendar@example.invalid",
                    sync_token="events-sync-1",
                )
            else:
                client.list_acl_page(
                    "operator@example.invalid",
                    "team-calendar@example.invalid",
                    sync_token="acl-sync-1",
                )
        assert "expired private token" not in str(caught.value)


def test_response_contract_rejects_unknown_fields_token_shape_and_page_overflow() -> None:
    unknown = _fixture("events_page.json").replace(
        b'"nextSyncToken":"events-sync-2"',
        b'"nextSyncToken":"events-sync-2","trace":"private"',
    )
    with (
        mock_source([(200, {}, unknown)]) as (base_url, _),
        pytest.raises(GoogleCalendarMalformedResponse, match="event-page fields"),
    ):
        _client(_configuration(base_url)).list_events_page(
            "operator@example.invalid", "team-calendar@example.invalid"
        )

    both_tokens = _fixture("acl_page.json").replace(
        b'"nextSyncToken":"acl-sync-2"',
        b'"nextPageToken":"next","nextSyncToken":"acl-sync-2"',
    )
    with (
        mock_source([(200, {}, both_tokens)]) as (base_url, _),
        pytest.raises(GoogleCalendarMalformedResponse, match="exactly one continuation"),
    ):
        _client(_configuration(base_url)).list_acl_page(
            "operator@example.invalid", "team-calendar@example.invalid"
        )

    with mock_source([]) as (base_url, requests):
        client = _client(_configuration(base_url))
        for token in ("", "two words", "x" * 2049):
            with pytest.raises(ValueError, match="sync token"):
                client.list_calendar_list_page("operator@example.invalid", sync_token=token)
    assert requests == []


def test_current_installation_authority_is_rechecked_after_http() -> None:
    with mock_source([(200, {}, _fixture("calendar_list_page.json"))]) as (base_url, _):
        configured = _configuration(base_url)
        changed = configured.model_copy(update={"installation_generation": 8})
        authorities = iter((configured, changed))
        client = _client(configured, current_configuration=lambda: next(authorities))
        with pytest.raises(GoogleCalendarAcquisitionError, match="authority changed"):
            client.list_calendar_list_page("operator@example.invalid")


def test_rate_limit_retry_is_bounded_by_shared_source_client() -> None:
    sleeps: list[float] = []
    with mock_source(
        [
            (429, {"Retry-After": "2"}, b'{"private":"not logged"}'),
            (200, {}, _fixture("calendar_list_page.json")),
        ]
    ) as (base_url, requests):
        configuration = _configuration(
            base_url,
            http_limits=SourceHttpLimitsV1(max_attempts=2, max_retry_after_seconds=5),
        )
        page = _client(configuration, sleep=sleeps.append).list_calendar_list_page(
            "operator@example.invalid"
        )

    assert page.entries[0].primary is True
    assert sleeps == [2.0]
    assert len(requests) == 2


def test_sanitized_fixtures_are_digest_locked() -> None:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    for filename, expected_digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURES / filename).read_bytes()).hexdigest() == expected_digest
    joined = b"".join((FIXTURES / name).read_bytes() for name in sorted(manifest["files"]))
    assert b"gmail.com" not in joined
    assert b"tenant-acme" not in joined
    assert b'@example.com"' not in joined
