"""Credential-free replay preserving transcript and attributed analysis documents."""

from __future__ import annotations

import hashlib
from datetime import datetime

from fyralis.connectors.fireflies_documents import (
    FirefliesMeetingAnalysisDocumentV1,
    FirefliesMeetingDocumentV1,
    adapt_fireflies_analysis_v1,
    adapt_fireflies_meeting_v1,
)
from fyralis.connectors.runtime.types import (
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
)

from .errors import FirefliesNormalizationError
from .normalization import normalize_fireflies_transcript_capture_v1
from .types import FirefliesInstallationConfigV1


def replay_fireflies_documents_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    *,
    configuration: FirefliesInstallationConfigV1,
    revision_order: int,
    predecessor_revision_key: str | None = None,
    analysis_predecessor_revision_key: str | None = None,
    approved_from_date: datetime | None = None,
    approved_to_date: datetime | None = None,
) -> tuple[FirefliesMeetingDocumentV1 | FirefliesMeetingAnalysisDocumentV1, ...]:
    """Replay only exact transcript custody under the current installation authority."""
    if not isinstance(message, (RawCaptureMessageV2, RawCaptureMessageV3)) or (
        not configuration.enabled
        or message.tenant_id != configuration.tenant_id
        or message.source_instance_id != configuration.source_instance_id
        or message.connector_installation_id != configuration.connector_installation_id
        or message.installation_generation != configuration.installation_generation
        or message.stream_name != "fyralis.v1.raw.fireflies"
        or message.ingress_kind != "fireflies_poll"
        or message.resource_kind != "fireflies_transcript"
        or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
        or message.object_content_length != len(raw_page)
    ):
        raise ValueError("Fireflies document replay custody authority mismatch")
    try:
        dossier = normalize_fireflies_transcript_capture_v1(
            raw_page,
            approved_from_date=approved_from_date,
            approved_to_date=approved_to_date,
        )
    except FirefliesNormalizationError as error:
        raise ValueError("Fireflies document replay rejected malformed custody") from error
    if message.resource_id != dossier.transcript_id:
        raise ValueError("Fireflies document replay resource identity mismatch")
    transcript = adapt_fireflies_meeting_v1(
        dossier,
        configuration,
        revision_order=revision_order,
        predecessor_revision_key=predecessor_revision_key,
    )
    analysis = adapt_fireflies_analysis_v1(
        dossier,
        configuration,
        revision_order=revision_order,
        predecessor_revision_key=analysis_predecessor_revision_key,
    )
    return (transcript,) if analysis is None else (transcript, analysis)
