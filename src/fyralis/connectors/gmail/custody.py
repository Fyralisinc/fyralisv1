from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV2,
    RawObjectStore,
    capture_raw_page_v2,
)

from .client import GmailReadOnlyClientV1
from .errors import GmailAcquisitionError
from .types import GmailInstallationConfigV1, GmailMessageCaptureResultV1, GmailMessageHydrationV1


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class _GmailCustodyPage:
    def __init__(self, hydration: GmailMessageHydrationV1) -> None:
        self.installation_generation = hydration.installation_generation
        self.raw_response = _canonical_bytes(
            {
                "attachments": [
                    {
                        "attachment_id": item.attachment_id,
                        "filename": item.filename,
                        "mime_type": item.mime_type,
                        "part_id": item.part_id,
                        "provider_response_base64": base64.b64encode(
                            item.provider_response
                        ).decode(),
                        "provider_response_sha256": item.provider_response_digest,
                    }
                    for item in hydration.attachments
                ],
                "history_id": hydration.history_id,
                "installation_generation": hydration.installation_generation,
                "mailbox_address": hydration.mailbox_address,
                "message_id": hydration.message_id,
                "message_response_base64": base64.b64encode(hydration.provider_response).decode(),
                "message_response_sha256": hydration.provider_response_digest,
                "schema_version": "gmail-raw-message-bundle-v1",
                "thread_id": hydration.thread_id,
            }
        )
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


def capture_gmail_message_v1(
    configuration: GmailInstallationConfigV1,
    mailbox_address: str,
    message_id: str,
    client: GmailReadOnlyClientV1,
    *,
    current_configuration: Callable[[], GmailInstallationConfigV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> GmailMessageCaptureResultV1:
    if client.configuration != configuration:
        raise GmailAcquisitionError("Gmail client authority does not match capture authority")
    if current_configuration() != configuration:
        raise GmailAcquisitionError("Gmail installation authority changed during capture")
    hydration = client.hydrate_message(mailbox_address, message_id)
    if current_configuration() != configuration:
        raise GmailAcquisitionError("Gmail installation authority changed during capture")
    page = _GmailCustodyPage(hydration)
    basis = _canonical_bytes(
        {
            "history_id": hydration.history_id,
            "mailbox_address": hydration.mailbox_address,
            "message_id": hydration.message_id,
        }
    )
    command = RawCaptureCommandV2(
        tenant_id=configuration.tenant_id,
        source_instance_id=configuration.source_instance_id,
        connector_installation_id=configuration.connector_installation_id,
        installation_generation=configuration.installation_generation,
        capture_id=hashlib.sha256(basis).hexdigest()[:32],
        ingress_kind="gmail_poll",
        resource_kind="gmail_message_bundle",
        resource_id=f"{hydration.mailbox_address}:{hydration.message_id}",
        stream_name="fyralis.v1.raw.gmail",
    )
    receipt = capture_raw_page_v2(command, page, objects=objects, broker=broker)
    if current_configuration() != configuration:
        raise GmailAcquisitionError("Gmail installation authority changed during capture")
    return GmailMessageCaptureResultV1(hydration=hydration, receipt=receipt)
