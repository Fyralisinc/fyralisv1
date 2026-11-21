from __future__ import annotations

import json
import unicodedata

from pydantic import model_validator

from fyralis.connectors.fireflies.types import (
    FirefliesActorReferenceV1,
    FirefliesInstallationConfigV1,
    FirefliesMeetingDossierV1,
    FirefliesProviderAnalysisV1,
    fireflies_authority_digest_v1,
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


class FirefliesMeetingDocumentV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    actor_references: tuple[FirefliesActorReferenceV1, ...]
    grounding_principal_id: str
    transcript_revision_digest: str
    authority_digest: str

    @model_validator(mode="after")
    def occurrence_matches_trusted_source_contract(self) -> FirefliesMeetingDocumentV1:
        claim = self.primary_object_claim
        attributes = dict(self.occurrence.attributes)
        expected = {
            "fireflies_authority_digest": self.authority_digest,
            "fireflies_transcript_id": claim.reference_value,
            "fireflies_transcript_revision_digest": self.transcript_revision_digest,
            "source_primary_claim_kind": claim.claim_kind,
            "source_primary_object_kind": claim.object_kind,
            "source_primary_reference_namespace": claim.reference_namespace,
            "source_primary_reference_value": claim.reference_value,
            "source_primary_relationship": claim.relationship,
        }
        if (
            self.occurrence.document_key != f"fireflies:meeting:{claim.reference_value}"
            or claim.relationship != "meeting_is_fireflies_transcript"
            or claim.object_kind != "meeting"
            or claim.reference_namespace != "fireflies.transcript.id"
            or self.occurrence.raw_content_digest != self.transcript_revision_digest
            or self.occurrence.entitlement.capability is not EntitlementCapability.FINE_GRAINED
            or self.occurrence.entitlement.tenant_visible
            or self.occurrence.entitlement.allowed_principal_ids != (self.grounding_principal_id,)
            or any(attributes.get(key) != value for key, value in expected.items())
        ):
            raise ValueError("Fireflies occurrence and primary claim do not match")
        identities = [
            (item.reference_namespace, item.reference_value) for item in self.actor_references
        ]
        if identities != sorted(set(identities)):
            raise ValueError("Fireflies actor references must be unique and sorted")
        return self


class FirefliesMeetingAnalysisDocumentV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    grounding_principal_id: str
    transcript_revision_digest: str
    analysis_revision_digest: str
    authority_digest: str

    @model_validator(mode="after")
    def analysis_is_attributed_and_source_bound(self) -> FirefliesMeetingAnalysisDocumentV1:
        claim = self.primary_object_claim
        attributes = dict(self.occurrence.attributes)
        expected = {
            "fireflies_analysis_revision_digest": self.analysis_revision_digest,
            "fireflies_authority_digest": self.authority_digest,
            "fireflies_content_authority": "provider_generated_analysis",
            "fireflies_derived_from_transcript_revision_digest": self.transcript_revision_digest,
            "fireflies_generated_by": "fireflies",
            "fireflies_transcript_id": claim.reference_value,
            "source_primary_claim_kind": claim.claim_kind,
            "source_primary_object_kind": claim.object_kind,
            "source_primary_reference_namespace": claim.reference_namespace,
            "source_primary_reference_value": claim.reference_value,
            "source_primary_relationship": claim.relationship,
        }
        if (
            self.occurrence.document_key != f"fireflies:analysis:{claim.reference_value}"
            or claim.relationship != "meeting_is_fireflies_transcript"
            or claim.object_kind != "meeting"
            or claim.reference_namespace != "fireflies.transcript.id"
            or self.occurrence.raw_content_digest != self.analysis_revision_digest
            or self.occurrence.entitlement.capability is not EntitlementCapability.FINE_GRAINED
            or self.occurrence.entitlement.tenant_visible
            or self.occurrence.entitlement.allowed_principal_ids != (self.grounding_principal_id,)
            or any(attributes.get(key) != value for key, value in expected.items())
        ):
            raise ValueError("Fireflies provider-analysis occurrence is not source-bound")
        return self


def adapt_fireflies_meeting_v1(
    dossier: FirefliesMeetingDossierV1,
    configuration: FirefliesInstallationConfigV1,
    *,
    revision_order: int,
    predecessor_revision_key: str | None = None,
) -> FirefliesMeetingDocumentV1:
    """Build the human-transcript document without claiming end-user access."""

    if type(dossier) is not FirefliesMeetingDossierV1:
        raise TypeError("Fireflies adapter requires an exact meeting dossier")
    if type(configuration) is not FirefliesInstallationConfigV1:
        raise TypeError("Fireflies adapter requires an exact installation contract")
    trusted = FirefliesMeetingDossierV1.model_validate(
        dossier.model_dump(mode="python"), strict=True
    )
    authority = FirefliesInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    authority_digest = fireflies_authority_digest_v1(authority)
    if (
        not authority.enabled
        or trusted.installation_generation != authority.installation_generation
        or trusted.authority_digest != authority_digest
    ):
        raise ValueError("Fireflies dossier differs from current installation authority")
    if type(revision_order) is not int or revision_order < 0:
        raise ValueError("Fireflies revision order must be a nonnegative integer")

    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="meeting_is_fireflies_transcript",
        object_kind="meeting",
        reference_namespace="fireflies.transcript.id",
        reference_value=trusted.transcript_id,
    )
    grounding_principal_id = f"fireflies-grounding:{authority_digest}"
    source_locator = (
        trusted.header.transcript_url.strip()
        if trusted.header.transcript_url and trusted.header.transcript_url.strip()
        else f"fireflies://transcript/{trusted.transcript_id}"
    )
    blocks = (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=trusted.header.title,
            native_block_id="fireflies-meeting-title-v1",
            heading_level=1,
            source_locator=source_locator,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text=_meeting_header_text(trusted),
            native_block_id="fireflies-meeting-header-v1",
            source_locator=source_locator,
        ),
        *(
            DocumentBlock(
                kind=DocumentBlockKind.QUOTE,
                text=section.content,
                native_block_id=section.section_id,
                source_locator=(
                    f"{source_locator}#sentences="
                    f"{section.first_sentence_index}-{section.last_sentence_index}"
                ),
                attributes=(
                    ("end_time_seconds", _number_text(section.end_time_seconds)),
                    ("first_sentence_index", str(section.first_sentence_index)),
                    ("last_sentence_index", str(section.last_sentence_index)),
                    ("section_revision_digest", section.section_revision_digest),
                    ("start_time_seconds", _number_text(section.start_time_seconds)),
                ),
            )
            for section in trusted.transcript_sections
        ),
    )
    attributes = {
        "fireflies_authority_digest": authority_digest,
        "fireflies_expected_user_id": authority.expected_user_id,
        "fireflies_connector_installation_id": authority.connector_installation_id,
        "fireflies_installation_generation": str(authority.installation_generation),
        "fireflies_transcript_id": trusted.transcript_id,
        "fireflies_transcript_revision_digest": trusted.transcript_revision_digest,
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
    }
    _optional_attribute(
        attributes, "fireflies_calendar_series_id", trusted.header.calendar_series_id
    )
    _optional_attribute(
        attributes, "fireflies_calendar_occurrence_id", trusted.header.calendar_occurrence_id
    )
    occurrence = DocumentOccurrence(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        document_key=f"fireflies:meeting:{trusted.transcript_id}",
        revision_key=f"fireflies-transcript-v1:{trusted.transcript_revision_digest}",
        predecessor_revision_key=predecessor_revision_key,
        revision_order=revision_order,
        title=trusted.header.title,
        source_locator=source_locator,
        mime_type="application/vnd.fireflies.transcript",
        source_created_at=trusted.header.meeting_started_at,
        access=AccessLabel(tenant_id=authority.tenant_id),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(grounding_principal_id,),
            source_acl_version=f"fireflies-grounding-only-v1:{authority_digest}",
            observed_at=trusted.header.meeting_started_at,
        ),
        raw_content_digest=trusted.transcript_revision_digest,
        blocks=blocks,
        attributes=tuple(sorted(attributes.items())),
    )
    return FirefliesMeetingDocumentV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        actor_references=_actor_references(trusted),
        grounding_principal_id=grounding_principal_id,
        transcript_revision_digest=trusted.transcript_revision_digest,
        authority_digest=authority_digest,
    )


