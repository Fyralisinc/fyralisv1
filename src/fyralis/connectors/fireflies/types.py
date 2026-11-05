from __future__ import annotations

import hashlib
import ipaddress
import json
import unicodedata
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from fyralis.connectors.runtime.types import RawCustodyReceiptV2
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
SectionText = Annotated[str, Field(min_length=1, max_length=100_000, pattern=r"\S")]
PositiveInteger = Annotated[int, Field(ge=1)]


def validate_fireflies_api_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Fireflies API URL must be an unambiguous origin")
    normalized = value.rstrip("/")
    if normalized == "https://api.fireflies.ai":
        return normalized
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError(
            "Fireflies provider-free API URL must use literal loopback HTTP"
        ) from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("Fireflies provider-free API URL must use literal loopback HTTP")
    return normalized


class FirefliesCoverageModeV1(StrEnum):
    PRINCIPAL_ACCESSIBLE = "principal_accessible"
    ENTERPRISE_SUPER_ADMIN_TEAM = "enterprise_super_admin_team"


class FirefliesAcquisitionLimitsV1(Contract):
    page_size: Annotated[int, Field(ge=1, le=50)] = 50
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_transcripts: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_requests: Annotated[int, Field(ge=1, le=10_000_000)] = 1_100_000


class FirefliesInstallationConfigV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    enabled: bool = False
    api_url: NonBlank = "https://api.fireflies.ai"
    credential_reference: EnvironmentSecretReferenceV1
    webhook_enabled: bool = False
    webhook_resend_on_change: bool = False
    webhook_signing_secret_reference: EnvironmentSecretReferenceV1 | None = None
    expected_user_id: NonBlank
    coverage_mode: FirefliesCoverageModeV1
    limits: FirefliesAcquisitionLimitsV1 = FirefliesAcquisitionLimitsV1()
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1()

    @field_validator("api_url")
    @classmethod
    def api_origin_is_exact(cls, value: str) -> str:
        return validate_fireflies_api_url(value)

    @field_validator(
        "tenant_id", "source_instance_id", "connector_installation_id", "expected_user_id"
    )
    @classmethod
    def normalize_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("Fireflies identity cannot be blank")
        return normalized

    @model_validator(mode="after")
    def webhook_configuration_is_complete(self) -> FirefliesInstallationConfigV1:
        if self.webhook_enabled and self.webhook_signing_secret_reference is None:
            raise ValueError("Fireflies enabled webhook requires a signing-secret reference")
        if self.webhook_resend_on_change and not self.webhook_enabled:
            raise ValueError("Fireflies webhook resend requires an enabled webhook")
        return self


