"""Provider-free managed Discord Gateway protocol core, without a network owner.

A caller supplies an already connected transport and the existing raw dispatch
capture callback. No socket, credential resolver, background loop or persistence
is constructed here. Durable session ownership is deliberately outside this gate.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from urllib.parse import urlsplit, urlunsplit

from pydantic import SecretStr

from fyralis.app.discord_gateway_authority_fence import (
    DiscordGatewayAuthorityChanged,
    discord_gateway_authority_fence_v1,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors.discord import DiscordGatewayCursorV1, DiscordGatewayIngestionV1
from fyralis.connectors.discord.parsing import parse_json_object_v1
from fyralis.connectors.http import SourceAuthenticationError, SourceHttpUnavailable

_INTENTS = {
    "GUILDS": 0,
    "GUILD_MEMBERS": 1,
    "GUILD_MODERATION": 2,
    "GUILD_EXPRESSIONS": 3,
    "GUILD_INTEGRATIONS": 4,
    "GUILD_WEBHOOKS": 5,
    "GUILD_INVITES": 6,
    "GUILD_VOICE_STATES": 7,
    "GUILD_MESSAGES": 9,
    "GUILD_MESSAGE_REACTIONS": 10,
    "GUILD_MESSAGE_TYPING": 11,
    "MESSAGE_CONTENT": 15,
    "GUILD_SCHEDULED_EVENTS": 16,
}
_PRIVILEGED_FLAGS = {
    "GUILD_MEMBERS": (1 << 14) | (1 << 15),
    "MESSAGE_CONTENT": (1 << 18) | (1 << 19),
}
_MESSAGE_EVENTS = frozenset(
    {"MESSAGE_CREATE", "MESSAGE_UPDATE", "MESSAGE_DELETE", "MESSAGE_DELETE_BULK"}
)
_FATAL_CLOSES = frozenset({4004, 4010, 4011, 4012, 4013, 4014})


class DiscordGatewayProtocolError(ValueError):
    """A safe terminal protocol failure; never includes a provider body or token."""


class DiscordGatewayReconnectRequired(SourceHttpUnavailable):
    """The caller must reconnect, respecting the core's finite retry deadline."""


class DiscordGatewayRetryEpisodeExhausted(DiscordGatewayProtocolError):
    """The owner must wait for its durable retry window before restoring a core."""


class DiscordGatewaySocketV1(Protocol):
    def send(self, payload: bytes) -> None: ...
    def close(self, code: int) -> None: ...


@dataclass(frozen=True)
class DiscordGatewayResumeV1:
    selection: CurrentDiscordSelectionV1
    cursor: DiscordGatewayCursorV1
    last_dispatch_digest: str | None = None


@dataclass(frozen=True)
class _PendingDispatch:
    raw: bytes
    observed_at: datetime
    event_type: str
    sequence: int
    prior_cursor: DiscordGatewayCursorV1 | None


CaptureDispatchV1 = Callable[
    [bytes, datetime, DiscordGatewayCursorV1 | None], DiscordGatewayIngestionV1
]


