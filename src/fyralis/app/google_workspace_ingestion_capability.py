"""Raw-to-document registrations for activated Google Workspace services."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime

from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.document_projection import DocumentRawNormalizerV1
from fyralis.connectors.gmail import GmailInstallationConfigV1
from fyralis.connectors.gmail.replay import replay_gmail_documents_v1
from fyralis.connectors.google_calendar import GoogleCalendarInstallationConfigV1
from fyralis.connectors.google_calendar.replay import (
    replay_google_calendar_governed_documents_v1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveMixedContentAdaptationV1,
    GoogleDriveProviderFreeConfigV1,
)
from fyralis.connectors.google_drive.transport import replay_google_drive_adaptation_v1
from fyralis.connectors.runtime import RawCaptureMessage, RawCaptureMessageV2, RawDeliveryV1
from fyralis.evidence import EntitlementCapability
from fyralis.foundation import Contract
from fyralis.ingestion import ProducerVersionsV1


def gmail_raw_normalizer_registration_v1(
    *,
    load_configuration: Callable[[], GmailInstallationConfigV1 | None],
    producer_versions: ProducerVersionsV1,
    legacy_normalized_at: Callable[[], datetime],
) -> RawNormalizerRegistrationV1:
    def replay(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[Contract, ...]:
        configuration = load_configuration()
        if configuration is None or not configuration.enabled:
            raise ValueError("Gmail normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV2):
            raise ValueError("Gmail normalization requires resource-bound custody")
        if message.resource_kind == "gmail_discovery_page":
            return ()
        if message.resource_kind != "gmail_message_bundle":
            raise ValueError("Gmail raw resource kind is unsupported")
        return replay_gmail_documents_v1(
            message,
            raw_page,
            configuration=configuration,
            revision_order=None,
        )

    return RawNormalizerRegistrationV1(
        source="gmail",
        ingress_kinds=frozenset({"gmail_poll"}),
        normalizer=DocumentRawNormalizerV1(
            source="gmail",
            replay=replay,
            projection_contract=lambda _adaptation: "gmail.message.document.v1",
            producer_versions=producer_versions,
            normalized_at=legacy_normalized_at,
        ),
    )


def google_calendar_raw_normalizer_registration_v1(
    *,
    load_configuration: Callable[[], GoogleCalendarInstallationConfigV1 | None],
    producer_versions: ProducerVersionsV1,
    legacy_normalized_at: Callable[[], datetime],
) -> RawNormalizerRegistrationV1:
    def replay(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[Contract, ...]:
        configuration = load_configuration()
        if configuration is None or not configuration.enabled:
            raise ValueError("Google Calendar normalization authority is unavailable")
        if not isinstance(message, RawCaptureMessageV2):
            raise ValueError("Google Calendar normalization requires resource-bound custody")
        if message.resource_kind != "google_calendar_governed_page":
            raise ValueError("Google Calendar raw resource kind is unsupported")
        return replay_google_calendar_governed_documents_v1(
            message,
            raw_page,
            configuration=configuration,
            revision_order=None,
        )

    return RawNormalizerRegistrationV1(
        source="google_calendar",
        ingress_kinds=frozenset({"google_calendar_poll"}),
        normalizer=DocumentRawNormalizerV1(
            source="google_calendar",
            replay=replay,
            projection_contract=lambda _adaptation: "google_calendar.event.document.v1",
            producer_versions=producer_versions,
            normalized_at=legacy_normalized_at,
        ),
    )


def google_drive_raw_normalizer_registration_v1(
    *,
    load_configuration: Callable[[], GoogleDriveProviderFreeConfigV1 | None],
    producer_versions: ProducerVersionsV1,
    legacy_normalized_at: Callable[[], datetime],
    validate_current_selection: Callable[
        [GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1], None
    ]
    | None = None,
) -> RawNormalizerRegistrationV1:
    def replay(
        message: RawCaptureMessage, raw_page: bytes, delivery: RawDeliveryV1
    ) -> tuple[Contract, ...]:
        del delivery
        configuration = load_configuration()
        if configuration is None or not configuration.authority.enabled:
            raise ValueError("Google Drive normalization authority is unavailable")
        authority = configuration.authority
        if not isinstance(message, RawCaptureMessageV2) or (
            message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or message.stream_name != "fyralis.v1.raw.google_drive"
            or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
            or message.object_content_length != len(raw_page)
        ):
            raise ValueError("Google Drive normalization custody authority mismatch")
        if message.resource_kind != "google_drive_document_adaptation":
            return ()
        adaptation = replay_google_drive_adaptation_v1(message, raw_page, authority=authority)[0]
        if validate_current_selection is not None:
            validate_current_selection(adaptation)
            if adaptation.occurrence.entitlement.capability is EntitlementCapability.UNAVAILABLE:
                # The source's durable current-selection owner already fences old content.
                # A verified negative is control metadata, never a readable document.
                return ()
        return (adaptation,)

    return RawNormalizerRegistrationV1(
        source="google_drive",
        ingress_kinds=frozenset(
            {
                "google_drive_change_poll",
                "google_drive_document_read",
                "google_drive_document_selection",
                "google_drive_file_read",
                "google_drive_permission_read",
                "google_drive_root_crawl",
            }
        ),
        normalizer=DocumentRawNormalizerV1(
            source="google_drive",
            replay=replay,
            projection_contract=lambda adaptation: (
                "google_drive.document.v1"
                if isinstance(adaptation, GoogleDriveDocumentAdaptationV1)
                else "google_drive.mixed_content.v1"
            ),
            producer_versions=producer_versions,
            normalized_at=legacy_normalized_at,
        ),
    )


__all__ = [
    "gmail_raw_normalizer_registration_v1",
    "google_calendar_raw_normalizer_registration_v1",
    "google_drive_raw_normalizer_registration_v1",
]
