"""Exact selected-message GET needed after a partial Gateway update."""

import hashlib
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.app.discord_gateway_hydration import (
    DiscordMessageHydrationHttpV1,
    normalize_discord_hydration_body_v1,
    validate_discord_hydration_body_v1,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, _authority, _message
from tests.connectors.test_chat_native_transport import NOW
from tests.connectors.test_source_http import mock_source

MESSAGE = "300000000000000001"


def client(base_url, **overrides):
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    arguments = dict(
        selection=selection,
        load_current=lambda: selection,
        resolve_token=lambda _: SecretStr("synthetic-reviewed-token"),
        limits=SourceHttpLimitsV1(max_attempts=3),
        base_url=base_url,
    )
    arguments.update(overrides)
    return DiscordMessageHydrationHttpV1(**arguments)


def test_selected_partial_update_can_fetch_the_exact_complete_message():
    body = json.dumps(_message()).encode()
    with mock_source([(200, {"Content-Type": "application/json"}, body)]) as (base_url, requests):
        http = client(base_url)
        raw = http.fetch(channel_id=ENGINEERING, message_id=MESSAGE)
        assert raw == body
        record = validate_discord_hydration_body_v1(
            http.selection, channel_id=ENGINEERING, message_id=MESSAGE, raw=raw
        )
        assert record.message_id == MESSAGE and record.content == _message()["content"]
        assert requests == [
            (f"/channels/{ENGINEERING}/messages/{MESSAGE}", "Bot synthetic-reviewed-token")
        ]


@pytest.mark.parametrize(
    "mistake", ["unselected", "invalid_id", "not_current", "pending_projection"]
)
def test_hydration_denies_unselected_or_stale_authority_before_http(mistake):
    with mock_source([]) as (base_url, requests):
        arguments = {}
        if mistake == "not_current":
            arguments["load_current"] = lambda: None
        if mistake == "pending_projection":

            def pending(_):
                raise SourceAuthenticationError("native credential projection is pending")

            arguments["resolve_token"] = pending
        http = client(base_url, **arguments)
        with pytest.raises((PermissionError, SourceAuthenticationError, ValueError)):
            http.fetch(
                channel_id="200000000000000099" if mistake == "unselected" else ENGINEERING,
                message_id="../other" if mistake == "invalid_id" else MESSAGE,
            )
        assert requests == []


@pytest.mark.parametrize("status", [401, 403, 404, 429, 503])
def test_hydration_one_attempt_returns_typed_fault_and_later_corrected_read_completes(status):
    body = json.dumps(_message()).encode()
    error = b'{"retry_after":0.125}' if status == 429 else b'{"private":"never expose"}'
    responses = [
        (status, {"Content-Type": "application/json"}, error),
        (200, {"Content-Type": "application/json"}, body),
    ]
    with mock_source(responses) as (base_url, requests):
        http = client(base_url)
        expected = (
            SourceAuthenticationError
            if status == 401
            else (SourceAccessOrExistenceUnknown if status in {403, 404} else SourceHttpUnavailable)
        )
        with pytest.raises(expected) as caught:
            http.fetch(channel_id=ENGINEERING, message_id=MESSAGE)
        assert len(requests) == 1
        assert "private" not in str(caught.value)
        if status == 429:
            assert caught.value.retry_after_seconds == 0.125
        # Caller retries this exact resource after its corrective authorization or
        # provider backoff; there is no exhausted pod-lifetime request counter.
        assert http.fetch(channel_id=ENGINEERING, message_id=MESSAGE) == body
        assert len(requests) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"id": "300000000000000099"},
        {"channel_id": "200000000000000099"},
        {"guild_id": "100000000000000099"},
        {"content": ""},
    ],
)
def test_full_hydration_body_must_match_exact_selected_message(change):
    http = client("http://127.0.0.1:12345")
    with pytest.raises((ValueError, SourceMalformedResponse)):
        validate_discord_hydration_body_v1(
            http.selection,
            channel_id=ENGINEERING,
            message_id=MESSAGE,
            raw=json.dumps(_message(**change)).encode(),
        )


def test_hydration_returns_exact_bytes_before_semantic_parse_and_rechecks_current_after_http():
    raw = b'{"partial":'
    with mock_source([(200, {"Content-Type": "application/json"}, raw)]) as (base_url, requests):
        http = client(base_url)
        assert http.fetch(channel_id=ENGINEERING, message_id=MESSAGE) == raw
        with pytest.raises(SourceMalformedResponse):
            validate_discord_hydration_body_v1(
                http.selection, channel_id=ENGINEERING, message_id=MESSAGE, raw=raw
            )
        assert len(requests) == 1
    with mock_source([(200, {}, json.dumps(_message()).encode())]) as (base_url, requests):
        http = client(base_url)
        current = iter([http.selection, http.selection, None])
        http.load_current = lambda: next(current)
        with pytest.raises(SourceAuthenticationError):
            http.fetch(channel_id=ENGINEERING, message_id=MESSAGE)
        assert len(requests) == 1


def test_hydration_sdk_singleton_keeps_actual_get_raw_custody_sha_and_original_clock():
    http = client("http://127.0.0.1:12345")
    authority = http.selection.authority
    raw = json.dumps(_message(timestamp=(NOW - timedelta(hours=1)).isoformat())).encode()
    command = RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id="b" * 32,
        captured_at=NOW,
        ingress_kind="discord_hydration",
        resource_kind="channel_message",
        resource_id=f"discord-hydrate:{ENGINEERING}:{MESSAGE}",
        stream_name="fyralis.v1.raw.discord",
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=authority.installation_generation,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    message = deserialize_raw_capture_message(broker.messages[0])
    outputs = normalize_discord_hydration_body_v1(
        http.selection,
        message,
        raw,
        RawDeliveryV1(
            stream_name=command.stream_name, partition=0, offset=4, message=broker.messages[0]
        ),
        channel_id=ENGINEERING,
        message_id=MESSAGE,
    )
    assert len(outputs) == 1
    envelope = deserialize_normalized_envelope(outputs[0].payload).root
    assert envelope.producer_versions.normalizer_version == "discord-native-v2"
    assert envelope.raw_lineage.raw_content_digest == hashlib.sha256(raw).hexdigest()
    assert envelope.raw_lineage.raw_object_key == receipt.object_receipt.object_key
    assert envelope.raw_lineage.ingress_kind == "discord_hydration"
    assert envelope.normalized_at == NOW
    assert objects.read(receipt.object_receipt.object_key) == raw