def adapt_fireflies_analysis_v1(
    dossier: FirefliesMeetingDossierV1,
    configuration: FirefliesInstallationConfigV1,
    *,
    revision_order: int,
    predecessor_revision_key: str | None = None,
) -> FirefliesMeetingAnalysisDocumentV1 | None:
    """Build a separately attributed provider-analysis document, never human speech."""

    if type(dossier) is not FirefliesMeetingDossierV1:
        raise TypeError("Fireflies analysis adapter requires an exact meeting dossier")
    if type(configuration) is not FirefliesInstallationConfigV1:
        raise TypeError("Fireflies analysis adapter requires an exact installation contract")
    trusted = FirefliesMeetingDossierV1.model_validate(
        dossier.model_dump(mode="python"), strict=True
    )
    authority = FirefliesInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    authority_digest = fireflies_authority_digest_v1(authority)
    if (
        not authority.enabled
        or trusted.installation_generation != authority.installation_generation
        or trusted.authority_digest != authority_digest
    ):
        raise ValueError("Fireflies dossier differs from current installation authority")
    if type(revision_order) is not int or revision_order < 0:
        raise ValueError("Fireflies analysis revision order must be a nonnegative integer")
    analysis = trusted.provider_analysis
    if analysis is None or trusted.analysis_revision_digest is None:
        return None
    fields = _analysis_fields(analysis)
    if not fields:
        return None
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="meeting_is_fireflies_transcript",
        object_kind="meeting",
        reference_namespace="fireflies.transcript.id",
        reference_value=trusted.transcript_id,
    )
    grounding_principal_id = f"fireflies-grounding:{authority_digest}"
    base_locator = (
        trusted.header.transcript_url.strip()
        if trusted.header.transcript_url and trusted.header.transcript_url.strip()
        else f"fireflies://transcript/{trusted.transcript_id}"
    )
    source_locator = f"{base_locator}#fireflies-provider-analysis"
    blocks = (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=f"{trusted.header.title} — Fireflies provider analysis",
            native_block_id="fireflies-provider-analysis-title-v1",
            heading_level=1,
            source_locator=source_locator,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.PARAGRAPH,
            text=(
                "Fireflies provider-generated analysis derived from the meeting transcript; "
                "this is not human speech or an independently verified fact."
            ),
            native_block_id="fireflies-provider-analysis-authority-v1",
            source_locator=source_locator,
            attributes=(("content_authority", "provider_generated_analysis"),),
        ),
        *(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=(
                    f"Fireflies provider-generated analysis (not human speech).\n{label}:\n{value}"
                ),
                native_block_id=f"fireflies-provider-analysis-{key}-v1",
                source_locator=f"{source_locator}#{key}",
                attributes=(
                    ("content_authority", "provider_generated_analysis"),
                    ("provider_field", key),
                ),
            )
            for key, label, value in fields
        ),
    )
    attributes = {
        "fireflies_analysis_revision_digest": trusted.analysis_revision_digest,
        "fireflies_authority_digest": authority_digest,
        "fireflies_expected_user_id": authority.expected_user_id,
        "fireflies_connector_installation_id": authority.connector_installation_id,
        "fireflies_content_authority": analysis.content_authority,
        "fireflies_derived_from_transcript_revision_digest": (
            analysis.derived_from_transcript_revision_digest
        ),
        "fireflies_generated_by": analysis.generated_by,
        "fireflies_installation_generation": str(authority.installation_generation),
        "fireflies_transcript_id": trusted.transcript_id,
        "source_primary_claim_kind": claim.claim_kind,
        "source_primary_object_kind": claim.object_kind,
        "source_primary_reference_namespace": claim.reference_namespace,
        "source_primary_reference_value": claim.reference_value,
        "source_primary_relationship": claim.relationship,
    }
    occurrence = DocumentOccurrence(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        document_key=f"fireflies:analysis:{trusted.transcript_id}",
        revision_key=f"fireflies-analysis-v1:{trusted.analysis_revision_digest}",
        predecessor_revision_key=predecessor_revision_key,
        revision_order=revision_order,
        title=f"{trusted.header.title} — Fireflies provider analysis",
        source_locator=source_locator,
        mime_type="application/vnd.fireflies.provider-analysis",
        source_created_at=trusted.header.meeting_started_at,
        access=AccessLabel(tenant_id=authority.tenant_id),
        entitlement=DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            allowed_principal_ids=(grounding_principal_id,),
            source_acl_version=f"fireflies-grounding-only-v1:{authority_digest}",
            observed_at=trusted.header.meeting_started_at,
        ),
        raw_content_digest=trusted.analysis_revision_digest,
        blocks=blocks,
        attributes=tuple(sorted(attributes.items())),
    )
    return FirefliesMeetingAnalysisDocumentV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        grounding_principal_id=grounding_principal_id,
        transcript_revision_digest=trusted.transcript_revision_digest,
        analysis_revision_digest=trusted.analysis_revision_digest,
        authority_digest=authority_digest,
    )


