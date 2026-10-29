from __future__ import annotations

import hashlib
import hmac
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    FirefliesMeetingRevisionHeadV1,
    FirefliesTranscriptDiscoveryV1,
    FirefliesTranscriptReferenceV1,
    FirefliesWebhookCursorV1,
    classify_fireflies_meeting_revision_v1,
    classify_fireflies_webhook_v2,
    fireflies_authority_digest_v1,
    fireflies_webhook_authority_digest_v1,
    normalize_fireflies_transcript_capture_v1,
    plan_fireflies_hydrations_v1,
    verify_fireflies_webhook_v2,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceRuntimeCredentialV1
from tests.connectors.test_fireflies_access import _dossier
from tests.connectors.test_fireflies_document_adapter import _configuration
from tests.connectors.test_fireflies_normalization import _capture, _provider

FIXTURES = Path(__file__).parent / "fixtures" / "fireflies" / "contracts_v1"
SECRET = b"synthetic-fireflies-webhook-secret-never-log"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _signature(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET, body, hashlib.sha256).hexdigest()


def _webhook_configuration():  # type: ignore[no-untyped-def]
    return _configuration(
        webhook_enabled=True,
        webhook_resend_on_change=True,
        webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_WEBHOOK_SECRET"
        ),
    )


def _secret() -> SourceRuntimeCredentialV1:
    return SourceRuntimeCredentialV1(secret=SecretStr(SECRET.decode()))


def test_signature_is_checked_over_exact_bytes_before_strict_parsing() -> None:
    body = _fixture("webhook_transcribed.json")
    event = verify_fireflies_webhook_v2(_webhook_configuration(), body, _signature(body), _secret())

    assert event.event == "meeting.transcribed"
    assert event.meeting_id == "meeting-synthetic-001"
    assert event.delivery_timestamp_milliseconds == 1_793_246_400_000
    assert event.reprocessed_at_milliseconds is None
    assert event.raw_body == body
    assert event.body_digest == hashlib.sha256(body).hexdigest()
    assert SECRET.decode() not in repr(event)
    with pytest.raises(ValueError, match="body digest"):
        classify_fireflies_webhook_v2(
            event.model_copy(update={"raw_body": body + b" "}),
            None,
        )

    for invalid_body, signature in (
        (body + b" ", _signature(body)),
        (body, ""),
        (body, "sha256=" + "0" * 64),
    ):
        with pytest.raises(ValueError, match="signature"):
            verify_fireflies_webhook_v2(
                _webhook_configuration(), invalid_body, signature, _secret()
            )

    unknown = body[:-1] + b',"unexpected":true}'
    with pytest.raises(ValueError, match="schema"):
        verify_fireflies_webhook_v2(
            _webhook_configuration(), unknown, _signature(unknown), _secret()
        )


def test_retry_and_resend_order_use_event_identity_not_delivery_timestamp() -> None:
    configuration = _webhook_configuration()
    initial_body = _fixture("webhook_transcribed.json")
    initial = verify_fireflies_webhook_v2(
        configuration, initial_body, _signature(initial_body), _secret()
    )
    first = classify_fireflies_webhook_v2(initial, None)
    retry_body = initial_body.replace(b"1793246400000", b"1793246401000")
    retry = verify_fireflies_webhook_v2(
        configuration, retry_body, _signature(retry_body), _secret()
    )
    duplicate = classify_fireflies_webhook_v2(retry, first.cursor)

    assert first.disposition == "hydrate"
    assert duplicate.disposition == "duplicate"
    assert duplicate.cursor == first.cursor

    resend_body = _fixture("webhook_summarized_resend.json")
    resend = verify_fireflies_webhook_v2(
        configuration, resend_body, _signature(resend_body), _secret()
    )
    newer = classify_fireflies_webhook_v2(resend, None)
    assert newer.disposition == "hydrate"

    later_delivery_same_change = resend_body.replace(b"1793246460000", b"1793246469000")
    same = verify_fireflies_webhook_v2(
        configuration,
        later_delivery_same_change,
        _signature(later_delivery_same_change),
        _secret(),
    )
    assert classify_fireflies_webhook_v2(same, newer.cursor).disposition == "duplicate"

    stale_body = resend_body.replace(b"1793246455000", b"1793246454000")
    stale = verify_fireflies_webhook_v2(
        configuration, stale_body, _signature(stale_body), _secret()
    )
    assert classify_fireflies_webhook_v2(stale, newer.cursor).disposition == "stale"


