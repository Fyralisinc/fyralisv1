from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import Field

from fyralis.connectors.runtime.kafka import ingestion_topic_v1
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.foundation import Contract
from fyralis.ingestion import (
    DOCUMENT_PROJECTION_COMMAND_DOMAIN_V1,
    AuthorityAssertionV1,
    DocumentProjectionContractV1,
    DocumentProjectionEnvelopeV1,
    DocumentProjectionPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    serialize_normalized_envelope_v1,
)

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class DocumentNormalizationControlV1(Contract):
    """Exact completion for a valid source page with no projectable document."""

    schema_version: Literal["document-normalization-control-v1"] = (
        "document-normalization-control-v1"
    )
    source: Literal["fireflies", "gmail", "google_calendar", "google_drive"]
    capture_id: NonBlank
    raw_digest: Sha256Hex
    reason: Literal["no_projectable_document"] = "no_projectable_document"


class DocumentReplayCall(Protocol):
    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[Contract, ...]: ...


ProjectionContractResolver = Callable[[Contract], DocumentProjectionContractV1]


class DocumentRawNormalizerV1:
    """Shared strict transport for source-owned document replay and projection."""

    def __init__(
        self,
        *,
        source: Literal["fireflies", "gmail", "google_calendar", "google_drive"],
        replay: DocumentReplayCall,
        projection_contract: ProjectionContractResolver,
        producer_versions: ProducerVersionsV1,
        normalized_at: Callable[[], datetime],
    ) -> None:
        self.source = source
        self.replay = replay
        self.projection_contract = projection_contract
        self.producer_versions = producer_versions
        self.normalized_at = normalized_at

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        if delivery.stream_name != ingestion_topic_v1("raw", self.source):
            raise ValueError("document normalizer delivery source does not match")
        adaptations = self.replay(message, raw_page, delivery)
        if not adaptations:
            control = DocumentNormalizationControlV1(
                source=self.source,
                capture_id=message.capture_id,
                raw_digest=hashlib.sha256(raw_page).hexdigest(),
            )
            payload = json.dumps(
                control.model_dump(mode="json"),
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            return (
                NormalizationOutputV1(
                    stream_name=ingestion_topic_v1("control", self.source),
                    kind=NormalizationOutputKindV1.CONTROL,
                    message_key=hashlib.sha256(payload).hexdigest(),
                    payload=payload,
                ),
            )
        timestamp = (
            message.captured_at
            if isinstance(message, RawCaptureMessageV3)
            else self.normalized_at()
        )
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("document normalization time must be timezone-aware")
        return tuple(
            document_projection_output_v1(
                source=self.source,
                projection_contract=self.projection_contract(adaptation),
                adaptation=adaptation,
                message=message,
                delivery=delivery,
                producer_versions=self.producer_versions,
                normalized_at=timestamp,
            )
            for adaptation in adaptations
        )


def decode_document_projection_v1(
    envelope: DocumentProjectionEnvelopeV1,
) -> Contract:
    """Decode only the exact source contract named by the sealed envelope."""

    contract = envelope.payload.projection_contract
    value = json.loads(envelope.payload.projection_json)
    if contract == "fireflies.transcript.document.v1":
        from fyralis.connectors.fireflies_documents import (
            FirefliesMeetingAnalysisDocumentV1,
            FirefliesMeetingDocumentV1,
        )

        document_type = (
            FirefliesMeetingAnalysisDocumentV1
            if "analysis_revision_digest" in value
            else FirefliesMeetingDocumentV1
        )
        return document_type.model_validate_json(
            envelope.payload.projection_json, strict=True
        )
    elif contract == "gmail.message.document.v1":
        from fyralis.connectors.gmail_documents import GmailMessageDocumentV1

        return GmailMessageDocumentV1.model_validate_json(
            envelope.payload.projection_json, strict=True
        )
    elif contract == "google_calendar.event.document.v1":
        from fyralis.connectors.google_calendar_documents import GoogleCalendarEventDocumentV1

        return GoogleCalendarEventDocumentV1.model_validate_json(
            envelope.payload.projection_json, strict=True
        )
    elif contract == "google_drive.document.v1":
        from fyralis.connectors.google_drive import GoogleDriveDocumentAdaptationV1

        return GoogleDriveDocumentAdaptationV1.model_validate_json(
            envelope.payload.projection_json, strict=True
        )
    elif contract == "google_drive.mixed_content.v1":
        from fyralis.connectors.google_drive import GoogleDriveMixedContentAdaptationV1

        return GoogleDriveMixedContentAdaptationV1.model_validate_json(
            envelope.payload.projection_json, strict=True
        )
    else:  # pragma: no cover - closed Literal plus strict envelope validation
        raise ValueError("unsupported document projection contract")


def document_projection_output_v1(
    *,
    source: str,
    projection_contract: DocumentProjectionContractV1,
    adaptation: Contract,
    message: RawCaptureMessage,
    delivery: RawDeliveryV1,
    producer_versions: ProducerVersionsV1,
    normalized_at: datetime,
) -> NormalizationOutputV1:
    """Wrap one exact source adaptation without flattening its document semantics."""

    if not isinstance(adaptation, Contract):
        raise TypeError("document projection output requires an exact Fyralis contract")
    if delivery.stream_name != ingestion_topic_v1("raw", source):
        raise ValueError("document projection raw delivery source does not match")
    if message.stream_name != delivery.stream_name:
        raise ValueError("document projection raw message stream does not match delivery")
    payload_json = json.dumps(
        adaptation.model_dump(mode="json", warnings=False),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    projection_digest = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
    command_basis = json.dumps(
        {
            "connector_installation_id": message.connector_installation_id,
            "installation_generation": message.installation_generation,
            "projection_contract": projection_contract,
            "projection_digest": projection_digest,
            "source": source,
            "source_instance_id": str(message.source_instance_id),
            "tenant_id": str(message.tenant_id),
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    command_digest = hashlib.sha256(command_basis).hexdigest()
    envelope = NormalizedEnvelopeV1(
        DocumentProjectionEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.DOCUMENT_PROJECTION,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=message.tenant_id,
                source_instance_id=message.source_instance_id,
                connector_installation_id=message.connector_installation_id,
                installation_generation=message.installation_generation,
                source_type=source,
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=delivery.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=f"{delivery.stream_name}:{delivery.partition}:{delivery.offset}",
            ),
            producer_versions=producer_versions,
            command_domain=DOCUMENT_PROJECTION_COMMAND_DOMAIN_V1,
            command_id_assertion=f"docproject_v1_{command_digest}",
            normalized_at=normalized_at,
            payload=DocumentProjectionPayloadV1(
                projection_contract=projection_contract,
                projection_json=payload_json,
                projection_digest=projection_digest,
            ),
        )
    )
    return NormalizationOutputV1(
        stream_name=ingestion_topic_v1("normalized", source),
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=command_digest,
        payload=serialize_normalized_envelope_v1(envelope),
    )


__all__ = [
    "DocumentNormalizationControlV1",
    "DocumentRawNormalizerV1",
    "decode_document_projection_v1",
    "document_projection_output_v1",
]
