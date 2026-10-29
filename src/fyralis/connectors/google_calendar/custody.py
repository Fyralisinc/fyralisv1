from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from typing import Literal

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawCustodyReceiptV2,
    RawObjectStore,
    capture_raw_page_v2,
)

from .errors import GoogleCalendarAcquisitionError
from .types import (
    GoogleCalendarAclPageV1,
    GoogleCalendarEventPageV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarListPageV1,
    _email_address,
    google_calendar_authority_digest_v1,
)

_Collection = Literal["calendar_list", "events", "acl"]
_Page = GoogleCalendarListPageV1 | GoogleCalendarEventPageV1 | GoogleCalendarAclPageV1


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class _GoogleCalendarCustodyPage:
    def __init__(
        self,
        configuration: GoogleCalendarInstallationConfigV1,
        *,
        collection: _Collection,
        credential_subject: str,
        calendar_id: str | None,
        requested_page_token: str | None,
        requested_sync_token: str | None,
        page: _Page,
    ) -> None:
        provider_digest = hashlib.sha256(page.raw_response).hexdigest()
        self.installation_generation = page.installation_generation
        self.raw_response = _canonical_bytes(
            {
                "authority_digest": google_calendar_authority_digest_v1(configuration),
                "calendar_id": calendar_id,
                "collection": collection,
                "credential_subject": credential_subject,
                "installation_generation": page.installation_generation,
                "next_page_token": page.next_page_token,
                "next_sync_token": page.next_sync_token,
                "provider_response_base64": base64.b64encode(page.raw_response).decode(),
                "provider_response_sha256": provider_digest,
                "requested_page_token": requested_page_token,
                "requested_sync_token": requested_sync_token,
                "schema_version": "google-calendar-raw-page-v1",
            }
        )
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def google_calendar_raw_page_bundle_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    page: _Page,
    *,
    collection: _Collection,
    calendar_id: str | None,
    requested_page_token: str | None = None,
    requested_sync_token: str | None = None,
) -> bytes:
    """Build the immutable CAL2 bundle without performing custody I/O."""

    return _GoogleCalendarCustodyPage(
        configuration,
        collection=collection,
        credential_subject=credential_subject,
        calendar_id=calendar_id,
        requested_page_token=requested_page_token,
        requested_sync_token=requested_sync_token,
        page=page,
    ).raw_response


def capture_google_calendar_list_page_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    page: GoogleCalendarListPageV1,
    *,
    requested_page_token: str | None = None,
    requested_sync_token: str | None = None,
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if type(page) is not GoogleCalendarListPageV1:
        raise TypeError("Google Calendar list custody requires a calendar-list page")
    return _capture_page(
        configuration,
        credential_subject,
        collection="calendar_list",
        calendar_id=None,
        page=page,
        requested_page_token=requested_page_token,
        requested_sync_token=requested_sync_token,
        current_configuration=current_configuration,
        objects=objects,
        broker=broker,
    )


def capture_google_calendar_event_page_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    page: GoogleCalendarEventPageV1,
    *,
    requested_page_token: str | None = None,
    requested_sync_token: str | None = None,
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if type(page) is not GoogleCalendarEventPageV1:
        raise TypeError("Google Calendar event custody requires an event page")
    return _capture_page(
        configuration,
        credential_subject,
        collection="events",
        calendar_id=page.calendar_id,
        page=page,
        requested_page_token=requested_page_token,
        requested_sync_token=requested_sync_token,
        current_configuration=current_configuration,
        objects=objects,
        broker=broker,
    )


def capture_google_calendar_acl_page_v1(
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    page: GoogleCalendarAclPageV1,
    *,
    requested_page_token: str | None = None,
    requested_sync_token: str | None = None,
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if type(page) is not GoogleCalendarAclPageV1:
        raise TypeError("Google Calendar ACL custody requires an ACL page")
    return _capture_page(
        configuration,
        credential_subject,
        collection="acl",
        calendar_id=page.calendar_id,
        page=page,
        requested_page_token=requested_page_token,
        requested_sync_token=requested_sync_token,
        current_configuration=current_configuration,
        objects=objects,
        broker=broker,
    )


def _capture_page(
    configuration: GoogleCalendarInstallationConfigV1,
    credential_subject: str,
    *,
    collection: _Collection,
    calendar_id: str | None,
    page: _Page,
    requested_page_token: str | None,
    requested_sync_token: str | None,
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    if not configuration.enabled:
        raise GoogleCalendarAcquisitionError("Google Calendar connector is disabled")
    if requested_page_token is not None and requested_sync_token is not None:
        raise ValueError("Google Calendar custody accepts at most one request cursor")
    requested_page_token = _cursor(requested_page_token, label="page")
    requested_sync_token = _cursor(requested_sync_token, label="sync")
    try:
        subject = _email_address(credential_subject)
    except ValueError as error:
        raise GoogleCalendarAcquisitionError(
            "Google Calendar credential subject binding is malformed"
        ) from error
    selected_subject = next(
        (item for item in configuration.selected_subjects if item.email_address == subject), None
    )
    if selected_subject is None or page.credential_subject != subject:
        raise GoogleCalendarAcquisitionError(
            "Google Calendar page is not bound to the selected credential subject"
        )
    if page.installation_generation != configuration.installation_generation:
        raise GoogleCalendarAcquisitionError(
            "Google Calendar page installation generation does not match capture authority"
        )
    if calendar_id is not None and all(
        item.calendar_id != calendar_id for item in selected_subject.selected_calendars
    ):
        raise GoogleCalendarAcquisitionError("Google Calendar calendar is not selected")
    _assert_current(configuration, current_configuration)

    identity = {
        "calendar_id": calendar_id,
        "collection": collection,
        "credential_subject": subject,
        "requested_page_token": requested_page_token,
        "requested_sync_token": requested_sync_token,
    }
    identity_digest = hashlib.sha256(_canonical_bytes(identity)).hexdigest()
    custody_page = _GoogleCalendarCustodyPage(
        configuration,
        collection=collection,
        credential_subject=subject,
        calendar_id=calendar_id,
        requested_page_token=requested_page_token,
        requested_sync_token=requested_sync_token,
        page=page,
    )
    _assert_current(configuration, current_configuration)
    command = RawCaptureCommandV2(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=identity_digest[:32],
        ingress_kind="google_calendar_poll",
        resource_kind={
            "acl": "google_calendar_acl_page",
            "calendar_list": "google_calendar_calendar_list_page",
            "events": "google_calendar_event_page",
        }[collection],
        resource_id=f"{collection}:{identity_digest}",
        stream_name="fyralis.v1.raw.google_calendar",
    )
    receipt = capture_raw_page_v2(command, custody_page, objects=objects, broker=broker)
    _assert_current(configuration, current_configuration)
    return receipt


def _cursor(value: str | None, *, label: str) -> str | None:
    if value is None:
        return None
    if not value or len(value) > 2048 or any(character.isspace() for character in value):
        raise ValueError(f"Google Calendar {label} token is malformed")
    return value


def _assert_current(
    configuration: GoogleCalendarInstallationConfigV1,
    current_configuration: Callable[[], GoogleCalendarInstallationConfigV1],
) -> None:
    if current_configuration() != configuration:
        raise GoogleCalendarAcquisitionError(
            "Google Calendar installation authority changed during capture"
        )
