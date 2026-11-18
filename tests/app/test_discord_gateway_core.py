"""Provider-free Gateway handshake and pre-custody source boundary."""

import hashlib
import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app.discord_gateway_authority_fence import DiscordGatewayAuthorityChanged
from fyralis.app.discord_gateway_core import (
    DiscordGatewayCoreV1,
    DiscordGatewayProtocolError,
    DiscordGatewayReconnectRequired,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors.discord import (
    DiscordLifecycleRecordV1,
    capture_discord_gateway_dispatch_v1,
)
from fyralis.connectors.http import SourceAuthenticationError
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore, RawCustodyError
from tests.app.test_source_onboarding_discord_runtime import (
    APP,
    BOT,
    ENGINEERING,
    GUILD,
    _authority,
    _message,
)
from tests.connectors.test_chat_native_transport import NOW


class FakeSocket:
    def __init__(self, fail_send=False):
        self.sent = []
        self.closed = []
        self.fail_send = fail_send

    def send(self, payload):
        if self.fail_send:
            self.fail_send = False
            raise OSError("synthetic Gateway send unavailable")
        self.sent.append(json.loads(payload))

    def close(self, code):
        self.closed.append(code)

    def interrupt(self):
        self.close(4000)


def ready(**changes):
    return {
        "op": 0,
        "s": 1,
        "t": "READY",
        "d": {
            "v": 10,
            "user": {"id": BOT, "bot": True},
            "guilds": [{"id": GUILD, "unavailable": True}],
            "application": {"id": APP, "flags": 1 << 19},
            "session_id": "session",
            "resume_gateway_url": "wss://resume.discord.gg/",
            **changes,
        },
    }


def receive(core, value, now):
    return core.receive(
        json.dumps(value, separators=(",", ":")).encode(),
        now=now,
        observed_at=NOW + timedelta(seconds=now),
    )


def setup(*, starts=2, socket=None, **changes):
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    current = [selection]
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    captures = []

    def capture(raw, observed_at, prior):
        outcome = capture_discord_gateway_dispatch_v1(
            selection.authority,
            raw,
            observed_at=observed_at,
            prior_cursor=prior,
            current_authority=lambda: current[0].authority,
            objects=objects,
            broker=broker,
        )
        captures.append(outcome)
        return outcome

    core = DiscordGatewayCoreV1(
        selection=selection,
        load_current=lambda: current[0],
        token=SecretStr("synthetic-gateway-token"),
        capture_dispatch=capture,
        remaining_session_starts=starts,
        approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
        **changes,
    )
    ws = socket or FakeSocket()
    core.attach(ws, now=0)
    receive(core, {"op": 10, "d": {"heartbeat_interval": 10000}}, 0)
    return core, ws, objects, broker, captures, current


def test_gateway_ready_cross_application_is_rejected_before_custody():
    core, ws, objects, broker, *_ = setup()
    with pytest.raises(SourceAuthenticationError):
        receive(core, ready(application={"id": "100000000000000099", "flags": 1 << 19}), 0.1)
    assert objects.write_count == 0 and not broker.messages
    assert core.phase == "failed" and ws.closed == [1000]


def test_gateway_ready_additive_metadata_preserves_original_bytes_without_work_items():
    core, _, objects, broker, captures, _ = setup()
    packet = ready(
        _trace=["opaque provider metadata"],
        **{f"provider_metadata_{i}": {"unused": i} for i in range(9)},
    )
    original = json.dumps(packet, separators=(",", ":")).encode()
    assert core.receive(original, now=0.1, observed_at=NOW) == "captured"
    assert core.phase == "active" and len(broker.messages) == 1
    assert len(captures) == 1 and captures[0].record is None
    assert objects.read(captures[0].custody.object_receipt.object_key) == original
    assert receive(core, packet, 0.2) == "replayed"
    assert len(broker.messages) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"application": {"id": "100000000000000099", "flags": 1 << 19}},
        {"application": {"id": APP, "flags": 0}},
        {"user": {"id": "100000000000000099", "bot": True}},
        {"user": {"id": BOT, "bot": False}},
        {"guilds": [{"id": "100000000000000099"}]},
        {"v": 9},
    ],
)
def test_gateway_additive_metadata_cannot_replace_authoritative_ready_fields(changes):
    core, ws, objects, broker, captures, _ = setup()
    with pytest.raises(SourceAuthenticationError):
        receive(core, ready(_trace=["opaque"], ignored_authority={"valid": True}, **changes), 0.1)
    assert objects.write_count == 0 and not broker.messages and not captures
    assert core.phase == "failed" and ws.closed == [1000]


