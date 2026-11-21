"""Credential-free replay into the existing access-pending Gmail document contract."""

from __future__ import annotations

import hashlib

from fyralis.connectors.gmail_documents import GmailMessageDocumentV1, adapt_gmail_message_v1
from fyralis.connectors.runtime.types import RawCaptureMessage, RawCaptureMessageV2

from .errors import GmailNormalizationError
from .normalization import normalize_gmail_message_bundle_v1
from .types import GmailInstallationConfigV1


def replay_gmail_documents_v1(
    message: RawCaptureMessage,
    raw_page: bytes,
    *,
    configuration: GmailInstallationConfigV1,
    revision_order: int | None,
    predecessor_revision_key: str | None = None,
) -> tuple[GmailMessageDocumentV1, ...]:
    """Validate custody authority before adapting one exact mailbox occurrence."""
    if not isinstance(message, RawCaptureMessageV2) or (
        not configuration.enabled
        or message.tenant_id != configuration.tenant_id
        or message.source_instance_id != configuration.source_instance_id
        or message.connector_installation_id != configuration.connector_installation_id
        or message.installation_generation != configuration.installation_generation
        or message.stream_name != "fyralis.v1.raw.gmail"
        or message.ingress_kind != "gmail_poll"
        or message.resource_kind != "gmail_message_bundle"
        or message.object_content_digest != hashlib.sha256(raw_page).hexdigest()
        or message.object_content_length != len(raw_page)
    ):
        raise ValueError("Gmail document replay custody authority mismatch")
    try:
        dossier = normalize_gmail_message_bundle_v1(raw_page)
    except GmailNormalizationError as error:
        raise ValueError("Gmail document replay rejected malformed custody") from error
    if message.resource_id != f"{dossier.mailbox_address}:{dossier.message_id}":
        raise ValueError("Gmail document replay resource identity mismatch")
    if configuration.query is not None:
        raise ValueError("Gmail query selection cannot be replay-authorized from message custody")
    if not set(configuration.label_ids) <= set(dossier.label_ids):
        return ()
    return (
        adapt_gmail_message_v1(
            dossier,
            configuration,
            # A managed delivery's broker position is not immutable message content order.
            revision_order=(
                dossier.internal_date_milliseconds if revision_order is None else revision_order
            ),
            predecessor_revision_key=predecessor_revision_key,
        ),
    )