def _analysis_fields(
    analysis: FirefliesProviderAnalysisV1,
) -> tuple[tuple[str, str, str], ...]:
    values = analysis.model_dump(mode="python")
    labels = {
        "action_items": "Action items",
        "bullet_gist": "Bullet gist",
        "gist": "Gist",
        "keywords": "Keywords",
        "meeting_type": "Meeting type",
        "notes": "Notes",
        "outline": "Outline",
        "overview": "Overview",
        "short_overview": "Short overview",
        "short_summary": "Short summary",
        "shorthand_bullet": "Shorthand bullets",
        "topics_discussed": "Topics discussed",
        "transcript_chapters": "Transcript chapters",
    }
    result: list[tuple[str, str, str]] = []
    for key, label in labels.items():
        value = values.get(key)
        if isinstance(value, (list, tuple)):
            rendered = "\n".join(f"- {item}" for item in value if str(item).strip())
        else:
            rendered = "" if value is None else str(value).strip()
        if rendered:
            result.append((key, label, rendered))
    return tuple(result)


def _meeting_header_text(dossier: FirefliesMeetingDossierV1) -> str:
    header = dossier.header
    lines = [
        f"Started: {header.meeting_started_at.isoformat()}",
        f"Duration minutes: {_number_text(header.duration_minutes)}",
    ]
    if header.organizer_email:
        lines.append(f"Organizer: {_email(header.organizer_email)}")
    if header.provider_user_id:
        lines.append(f"Provider user ID: {header.provider_user_id}")
    if header.provider_user_name:
        lines.append(f"Provider user name: {header.provider_user_name}")
    if header.participant_emails:
        lines.append(
            "Participants: " + ", ".join(sorted(_email(item) for item in header.participant_emails))
        )
    if header.calendar_series_id:
        lines.append(f"Calendar series: {header.calendar_series_id}")
    if header.calendar_occurrence_id:
        lines.append(f"Calendar occurrence: {header.calendar_occurrence_id}")
    if header.attendance:
        lines.append("Attendance:")
        lines.extend(
            f"- {item.name or 'Unknown attendee'}: "
            f"{_number_text(item.join_time_seconds)}-{_number_text(item.leave_time_seconds)}s"
            for item in header.attendance
        )
    return "\n".join(lines)


