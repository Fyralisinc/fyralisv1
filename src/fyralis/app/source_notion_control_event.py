"""Sealed Notion change-signal audit custody, with no transport or lifecycle effects.

Exact body/context retries reuse one content-addressed object. Different delivery
attempt bytes remain distinct evidence; event IDs do not establish cross-receipt
exactly-once semantics. REST acquisition alone supplies canonical document content.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict

from pydantic import SecretStr

from fyralis.connectors.notion.events import (
    Authority,
    VerifiedNotionEventSignalV1,
    VerifiedNotionInstallationHintV1,
    verify_notion_event_signal_v1,
    verify_notion_installation_hint_v1,
)
from fyralis.connectors.runtime import RawCustodyConflict, RawObjectReceiptV3, RawObjectStore


def custody_notion_source_control_v1(
    authority: Authority,
    *,
    body: bytes,
    signature: str,
    verification_token: SecretStr,
    expected_workspace_id: str,
    expected_integration_id: str,
    expected_subscription_id: str,
    current_authority: Callable[[], Authority],
    objects: RawObjectStore,
    current_page_data_source: Callable[[str], str | None] | None = None,
) -> tuple[VerifiedNotionEventSignalV1, RawObjectReceiptV3]:
    """Return custody only after receipt and current scope revalidation; errors cannot ack.

    No broker, acquisition ledger, permission, refresh, schedule or canonical writer
    is accepted here. The caller owns trusted tenant/generation-bound authority and
    subscription pins; a payload-supplied parent never authorizes a row page.
    """

    def verify() -> VerifiedNotionEventSignalV1:
        return verify_notion_event_signal_v1(
            body=body,
            signature=signature,
            verification_token=verification_token,
            expected_workspace_id=expected_workspace_id,
            expected_integration_id=expected_integration_id,
            expected_subscription_id=expected_subscription_id,
            authority=authority,
            current_authority=current_authority,
            current_page_data_source=current_page_data_source,
        )

    signal = verify()
    signal_payload = {**asdict(signal), "timestamp": signal.timestamp.isoformat()}
    envelope = json.dumps(
        {
            "schema_version": "notion-source-control-custody-v1",
            "tenant_id": authority.tenant_id,
            "source_instance_id": authority.source_instance_id,
            "connector_installation_id": authority.connector_installation_id,
            "installation_generation": authority.installation_generation,
            "workspace_id": authority.workspace_id,
            "authority_digest": hashlib.sha256(authority.model_dump_json().encode()).hexdigest(),
            "signal": signal_payload,
            "canonical_eligible": False,
            "payload_digest": signal.payload_digest,
            "body_base64": base64.b64encode(body).decode("ascii"),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    digest = hashlib.sha256(envelope).hexdigest()
    key = "raw/v3/" + digest
    if current_authority() != authority:
        raise ValueError("Notion source-control authority changed before custody")
    try:
        receipt = RawObjectReceiptV3.model_validate(
            objects.put_if_absent(key, envelope, digest).model_dump(mode="python"), strict=True
        )
    except (ValueError, TypeError) as error:
        raise RawCustodyConflict("Notion source-control custody receipt is invalid") from error
    if (
        receipt.object_key != key
        or receipt.content_digest != digest
        or receipt.content_length != len(envelope)
    ):
        raise RawCustodyConflict("Notion source-control custody receipt differs from exact bytes")
    # Includes trusted current row-parent membership, not just immutable authority equality.
    if verify() != signal:
        raise ValueError("Notion source-control identity changed after custody")
    return signal, receipt


def custody_notion_installation_hint_v1(
    authority: Authority,
    *,
    body: bytes,
    signature: str,
    verification_token: SecretStr,
    expected_workspace_id: str,
    expected_integration_id: str,
    expected_subscription_id: str,
    current_authority: Callable[[], Authority],
    objects: RawObjectStore,
) -> tuple[VerifiedNotionInstallationHintV1, RawObjectReceiptV3]:
    """Seal metadata only; an installation hint makes no row-scope assertion.

    Even a valid signed event may describe an unselected entity. Its payload data,
    parent and raw body are deliberately absent from this audit object.
    """

    def verify() -> VerifiedNotionInstallationHintV1:
        return verify_notion_installation_hint_v1(
            body=body,
            signature=signature,
            verification_token=verification_token,
            expected_workspace_id=expected_workspace_id,
            expected_integration_id=expected_integration_id,
            expected_subscription_id=expected_subscription_id,
            authority=authority,
            current_authority=current_authority,
        )

    hint = verify()
    envelope = json.dumps(
        {
            "schema_version": "notion-installation-hint-custody-v1",
            "tenant_id": authority.tenant_id,
            "source_instance_id": authority.source_instance_id,
            "connector_installation_id": authority.connector_installation_id,
            "installation_generation": authority.installation_generation,
            "authority_digest": hashlib.sha256(authority.model_dump_json().encode()).hexdigest(),
            "hint": {**asdict(hint), "timestamp": hint.timestamp.isoformat()},
            "canonical_eligible": False,
            "entity_authorized": False,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    digest = hashlib.sha256(envelope).hexdigest()
    receipt = RawObjectReceiptV3.model_validate(
        objects.put_if_absent("raw/v3/" + digest, envelope, digest).model_dump(mode="python"),
        strict=True,
    )
    if (
        receipt.object_key != "raw/v3/" + digest
        or receipt.content_digest != digest
        or receipt.content_length != len(envelope)
    ):
        raise RawCustodyConflict("Notion installation hint custody differs from exact metadata")
    if verify() != hint:
        raise ValueError("Notion installation hint changed during custody")
    return hint, receipt
