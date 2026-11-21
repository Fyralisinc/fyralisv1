"""Credential-free event-page replay into the existing Calendar document contract."""

from __future__ import annotations

import hashlib
import json

from fyralis.connectors.google_calendar_documents import (
    GoogleCalendarEventDocumentV1,
    adapt_google_calendar_event_observation_v2,
    adapt_google_calendar_event_v1,
)
from fyralis.connectors.runtime.types import RawCaptureMessage, RawCaptureMessageV2

from .normalization import normalize_google_calendar_event_page_v1
from .types import GoogleCalendarEventPageV1, GoogleCalendarInstallationConfigV1


def replay_google_calendar_governed_documents_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    *,
    configuration: GoogleCalendarInstallationConfigV1,
    revision_order: int | None,
    predecessor_revision_keys: tuple[tuple[str, str], ...] = (),
) -> tuple[GoogleCalendarEventDocumentV1, ...]:
    """Replay an event page captured by the durable governed worker.

    Calendar-list and ACL custody are valid lifecycle inputs but intentionally
    produce no document projection.
    """
    if not isinstance(message, RawCaptureMessageV2) or (
        not configuration.enabled
        or message.tenant_id != configuration.tenant_id
        or message.source_instance_id != configuration.source_instance_id
        or message.connector_installation_id != configuration.connector_installation_id
        or message.installation_generation != configuration.installation_generation
        or message.stream_name != "fyralis.v1.raw.google_calendar"
        or message.ingress_kind != "google_calendar_poll"
        or message.resource_kind != "google_calendar_governed_page"
        or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
        or message.object_content_length != len(raw_page)
    ):
        raise ValueError("Google Calendar governed replay custody authority mismatch")

    # The governed decoder verifies the exact wrapper schema, authority digest,
    # embedded bundle digest and provider-response digest before returning bytes.
    from .governed import _decode_governed_page

    page, inner = _decode_governed_page(raw_page, configuration, None)
    wrapper = json.loads(raw_page)
    if wrapper["resource_id"] != message.resource_id:
        raise ValueError("Google Calendar governed replay resource identity mismatch")
    if wrapper["collection"] != "events":
        return ()

    dossier = normalize_google_calendar_event_page_v1(inner, configuration)
    predecessors = dict(predecessor_revision_keys)
    if len(predecessors) != len(predecessor_revision_keys) or not predecessors.keys() <= {
        event.event_id for event in dossier.events
    }:
        raise ValueError("Google Calendar replay predecessor identities mismatch")
    if type(page) is not GoogleCalendarEventPageV1 or page.calendar_id != dossier.calendar_id:
        raise ValueError("Google Calendar governed replay page identity mismatch")
    if revision_order is None:
        if predecessor_revision_keys:
            raise ValueError("Managed Calendar observation predecessor is canonical-owner metadata")
        return tuple(
            adapt_google_calendar_event_observation_v2(dossier, event.event_id, configuration)
            for event in dossier.events
        )
    return tuple(
        adapt_google_calendar_event_v1(
            dossier,
            event.event_id,
            configuration,
            revision_order=revision_order,
            predecessor_revision_key=predecessors.get(event.event_id),
        )
        for event in dossier.events
    )


def replay_google_calendar_documents_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    *,
    configuration: GoogleCalendarInstallationConfigV1,
    revision_order: int,
    predecessor_revision_keys: tuple[tuple[str, str], ...] = (),
) -> tuple[GoogleCalendarEventDocumentV1, ...]:
    """Preserve separate event copies, including explicit cancelled occurrences."""
    if not isinstance(message, RawCaptureMessageV2) or (
        not configuration.enabled
        or message.tenant_id != configuration.tenant_id
        or message.source_instance_id != configuration.source_instance_id
        or message.connector_installation_id != configuration.connector_installation_id
        or message.installation_generation != configuration.installation_generation
        or message.stream_name != "fyralis.v1.raw.google_calendar"
        or message.ingress_kind != "google_calendar_poll"
        or message.resource_kind != "google_calendar_event_page"
        or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
        or message.object_content_length != len(raw_page)
    ):
        raise ValueError("Google Calendar document replay custody authority mismatch")
    dossier = normalize_google_calendar_event_page_v1(raw_page, configuration)
    identity = {
        "calendar_id": dossier.calendar_id,
        "collection": "events",
        "credential_subject": dossier.credential_subject,
        "requested_page_token": dossier.requested_page_token,
        "requested_sync_token": dossier.requested_sync_token,
    }
    identity_digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if message.resource_id != f"events:{identity_digest}":
        raise ValueError("Google Calendar document replay resource identity mismatch")
    predecessors = dict(predecessor_revision_keys)
    if len(predecessors) != len(predecessor_revision_keys) or not predecessors.keys() <= {
        event.event_id for event in dossier.events
    }:
        raise ValueError("Google Calendar replay predecessor identities mismatch")
    return tuple(
        adapt_google_calendar_event_v1(
            dossier,
            event.event_id,
            configuration,
            revision_order=revision_order,
            predecessor_revision_key=predecessors.get(event.event_id),
        )
        for event in dossier.events
    )
