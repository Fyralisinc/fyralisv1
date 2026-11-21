from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import quote

from pydantic import Field, model_validator

from fyralis.connectors.google_calendar.types import (
    GoogleCalendarEventPageDossierV1,
    GoogleCalendarEventRelationV1,
    GoogleCalendarInstallationConfigV1,
    GoogleCalendarNormalizedEventV1,
    google_calendar_authority_digest_v1,
)
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

_EVENT_NAMESPACE: Literal["google_calendar.event_copy.identity.v1"] = (
    "google_calendar.event_copy.identity.v1"
)
_SERIES_NAMESPACE: Literal["google_calendar.series.identity.v1"] = (
    "google_calendar.series.identity.v1"
)


class GoogleCalendarActorReferenceV1(Contract):
    reference_namespace: Literal["google_calendar.actor.email"] = "google_calendar.actor.email"
    reference_value: Annotated[str, Field(min_length=3, max_length=320)]
    roles: tuple[Literal["attendee", "creator", "organizer"], ...]

    @model_validator(mode="after")
    def roles_are_unique_and_sorted(self) -> GoogleCalendarActorReferenceV1:
        if not self.roles or self.roles != tuple(sorted(set(self.roles))):
            raise ValueError("Calendar actor roles must be nonempty, unique and sorted")
        return self


class GoogleCalendarAttachmentReferenceAssertionV1(Contract):
    reference_namespace: Literal["google_calendar.attachment.drive_file_id"] = (
        "google_calendar.attachment.drive_file_id"
    )
    reference_value: Annotated[str, Field(min_length=1, max_length=4_096)]
    file_id: Annotated[str, Field(min_length=1, max_length=4_096)]

    @model_validator(mode="after")
    def identity_matches_file(self) -> GoogleCalendarAttachmentReferenceAssertionV1:
        if self.reference_value != self.file_id:
            raise ValueError("Calendar attachment assertion does not match its Drive file")
        return self


GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE = "google_calendar_observation_contract"
GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2 = "provider-updated-v2"