def test_gateway_new_unselected_channel_is_filtered_before_custody():
    core, _, objects, broker, captures, _ = setup()
    assert receive(core, ready(), 0.1) == "captured"
    count = objects.write_count
    for sequence, fields in enumerate(
        [
            {"guild_id": GUILD, "channel_id": "200000000000000077"},
            {"guild_id": "100000000000000099", "channel_id": ENGINEERING},
            {"channel_id": "200000000000000088"},
        ],
        2,
    ):
        assert (
            receive(
                core,
                {"op": 0, "s": sequence, "t": "MESSAGE_CREATE", "d": _message(**fields)},
                sequence,
            )
            == "filtered"
        )
    assert objects.write_count == count and len(broker.messages) == 1
    assert core.filtered_count == 3 and core.resume_state.cursor.sequence == 4
    receive(
        core,
        {
            "op": 0,
            "s": 5,
            "t": "MESSAGE_CREATE",
            "d": _message(guild_id=GUILD, timestamp=NOW.isoformat()),
        },
        5,
    )
    assert len(captures) == 2 and captures[-1].record.content == "Selected channel body"
    receive(
        core,
        {
            "op": 0,
            "s": 6,
            "t": "MESSAGE_UPDATE",
            "d": {
                "guild_id": GUILD,
                "channel_id": ENGINEERING,
                "id": "300000000000000001",
                "content": "partial edit",
            },
        },
        6,
    )
    assert isinstance(captures[-1].record, DiscordLifecycleRecordV1)
    assert captures[-1].record.event_type == "MESSAGE_UPDATE"


def test_gateway_hello_jitter_heartbeat_ack_timeout_and_resume():
    core, ws, objects, _, _, _ = setup(starts=1)
    assert ws.sent[0]["op"] == 2
    assert ws.sent[0]["d"]["intents"] == (1 << 0) | (1 << 9) | (1 << 10) | (1 << 15)
    receive(core, ready(), 0.1)
    assert not core.tick(now=4.9)
    assert core.tick(now=5)
    assert ws.sent[-1] == {"op": 1, "d": 1}
    receive(core, {"op": 11}, 5.1)
    assert core.tick(now=15)
    with pytest.raises(DiscordGatewayReconnectRequired):
        core.tick(now=25)
    assert ws.closed == [4000] and core.phase == "reconnect"
    assert core.connection_url == "wss://resume.discord.gg/?v=10&encoding=json"
    resumed = FakeSocket()
    core.attach(resumed, now=25)
    receive(core, {"op": 10, "d": {"heartbeat_interval": 10000}}, 25)
    assert resumed.sent == [
        {"op": 6, "d": {"token": "synthetic-gateway-token", "session_id": "session", "seq": 1}}
    ]
    receive(core, {"op": 0, "s": 2, "t": "RESUMED", "d": {}}, 25.1)
    assert core.phase == "active" and core.remaining_session_starts == 0
    assert core.resume_state.cursor.sequence == 2 and objects.write_count == 2


def test_gateway_requested_heartbeat_does_not_postpone_periodic_deadline():
    core, ws, *_ = setup()
    receive(core, ready(), 0.1)
    receive(core, {"op": 1, "d": None}, 1)
    assert ws.sent[-1] == {"op": 1, "d": 1}
    receive(core, {"op": 11}, 1.1)
    assert not core.tick(now=4.9)
    assert core.tick(now=5)


@pytest.mark.parametrize("resumable", [True, False])
def test_gateway_invalid_session_has_bounded_resume_or_fresh_identify(resumable):
    core, ws, *_ = setup()
    receive(core, ready(), 0.1)
    with pytest.raises(DiscordGatewayReconnectRequired):
        receive(core, {"op": 9, "d": resumable}, 0.2)
    if not resumable:
        assert core.resume_state is None and core.retry_at >= 5
    following = FakeSocket()
    core.attach(following, now=core.retry_at)
    receive(core, {"op": 10, "d": {"heartbeat_interval": 10000}}, core.retry_at)
    assert following.sent[0]["op"] == (6 if resumable else 2)
    if not resumable:
        receive(core, ready(session_id="new-session"), core.retry_at + 0.1)
        assert core.resume_state.cursor.session_id == "new-session"
        assert core.remaining_session_starts == 0
    assert ws.closed == [4000]


