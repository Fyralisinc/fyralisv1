"""Object-custody and durable recovery gates for ordinary WhatsApp media."""

import hashlib
import io
import json
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from fyralis.app.whatsapp_gateway import (
    WHATSAPP_ACK_TOPIC_V1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayMediaV1,
)
from fyralis.app.whatsapp_media_runtime import S3WhatsAppObjectReaderV1, WhatsAppMediaWorkerV1
from fyralis.connectors.runtime import (
    NormalizationOutputKindV1,
    NormalizationPublishReceiptV1,
)
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId

NOW = datetime(2026, 11, 20, tzinfo=UTC)


def inbound(content=b"media", *, kind="file", tenant="tenant!a", installation="company()"):
    digest = hashlib.sha256(content).hexdigest()
    event = "b" * 64
    key = f"whatsapp/v1/{tenant}/{installation}/generation-1/{event}/{digest}"
    return WhatsAppGatewayInboundV1(
        event_id=event,
        tenant_id=tenant,
        installation_id=installation,
        installation_generation=1,
        provider_message_id="provider-1",
        chat_jid="15550000000@s.whatsapp.net",
        sender_jid="15550000000@s.whatsapp.net",
        admission_mode="company",
        from_me=False,
        paired_account_digest="c" * 64,
        sender_identity_digest="d" * 64,
        received_at=NOW,
        message_kind=kind,
        media=WhatsAppGatewayMediaV1(
            object_key=key,
            sha256=digest,
            byte_count=len(content),
            mime_type="application/pdf" if kind == "file" else "video/mp4",
        ),
    )


class Body(io.BytesIO):
    closed_by_reader = False

    def close(self):
        self.closed_by_reader = True
        super().close()


class S3:
    def __init__(self, message, content=b"media", **overrides):
        self.message, self.content, self.overrides = message, content, overrides
        self.calls = []

    def get_object(self, **request):
        self.calls.append(request)
        media = self.message.media
        assert media is not None
        response = {
            "Body": Body(self.content),
            "Metadata": {"sha256": media.sha256, "byte-count": str(media.byte_count)},
            "ContentLength": media.byte_count,
            "ContentType": media.mime_type,
        }
        response.update(self.overrides)
        return response


def test_object_reader_binds_exact_js_encoded_source_and_durable_metadata():
    message = inbound()
    client = S3(message)
    assert S3WhatsAppObjectReaderV1(client, bucket="media").read_verified(message) == b"media"
    assert client.calls == [{"Bucket": "media", "Key": message.media.object_key}]

    changed = message.model_copy(
        update={"media": message.media.model_copy(update={"object_key": "whatsapp/v1/foreign"})}
    )
    never = S3(changed)
    with pytest.raises(ValueError, match="source event"):
        S3WhatsAppObjectReaderV1(never, bucket="media").read_verified(changed)
    assert never.calls == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"Metadata": {"sha256": "0" * 64, "byte-count": "5"}},
        {"ContentLength": 6},
        {"ContentType": "text/plain"},
    ],
)
def test_object_reader_rejects_metadata_or_header_drift(overrides):
    message = inbound()
    with pytest.raises(ValueError, match="durable custody"):
        S3WhatsAppObjectReaderV1(S3(message, **overrides), bucket="media").read_verified(message)


class Store:
    def __init__(self, row=None):
        self.row, self.advances, self.published_replies = row, [], []

    def claim(self, owner):
        row, self.row = self.row, None
        return row

    def advance(self, event_id, owner, state, **values):
        self.advances.append((event_id, owner, state, values))

    def published(self, reply, receipt):
        self.published_replies.append((reply, receipt))

    def release(self, *args):
        raise AssertionError("terminal recovery must not release the poison job")


class Publisher:
    def __init__(self):
        self.outputs = []

    def publish_output_confirmed(self, output, *, partition_key):
        self.outputs.append((output, partition_key))
        return NormalizationPublishReceiptV1(
            stream_name=output.stream_name,
            partition=0,
            offset=1,
            kind=output.kind,
            message_key=output.message_key,
            message_digest=hashlib.sha256(output.payload).hexdigest(),
        )