def fireflies_authority_digest_v1(configuration: FirefliesInstallationConfigV1) -> str:
    basis = {
        "connector_installation_id": configuration.connector_installation_id,
        "coverage_mode": configuration.coverage_mode,
        "expected_user_id": configuration.expected_user_id,
        "installation_generation": configuration.installation_generation,
        "source_instance_id": configuration.source_instance_id,
        "tenant_id": configuration.tenant_id,
    }
    raw = json.dumps(basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class FirefliesPrincipalV1(Contract):
    user_id: NonBlank
    name: NonBlank
    email: NonBlank
    is_admin: bool


class FirefliesTranscriptReferenceV1(Contract):
    transcript_id: NonBlank
    created_at_milliseconds: Annotated[int, Field(ge=0)]


class FirefliesTranscriptDiscoveryV1(Contract):
    transcripts: tuple[FirefliesTranscriptReferenceV1, ...]
    pages: Annotated[int, Field(ge=1)]


class FirefliesTranscriptPageV1(Contract):
    installation_generation: PositiveInteger
    from_date: datetime
    to_date: datetime
    request_skip: Annotated[int, Field(ge=0)]
    next_skip: Annotated[int, Field(ge=1)] | None
    complete: bool
    transcripts: tuple[FirefliesTranscriptReferenceV1, ...]
    raw_response: bytes
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @field_validator("from_date", "to_date")
    @classmethod
    def discovery_date_is_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Fireflies discovery timestamps must be timezone-aware")
        return value

    @model_validator(mode="after")
    def page_is_consistent(self) -> FirefliesTranscriptPageV1:
        if self.from_date >= self.to_date:
            raise ValueError("Fireflies discovery window must be strictly ordered")
        if hashlib.sha256(self.raw_response).hexdigest() != self.raw_digest:
            raise ValueError("Fireflies discovery raw digest does not match")
        if self.complete != (self.next_skip is None):
            raise ValueError("Fireflies discovery completion and cursor disagree")
        return self


class FirefliesTranscriptHydrationV1(Contract):
    installation_generation: PositiveInteger
    transcript_id: NonBlank
    discovered_created_at_milliseconds: Annotated[int, Field(ge=0)]
    operation_name: Literal["FyralisFirefliesTranscriptV1"] = "FyralisFirefliesTranscriptV1"
    query_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    variables: dict[str, str]
    provider_response: bytes
    provider_response_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FirefliesTranscriptCaptureResultV1(Contract):
    hydration: FirefliesTranscriptHydrationV1
    receipt: RawCustodyReceiptV2


class FirefliesWebhookCaptureResultV1(Contract):
    event_identity_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    body_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    receipt: RawCustodyReceiptV2


class FirefliesNormalizationLimitsV1(Contract):
    max_sentences: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_sections: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_section_characters: Annotated[int, Field(ge=256, le=100_000)] = 8_000
    max_section_duration_seconds: Annotated[float, Field(ge=1, le=86_400)] = 1_800


class FirefliesMeetingAttendeeV1(Contract):
    display_name: str | None
    email: str | None
    phone_number: str | None
    name: str | None
    location: str | None


class FirefliesMeetingAttendanceV1(Contract):
    name: str | None
    join_time_seconds: float
    leave_time_seconds: float


class FirefliesMeetingSpeakerV1(Contract):
    speaker_id: int | None
    name: str | None


class FirefliesMeetingSentenceV1(Contract):
    index: int = Field(ge=0)
    speaker_id: int | None
    speaker_name: str | None
    text: str
    raw_text: str | None
    start_time_seconds: float = Field(ge=0)
    end_time_seconds: float = Field(ge=0)


class FirefliesMeetingHeaderV1(Contract):
    title: str
    organizer_email: str | None
    provider_user_id: str | None
    provider_user_email: str | None
    provider_user_name: str | None
    participant_emails: tuple[str, ...]
    fireflies_user_emails: tuple[str, ...]
    workspace_user_emails: tuple[str, ...]
    attendees: tuple[FirefliesMeetingAttendeeV1, ...]
    attendance: tuple[FirefliesMeetingAttendanceV1, ...]
    meeting_started_at: datetime
    duration_minutes: float
    calendar_series_id: str | None
    calendar_occurrence_id: str | None
    calendar_type: str | None
    meeting_link: str | None
    transcript_url: str | None
    channel_ids: tuple[str, ...]
    privacy: str | None
    summary_status: Literal["processing", "processed", "failed", "skipped"]
    fred_joined: bool | None
    silent_meeting: bool
    is_live: bool


class FirefliesTranscriptSectionV1(Contract):
    ordinal: int = Field(ge=0)
    section_id: NonBlank
    section_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    first_sentence_index: int = Field(ge=0)
    last_sentence_index: int = Field(ge=0)
    start_time_seconds: float = Field(ge=0)
    end_time_seconds: float = Field(ge=0)
    speaker_labels: tuple[str, ...]
    content: SectionText
    raw_content: str | None
    previous_section_id: str | None
    next_section_id: str | None


class FirefliesProviderAnalysisV1(Contract):
    content_authority: Literal["provider_generated_analysis"] = "provider_generated_analysis"
    generated_by: Literal["fireflies"] = "fireflies"
    derived_from_transcript_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    keywords: tuple[str, ...]
    action_items: str | None
    outline: str | None
    overview: str | None
    shorthand_bullet: str | None
    notes: str | None
    gist: str | None
    bullet_gist: str | None
    short_summary: str | None
    short_overview: str | None
    meeting_type: str | None
    topics_discussed: tuple[str, ...]
    transcript_chapters: tuple[str, ...]


class FirefliesMeetingDossierV1(Contract):
    schema_version: Literal["fireflies-meeting-dossier-v1"] = "fireflies-meeting-dossier-v1"
    transcript_id: NonBlank
    installation_generation: PositiveInteger
    discovered_created_at_milliseconds: int = Field(ge=0)
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    provider_response_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    raw_capture_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    header: FirefliesMeetingHeaderV1
    speakers: tuple[FirefliesMeetingSpeakerV1, ...]
    sentences: tuple[FirefliesMeetingSentenceV1, ...]
    transcript_sections: tuple[FirefliesTranscriptSectionV1, ...]
    provider_analysis: FirefliesProviderAnalysisV1 | None
    transcript_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    analysis_revision_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None
    dossier_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class FirefliesActorReferenceV1(Contract):
    reference_namespace: Literal["fireflies.user.id", "fireflies.user.email"]
    reference_value: NonBlank
    roles: tuple[
        Literal[
            "attendee",
            "fireflies_user",
            "organizer",
            "participant",
            "provider_user",
            "workspace_user",
        ],
        ...,
    ]
    display_name: str | None = None

    @model_validator(mode="after")
    def stable_identity_only(self) -> FirefliesActorReferenceV1:
        if not self.roles or tuple(sorted(set(self.roles))) != self.roles:
            raise ValueError("Fireflies actor roles must be unique and sorted")
        if self.reference_namespace == "fireflies.user.email" and (
            self.reference_value != self.reference_value.casefold()
            or self.reference_value.count("@") != 1
        ):
            raise ValueError("Fireflies actor email must be canonical")
        return self