@pytest.mark.parametrize("code", [4004, 4010, 4011, 4012, 4013, 4014])
def test_gateway_auth_version_intent_or_shard_close_never_reconnects(code):
    core, ws, *_ = setup()
    receive(core, ready(), 0.1)
    with pytest.raises(SourceAuthenticationError):
        core.on_close(code, now=1)
    assert core.phase == "failed" and core.resume_state is None
    with pytest.raises(DiscordGatewayProtocolError):
        core.attach(FakeSocket(), now=100)
    assert len(ws.sent) == 1


def test_gateway_ready_bot_guild_and_intent_flags_are_exact_before_custody():
    for change in (
        {"user": {"id": "100000000000000099", "bot": True}},
        {"guilds": [{"id": "100000000000000099"}]},
        {"application": {"id": APP, "flags": 0}},
        {"guilds": [{"id": GUILD, "messages": [{"content": "unselected"}]}]},
    ):
        core, _, objects, *_ = setup()
        with pytest.raises(SourceAuthenticationError):
            receive(core, ready(**change), 0.1)
        assert objects.write_count == 0


def test_gateway_identify_allowance_intent_approval_and_resume_epoch_are_fenced():
    with pytest.raises(DiscordGatewayProtocolError):
        setup(starts=0)
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    with pytest.raises(SourceAuthenticationError):
        DiscordGatewayCoreV1(
            selection=selection,
            load_current=lambda: selection,
            token=SecretStr("fixture"),
            capture_dispatch=lambda *_: None,
            remaining_session_starts=1,
            approved_privileged_intents=frozenset(),
        )
    core, _, _, _, _, current = setup()
    receive(core, ready(), 0.1)
    resume = core.resume_state
    successor = CurrentDiscordSelectionV1(
        selection.authority.model_copy(update={"installation_generation": 4}), (ENGINEERING,)
    )
    with pytest.raises(SourceAuthenticationError):
        DiscordGatewayCoreV1(
            selection=successor,
            load_current=lambda: successor,
            token=SecretStr("fixture"),
            capture_dispatch=lambda *_: None,
            remaining_session_starts=1,
            approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
            resume=resume,
        )
    current[0] = successor
    with pytest.raises(SourceAuthenticationError):
        core.tick(now=1)
    assert core.phase == "failed" and core.resume_state is None


def test_gateway_capture_failure_replays_original_bytes_clock_and_cursor_before_resume():
    core, ws, objects, broker, captures, _ = setup()
    receive(core, ready(), 0.1)
    broker.fail_publishes = True
    event = {
        "op": 0,
        "s": 2,
        "t": "MESSAGE_CREATE",
        "d": _message(guild_id=GUILD, timestamp=NOW.isoformat()),
    }
    with pytest.raises(RawCustodyError, match="broker publish failed"):
        receive(core, event, 1)
    assert core.has_pending_dispatch and core.resume_state.cursor.sequence == 1
    assert objects.write_count == 2 and len(broker.messages) == 1
    assert ws.closed == [4000]
    with pytest.raises(DiscordGatewayProtocolError, match="pending"):
        core.attach(FakeSocket(), now=5)
    broker.fail_publishes = False
    core.replay_pending(now=5)
    assert not core.has_pending_dispatch and core.resume_state.cursor.sequence == 2
    assert objects.write_count == 2 and len(broker.messages) == 2
    assert captures[-1].custody.captured_at == NOW + timedelta(seconds=1)
    next_socket = FakeSocket()
    core.attach(next_socket, now=5)
    receive(core, {"op": 10, "d": {"heartbeat_interval": 10000}}, 5)
    assert next_socket.sent[0]["op"] == 6 and next_socket.sent[0]["d"]["seq"] == 2


def test_gateway_outbound_transport_retry_counts_identify_attempt_and_corrects():
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

    def capture(raw, observed_at, prior):
        return capture_discord_gateway_dispatch_v1(
            selection.authority,
            raw,
            observed_at=observed_at,
            prior_cursor=prior,
            current_authority=lambda: selection.authority,
            objects=objects,
            broker=broker,
        )

    core = DiscordGatewayCoreV1(
        selection=selection,
        load_current=lambda: selection,
        token=SecretStr("fixture"),
        capture_dispatch=capture,
        remaining_session_starts=2,
        approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
    )
    failed = FakeSocket(fail_send=True)
    core.attach(failed, now=0)
    with pytest.raises(DiscordGatewayReconnectRequired):
        receive(core, {"op": 10, "d": {"heartbeat_interval": 10000}}, 0)
    assert core.remaining_session_starts == 1 and core.retry_at >= 5 and failed.closed == [4000]
    corrected = FakeSocket()
    core.attach(corrected, now=5)
    receive(core, {"op": 10, "d": {"heartbeat_interval": 10000}}, 5)
    assert corrected.sent[0]["op"] == 2 and core.remaining_session_starts == 0
    receive(core, ready(session_id="corrected-session"), 5.1)
    assert core.phase == "active" and core.resume_state.cursor.session_id == "corrected-session"
    assert objects.write_count == 1 and len(broker.messages) == 1


