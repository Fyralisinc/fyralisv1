from __future__ import annotations

import base64
import hashlib
import json

import pytest

from fyralis.connectors.fireflies.replay import replay_fireflies_documents_v1
from fyralis.connectors.fireflies.types import fireflies_authority_digest_v1
from fyralis.connectors.gmail.replay import replay_gmail_documents_v1
from fyralis.connectors.google_calendar.replay import replay_google_calendar_documents_v1
from fyralis.connectors.runtime.types import RawCaptureMessageV2
from fyralis.evidence import EntitlementCapability
from tests.connectors.test_fireflies_document_adapter import _configuration as fireflies_config
from tests.connectors.test_fireflies_normalization import _capture, _provider
from tests.connectors.test_gmail_document_adapter import _configuration as gmail_config
from tests.connectors.test_gmail_normalization import _bundle as gmail_bundle
from tests.connectors.test_google_calendar_normalization import _bundle as calendar_bundle
from tests.connectors.test_google_calendar_normalization import _configuration as calendar_config


def _case(source: str):  # type: ignore[no-untyped-def]
    if source == "gmail":
        config = gmail_config()
        raw = gmail_bundle()
        kind, resource = "gmail_message_bundle", "operator@example.invalid:message-003"
        replay = replay_gmail_documents_v1
    elif source == "fireflies":
        config = fireflies_config()
        capture = json.loads(_capture(_provider()))
        capture["authority_sha256"] = fireflies_authority_digest_v1(config)
        raw = json.dumps(capture).encode()
        kind, resource = "fireflies_transcript", "meeting-synthetic-001"
        replay = replay_fireflies_documents_v1
    else:
        config = calendar_config()
        raw = calendar_bundle()
        bundle = json.loads(raw)
        identity = {
            key: bundle[key]
            for key in (
                "calendar_id",
                "collection",
                "credential_subject",
                "requested_page_token",
                "requested_sync_token",
            )
        }
        digest = hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        kind, resource = "google_calendar_event_page", f"events:{digest}"
        replay = replay_google_calendar_documents_v1
    message = RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id=config.tenant_id,
        source_instance_id=config.source_instance_id,
        connector_installation_id=config.connector_installation_id,
        installation_generation=config.installation_generation,
        capture_id="a" * 32,
        ingress_kind=f"{source}_poll",
        resource_kind=kind,
        resource_id=resource,
        stream_name=f"fyralis.v1.raw.{source}",
        object_key=f"raw/v2/{'b' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )
    return config, raw, message, replay


@pytest.mark.parametrize(
    "source,expected", [("gmail", 1), ("fireflies", 2), ("google_calendar", 2)]
)
def test_credential_free_document_replay_preserves_exact_contracts(
    source: str, expected: int
) -> None:
    config, raw, message, replay = _case(source)
    first = replay(message, raw, configuration=config, revision_order=1)
    assert len(first) == expected
    assert first == replay(message, raw, configuration=config, revision_order=1)
    for document in first:
        assert document.occurrence.entitlement.capability is EntitlementCapability.FINE_GRAINED
        assert not document.occurrence.entitlement.tenant_visible
        assert document.occurrence.entitlement.allowed_principal_ids == (
            document.grounding_principal_id,
        )
    if source == "fireflies":
        assert "fireflies:analysis:" in first[1].occurrence.document_key
        assert first[0].occurrence.document_key != first[1].occurrence.document_key
    if source == "google_calendar":
        assert any(
            "cancelled_exception" in block.text for doc in first for block in doc.occurrence.blocks
        )


@pytest.mark.parametrize("source", ["gmail", "fireflies", "google_calendar"])
@pytest.mark.parametrize(
    "changes",
    [
        {"tenant_id": "different-tenant"},
        {"source_instance_id": "different-source"},
        {"connector_installation_id": "different-installation"},
        {"installation_generation": 99},
        {"resource_id": "different-resource"},
        {"resource_kind": "unqualified_resource"},
        {"ingress_kind": "wrong_poll"},
        {"stream_name": "fyralis.v1.raw.jira"},
        {"object_content_digest": "c" * 64},
        {"object_content_length": 0},
    ],
)
def test_document_replay_rejects_custody_authority_drift(
    source: str, changes: dict[str, object]
) -> None:
    config, raw, message, replay = _case(source)
    with pytest.raises(ValueError):
        replay(message.model_copy(update=changes), raw, configuration=config, revision_order=1)


@pytest.mark.parametrize("source", ["gmail", "fireflies", "google_calendar"])
def test_document_replay_rejects_disabled_or_malformed_source(source: str) -> None:
    config, raw, message, replay = _case(source)
    with pytest.raises(ValueError):
        replay(
            message,
            raw,
            configuration=config.model_copy(update={"enabled": False}),
            revision_order=1,
        )
    malformed = b'{"unknown":true}'
    with pytest.raises(ValueError):
        replay(
            message.model_copy(
                update={
                    "object_content_digest": hashlib.sha256(malformed).hexdigest(),
                    "object_content_length": len(malformed),
                }
            ),
            malformed,
            configuration=config,
            revision_order=1,
        )


def test_calendar_empty_complete_page_produces_no_document_and_foreign_predecessor_rejects() -> (
    None
):
    config, raw, message, replay = _case("google_calendar")
    with pytest.raises(ValueError, match="predecessor"):
        replay(
            message,
            raw,
            configuration=config,
            revision_order=1,
            predecessor_revision_keys=(("foreign-event", "prior"),),
        )
    bundle = json.loads(raw)
    provider = json.loads(base64.b64decode(bundle["provider_response_base64"]))
    provider["items"] = []
    provider_raw = json.dumps(provider).encode()
    bundle["provider_response_base64"] = base64.b64encode(provider_raw).decode()
    bundle["provider_response_sha256"] = hashlib.sha256(provider_raw).hexdigest()
    empty = json.dumps(bundle).encode()
    message = message.model_copy(
        update={
            "object_content_digest": hashlib.sha256(empty).hexdigest(),
            "object_content_length": len(empty),
        }
    )
    assert replay(message, empty, configuration=config, revision_order=1) == ()


def test_gmail_scope_removal_is_nonsemantic_and_query_fails_closed() -> None:
    config, raw, message, replay = _case("gmail")
    selected = config.model_copy(update={"label_ids": ("INBOX",)})
    assert len(replay(message, raw, configuration=selected, revision_order=1)) == 1
    removed = config.model_copy(update={"label_ids": ("missing-label",)})
    assert replay(message, raw, configuration=removed, revision_order=1) == ()
    with pytest.raises(ValueError, match="cannot be replay-authorized"):
        replay(
            message,
            raw,
            configuration=config.model_copy(update={"query": "is:unread"}),
            revision_order=1,
        )