def test_poll_and_webhook_overlap_produce_one_hydration_per_meeting() -> None:
    body = _fixture("webhook_transcribed.json")
    event = verify_fireflies_webhook_v2(_webhook_configuration(), body, _signature(body), _secret())
    webhook = classify_fireflies_webhook_v2(event, None)
    webhook_only_body = body.replace(b"meeting-synthetic-001", b"meeting-synthetic-003")
    webhook_only = classify_fireflies_webhook_v2(
        verify_fireflies_webhook_v2(
            _webhook_configuration(),
            webhook_only_body,
            _signature(webhook_only_body),
            _secret(),
        ),
        None,
    )
    polled = FirefliesTranscriptDiscoveryV1(
        transcripts=(
            FirefliesTranscriptReferenceV1(
                transcript_id="meeting-synthetic-001",
                created_at_milliseconds=1_793_214_000_000,
            ),
            FirefliesTranscriptReferenceV1(
                transcript_id="meeting-synthetic-002",
                created_at_milliseconds=1_793_214_100_000,
            ),
        ),
        pages=1,
    )

    plan = plan_fireflies_hydrations_v1(polled, (webhook, webhook_only))

    assert [item.transcript_id for item in plan] == [
        "meeting-synthetic-001",
        "meeting-synthetic-002",
        "meeting-synthetic-003",
    ]
    assert plan[0].triggers == ("meeting.transcribed", "poll")
    assert plan[0].discovered_created_at_milliseconds == 1_793_214_000_000
    assert plan[1].triggers == ("poll",)
    assert plan[2].triggers == ("meeting.transcribed",)
    assert plan[2].discovered_created_at_milliseconds is None


def test_hydrated_semantics_distinguish_summary_later_reprocess_and_conflict() -> None:
    configuration = _configuration()
    original = _dossier(configuration)
    head = FirefliesMeetingRevisionHeadV1.from_dossier(
        original,
        reprocessed_at_milliseconds=1_793_246_455_000,
    )
    summary_provider = _provider()
    summary_provider["data"]["transcript"]["summary"]["overview"] = (  # type: ignore[index]
        "A later generated summary."
    )
    summary_later = normalize_fireflies_transcript_capture_v1(
        _capture(summary_provider)
    ).model_copy(update={"authority_digest": fireflies_authority_digest_v1(configuration)})
    transcript_provider = _provider()
    transcript_provider["data"]["transcript"]["sentences"][0]["text"] = (  # type: ignore[index]
        "Edited human transcript sentence."
    )
    transcript_changed = normalize_fireflies_transcript_capture_v1(
        _capture(transcript_provider)
    ).model_copy(update={"authority_digest": fireflies_authority_digest_v1(configuration)})

    assert (
        classify_fireflies_meeting_revision_v1(
            head, original, reprocessed_at_milliseconds=1_793_246_455_000
        ).disposition
        == "duplicate"
    )
    assert (
        classify_fireflies_meeting_revision_v1(
            head, summary_later, reprocessed_at_milliseconds=1_793_246_456_000
        ).disposition
        == "analysis_changed"
    )
    assert (
        classify_fireflies_meeting_revision_v1(
            head, transcript_changed, reprocessed_at_milliseconds=1_793_246_456_000
        ).disposition
        == "transcript_changed"
    )
    assert (
        classify_fireflies_meeting_revision_v1(
            head, transcript_changed, reprocessed_at_milliseconds=1_793_246_455_000
        ).disposition
        == "conflict"
    )
    assert (
        classify_fireflies_meeting_revision_v1(
            head, transcript_changed, reprocessed_at_milliseconds=1_793_246_454_000
        ).disposition
        == "stale"
    )


def test_webhook_configuration_and_cursor_are_generation_bound() -> None:
    disabled = _configuration()
    webhook_configuration = _webhook_configuration()
    assert fireflies_authority_digest_v1(disabled) == fireflies_authority_digest_v1(
        webhook_configuration
    )
    assert fireflies_webhook_authority_digest_v1(webhook_configuration) != (
        fireflies_authority_digest_v1(webhook_configuration)
    )
    body = _fixture("webhook_transcribed.json")
    with pytest.raises(ValueError, match="disabled"):
        verify_fireflies_webhook_v2(disabled, body, _signature(body), _secret())
    with pytest.raises(ValueError, match="signing-secret"):
        _configuration(webhook_enabled=True)

    cursor = FirefliesWebhookCursorV1(
        tenant_id="tenant-synthetic",
        source_instance_id="fireflies:synthetic",
        connector_installation_id="fireflies-installation-synthetic",
        installation_generation=3,
        authority_digest=fireflies_webhook_authority_digest_v1(webhook_configuration),
        event="meeting.transcribed",
        meeting_id="meeting-synthetic-001",
        initial_seen=True,
        latest_reprocessed_at_milliseconds=None,
    )
    changed = verify_fireflies_webhook_v2(
        _webhook_configuration().model_copy(update={"installation_generation": 4}),
        body,
        _signature(body),
        _secret(),
    )
    with pytest.raises(ValueError, match="generation"):
        classify_fireflies_webhook_v2(changed, cursor)