class Never:
    def __getattr__(self, name):
        raise AssertionError(f"recovery unexpectedly called {name}")


def worker(store, publisher=None):
    principal = PrincipalContext(
        tenant_id=TenantId("tenant!a"),
        principal_id=PrincipalId("media-reader"),
        compartments=frozenset(),
        policy_version=1,
    )
    return WhatsAppMediaWorkerV1(
        cast(Any, store),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, Never()),
        cast(Any, publisher or Never()),
        principal,
        lambda: NOW,
        max_visual_calls=1,
    )


def test_interrupted_visual_contact_terminalizes_without_recontact():
    message = inbound()
    store = Store()
    worker(store)._process({"state": "interpreting"}, message)
    assert store.advances[-1][2] == "terminal_failed"
    assert store.advances[-1][3]["failure_category"] == "visual_outcome_unknown"
    assert store.advances[-1][3]["provider_usage_may_have_occurred"] is True


def test_authority_change_terminalizes_instead_of_starving_queue():
    message = inbound()
    row = {
        "state": "captured",
        "principal_digest": "0" * 64,
        "inbound_payload": message.model_dump(mode="json"),
    }
    store = Store(row)
    assert worker(store).run_once() is True
    assert store.advances[-1][2] == "terminal_failed"
    assert store.advances[-1][3]["failure_category"] == "media_authority_changed"


def test_terminal_reply_is_published_once_through_whatsapp_control_boundary():
    message = inbound()
    store, publisher = Store(), Publisher()
    runtime = worker(store, publisher)
    runtime._process({"state": "interpreting"}, message)
    terminal = store.advances[-1][3]["reply_payload"]
    runtime._process({"state": "terminal_failed", "reply_payload": terminal}, message)
    assert len(publisher.outputs) == 1 and len(store.published_replies) == 1
    output, partition_key = publisher.outputs[0]
    assert output.stream_name == WHATSAPP_ACK_TOPIC_V1
    assert output.kind is NormalizationOutputKindV1.CONTROL
    assert isinstance(partition_key, str) and len(partition_key) == 64


def test_voice_note_contract_is_audio_only_and_legacy_bytes_omit_false_flag():
    message = inbound()
    assert '"voice_note"' not in message.model_dump_json()
    payload = message.model_dump(mode="json")
    payload["voice_note"] = True
    with pytest.raises(ValueError, match="audio message"):
        WhatsAppGatewayInboundV1.model_validate_json(json.dumps(payload))


def test_media_provider_failure_is_replied_to_without_killing_intake_or_retry(monkeypatch):
    from fyralis.providers.codex_media import CodexMediaUnsupportedInput

    message = inbound()
    import hashlib

    principal = PrincipalContext(
        tenant_id=TenantId(message.tenant_id), principal_id=PrincipalId("reader"), policy_version=1
    )
    # Use the runtime's actual authority digest to enter the provider boundary.
    runtime_store = Store(
        {
            "state": "captured",
            "inbound_payload": message.model_dump(mode="json"),
            "principal_digest": hashlib.sha256(principal.model_dump_json().encode()).hexdigest(),
        }
    )
    publisher = Publisher()
    runtime = worker(runtime_store, publisher)
    runtime.principal = principal
    calls = []

    def fail(_row, _message):
        calls.append(1)
        raise CodexMediaUnsupportedInput("Selected CLI model is not advertised")

    monkeypatch.setattr(runtime, "_process", fail)
    assert runtime.run_once() is True
    assert calls == [1]
    assert runtime_store.advances[-1][2] == "terminal_failed"
    assert runtime_store.advances[-1][3]["failure_category"] == "media_provider_unavailable"
    assert "resend" in runtime_store.advances[-1][3]["reply_payload"]["reply_text"]

    terminal = runtime_store.advances[-1][3]["reply_payload"]
    WhatsAppMediaWorkerV1._process(
        runtime, {"state": "terminal_failed", "reply_payload": terminal}, message
    )
    assert len(publisher.outputs) == 1
    assert len(runtime_store.published_replies) == 1
    assert calls == [1]
