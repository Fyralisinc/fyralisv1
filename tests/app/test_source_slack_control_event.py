"""Lifecycle events are signed audit signals, not proof that the current grant was revoked."""

import base64
import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_slack_webhook import SlackWebhookCustodyHandlerV1
from fyralis.connectors.runtime import InMemoryRawObjectStore, RawCustodyConflict, RawCustodyError
from fyralis.connectors.slack import SlackAcquisitionError
from tests.app.test_source_onboarding_slack_notion_native import _slack
from tests.app.test_source_slack_webhook import NOW, SECRET, _request


class NoCanonicalBroker:
    def publish_confirmed(self, **_kwargs):
        raise AssertionError("source-control signal must not publish a canonical message")


def configuration(generation=7):
    return _slack("https://slack.com").model_copy(
        update={
            "enabled": True,
            "installation_generation": generation,
        }
    )


def body(kind, *, users=None):
    event = {"type": kind}
    if kind == "tokens_revoked":
        event["tokens"] = {"oauth": users if users is not None else ["U-1"], "bot": []}
    return json.dumps(
        {
            "type": "event_callback",
            "team_id": "T-SYNTHETIC",
            "api_app_id": "A-SYNTHETIC",
            "event_id": "Ev-OLD-GRANT",
            "event_time": int(NOW.timestamp()) - 86400,
            "event": event,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def handler(objects, current=None, lifecycle=None):
    current = current if current is not None else [configuration()]
    lifecycle = (
        lifecycle
        if lifecycle is not None
        else SimpleNamespace(
            snapshot=SimpleNamespace(state=SourceConnectionStateV1.HEALTHY),
        )
    )
    return SlackWebhookCustodyHandlerV1(
        load_configuration=lambda: current[0],
        load_lifecycle=lambda _config: lifecycle,
        resolve_signing_secret=lambda: SECRET,
        objects=objects,
        broker=NoCanonicalBroker(),
        now=lambda: NOW,
    )


@pytest.mark.parametrize(
    ("kind", "users", "mentioned"),
    [
        ("app_uninstalled", None, None),
        ("tokens_revoked", ["U-1"], True),
        ("tokens_revoked", ["U-OTHER"], False),
    ],
)
def test_old_signed_lifecycle_signal_is_recoverable_audit_only_for_current_successor(
    kind, users, mentioned
):
    objects = InMemoryRawObjectStore()
    lifecycle = SimpleNamespace(snapshot=SimpleNamespace(state=SourceConnectionStateV1.HEALTHY))
    app = handler(objects, [configuration(generation=8)], lifecycle)
    raw = body(kind, users=users)
    assert app(_request(raw)).status == 200
    assert app(_request(raw)).status == 200
    assert objects.write_count == 1
    envelope_raw = next(iter(objects._objects.values()))
    envelope = json.loads(envelope_raw)
    assert envelope["installation_generation"] == 8
    assert envelope["signal"]["classification"] == "grant_generation_ambiguous"
    assert envelope["signal"]["authorizing_user_mentioned"] is mentioned
    assert envelope["signal"]["provider_reported_app_id"] == "A-SYNTHETIC"
    assert base64.b64decode(envelope["body_base64"]) == raw
    assert envelope["payload_digest"] == hashlib.sha256(raw).hexdigest()
    assert next(iter(objects._objects)) == "raw/v3/" + hashlib.sha256(envelope_raw).hexdigest()
    assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY


@pytest.mark.parametrize(
    "failure", ["signature", "workspace", "users", "app-id", "event-time", "duplicate"]
)
def test_invalid_control_cannot_create_custody_or_ack(failure):
    payload = json.loads(body("tokens_revoked"))
    if failure == "workspace":
        payload["team_id"] = "T-FOREIGN"
    elif failure == "users":
        payload["event"]["tokens"]["oauth"] = "U-1"
    elif failure == "app-id":
        payload.pop("api_app_id")
    elif failure == "event-time":
        payload["event_time"] = True
    raw = json.dumps(payload).encode()
    if failure == "duplicate":
        raw = raw[:-1] + b',"event_id":"Ev-OTHER"}'
    request = _request(raw)
    if failure == "signature":
        request = replace(
            request, headers={**request.headers, "X-Slack-Signature": "v0=" + "0" * 64}
        )
    objects = InMemoryRawObjectStore()
    with pytest.raises(SlackAcquisitionError):
        handler(objects)(request)
    assert objects.write_count == 0


def test_failed_or_mismatched_control_custody_cannot_ack_or_change_lifecycle():
    raw = body("app_uninstalled")
    with pytest.raises(RawCustodyError):
        handler(InMemoryRawObjectStore(fail_writes=True))(_request(raw))

    class WrongReceipt(InMemoryRawObjectStore):
        def put_if_absent(self, key, content, content_digest):
            receipt = super().put_if_absent(key, content, content_digest)
            return receipt.model_copy(update={"content_digest": "0" * 64})

    with pytest.raises(RawCustodyConflict):
        handler(WrongReceipt())(_request(raw))


def test_concurrent_generation_change_rejects_ack_and_never_fences_either_generation():
    current = [configuration()]

    class ChangeAfterCustody(InMemoryRawObjectStore):
        def put_if_absent(self, key, content, content_digest):
            result = super().put_if_absent(key, content, content_digest)
            current[0] = configuration(8)
            return result

    objects = ChangeAfterCustody()
    lifecycle = SimpleNamespace(snapshot=SimpleNamespace(state=SourceConnectionStateV1.HEALTHY))
    app = handler(objects, current, lifecycle)
    raw = body("tokens_revoked")
    with pytest.raises(SlackAcquisitionError, match="changed after custody"):
        app(_request(raw))
    assert objects.write_count == 1
    assert app(_request(raw)).status == 200
    assert {
        json.loads(value)["installation_generation"] for value in objects._objects.values()
    } == {7, 8}
    assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