def test_gateway_reconnect_loop_is_finite_and_sequence_conflicts_do_not_recapture():
    core, _, objects, *_ = setup(maximum_reconnects=1)
    frame = ready()
    receive(core, frame, 0.1)
    assert receive(core, frame, 0.2) == "replayed"
    assert objects.write_count == 1
    with pytest.raises(DiscordGatewayProtocolError):
        receive(core, {**frame, "d": {**frame["d"], "session_id": "other"}}, 0.3)
    with pytest.raises(DiscordGatewayReconnectRequired):
        receive(core, {"op": 7, "d": None}, 1)
    core.attach(FakeSocket(), now=1)
    with pytest.raises(DiscordGatewayProtocolError, match="exhausted"):
        receive(core, {"op": 7, "d": None}, 1.1)
    assert core.phase == "failed"


def test_gateway_outbound_rate_and_payload_bytes_remain_bounded():
    core, ws, *_ = setup()
    receive(core, ready(), 0.1)
    for number in range(119):
        now = 1 + number / 1000
        receive(core, {"op": 1, "d": None}, now)
        receive(core, {"op": 11}, now)
    with pytest.raises(DiscordGatewayReconnectRequired):
        receive(core, {"op": 1, "d": None}, 2)
    assert len(ws.sent) == 120
    assert core.retry_at >= 60
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    bounded = DiscordGatewayCoreV1(
        selection=selection,
        load_current=lambda: selection,
        token=SecretStr("x" * 4096),
        capture_dispatch=lambda *_: None,
        remaining_session_starts=1,
        approved_privileged_intents=frozenset({"MESSAGE_CONTENT"}),
    )
    socket = FakeSocket()
    bounded.attach(socket, now=0)
    with pytest.raises(DiscordGatewayProtocolError, match="byte bound"):
        receive(bounded, {"op": 10, "d": {"heartbeat_interval": 10000}}, 0)
    assert not socket.sent and bounded.phase == "failed"


def test_gateway_explicit_stop_fences_retained_pending_capture():
    core, _, objects, broker, _, _ = setup()
    receive(core, ready(), 0.1)
    broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        receive(core, {"op": 0, "s": 2, "t": "MESSAGE_CREATE", "d": _message(guild_id=GUILD)}, 1)
    core.stop()
    broker.fail_publishes = False
    with pytest.raises(SourceAuthenticationError):
        core.replay_pending(now=5)
    assert core.phase == "stopped" and len(broker.messages) == 1 and objects.write_count == 2


@pytest.mark.parametrize(
    "event,data",
    [
        ("GUILD_DELETE", {"id": GUILD, "unavailable": False}),
        ("GUILD_DELETE", {"id": GUILD, "unavailable": True}),
        ("CHANNEL_DELETE", {"id": ENGINEERING, "guild_id": GUILD}),
        (
            "CHANNEL_UPDATE",
            {
                "id": "200000000000000099",
                "guild_id": GUILD,
                "topic": "never-store-metadata",
                "name": "never-store-metadata",
            },
        ),
        ("GUILD_MEMBER_UPDATE", {"guild_id": GUILD, "user": {"id": BOT}, "roles": []}),
        ("GUILD_ROLE_UPDATE", {"guild_id": GUILD, "role": {"id": "100000000000000099"}}),
        ("THREAD_DELETE", {"id": ENGINEERING, "guild_id": GUILD}),
        (
            "THREAD_MEMBERS_UPDATE",
            {"id": ENGINEERING, "guild_id": GUILD, "removed_member_ids": [BOT]},
        ),
    ],
)
def test_gateway_authority_loss_is_not_silently_filtered(event, data):
    core, socket, objects, broker, _, _ = setup()
    receive(core, ready(), 0.1)
    frame = {"op": 0, "s": 2, "t": event, "d": data}
    with pytest.raises(DiscordGatewayAuthorityChanged) as caught:
        receive(core, frame, 0.2)
    assert (
        caught.value.proof.original_frame_digest
        == hashlib.sha256(json.dumps(frame, separators=(",", ":")).encode()).hexdigest()
    )
    assert b"never-store-metadata" not in caught.value.proof.model_dump_json().encode()
    assert core.phase == "failed" and socket.closed[-1] == 1000
    assert len(broker.messages) == 1 and objects.write_count == 1
