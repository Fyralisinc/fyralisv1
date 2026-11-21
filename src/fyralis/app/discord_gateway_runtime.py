"""Leased Gateway session and selected-frame recovery, without a network opener.

The existing acquisition cursor stores the last confirmed session. An immutable
slot envelope precedes rawV3 preparation, preserving selected bytes and their
original clock even when a process dies before the attempt exists. Unknown
session gaps require reconciliation; this module does not claim lossless replay.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal, Protocol

from pydantic import SecretStr

from fyralis.app.discord_gateway_core import (
    DiscordGatewayCoreV1,
    DiscordGatewayReconnectRequired,
    DiscordGatewayResumeV1,
    DiscordGatewayRetryEpisodeExhausted,
    DiscordGatewaySocketV1,
)
from fyralis.app.discord_gateway_transport import (
    DiscordGatewayTransportClosed,
    DiscordGatewayTransportUnavailable,
)
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.source_activation_discord import (
    _CurrentBroker,
    _CurrentObjects,
    discord_acquisition_installation_v1,
)
from fyralis.connectors.discord import DiscordGatewayCursorV1, DiscordGatewayIngestionV1
from fyralis.connectors.discord.parsing import parse_gateway_dispatch_v1, parse_json_object_v1
from fyralis.connectors.http import (
    SourceAuthenticationError,
    SourceHttpUnavailable,
    SourceMalformedResponse,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionLeaseV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    PostgresAcquisitionState,
    RawBroker,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawObjectMissing,
    RawObjectReader,
    RawObjectStore,
    capture_and_advance_raw_page_v3,
    raw_object_key_v3,
)
from fyralis.foundation import Contract


class DiscordGatewayReconciliationRequired(SourceMalformedResponse):
    """Session continuity is unknown; reviewed bounded reconciliation is needed."""


class DiscordGatewayRetryLater(SourceHttpUnavailable):
    """A durable retry window is exhausted; retry automatically after its deadline."""


class _StopRequested(SourceHttpUnavailable):
    pass


class DiscordGatewayInterruptibleSocketV1(DiscordGatewaySocketV1, Protocol):
    def interrupt(self) -> None: ...


class _Position(Contract):
    version: Literal["discord-managed-gateway-position-v1"] = "discord-managed-gateway-position-v1"
    selection_digest: str
    cursor: DiscordGatewayCursorV1
    last_dispatch_digest: str


DiscordGatewayPositionV1 = _Position


def discord_gateway_selection_digest_v1(selection: CurrentDiscordSelectionV1) -> str:
    return hashlib.sha256(
        (
            selection.authority.model_dump_json() + json.dumps(selection.selected_channel_ids)
        ).encode()
    ).hexdigest()


class DiscordGatewaySealedDispatchV1(Contract):
    version: Literal["discord-managed-gateway-seal-v1"] = "discord-managed-gateway-seal-v1"
    selection_digest: str
    cursor_version: int
    command: RawCaptureCommandV3
    prior_cursor: DiscordGatewayCursorV1 | None
    next_cursor: DiscordGatewayCursorV1
    event_type: str
    body_base64: str
    body_digest: str

    def body(self) -> bytes:
        try:
            raw = base64.b64decode(self.body_base64, validate=True)
        except ValueError:
            raise SourceMalformedResponse("Gateway sealed encoding is invalid") from None
        if hashlib.sha256(raw).hexdigest() != self.body_digest:
            raise SourceMalformedResponse("Gateway sealed digest differs from bytes")
        return raw


@dataclass
class _Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str = field(init=False)

    def __post_init__(self) -> None:
        self.raw_digest = hashlib.sha256(self.raw_response).hexdigest()


class _Socket:
    def __init__(self, runtime: DiscordGatewayRuntimeV1, socket: DiscordGatewaySocketV1):
        self.runtime, self.socket = runtime, socket

    def send(self, payload: bytes) -> None:
        self.runtime._assert_current()
        operation = json.loads(payload)["op"]
        if operation == 6:
            self.runtime._reserve_resume()
        if operation == 2:
            # A failed send may have reached Discord. Never silently identify again.
            if self.runtime._read(self.runtime._start_key()) is not None:
                raise DiscordGatewayReconciliationRequired(
                    "Gateway identification outcome needs bounded reconciliation"
                )
            self.runtime._put(self.runtime._start_key(), self.runtime.selection_digest.encode())
        self.runtime._assert_current()
        self.socket.send(payload)

    def close(self, code: int) -> None:
        self.socket.close(code)


class DiscordGatewayRuntimeV1:
    """One guild LIVE lease; callers drive the bounded transport and clock.

    resolve_token MUST use the existing generation-bound durable projection
    resolver. Revalidation before every send/seal/publish/checkpoint fences an
    old mount after credential replacement. No credential is persisted here.
    """

    def __init__(
        self,
        *,
        state: PostgresAcquisitionState,
        selection: CurrentDiscordSelectionV1,
        load_current: Callable[[], CurrentDiscordSelectionV1 | None],
        resolve_token: Callable[[CurrentDiscordSelectionV1], SecretStr],
        credential_reference: str,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        owner_id: str,
        approved_privileged_intents: frozenset[str],
        remaining_session_starts: int,
        clock: Callable[[], datetime],
        maximum_concurrent_leases: Literal[1, 2] = 1,
        heartbeat_jitter: Callable[[], float] = random.random,
        gateway_url: str = "wss://gateway.discord.gg/",
        session_start_reset_after_seconds: float = 30,
        lease_ttl: timedelta = timedelta(minutes=1),
    ) -> None:
        self.state, self.selection, self.load_current = state, selection, load_current
        self.resolve_token, self.objects, self.reader, self.broker = (
            resolve_token,
            objects,
            reader,
            broker,
        )
        self.owner_id, self.lease_ttl = owner_id, lease_ttl
        self.approved_privileged_intents = approved_privileged_intents
        self.remaining_session_starts = remaining_session_starts
        self.clock = clock
        self.heartbeat_jitter = heartbeat_jitter
        self.gateway_url = DiscordGatewayCoreV1._url(gateway_url)
        self.session_start_reset_after_seconds = session_start_reset_after_seconds
        self.installation = discord_acquisition_installation_v1(
            selection,
            credential_reference=credential_reference,
            maximum_concurrent_leases=maximum_concurrent_leases,
        )
        self.resource = AcquisitionResourceV1(
            tenant_id=self.installation.tenant_id,
            source_instance_id=self.installation.source_instance_id,
            connector_installation_id=self.installation.connector_installation_id,
            installation_generation=self.installation.installation_generation,
            resource_id=f"discord-gateway-guild:{selection.authority.guild_id}",
            lane=AcquisitionLaneV1.LIVE,
        )
        self.selection_digest = discord_gateway_selection_digest_v1(selection)
        self.lease: AcquisitionLeaseV1 | None = None
        self.core: DiscordGatewayCoreV1 | None = None
        self._token: SecretStr | None = None
        self._now: datetime | None = None
        self._inflight: DiscordGatewaySealedDispatchV1 | None = None
        self._transport: DiscordGatewayInterruptibleSocketV1 | None = None
        self._deadline_closed = threading.Event()
        self.stop_requested: Callable[[], bool] = lambda: False

    def _check_stop(self) -> None:
        if self.stop_requested():
            raise _StopRequested("Discord managed owner is stopping")

    def _assert_current(self) -> None:
        try:
            self._check_stop()
            if self.load_current() != self.selection:
                raise SourceAuthenticationError("Gateway current reviewed selection changed")
            self._check_stop()
            token = self.resolve_token(self.selection)
            self._check_stop()
            if self._token is not None and token != self._token:
                raise SourceAuthenticationError("Gateway credential projection changed")
            if self.lease is not None:
                assert self._now is not None
                self.state.assert_lease(self.installation, self.lease, now=self._authority_now())
        except _StopRequested:
            raise
        except Exception:
            if self.core is not None:
                self.core.stop()
            raise

    def _authority_now(self) -> datetime:
        assert self._now is not None
        actual = self.clock()
        if actual.tzinfo is None:
            raise ValueError("Gateway authority clock must be timezone-aware")
        return max(actual, self._now)

    def _current(self) -> CurrentDiscordSelectionV1:
        self._assert_current()
        return self.selection

    def _command(self, capture_id: str, captured_at: datetime, kind: str) -> RawCaptureCommandV3:
        return RawCaptureCommandV3(
            tenant_id=self.installation.tenant_id,
            source_instance_id=self.installation.source_instance_id,
            connector_installation_id=self.installation.connector_installation_id,
            installation_generation=self.installation.installation_generation,
            capture_id=capture_id,
            captured_at=captured_at,
            ingress_kind="discord_gateway",
            resource_kind=kind,
            resource_id=self.resource.resource_id,
            stream_name="fyralis.v1.raw.discord",
        )

    def _key(self, suffix: str) -> str:
        assert self._now is not None
        capture_id = hashlib.sha256(f"{self.selection_digest}/{suffix}".encode()).hexdigest()[:32]
        return raw_object_key_v3(self._command(capture_id, self._now, "gateway_session_context"))

    def _start_key(self) -> str:
        return self._key("identify-intention")

    def _reserve_resume(self) -> None:
        self._reserve_attempt("resume")

    def _reserve_attempt(self, kind: str) -> None:
        # The same lease serializes these immutable reservations. Three failed
        # Resume transmissions remain three after process replacement within the
        # same bounded window. Transient exhaustion automatically ages out.
        window = int(self._authority_now().timestamp()) // 30
        for attempt in range(min(3, self.selection.authority.limits.maximum_calls)):
            key = self._key(f"{kind}/{window}/{attempt}")
            if self._read(key) is None:
                self._put(key, self.selection_digest.encode())
                return
        raise DiscordGatewayRetryLater(
            "Gateway durable connection or Resume retry window exhausted",
            retry_after_seconds=self.retry_after_seconds(),
        )

    def retry_after_seconds(self) -> float:
        return 30 - self._authority_now().timestamp() % 30

    def before_dial(self, *, now: datetime) -> None:
        """Fence and reserve a bounded connection attempt before any network effect."""
        self._now = now
        self._assert_current()
        self._reserve_attempt("dial")

    def _mark_gap(self, reason: bytes) -> None:
        key = self._key("reconciliation-required")
        if self._read(key) is None:
            self._put(key, reason)

    def _read(self, key: str) -> bytes | None:
        self._assert_current()
        try:
            return self.reader.read(key)
        except (KeyError, RawObjectMissing):
            return None

    def _put(self, key: str, raw: bytes) -> None:
        self._assert_current()
        digest = hashlib.sha256(raw).hexdigest()
        receipt = self.objects.put_if_absent(key, raw, digest)
        if (receipt.object_key, receipt.content_digest, receipt.content_length) != (
            key,
            digest,
            len(raw),
        ):
            raise SourceMalformedResponse("Gateway seal receipt differs from original bytes")

    def start(self, *, now: datetime) -> DiscordGatewayCoreV1:
        if self.core is not None or self.lease is not None:
            raise ValueError("Gateway runtime has already acquired ownership")
        if now.tzinfo is None:
            raise ValueError("Gateway runtime needs an aware clock")
        self._now = now
        self._assert_current()
        self._token = self.resolve_token(self.selection)
        self.state.register_resource(self.resource, now=now)
        try:
            self.lease = self.state.acquire_next_lease(
                self.installation,
                owner_id=self.owner_id,
                now=now,
                ttl=self.lease_ttl,
                resource_id=self.resource.resource_id,
            )
        except AcquisitionStateConflict as error:
            if str(error) in {
                "no acquisition resource is currently eligible",
                "installation lease concurrency limit reached",
            }:
                raise SourceHttpUnavailable(
                    "Discord guild owner or acquisition slot is busy", retry_after_seconds=1
                ) from error
            raise
        return self._restore_core()

    def _restore_core(self) -> DiscordGatewayCoreV1:
        position = self.state.cursor(self.installation, self.resource)
        pending = self._read(self._key(f"slot/{position.cursor_version}"))
        if pending is not None:
            self._complete(DiscordGatewaySealedDispatchV1.model_validate_json(pending, strict=True))
            position = self.state.cursor(self.installation, self.resource)
        if self._read(self._key("reconciliation-required")) is not None:
            raise DiscordGatewayReconciliationRequired(
                "Gateway session gap requires reconciliation"
            )
        resume = None
        if position.cursor_value is not None:
            saved = _Position.model_validate_json(position.cursor_value, strict=True)
            if saved.selection_digest != self.selection_digest:
                raise SourceAuthenticationError("Gateway session belongs to another selection")
            resume = DiscordGatewayResumeV1(
                self.selection, saved.cursor, saved.last_dispatch_digest
            )
        elif self._read(self._start_key()) is not None:
            raise DiscordGatewayReconciliationRequired(
                "Gateway process lost an unconfirmed initial session"
            )
        assert self._token is not None
        self.core = DiscordGatewayCoreV1(
            selection=self.selection,
            load_current=self._current,
            token=self._token,
            capture_dispatch=self._capture,
            remaining_session_starts=self.remaining_session_starts,
            approved_privileged_intents=self.approved_privileged_intents,
            maximum_reconnects=min(3, self.selection.authority.limits.maximum_calls),
            jitter=self.heartbeat_jitter(),
            initial_url=self.gateway_url,
            resume=resume,
        )
        return self.core

    def recover(self, *, now: datetime) -> DiscordGatewayCoreV1:
        """Replay the exact original selected envelope, then restore durable Resume."""
        self._now = now
        self._assert_current()
        if self._inflight is not None:
            self._reserve_attempt("custody-replay")
            envelope = self._inflight
            self._put(
                self._key(f"slot/{envelope.cursor_version}"), envelope.model_dump_json().encode()
            )
            self._complete(envelope)
            self._inflight = None
        self.core = None
        return self._restore_core()

    @property
    def has_pending_custody(self) -> bool:
        return self._inflight is not None

    def _capture(
        self, raw: bytes, observed_at: datetime, prior: DiscordGatewayCursorV1 | None
    ) -> DiscordGatewayIngestionV1:
        self._assert_current()
        value = parse_json_object_v1(raw)
        data = value["d"]
        assert type(data) is dict
        sequence, event = value["s"], value["t"]
        assert type(sequence) is int and type(event) is str
        if event == "READY":
            next_cursor = DiscordGatewayCursorV1.model_validate(
                {
                    "session_id": data["session_id"],
                    "sequence": sequence,
                    "resume_gateway_url": data["resume_gateway_url"],
                },
                strict=True,
            )
        else:
            if prior is None:
                raise SourceMalformedResponse("Gateway selected dispatch has no session")
            next_cursor = prior.model_copy(update={"sequence": sequence})
        position = self.state.cursor(self.installation, self.resource)
        capture_id = hashlib.sha256(
            f"{self.selection_digest}/{next_cursor.session_id}/{sequence}".encode()
        ).hexdigest()[:32]
        envelope = DiscordGatewaySealedDispatchV1(
            selection_digest=self.selection_digest,
            cursor_version=position.cursor_version,
            command=self._command(capture_id, observed_at, "discord_gateway_dispatch"),
            prior_cursor=prior,
            next_cursor=next_cursor,
            event_type=event,
            body_base64=base64.b64encode(raw).decode("ascii"),
            body_digest=hashlib.sha256(raw).hexdigest(),
        )
        self._inflight = envelope
        key = self._key(f"slot/{position.cursor_version}")
        self._put(key, envelope.model_dump_json().encode())
        result = self._complete(envelope)
        self._inflight = None
        return result

    def _complete(self, envelope: DiscordGatewaySealedDispatchV1) -> DiscordGatewayIngestionV1:
        self._assert_current()
        assert self.lease is not None and self._now is not None
        position = self.state.cursor(self.installation, self.resource)
        if (
            envelope.selection_digest != self.selection_digest
            or envelope.cursor_version != position.cursor_version
            or envelope.command
            != self._command(
                envelope.command.capture_id,
                envelope.command.captured_at,
                "discord_gateway_dispatch",
            )
        ):
            raise SourceAuthenticationError("Gateway sealed source or checkpoint changed")
        raw = envelope.body()
        if len(raw) > self.selection.authority.limits.maximum_response_bytes:
            raise SourceMalformedResponse("Gateway sealed frame exceeds reviewed byte bound")
        value = parse_json_object_v1(raw)
        data = value.get("d")
        if type(data) is not dict:
            raise SourceMalformedResponse("Gateway sealed dispatch data is invalid")
        event = value.get("t")
        if event == "READY":
            application, user = data.get("application"), data.get("user")
            if (
                type(application) is not dict
                or application.get("id") != self.selection.authority.application_id
                or type(user) is not dict
                or user.get("id") != self.selection.authority.bot_user_id
                or user.get("bot") is not True
                or envelope.prior_cursor is not None
                or position.cursor_value is not None
            ):
                raise SourceAuthenticationError("Gateway sealed READY identity changed")
            expected_cursor = DiscordGatewayCursorV1.model_validate(
                {
                    "session_id": data.get("session_id"),
                    "sequence": value.get("s"),
                    "resume_gateway_url": data.get("resume_gateway_url"),
                },
                strict=True,
            )
        elif event == "RESUMED":
            if envelope.prior_cursor is None:
                raise SourceAuthenticationError("Gateway sealed resume has no prior session")
        else:
            self.selection.require_channel(
                guild_id=str(data.get("guild_id")), channel_id=str(data.get("channel_id"))
            )
        if event != "READY":
            if envelope.prior_cursor is None or position.cursor_value is None:
                raise SourceMalformedResponse("Gateway sealed frame lost its original session")
            previous = _Position.model_validate_json(position.cursor_value, strict=True)
            if (
                envelope.prior_cursor.session_id != previous.cursor.session_id
                or envelope.prior_cursor.resume_gateway_url != previous.cursor.resume_gateway_url
                or envelope.prior_cursor.sequence < previous.cursor.sequence
                or envelope.next_cursor.sequence <= envelope.prior_cursor.sequence
            ):
                raise SourceMalformedResponse("Gateway sealed prior session or sequence changed")
            expected_cursor = envelope.prior_cursor.model_copy(update={"sequence": value.get("s")})
        if envelope.next_cursor != expected_cursor:
            raise SourceMalformedResponse("Gateway sealed next session changed")
        event_type, sequence, record, _ = parse_gateway_dispatch_v1(
            raw, self.selection.authority, observed_at=envelope.command.captured_at
        )
        if event_type != envelope.event_type or sequence != envelope.next_cursor.sequence:
            raise SourceMalformedResponse("Gateway sealed sequence differs from checkpoint")
        expected_id = hashlib.sha256(
            f"{self.selection_digest}/{envelope.next_cursor.session_id}/{sequence}".encode()
        ).hexdigest()[:32]
        if envelope.command.capture_id != expected_id:
            raise SourceMalformedResponse("Gateway deterministic capture identity changed")
        saved = _Position(
            selection_digest=self.selection_digest,
            cursor=envelope.next_cursor,
            last_dispatch_digest=envelope.body_digest,
        )

        def after_stage(stage: str) -> None:
            self._assert_current()
            if stage == "receipt_persisted" and envelope.event_type == "MESSAGE_UPDATE":
                from fyralis.app.discord_gateway_hydration_runtime import (
                    register_discord_hydration_target_v1,
                )

                register_discord_hydration_target_v1(
                    self.state,
                    self.installation,
                    self.selection,
                    envelope.command,
                    raw,
                    now=self._authority_now(),
                )
                self._assert_current()

        result = capture_and_advance_raw_page_v3(
            self.state,
            self.installation,
            self.lease,
            envelope.command,
            _Page(self.installation.installation_generation, raw),
            cursor_after=saved.model_dump_json(),
            cycle_complete=False,
            next_eligible_at=envelope.command.captured_at,
            objects=_CurrentObjects(self.objects, self._assert_current),
            broker=_CurrentBroker(self.broker, self._assert_current),
            now=self._authority_now(),
            after_stage=after_stage,
        )
        if not isinstance(result.receipt, RawCustodyReceiptV3):
            raise SourceMalformedResponse("Gateway custody returned another wire version")
        return DiscordGatewayIngestionV1(
            event_type=event_type,
            sequence=sequence,
            record=record,
            custody=result.receipt,
            next_cursor=envelope.next_cursor,
        )

    def attach(
        self, socket: DiscordGatewayInterruptibleSocketV1, *, now: datetime, monotonic: float
    ) -> None:
        self._now = now
        self._assert_current()
        assert self.core is not None
        self._transport = socket
        self._deadline_closed.clear()
        self.core.attach(_Socket(self, socket), now=monotonic)

    def receive(self, raw: bytes, *, now: datetime, monotonic: float) -> str:
        self._now = now
        assert self.core is not None
        if len(raw) > self.selection.authority.limits.maximum_response_bytes:
            raise SourceMalformedResponse("Gateway frame exceeds reviewed byte bound")
        value = parse_json_object_v1(raw)
        if value.get("op") == 9 and value.get("d") is False:
            self._mark_gap(b"invalid-session")
            self.core.stop()
            raise DiscordGatewayReconciliationRequired(
                "Gateway invalid session needs reconciliation"
            )
        timer = None
        started = time.monotonic()
        if value.get("op") == 0 and self._transport is not None:
            delay = max(0.001, self.core.next_heartbeat_at - monotonic)
            if math.isfinite(delay):
                transport = self._transport

                def expire() -> None:
                    self._deadline_closed.set()
                    transport.interrupt()

                timer = threading.Timer(delay, expire)
                timer.daemon = True
                timer.start()
        try:
            self._assert_current()
            result = self.core.receive(raw, now=monotonic, observed_at=now)
        finally:
            if timer is not None:
                timer.cancel()
                timer.join()
        if self._deadline_closed.is_set():
            self.core.on_close(4000, now=monotonic + time.monotonic() - started)
        return result

    def tick(self, *, now: datetime, monotonic: float) -> bool:
        self._now = now
        self._assert_current()
        assert self.core is not None and self.lease is not None
        self.lease = self.state.renew_lease(
            self.installation, self.lease, now=now, ttl=self.lease_ttl
        )
        return self.core.tick(now=monotonic)

    def on_close(self, code: int, *, now: datetime, monotonic: float) -> None:
        self._now = now
        self._assert_current()
        assert self.core is not None
        if code in {1000, 1001, 4007, 4009}:
            self._mark_gap(b"non-resumable-session")
            self.core.stop()
            raise DiscordGatewayReconciliationRequired("Gateway resume gap needs reconciliation")
        try:
            self.core.on_close(code, now=monotonic)
        except SourceAuthenticationError:
            self._mark_gap(b"terminal-provider-authentication")
            raise

    def close(self, *, now: datetime) -> None:
        self._now = now
        if self.core is not None and self.core.phase not in {"failed", "stopped"}:
            # A planned process shutdown preserves Discord's resumable session.
            # Revocation/fatal paths already used their terminal close above.
            self.core.stop(close_code=4000)
        if self.lease is not None:
            self.state.release_lease(self.installation, self.lease, now=now)
            self.lease = None


class DiscordGatewayDuplexV1(DiscordGatewayInterruptibleSocketV1, Protocol):
    def recv(self, timeout_seconds: float) -> bytes | None: ...


class DiscordGatewayManagedLoopV1:
    """One bounded Gateway thread, independent of the REST/source poll caller.

    The caller supplies the reviewed runtime and bounded concrete dialer. Thread
    construction is inert; start() is the explicit outbound activation boundary.
    A current-selection/credential failure stops this owner. A supervisor must
    review/load the next generation before constructing a replacement.
    """

    def __init__(
        self,
        *,
        runtime: DiscordGatewayRuntimeV1,
        dial: Callable[[str], DiscordGatewayDuplexV1],
        now: Callable[[], datetime],
        monotonic: Callable[[], float] = time.monotonic,
        receive_timeout_seconds: float = 0.25,
        on_failure: Callable[[Exception], None] | None = None,
    ) -> None:
        if runtime.installation.max_concurrent_leases != 2:
            raise ValueError("Managed Gateway loop requires a reviewed two-slot generation")
        if (
            isinstance(receive_timeout_seconds, bool)
            or not math.isfinite(receive_timeout_seconds)
            or not 0 < receive_timeout_seconds <= 1
        ):
            raise ValueError("Gateway receive must use a bounded heartbeat poll interval")
        self.runtime, self.dial, self.now, self.monotonic = runtime, dial, now, monotonic
        self.receive_timeout_seconds = receive_timeout_seconds
        self.on_failure = on_failure
        self._stop = threading.Event()
        self.runtime.stop_requested = self._stop.is_set
        self._thread: threading.Thread | None = None
        self._socket: DiscordGatewayDuplexV1 | None = None
        self.failure: Exception | None = None
        self.notification_failure: Exception | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self._thread is not None:
            raise ValueError("Gateway loop cannot start twice")
        self._thread = threading.Thread(
            target=self._run, name="fyralis-discord-gateway", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        try:
            core = self.runtime.start(now=self.now())
            if core.remaining_session_starts == 0 and core.resume_state is None:
                raise DiscordGatewayRetryLater(
                    "Discord provider session-start allowance is unavailable",
                    retry_after_seconds=max(1, self.runtime.session_start_reset_after_seconds),
                )
            recover_after = None
            while not self._stop.is_set():
                try:
                    if recover_after is not None:
                        delay = recover_after - self.monotonic()
                        if delay > 0:
                            self._stop.wait(min(delay, self.receive_timeout_seconds))
                            self.runtime.tick(now=self.now(), monotonic=self.monotonic())
                            continue
                        core = self.runtime.recover(now=self.now())
                        recover_after = None
                    if core.phase in {"new", "reconnect"}:
                        self._socket = None
                        delay = core.retry_at - self.monotonic()
                        if delay > 0:
                            self._stop.wait(min(delay, self.receive_timeout_seconds))
                            # Retry waits also revalidate/renew the existing lease.
                            self.runtime.tick(now=self.now(), monotonic=self.monotonic())
                            continue
                        if self.runtime.has_pending_custody:
                            core = self.runtime.recover(now=self.now())
                        self.runtime.before_dial(now=self.now())
                        socket = self.dial(core.connection_url)
                        self._socket = socket
                        self.runtime.attach(socket, now=self.now(), monotonic=self.monotonic())
                    if core.phase in {"failed", "stopped"}:
                        break
                    assert self._socket is not None
                    raw = self._socket.recv(self.receive_timeout_seconds)
                    if self._stop.is_set():
                        break
                    if raw is not None:
                        self.runtime.receive(raw, now=self.now(), monotonic=self.monotonic())
                    # Drain an already available ACK before deciding it missed
                    # the next heartbeat deadline. Custody of the previous frame
                    # may have consumed time while this ACK waited in the socket.
                    self.runtime.tick(now=self.now(), monotonic=self.monotonic())
                except DiscordGatewayTransportClosed as error:
                    if self._stop.is_set():
                        break
                    retry_delay = self._schedule_closed(error.close_code)
                    if retry_delay is not None:
                        recover_after = self.monotonic() + retry_delay
                except DiscordGatewayTransportUnavailable:
                    if self._stop.is_set():
                        break
                    retry_delay = self._schedule_closed(4000)
                    if retry_delay is not None:
                        recover_after = self.monotonic() + retry_delay
                except DiscordGatewayRetryEpisodeExhausted:
                    recover_after = self.monotonic() + self.runtime.retry_after_seconds()
                except SourceHttpUnavailable as error:
                    if self._stop.is_set():
                        break
                    budget = (
                        error if isinstance(error, DiscordGatewayRetryLater) else error.__cause__
                    )
                    if isinstance(budget, DiscordGatewayRetryLater):
                        recover_after = self.monotonic() + budget.retry_after_seconds
                    elif self.runtime.has_pending_custody:
                        recover_after = self.monotonic() + max(1, error.retry_after_seconds)
                    elif core.phase != "reconnect":
                        raise
        except Exception as error:
            if not self._stop.is_set():
                self.failure = error
            if self.on_failure is not None and not self._stop.is_set():
                try:
                    self.on_failure(error)
                except Exception as notification_error:
                    self.notification_failure = notification_error
        finally:
            try:
                self.runtime.close(now=self.now())
            except Exception as error:
                if self.failure is None:
                    self.failure = error

    def _schedule_closed(self, code: int) -> float | None:
        try:
            self.runtime.on_close(code, now=self.now(), monotonic=self.monotonic())
        except DiscordGatewayReconnectRequired:
            return None
        except DiscordGatewayRetryEpisodeExhausted:
            return self.runtime.retry_after_seconds()
        return None

    def stop(self, *, timeout_seconds: float = 2) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not math.isfinite(timeout_seconds)
            or not 0 < timeout_seconds <= 30
        ):
            raise ValueError("Gateway shutdown must have a finite deadline")
        self._stop.set()
        if self._socket is not None and self.running:
            self._socket.interrupt()
        if self._thread is not None:
            self._thread.join(timeout_seconds)
            if self._thread.is_alive():
                raise SourceHttpUnavailable("Gateway shutdown has not reached its lease fence")