def _actor_references(
    dossier: FirefliesMeetingDossierV1,
) -> tuple[FirefliesActorReferenceV1, ...]:
    collected: dict[tuple[str, str], tuple[set[str], str | None]] = {}

    def add(
        namespace: str,
        value: str | None,
        role: str,
        display_name: str | None = None,
    ) -> None:
        if value is None or not value.strip():
            return
        normalized = _email(value) if namespace == "fireflies.user.email" else _text(value)
        key = (namespace, normalized)
        roles, prior_name = collected.setdefault(key, (set(), None))
        roles.add(role)
        if prior_name is None and display_name and display_name.strip():
            collected[key] = (roles, _text(display_name))

    header = dossier.header
    add("fireflies.user.id", header.provider_user_id, "provider_user", header.provider_user_name)
    add(
        "fireflies.user.email",
        header.provider_user_email,
        "provider_user",
        header.provider_user_name,
    )
    add("fireflies.user.email", header.organizer_email, "organizer")
    for email in header.participant_emails:
        add("fireflies.user.email", email, "participant")
    for email in header.fireflies_user_emails:
        add("fireflies.user.email", email, "fireflies_user")
    for email in header.workspace_user_emails:
        add("fireflies.user.email", email, "workspace_user")
    for attendee in header.attendees:
        add(
            "fireflies.user.email",
            attendee.email,
            "attendee",
            attendee.display_name or attendee.name,
        )
    return tuple(
        FirefliesActorReferenceV1(
            reference_namespace=namespace,  # type: ignore[arg-type]
            reference_value=value,
            roles=tuple(sorted(roles)),  # type: ignore[arg-type]
            display_name=display_name,
        )
        for (namespace, value), (roles, display_name) in sorted(collected.items())
    )


def _email(value: str) -> str:
    return _text(value).casefold()


def _text(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip()


def _number_text(value: float) -> str:
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def _optional_attribute(values: dict[str, str], key: str, value: str | None) -> None:
    if value is not None and value.strip():
        values[key] = value