def google_calendar_provider_order_v2(instant: datetime) -> int:
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Google Calendar provider time must be timezone-aware")
    elapsed = instant.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    return (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds


def google_calendar_observation_key_v2(instant: datetime, semantic_digest: str) -> str:
    return (
        f"google-calendar-observation-v2:{google_calendar_provider_order_v2(instant)}:"
        f"{semantic_digest}"
    )


class GoogleCalendarEventDocumentV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    series_reference_namespace: Literal["google_calendar.series.identity.v1"] | None = None
    series_reference_value: Annotated[str, Field(min_length=1, max_length=16_384)] | None = None
    actor_references: tuple[GoogleCalendarActorReferenceV1, ...]
    attachment_references: tuple[GoogleCalendarAttachmentReferenceAssertionV1, ...]
    grounding_principal_id: Annotated[str, Field(min_length=1, max_length=4_096)]
    duplicate_fusion_key: (
        Annotated[str, Field(pattern=r"^google-calendar-fusion-v1:[a-f0-9]{64}$")] | None
    )
    semantic_revision_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def occurrence_matches_exact_source_claims(self) -> GoogleCalendarEventDocumentV1:
        claim = self.primary_object_claim
        event_identity = _parse_source_identity(claim.reference_value)
        attributes = dict(self.occurrence.attributes)
        expected = {
            "google_calendar_authority_digest": self.authority_digest,
            "google_calendar_event_id": event_identity[3],
            "google_calendar_duplicate_fusion_key": self.duplicate_fusion_key or "none",
            "google_calendar_semantic_revision_sha256": self.semantic_revision_sha256,
            "source_primary_claim_kind": claim.claim_kind,
            "source_primary_object_kind": claim.object_kind,
            "source_primary_reference_namespace": claim.reference_namespace,
            "source_primary_reference_value": claim.reference_value,
            "source_primary_relationship": claim.relationship,
        }
        series_identity = (
            None
            if self.series_reference_value is None
            else _parse_source_identity(self.series_reference_value)
        )
        contract = attributes.get(GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE)
        revision_key = f"google-calendar-event-v1:{self.semantic_revision_sha256}"
        if contract is not None:
            if contract != GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2:
                raise ValueError("Google Calendar observation contract is unsupported")
            instant = self.occurrence.source_updated_at
            if (
                instant is None
                or self.occurrence.revision_order != google_calendar_provider_order_v2(instant)
                or self.occurrence.revision_order < 0
                or self.occurrence.entitlement.observed_at != instant
            ):
                raise ValueError("Google Calendar observation differs from provider UTC time")
            revision_key = google_calendar_observation_key_v2(
                instant, self.semantic_revision_sha256
            )
        expected_document_key = (
            "google-calendar:event-copy:v1:"
            f"{hashlib.sha256(claim.reference_value.encode()).hexdigest()}"
        )
        if (
            (self.series_reference_namespace is None) != (self.series_reference_value is None)
            or (series_identity is not None and series_identity[:3] != event_identity[:3])
            or self.occurrence.document_key != expected_document_key
            or self.occurrence.revision_key != revision_key
            or claim.relationship != "document_is_google_calendar_event_copy"
            or claim.object_kind != "other"
            or claim.reference_namespace != _EVENT_NAMESPACE
            or self.occurrence.raw_content_digest != self.semantic_revision_sha256
            or self.occurrence.entitlement.capability is not EntitlementCapability.FINE_GRAINED
            or self.occurrence.entitlement.tenant_visible
            or self.occurrence.entitlement.allowed_principal_ids != (self.grounding_principal_id,)
            or attributes.get("google_calendar_installation_generation") != str(event_identity[0])
            or attributes.get("google_calendar_credential_subject") != event_identity[1]
            or attributes.get("google_calendar_calendar_id") != event_identity[2]
            or attributes.get("google_calendar_series_reference_namespace")
            != (self.series_reference_namespace or "none")
            or attributes.get("google_calendar_series_reference_value")
            != (self.series_reference_value or "none")
            or any(attributes.get(key) != value for key, value in expected.items())
        ):
            raise ValueError("Google Calendar occurrence and exact source claims do not match")
        actor_keys = tuple(item.reference_value for item in self.actor_references)
        attachment_keys = tuple(item.file_id for item in self.attachment_references)
        if actor_keys != tuple(sorted(set(actor_keys))):
            raise ValueError("Calendar actor references must be unique and sorted")
        if attachment_keys != tuple(sorted(set(attachment_keys))):
            raise ValueError("Calendar attachment references must be unique and sorted")
        return self


def adapt_google_calendar_event_v1(
    dossier: GoogleCalendarEventPageDossierV1,
    event_id: str,
    configuration: GoogleCalendarInstallationConfigV1,
    *,
    revision_order: int,
    predecessor_revision_key: str | None = None,
) -> GoogleCalendarEventDocumentV1:
    """Build one Calendar-copy coordination document without granting end-user access."""

    if type(dossier) is not GoogleCalendarEventPageDossierV1:
        raise TypeError("Google Calendar adapter requires an exact event dossier")
    if type(configuration) is not GoogleCalendarInstallationConfigV1:
        raise TypeError("Google Calendar adapter requires an exact installation contract")
    trusted = GoogleCalendarEventPageDossierV1.model_validate(
        dossier.model_dump(mode="python"), strict=True
    )
    authority = GoogleCalendarInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    authority_digest = google_calendar_authority_digest_v1(authority)
    if (
        not authority.enabled
        or trusted.installation_generation != authority.installation_generation
        or trusted.authority_digest != authority_digest
        or not any(
            subject.email_address == trusted.credential_subject
            and any(
                calendar.calendar_id == trusted.calendar_id
                for calendar in subject.selected_calendars
            )
            for subject in authority.selected_subjects
        )
    ):
        raise ValueError("Google Calendar dossier differs from current authority")
    if type(revision_order) is not int or revision_order < 0:
        raise ValueError("Google Calendar revision order must be nonnegative")
    event = next((item for item in trusted.events if item.event_id == event_id), None)
    if event is None:
        raise ValueError("Google Calendar event is absent from the normalized dossier")

    event_reference = _source_identity(event)
    series_id = (
        event.event_id
        if event.relation is GoogleCalendarEventRelationV1.RECURRING_MASTER
        else event.recurring_event_id
    )
    series_reference = None if series_id is None else _source_identity(event, event_id=series_id)
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_google_calendar_event_copy",
        object_kind="other",
        reference_namespace=_EVENT_NAMESPACE,
        reference_value=event_reference,
    )
    title = event.summary or f"Calendar event {event.event_id}"
    locator = (
        "google-calendar://"
        f"{quote(event.credential_subject, safe='')}/"
        f"{quote(event.calendar_id, safe='')}/events/{quote(event.event_id, safe='')}"
    )
    identity_text = f"Calendar event copy: {event.event_id}"
    if series_id is not None:
        identity_text += f"\nCalendar recurring series: {series_id}"
    blocks: list[DocumentBlock] = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id="google-calendar-event-title-v1",
            heading_level=1,
            source_locator=locator,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=identity_text,
            native_block_id="google-calendar-event-identity-v1",
            heading_level=2,
            source_locator=locator,
            attributes=(("content_authority", "trusted_source_identity"),),
        ),
    ]
    blocks.append(
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text=_coordination_text(event),
            native_block_id="google-calendar-coordination-state-v1",
            source_locator=locator,
            attributes=(("content_authority", "provider_asserted_coordination_state"),),
        )
    )
    if event.description is not None:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=event.description,
                native_block_id="google-calendar-description-v1",
                source_locator=f"{locator}#description",
                attributes=(("content_authority", "untrusted_source_text"),),
            )
        )
    if event.location is not None:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=f"Location assertion: {event.location}",
                native_block_id="google-calendar-location-v1",
                source_locator=f"{locator}#location",
                attributes=(("content_authority", "untrusted_source_text"),),
            )
        )
    for attachment in event.attachments:
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=(
                    f"Drive attachment assertion: {attachment.title}\n"
                    f"Drive file ID: {attachment.file_id}\nMIME type: {attachment.mime_type}"
                ),
                native_block_id=f"google-calendar-attachment-{attachment.file_id}",
                source_locator=f"{locator}#attachment={quote(attachment.file_id, safe='')}",
                attributes=(("content_authority", "provider_asserted_drive_reference"),),
            )
        )

    grounding_principal = f"google-calendar-grounding:{authority_digest}"
    duplicate_fusion_key = (
        None
        if event.i_cal_uid is None
        else "google-calendar-fusion-v1:"
        + hashlib.sha256(
            json.dumps(
                [
                    event.i_cal_uid,
                    event.content_revision_sha256,
                    event.schedule_revision_sha256,
                    event.participant_revision_sha256,
                ],
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
    )
    attributes = {
        "google_calendar_authority_digest": authority_digest,
        "google_calendar_calendar_id": event.calendar_id,
        "google_calendar_connector_installation_id": authority.connector_installation_id,
        "google_calendar_credential_subject": event.credential_subject,
        "google_calendar_event_id": event.event_id,
        "google_calendar_duplicate_fusion_key": duplicate_fusion_key or "none",
        "google_calendar_installation_generation": str(event.installation_generation),
        "google_calendar_semantic_revision_sha256": event.semantic_revision_sha256,
        "google_calendar_series_reference_namespace": (
            _SERIES_NAMESPACE if series_reference is not None else "none"
        ),
        "google_calendar_series_reference_value": series_reference or "none",
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
    }
    observed = _instant(event.source_updated_at or trusted.collection_updated_at)
    occurrence = DocumentOccurrence(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        document_key=(
            f"google-calendar:event-copy:v1:{hashlib.sha256(event_reference.encode()).hexdigest()}"
        ),
        revision_key=f"google-calendar-event-v1:{event.semantic_revision_sha256}",
        predecessor_revision_key=predecessor_revision_key,
        revision_order=revision_order,
        title=title,
        source_locator=locator,
        mime_type="application/vnd.google-calendar.event",
        source_created_at=(
            None if event.source_created_at is None else _instant(event.source_created_at)
        ),
        source_updated_at=observed,
        access=AccessLabel(tenant_id=authority.tenant_id),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(grounding_principal,),
            source_acl_version=f"google-calendar-grounding-only-v1:{authority_digest}",
            observed_at=observed,
        ),
        raw_content_digest=event.semantic_revision_sha256,
        blocks=tuple(blocks),
        attributes=tuple(sorted(attributes.items())),
    )
    return GoogleCalendarEventDocumentV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        series_reference_namespace=_SERIES_NAMESPACE if series_reference is not None else None,
        series_reference_value=series_reference,
        actor_references=_actor_references(event),
        attachment_references=tuple(
            GoogleCalendarAttachmentReferenceAssertionV1(
                reference_value=item.file_id, file_id=item.file_id
            )
            for item in event.attachments
        ),
        grounding_principal_id=grounding_principal,
        duplicate_fusion_key=duplicate_fusion_key,
        semantic_revision_sha256=event.semantic_revision_sha256,
        authority_digest=authority_digest,
    )