class DiscordGatewayCoreV1:
    """One bounded protocol session; all provider/network ownership stays with its caller."""

    def __init__(
        self,
        *,
        selection: CurrentDiscordSelectionV1,
        load_current: Callable[[], CurrentDiscordSelectionV1 | None],
        token: SecretStr,
        capture_dispatch: CaptureDispatchV1,
        remaining_session_starts: int,
        approved_privileged_intents: frozenset[str],
        resume: DiscordGatewayResumeV1 | None = None,
        initial_url: str = "wss://gateway.discord.gg/",
        jitter: float = 0.5,
        maximum_reconnects: int = 3,
    ) -> None:
        intents = selection.authority.granted_intents
        if (
            not {"GUILDS", "GUILD_MESSAGES", "MESSAGE_CONTENT"} <= intents
            or not intents <= _INTENTS.keys()
        ):
            raise SourceAuthenticationError("Gateway needs the exact reviewed message intents")
        if (
            not approved_privileged_intents <= _PRIVILEGED_FLAGS.keys()
            or not (intents & _PRIVILEGED_FLAGS.keys()) <= approved_privileged_intents
        ):
            raise SourceAuthenticationError("Privileged Gateway intents need provider review")
        if type(remaining_session_starts) is not int or remaining_session_starts < 0:
            raise ValueError("Gateway session start allowance must be nonnegative")
        if (
            type(maximum_reconnects) is not int
            or not 1 <= maximum_reconnects <= selection.authority.limits.maximum_calls
        ):
            raise ValueError("Gateway reconnect count exceeds its reviewed call bound")
        if isinstance(jitter, bool) or not math.isfinite(jitter) or not 0 <= jitter <= 1:
            raise ValueError("Gateway initial heartbeat jitter must be between zero and one")
        if not isinstance(token, SecretStr) or not token.get_secret_value():
            raise SourceAuthenticationError("Gateway bot credential is unavailable")
        if resume is not None and resume.selection != selection:
            raise SourceAuthenticationError("Gateway resume belongs to another reviewed selection")
        self.selection, self._load_current, self._token = selection, load_current, token
        self._capture = capture_dispatch
        self._initial_url = self._url(initial_url)
        self._cursor = None if resume is None else resume.cursor
        self._sequence = None if resume is None else resume.cursor.sequence
        self._last_digest = None if resume is None else resume.last_dispatch_digest
        self._remaining = min(remaining_session_starts, selection.authority.limits.maximum_calls)
        self._jitter, self._maximum_reconnects = jitter, maximum_reconnects
        self._socket: DiscordGatewaySocketV1 | None = None
        self._phase = "new"
        self._interval: float | None = None
        self._next_heartbeat = math.inf
        self._awaiting_ack = False
        self._next_identify = 0.0
        self._retry_at = 0.0
        self._reconnects = 0
        self._sent: deque[float] = deque()
        self._last_now = -math.inf
        self._pending: _PendingDispatch | None = None
        self._invalidated = False
        self.filtered_count = 0
        self.unsupported_count = 0

    @staticmethod
    def _url(value: str) -> str:
        DiscordGatewayCursorV1(session_id="url-validation", sequence=0, resume_gateway_url=value)
        parsed = urlsplit(value)
        if parsed.port not in {None, 443}:
            raise ValueError("Gateway URL has an unsupported port")
        return urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path or "/", "v=10&encoding=json", "")
        )

    @property
    def phase(self) -> str:
        return self._phase

    @property
    def retry_at(self) -> float:
        return self._retry_at

    @property
    def remaining_session_starts(self) -> int:
        return self._remaining

    @property
    def resume_state(self) -> DiscordGatewayResumeV1 | None:
        return (
            None
            if self._cursor is None
            else DiscordGatewayResumeV1(self.selection, self._cursor, self._last_digest)
        )

    @property
    def connection_url(self) -> str:
        return (
            self._initial_url
            if self._cursor is None
            else self._url(self._cursor.resume_gateway_url)
        )

    @property
    def has_pending_dispatch(self) -> bool:
        return self._pending is not None

    @property
    def next_heartbeat_at(self) -> float:
        return self._next_heartbeat

    def _clock(self, now: float) -> None:
        if not math.isfinite(now) or now < self._last_now:
            raise DiscordGatewayProtocolError("Gateway monotonic clock regressed or is invalid")
        self._last_now = now

    def _close(self, code: int) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            socket.close(code)

    def _assert_current(self) -> None:
        try:
            current = self._load_current()
        except Exception:
            self._phase = "reconnect"
            self._close(4000)
            raise
        if current != self.selection:
            self._phase = "failed"
            self._cursor = None
            self._close(1000)
            raise SourceAuthenticationError("Gateway reviewed authority is no longer current")

    def attach(self, socket: DiscordGatewaySocketV1, *, now: float) -> None:
        self._clock(now)
        self._assert_current()
        if self._phase not in {"new", "reconnect"} or now < self._retry_at:
            raise DiscordGatewayProtocolError("Gateway connection is not eligible")
        if self._pending is not None:
            raise DiscordGatewayProtocolError(
                "Replay the original pending dispatch before reconnecting"
            )
        self._socket, self._phase = socket, "hello"
        self._interval, self._awaiting_ack = None, False
        self._next_heartbeat = math.inf

    def _reconnect(self, now: float, *, resume: bool, delay: float) -> None:
        self._reconnects += 1
        if self._reconnects > self._maximum_reconnects:
            self._phase = "failed"
            self._close(4000)
            raise DiscordGatewayRetryEpisodeExhausted(
                "Gateway bounded reconnect attempts exhausted"
            )
        if not resume:
            self._invalidated = True
            self._cursor, self._sequence, self._last_digest = None, None, None
        self._phase = "reconnect"
        self._retry_at = max(now + delay, self._next_identify if self._cursor is None else now)
        self._interval, self._awaiting_ack = None, False
        self._close(4000)

    def _request_reconnect(self, now: float, *, resume: bool, delay: float) -> None:
        self._reconnect(now, resume=resume, delay=delay)
        raise DiscordGatewayReconnectRequired(
            "Gateway reconnect requires bounded rescheduling",
            retry_after_seconds=self._retry_at - now,
        )

    def _send(self, op: int, data: object, *, now: float) -> None:
        self._assert_current()
        if self._socket is None:
            raise DiscordGatewayProtocolError("Gateway transport is not connected")
        while self._sent and self._sent[0] <= now - 60:
            self._sent.popleft()
        if len(self._sent) >= 120:
            self._request_reconnect(
                now, resume=self._cursor is not None, delay=self._sent[0] + 60 - now
            )
        payload = json.dumps(
            {"op": op, "d": data}, separators=(",", ":"), ensure_ascii=False
        ).encode()
        if len(payload) > 4096:
            self._phase = "failed"
            self._close(1000)
            raise DiscordGatewayProtocolError(
                "Gateway outbound payload exceeds protocol byte bound"
            )
        self._sent.append(now)
        try:
            self._socket.send(payload)
        except (OSError, SourceHttpUnavailable) as error:
            self._reconnect(
                now, resume=self._cursor is not None, delay=min(30.0, 2.0**self._reconnects)
            )
            raise DiscordGatewayReconnectRequired(
                "Gateway send transport is unavailable", retry_after_seconds=self._retry_at - now
            ) from error

    def _heartbeat(self, now: float) -> None:
        if self._awaiting_ack:
            self._request_reconnect(now, resume=self._cursor is not None, delay=0)
        self._send(1, self._sequence, now=now)
        self._awaiting_ack = True

    def tick(self, *, now: float) -> bool:
        self._clock(now)
        self._assert_current()
        if self._socket is None or self._interval is None or now < self._next_heartbeat:
            return False
        self._heartbeat(now)
        self._next_heartbeat = now + self._interval
        return True

    def receive(self, raw: bytes, *, now: float, observed_at: datetime) -> str:
        self._clock(now)
        self._assert_current()
        if self._socket is None or self._phase in {"new", "reconnect", "failed", "stopped"}:
            raise DiscordGatewayProtocolError("Gateway frame arrived outside a connected session")
        if (
            observed_at.tzinfo is None
            or observed_at.utcoffset() is None
            or len(raw) > self.selection.authority.limits.maximum_response_bytes
        ):
            raise DiscordGatewayProtocolError("Gateway frame clock or byte bound is invalid")
        value = parse_json_object_v1(raw)
        op = value.get("op")
        if type(op) is not int:
            raise DiscordGatewayProtocolError("Gateway opcode is malformed")
        if op == 10:
            hello = value.get("d")
            if self._phase != "hello" or type(hello) is not dict:
                raise DiscordGatewayProtocolError("Gateway HELLO is out of sequence")
            interval = hello.get("heartbeat_interval")
            if type(interval) is not int or interval <= 0:
                raise DiscordGatewayProtocolError("Gateway heartbeat interval is invalid")
            self._interval = interval / 1000
            self._next_heartbeat = now + self._interval * self._jitter
            if self._cursor is not None:
                self._send(
                    6,
                    {
                        "token": self._token.get_secret_value(),
                        "session_id": self._cursor.session_id,
                        "seq": self._cursor.sequence,
                    },
                    now=now,
                )
                self._phase = "resuming"
            else:
                if self._remaining <= 0 or now < self._next_identify:
                    self._phase = "failed"
                    self._close(1000)
                    raise DiscordGatewayProtocolError(
                        "Gateway IDENTIFY allowance or concurrency is unavailable"
                    )
                self._remaining -= 1
                self._next_identify = now + 5
                self._send(
                    2,
                    {
                        "token": self._token.get_secret_value(),
                        "intents": sum(
                            1 << _INTENTS[name] for name in self.selection.authority.granted_intents
                        ),
                        "properties": {"os": "linux", "browser": "fyralis", "device": "fyralis"},
                    },
                    now=now,
                )
                self._phase = "identifying"
            return "hello"
        if op == 11:
            if not self._awaiting_ack:
                raise DiscordGatewayProtocolError("Gateway heartbeat ACK has no pending heartbeat")
            self._awaiting_ack = False
            return "heartbeat_ack"
        if op == 1:
            if self._interval is None:
                raise DiscordGatewayProtocolError("Gateway requested heartbeat before HELLO")
            self._heartbeat(now)
            return "heartbeat_requested"
        if op == 7:
            self._request_reconnect(now, resume=self._cursor is not None, delay=0)
        if op == 9:
            resumable = value.get("d")
            if type(resumable) is not bool:
                raise DiscordGatewayProtocolError(
                    "Gateway invalid-session disposition is malformed"
                )
            self._request_reconnect(
                now,
                resume=resumable and self._cursor is not None,
                delay=min(30.0, 2.0**self._reconnects),
            )
        if op != 0:
            raise DiscordGatewayProtocolError("Gateway opcode is outside the managed protocol")
        return self._dispatch(raw, value, observed_at=observed_at, now=now)

    def _ready(self, data: dict[str, object]) -> None:
        authority = self.selection.authority
        user, application, guilds = data.get("user"), data.get("application"), data.get("guilds")
        # READY is provider session metadata. Additive fields are opaque custody,
        # never authority or work items; only the known fields below grant a session.
        if (
            type(user) is not dict
            or user.get("id") != authority.bot_user_id
            or user.get("bot") is not True
            or type(application) is not dict
            or application.get("id") != authority.application_id
            or type(guilds) is not list
            or not all(
                type(guild) is dict and set(guild) <= {"id", "unavailable"} for guild in guilds
            )
            or not any(guild.get("id") == authority.guild_id for guild in guilds)
            or data.get("v") != 10
        ):
            raise SourceAuthenticationError(
                "Gateway READY differs from reviewed application, bot or guild"
            )
        flags = application.get("flags_new", application.get("flags"))
        if type(flags) is str and flags.isascii() and flags.isdigit():
            flags = int(flags)
        if (
            type(flags) is not int
            or flags < 0
            or any(
                not flags & bit
                for name, bit in _PRIVILEGED_FLAGS.items()
                if name in authority.granted_intents
            )
        ):
            raise SourceAuthenticationError("Gateway READY lacks reviewed privileged intent access")
        session_id, resume_url = data.get("session_id"), data.get("resume_gateway_url")
        if type(session_id) is not str or type(resume_url) is not str:
            raise DiscordGatewayProtocolError("Gateway READY session identity is malformed")
        DiscordGatewayCursorV1(session_id=session_id, sequence=0, resume_gateway_url=resume_url)

    def _dispatch(
        self, raw: bytes, value: dict[str, object], *, observed_at: datetime, now: float
    ) -> str:
        event, sequence, data = value.get("t"), value.get("s"), value.get("d")
        if (
            type(event) is not str
            or type(sequence) is not int
            or sequence < 0
            or type(data) is not dict
        ):
            raise DiscordGatewayProtocolError("Gateway dispatch header is malformed")
        if self._sequence is not None and sequence <= self._sequence:
            if sequence == self._sequence and self._last_digest == hashlib.sha256(raw).hexdigest():
                return "replayed"
            raise DiscordGatewayProtocolError("Gateway sequence regressed or conflicted")
        if event == "READY":
            if self._phase != "identifying":
                raise DiscordGatewayProtocolError("Gateway READY has no new identification")
            try:
                self._ready(data)
            except Exception:
                self._phase = "failed"
                self._close(1000)
                raise
        elif self._phase not in {"active", "resuming"}:
            raise DiscordGatewayProtocolError("Gateway dispatch arrived before authentication")
        elif event == "RESUMED":
            if self._phase != "resuming" or self._cursor is None or not set(data) <= {"_trace"}:
                raise DiscordGatewayProtocolError("Gateway RESUMED has no reviewed session")
        elif (
            event not in _MESSAGE_EVENTS
            or data.get("guild_id") != self.selection.authority.guild_id
            or data.get("channel_id") not in self.selection.selected_channel_ids
        ):
            self._assert_current()
            proof = discord_gateway_authority_fence_v1(
                self.selection, event, data, raw, observed_at=observed_at, sequence=sequence
            )
            if proof is not None:
                self._phase = "failed"
                self._cursor = None
                self._close(1000)
                raise DiscordGatewayAuthorityChanged(proof)
            self._sequence, self._last_digest = sequence, None
            if self._cursor is not None:
                self._cursor = self._cursor.model_copy(update={"sequence": sequence})
            self.filtered_count += 1
            if event not in _MESSAGE_EVENTS:
                self.unsupported_count += 1
            return "filtered"
        self._pending = _PendingDispatch(raw, observed_at, event, sequence, self._cursor)
        self._commit_pending(now=now)
        return "captured"

    def _commit_pending(self, *, now: float) -> None:
        self._assert_current()
        if self._phase in {"failed", "stopped"}:
            raise SourceAuthenticationError("Gateway pending capture is fenced by session state")
        pending = self._pending
        if pending is None:
            raise DiscordGatewayProtocolError("Gateway has no original pending dispatch")
        try:
            result = self._capture(pending.raw, pending.observed_at, pending.prior_cursor)
            self._assert_current()
            if result.next_cursor is None or result.next_cursor.sequence != pending.sequence:
                raise DiscordGatewayProtocolError("Gateway capture cursor differs from dispatch")
            if (
                result.sequence != pending.sequence
                or result.event_type != pending.event_type
                or result.custody.page_digest != hashlib.sha256(pending.raw).hexdigest()
                or any(
                    getattr(result.custody, name) != getattr(self.selection.authority, name)
                    for name in (
                        "tenant_id",
                        "source_instance_id",
                        "connector_installation_id",
                        "installation_generation",
                    )
                )
            ):
                raise DiscordGatewayProtocolError(
                    "Gateway capture differs from exact source dispatch"
                )
        except SourceAuthenticationError:
            self._phase = "failed"
            self._close(1000)
            raise
        except Exception:
            self._reconnect(
                now, resume=self._cursor is not None, delay=min(30.0, 2.0**self._reconnects)
            )
            raise
        self._pending = None
        if pending.event_type == "READY":
            self._invalidated = False
        if not self._invalidated:
            self._cursor = result.next_cursor
            self._sequence = pending.sequence
            self._last_digest = hashlib.sha256(pending.raw).hexdigest()
        if pending.event_type in {"READY", "RESUMED"}:
            self._invalidated = False
            if self._socket is not None:
                self._phase = "active"

    def replay_pending(self, *, now: float) -> None:
        self._clock(now)
        self._commit_pending(now=now)

    def on_close(self, code: int, *, now: float) -> None:
        self._clock(now)
        if self._phase in {"failed", "stopped"}:
            return
        if code in _FATAL_CLOSES:
            self._phase = "failed"
            self._cursor, self._sequence = None, None
            self._close(1000)
            raise SourceAuthenticationError(
                "Gateway close requires reviewed credential or intent correction"
            )
        self._request_reconnect(
            now,
            resume=code not in {1000, 1001, 4007, 4009} and self._cursor is not None,
            delay=5.0 if code == 4008 else min(30.0, 2.0**self._reconnects),
        )

    def stop(self, *, close_code: Literal[1000, 4000] = 1000) -> None:
        self._phase = "stopped"
        self._cursor = None
        self._close(close_code)
