from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import cast

import pytest

from fyralis.connectors.document_projection import (
    DocumentRawNormalizerV1,
    decode_document_projection_v1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
)
from fyralis.connectors.google_drive.transport import (
    google_drive_adaptation_custody_v1,
    replay_google_drive_adaptation_v1,
)
from fyralis.connectors.runtime import RawCaptureMessageV2, RawDeliveryV1
from fyralis.ingestion import (
    DocumentProjectionEnvelopeV1,
    ProducerVersionsV1,
    deserialize_normalized_envelope,
)
from tests.connectors.test_google_drive_document_adapter import _adapt, _inputs

NOW = datetime(2026, 11, 8, tzinfo=UTC)


def _case():  # type: ignore[no-untyped-def]
    inputs = _inputs()
    adaptation = cast(GoogleDriveDocumentAdaptationV1, _adapt(inputs))
    authority = cast(GoogleDriveInstallationAuthorityV1, inputs[4])
    raw = google_drive_adaptation_custody_v1(adaptation, authority)
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id="a" * 32,
        ingress_kind="google_drive_document_selection",
        resource_kind="google_drive_document_adaptation",
        resource_id=adaptation.primary_object_claim.reference_value,
        stream_name="fyralis.v1.raw.google_drive",
        object_key=f"raw/v2/{'b' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    return authority, adaptation, raw, message


def test_permission_fenced_drive_adaptation_replays_without_provider_credentials() -> None:
    authority, adaptation, raw, message = _case()

    replayed, contract = replay_google_drive_adaptation_v1(
        message, raw, authority=authority
    )

    assert replayed == adaptation
    assert contract == "google_drive.document.v1"


def test_drive_adaptation_reaches_sealed_document_projection() -> None:
    authority, adaptation, raw, message = _case()
    normalizer = DocumentRawNormalizerV1(
        source="google_drive",
        replay=lambda raw_message, payload, _delivery: (
            replay_google_drive_adaptation_v1(
                raw_message, payload, authority=authority
            )[0],
        ),
        projection_contract=lambda _adaptation: "google_drive.document.v1",
        producer_versions=ProducerVersionsV1(
            connector_version="google-drive-native-v1",
            parser_version="google-drive-parser-v1",
            normalizer_version="google-drive-document-v1",
        ),
        normalized_at=lambda: NOW,
    )
    delivery = RawDeliveryV1(
        stream_name=message.stream_name,
        partition=0,
        offset=7,
        message=json.dumps(message.model_dump(mode="json")).encode(),
    )

    (output,) = normalizer(message, raw, delivery)
    envelope = deserialize_normalized_envelope(output.payload).root

    assert isinstance(envelope, DocumentProjectionEnvelopeV1)
    assert decode_document_projection_v1(envelope) == adaptation


@pytest.mark.parametrize(
    "change",
    (
        {"resource_id": "different-file"},
        {"installation_generation": 99},
        {"object_content_digest": "c" * 64},
    ),
)
def test_drive_adaptation_replay_rejects_authority_drift(change: dict[str, object]) -> None:
    authority, _adaptation, raw, message = _case()

    with pytest.raises(ValueError):
        replay_google_drive_adaptation_v1(
            message.model_copy(update=change), raw, authority=authority
        )