def adapt_google_calendar_event_observation_v2(
    dossier: GoogleCalendarEventPageDossierV1,
    event_id: str,
    configuration: GoogleCalendarInstallationConfigV1,
) -> GoogleCalendarEventDocumentV1:
    """Version canonical observations by actual provider time, separate from semantic body."""
    value = adapt_google_calendar_event_v1(dossier, event_id, configuration, revision_order=0)
    instant = value.occurrence.source_updated_at
    if instant is None:
        raise ValueError("Google Calendar observation lacks provider update time")
    attributes = dict(value.occurrence.attributes)
    attributes[GOOGLE_CALENDAR_OBSERVATION_CONTRACT_ATTRIBUTE] = (
        GOOGLE_CALENDAR_OBSERVATION_CONTRACT_V2
    )
    occurrence = value.occurrence.model_copy(
        update={
            "revision_key": google_calendar_observation_key_v2(
                instant, value.semantic_revision_sha256
            ),
            "revision_order": google_calendar_provider_order_v2(instant),
            "attributes": tuple(sorted(attributes.items())),
        }
    )
    return GoogleCalendarEventDocumentV1.model_validate(
        value.model_copy(update={"occurrence": occurrence}).model_dump(mode="python"),
        strict=True,
    )


def _source_identity(event: GoogleCalendarNormalizedEventV1, *, event_id: str | None = None) -> str:
    return json.dumps(
        [
            event.installation_generation,
            event.credential_subject,
            event.calendar_id,
            event_id or event.event_id,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _parse_source_identity(value: str) -> tuple[int, str, str, str]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError("Google Calendar source identity is malformed") from error
    if (
        type(parsed) is not list
        or len(parsed) != 4
        or type(parsed[0]) is not int
        or parsed[0] < 1
        or any(type(item) is not str or not item for item in parsed[1:])
        or value != json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
    ):
        raise ValueError("Google Calendar source identity is malformed")
    return parsed[0], parsed[1], parsed[2], parsed[3]


def _actor_references(
    event: GoogleCalendarNormalizedEventV1,
) -> tuple[GoogleCalendarActorReferenceV1, ...]:
    roles: dict[str, set[Literal["attendee", "creator", "organizer"]]] = {}
    if event.organizer is not None:
        roles.setdefault(event.organizer.email_address, set()).add("organizer")
    if event.creator is not None:
        roles.setdefault(event.creator.email_address, set()).add("creator")
    for attendee in event.attendees:
        if not attendee.resource:
            roles.setdefault(attendee.email_address, set()).add("attendee")
    return tuple(
        GoogleCalendarActorReferenceV1(
            reference_value=email,
            roles=tuple(sorted(values)),
        )
        for email, values in sorted(roles.items())
    )


def _coordination_text(event: GoogleCalendarNormalizedEventV1) -> str:
    lines = [
        f"Status: {event.status.value}",
        f"Event type: {event.event_type.value if event.event_type is not None else 'unknown'}",
        f"Source relation: {event.relation.value}",
        f"Attendee list complete: {'no' if event.attendees_omitted else 'yes'}",
    ]
    if event.start is not None:
        lines.append(f"Start: {event.start.original_value}")
    if event.end is not None:
        lines.append(f"End: {event.end.original_value}")
    for attendee in event.attendees:
        kind = "resource" if attendee.resource else "person assertion"
        lines.append(
            f"Attendee {kind}: {attendee.email_address} — response {attendee.response_status.value}"
        )
    return "\n".join(lines)


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.removesuffix("Z") + "+00:00").astimezone(UTC)
