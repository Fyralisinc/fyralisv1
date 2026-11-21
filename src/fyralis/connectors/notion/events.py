"""Authenticated Notion change signals, without custody, scheduling or content publication.

Provider contract: https://developers.notion.com/reference/webhooks and
https://developers.notion.com/reference/webhooks-events-delivery . A signature has no
short freshness window: delayed/reordered delivery and retries are legitimate. Durable
replay handling belongs to the later custody boundary, not this pure verifier.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import SecretStr

from .managed_types import ManagedNotionAuthorityV2
from .types import NotionInstallationAuthorityV1

Authority = NotionInstallationAuthorityV1 | ManagedNotionAuthorityV2
_MAX_BODY_BYTES = 1_048_576
_EVENT_ENTITIES = {
    "page.content_updated": "page",
    "page.properties_updated": "page",
    "data_source.content_updated": "data_source",
    "data_source.schema_updated": "data_source",
}


@dataclass(frozen=True)
class VerifiedNotionEventSignalV1:
    event_id: str
    event_type: str
    timestamp: datetime
    workspace_id: str
    integration_id: str
    subscription_id: str
    entity_type: str
    entity_id: str
    installation_generation: int
    payload_digest: str
    attempt_number: int | None
    canonical_eligible: Literal[False] = False


@dataclass(frozen=True)
class VerifiedNotionInstallationHintV1:
    event_id: str
    event_type: str
    timestamp: datetime
    workspace_id: str
    integration_id: str
    subscription_id: str
    entity_type: str
    entity_id: str
    installation_generation: int
    payload_digest: str
    attempt_number: int | None
    canonical_eligible: Literal[False] = False
    entity_authorized: Literal[False] = False


def _uuid(value: object) -> str:
    if not isinstance(value, str) or len(value) > 36:
        raise ValueError("Notion event identity must be a UUID")
    try:
        return str(UUID(value))
    except ValueError:
        raise ValueError("Notion event identity must be a UUID") from None


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Notion event has duplicate JSON keys")
        result[key] = value
    return result


def _nonfinite(_value: str) -> None:
    raise ValueError("Notion event has nonfinite JSON")


def _authenticate_notion_event_v1(
    *,
    body: bytes,
    signature: str,
    verification_token: SecretStr,
    expected_workspace_id: str,
    expected_integration_id: str,
    expected_subscription_id: str,
    authority: Authority,
    current_authority: Callable[[], Authority],
    event_entities: dict[str, str],
) -> VerifiedNotionInstallationHintV1:
    if not isinstance(body, bytes) or not 1 <= len(body) <= _MAX_BODY_BYTES:
        raise ValueError("Notion event body exceeds bounds")
    token = verification_token.get_secret_value()
    if not token or len(token.encode()) > 4096:
        raise ValueError("Notion webhook verification token is unavailable")
    if not isinstance(signature, str) or re.fullmatch(r"sha256=[a-f0-9]{64}", signature) is None:
        raise ValueError("Notion webhook signature is malformed")
    expected = "sha256=" + hmac.new(token.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("Notion webhook signature mismatch")
    try:
        payload = json.loads(
            body.decode("utf-8"), object_pairs_hook=_object, parse_constant=_nonfinite
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("Notion event JSON is malformed") from None
    if not isinstance(payload, dict):
        raise ValueError("Notion event must be a JSON object")
    workspace = _uuid(payload.get("workspace_id"))
    integration = _uuid(payload.get("integration_id"))
    subscription = _uuid(payload.get("subscription_id"))
    if (
        workspace != _uuid(expected_workspace_id)
        or workspace != _uuid(authority.workspace_id)
        or integration != _uuid(expected_integration_id)
        or subscription != _uuid(expected_subscription_id)
    ):
        raise ValueError("Notion event differs from trusted subscription authority")
    event_id = _uuid(payload.get("id"))
    event_type = payload.get("type")
    if not isinstance(event_type, str) or event_type not in event_entities:
        raise ValueError("Notion event type is unsupported")
    entity = payload.get("entity")
    if not isinstance(entity, dict) or entity.get("type") != event_entities[event_type]:
        raise ValueError("Notion event entity type differs from event type")
    entity_type, entity_id = event_entities[event_type], _uuid(entity.get("id"))
    timestamp = payload.get("timestamp")
    if not isinstance(timestamp, str) or len(timestamp) > 64 or "T" not in timestamp:
        raise ValueError("Notion event timestamp is malformed")
    try:
        observed = datetime.fromisoformat(timestamp)
    except ValueError:
        raise ValueError("Notion event timestamp is malformed") from None
    if observed.tzinfo is None or observed.utcoffset() is None:
        raise ValueError("Notion event timestamp must be timezone aware")
    attempt = payload.get("attempt_number")
    if "attempt_number" in payload and (type(attempt) is not int or attempt < 1):
        raise ValueError("Notion event attempt number must be positive")

    return VerifiedNotionInstallationHintV1(
        event_id=event_id,
        event_type=event_type,
        timestamp=observed,
        workspace_id=workspace,
        integration_id=integration,
        subscription_id=subscription,
        entity_type=entity_type,
        entity_id=entity_id,
        installation_generation=authority.installation_generation,
        payload_digest=hashlib.sha256(body).hexdigest(),
        attempt_number=attempt,
    )


def verify_notion_event_signal_v1(
    *,
    body: bytes,
    signature: str,
    verification_token: SecretStr,
    expected_workspace_id: str,
    expected_integration_id: str,
    expected_subscription_id: str,
    authority: Authority,
    current_authority: Callable[[], Authority],
    current_page_data_source: Callable[[str], str | None] | None = None,
) -> VerifiedNotionEventSignalV1:
    """Verify an event against exact trusted pins and current approved resource scope.

    Integration/subscription pins are independent trusted configuration, never inferred
    from OAuth client_id. The optional parent callback must resolve a page's CURRENT
    data source under this exact tenant/generation; event data.parent is untrusted for
    authorization. No callback runs before authenticating the exact raw bytes.
    """
    identity = _authenticate_notion_event_v1(
        body=body,
        signature=signature,
        verification_token=verification_token,
        expected_workspace_id=expected_workspace_id,
        expected_integration_id=expected_integration_id,
        expected_subscription_id=expected_subscription_id,
        authority=authority,
        current_authority=current_authority,
        event_entities=_EVENT_ENTITIES,
    )
    entity_type, entity_id = identity.entity_type, identity.entity_id

    def selected_parent() -> str | None:
        if not authority.enabled or current_authority() != authority:
            raise ValueError("Notion event authority is no longer current")
        if entity_type == "page" and entity_id in {
            _uuid(p.page_id) for p in authority.selected_pages
        }:
            return None
        selected_sources = (
            {_uuid(s.data_source_id) for s in authority.selected_data_sources}
            if isinstance(authority, ManagedNotionAuthorityV2)
            else set()
        )
        if entity_type == "data_source" and entity_id in selected_sources:
            return entity_id
        if entity_type == "page" and selected_sources and current_page_data_source is not None:
            parent = current_page_data_source(entity_id)
            if parent is not None and _uuid(parent) in selected_sources:
                return _uuid(parent)
        raise ValueError("Notion event entity is outside approved scope")

    parent = selected_parent()
    if selected_parent() != parent or current_authority() != authority:
        raise ValueError("Notion event authority changed during verification")
    return VerifiedNotionEventSignalV1(
        event_id=identity.event_id,
        event_type=identity.event_type,
        timestamp=identity.timestamp,
        workspace_id=identity.workspace_id,
        integration_id=identity.integration_id,
        subscription_id=identity.subscription_id,
        entity_type=identity.entity_type,
        entity_id=identity.entity_id,
        installation_generation=identity.installation_generation,
        payload_digest=identity.payload_digest,
        attempt_number=identity.attempt_number,
    )


def verify_notion_installation_hint_v1(
    *,
    body: bytes,
    signature: str,
    verification_token: SecretStr,
    expected_workspace_id: str,
    expected_integration_id: str,
    expected_subscription_id: str,
    authority: Authority,
    current_authority: Callable[[], Authority],
) -> VerifiedNotionInstallationHintV1:
    """Authenticate an installation hint, never an entity grant or provider parent.

    Only reviewed query/page collectors may be scheduled. Payload data/parent and
    content are not returned and cannot authorize row issuance or canonical writes.
    Notion has no documented unshare event; fresh REST observations own that fact.
    """
    hint = _authenticate_notion_event_v1(
        body=body,
        signature=signature,
        verification_token=verification_token,
        expected_workspace_id=expected_workspace_id,
        expected_integration_id=expected_integration_id,
        expected_subscription_id=expected_subscription_id,
        authority=authority,
        current_authority=current_authority,
        event_entities={
            **_EVENT_ENTITIES,
            "page.created": "page",
            "page.moved": "page",
            "page.deleted": "page",
            "page.undeleted": "page",
            "data_source.created": "data_source",
            "data_source.moved": "data_source",
            "data_source.deleted": "data_source",
            "data_source.undeleted": "data_source",
        },
    )
    if not authority.enabled or current_authority() != authority:
        raise ValueError("Notion installation hint authority is no longer current")
    return hint
