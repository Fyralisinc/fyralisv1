"""Credential-free transport for a permission-fenced Drive adaptation."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawCaptureMessage,
    RawCaptureMessageV2,
    RawCustodyReceiptV2,
    RawObjectStore,
    capture_raw_page_v2,
)
from fyralis.foundation import Contract

from .adapter import GoogleDriveDocumentAdaptationV1
from .mixed_adapter import GoogleDriveMixedContentAdaptationV1
from .types import GoogleDriveInstallationAuthorityV1

DriveAdaptation = GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1
DriveAdaptationContract = Literal[
    "google_drive.document.v1", "google_drive.mixed_content.v1"
]


class GoogleDriveAdaptationCustodyV1(Contract):
    schema_version: Literal["google-drive-adaptation-custody-v1"] = (
        "google-drive-adaptation-custody-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    adaptation_contract: DriveAdaptationContract
    adaptation_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    adaptation: dict[str, object]


def google_drive_adaptation_custody_v1(
    adaptation: DriveAdaptation,
    authority: GoogleDriveInstallationAuthorityV1,
) -> bytes:
    """Seal an already permission-fenced adaptation for broker transport."""
    value = _validate_adaptation(adaptation)
    _assert_authority(value, authority)
    contract: DriveAdaptationContract = (
        "google_drive.document.v1"
        if type(value) is GoogleDriveDocumentAdaptationV1
        else "google_drive.mixed_content.v1"
    )
    payload = value.model_dump(mode="json")
    digest = _digest(payload)
    custody = GoogleDriveAdaptationCustodyV1(
        authority_digest=_authority_digest(authority),
        adaptation_contract=contract,
        adaptation_digest=digest,
        adaptation=payload,
    )
    return json.dumps(
        custody.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def capture_google_drive_adaptation_v1(
    adaptation: DriveAdaptation,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> RawCustodyReceiptV2:
    raw = google_drive_adaptation_custody_v1(adaptation, authority)
    digest = hashlib.sha256(raw).hexdigest()
    file_id = adaptation.primary_object_claim.reference_value
    command = RawCaptureCommandV2(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(
            f"{_authority_digest(authority)}:{file_id}:{digest}".encode()
        ).hexdigest()[:32],
        ingress_kind="google_drive_document_selection",
        resource_kind="google_drive_document_adaptation",
        resource_id=file_id,
        stream_name="fyralis.v1.raw.google_drive",
    )
    return capture_raw_page_v2(
        command,
        _RawAdaptationPage(raw, digest, authority.installation_generation),
        objects=objects,
        broker=broker,
    )


def replay_google_drive_adaptation_v1(
    message: RawCaptureMessage,
    raw: bytes,
    *,
    authority: GoogleDriveInstallationAuthorityV1,
) -> tuple[DriveAdaptation, DriveAdaptationContract]:
    if not isinstance(message, RawCaptureMessageV2) or (
        not authority.enabled
        or message.tenant_id != authority.tenant_id
        or message.source_instance_id != authority.source_instance_id
        or message.connector_installation_id != authority.connector_installation_id
        or message.installation_generation != authority.installation_generation
        or message.stream_name != "fyralis.v1.raw.google_drive"
        or message.ingress_kind != "google_drive_document_selection"
        or message.resource_kind != "google_drive_document_adaptation"
        or message.object_content_digest != hashlib.sha256(raw).hexdigest()
        or message.object_content_length != len(raw)
    ):
        raise ValueError("Google Drive adaptation custody authority mismatch")
    custody = GoogleDriveAdaptationCustodyV1.model_validate_json(raw, strict=True)
    if custody.authority_digest != _authority_digest(authority):
        raise ValueError("Google Drive adaptation authority digest mismatch")
    adaptation: DriveAdaptation
    adaptation_json = json.dumps(
        custody.adaptation, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    if custody.adaptation_contract == "google_drive.document.v1":
        adaptation = GoogleDriveDocumentAdaptationV1.model_validate_json(
            adaptation_json, strict=True
        )
    else:
        adaptation = GoogleDriveMixedContentAdaptationV1.model_validate_json(
            adaptation_json, strict=True
        )
    if custody.adaptation_digest != _digest(adaptation.model_dump(mode="json")):
        raise ValueError("Google Drive adaptation custody digest mismatch")
    _assert_authority(adaptation, authority)
    if message.resource_id != adaptation.primary_object_claim.reference_value:
        raise ValueError("Google Drive adaptation resource identity mismatch")
    return adaptation, custody.adaptation_contract


def _validate_adaptation(adaptation: DriveAdaptation) -> DriveAdaptation:
    if type(adaptation) is GoogleDriveDocumentAdaptationV1:
        return GoogleDriveDocumentAdaptationV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
    if type(adaptation) is GoogleDriveMixedContentAdaptationV1:
        return GoogleDriveMixedContentAdaptationV1.model_validate(
            adaptation.model_dump(mode="python"), strict=True
        )
    raise TypeError("Google Drive transport requires an exact adaptation")


class _RawAdaptationPage:
    def __init__(self, raw: bytes, digest: str, generation: int) -> None:
        self.raw_response = raw
        self.raw_digest = digest
        self.installation_generation = generation


def _assert_authority(
    adaptation: DriveAdaptation, authority: GoogleDriveInstallationAuthorityV1
) -> None:
    occurrence = adaptation.occurrence
    attributes = dict(occurrence.attributes)
    if (
        occurrence.tenant_id != authority.tenant_id
        or occurrence.source_instance_id != authority.source_instance_id
        or attributes.get("google_drive_connector_installation_id")
        != authority.connector_installation_id
        or attributes.get("google_drive_installation_generation")
        != str(authority.installation_generation)
        or attributes.get("google_drive_authority_digest") != _authority_digest(authority)
    ):
        raise ValueError("Google Drive adaptation does not match current authority")


def _authority_digest(authority: GoogleDriveInstallationAuthorityV1) -> str:
    from .client import _authority_digest as authority_digest

    return authority_digest(authority)


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


__all__ = [
    "GoogleDriveAdaptationCustodyV1",
    "capture_google_drive_adaptation_v1",
    "google_drive_adaptation_custody_v1",
    "replay_google_drive_adaptation_v1",
]
