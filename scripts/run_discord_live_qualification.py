from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import stat
import sys
import tempfile
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import ValidationError
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from fyralis.connectors.discord import (
    DISCORD_API_BASE,
    DiscordGatewayCursorV1,
    DiscordLiveQualificationConfigV1,
    DiscordLiveQualificationReceiptV1,
    DiscordNativeClientV1,
    DiscordNativeExchangeV1,
    DiscordNativeIngestionError,
    DiscordNativeRequestV1,
    build_discord_native_connector_v1,
    capture_discord_gateway_frame_v1,
    discord_identity_digest_v1,
    discord_qualification_profile_digest_v1,
)
from fyralis.connectors.runtime import (
    RawBrokerReceiptV1,
    RawCustodyConflict,
    RawObjectReceiptV3,
)

_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
_INTENT_BITS = {
    "GUILDS": 1 << 0,
    "GUILD_MEMBERS": 1 << 1,
    "GUILD_MODERATION": 1 << 2,
    "GUILD_EXPRESSIONS": 1 << 3,
    "GUILD_INTEGRATIONS": 1 << 4,
    "GUILD_WEBHOOKS": 1 << 5,
    "GUILD_INVITES": 1 << 6,
    "GUILD_VOICE_STATES": 1 << 7,
    "GUILD_MESSAGES": 1 << 9,
    "GUILD_MESSAGE_REACTIONS": 1 << 10,
    "GUILD_MESSAGE_TYPING": 1 << 11,
    "MESSAGE_CONTENT": 1 << 15,
    "GUILD_SCHEDULED_EVENTS": 1 << 16,
}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, read-only native Discord qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _atomic_write(path: Path, content: bytes, *, replace: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists() and not replace:
        if path.read_bytes() != content:
            raise ValueError("Discord qualification artifact contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _protected_configuration(
    path: Path,
) -> tuple[DiscordLiveQualificationConfigV1, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Discord qualification configuration is unavailable")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Discord qualification configuration must be outside the repository")
    if stat.S_IMODE(resolved.stat().st_mode) & 0o077:
        raise ValueError("Discord qualification configuration permissions are too broad")
    raw = resolved.read_bytes()
    try:
        configuration = DiscordLiveQualificationConfigV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Discord qualification configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Discord qualification configuration is disabled")
    return configuration, raw


def _external_directory(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Discord qualification output cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Discord qualification output must be outside the repository")
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if stat.S_IMODE(resolved.stat().st_mode) != 0o700:
        raise ValueError("Discord qualification output must use mode 0700")
    return resolved


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


_REST_PATHS = {
    "get_channel": ("/channels/{channel_id}", ()),
    "get_current_application": ("/oauth2/applications/@me", ()),
    "get_current_user": ("/users/@me", ()),
    "get_guild": ("/guilds/{guild_id}", ()),
    "get_guild_channels": ("/guilds/{guild_id}/channels", ()),
    "get_guild_roles": ("/guilds/{guild_id}/roles", ()),
    "list_guild_members": ("/guilds/{guild_id}/members", ("limit", "after")),
    "get_guild_scheduled_events": (
        "/guilds/{guild_id}/scheduled-events",
        ("with_user_count",),
    ),
    "list_active_guild_threads": ("/guilds/{guild_id}/threads/active", ()),
    "list_public_archived_threads": (
        "/channels/{channel_id}/threads/archived/public",
        ("limit", "before"),
    ),
    "list_private_archived_threads": (
        "/channels/{channel_id}/threads/archived/private",
        ("limit", "before"),
    ),
    "list_joined_private_archived_threads": (
        "/channels/{channel_id}/users/@me/threads/archived/private",
        ("limit", "before"),
    ),
    "list_thread_members": (
        "/channels/{channel_id}/thread-members",
        ("limit", "after", "with_member"),
    ),
    "get_channel_messages": ("/channels/{channel_id}/messages", ("limit", "before")),
    "get_guild_audit_log": ("/guilds/{guild_id}/audit-logs", ("limit", "before")),
}


class DiscordOfficialRestClientV1:
    """Finite GET-only official Discord REST transport; it cannot issue source writes."""

    def __init__(self, token: str, max_response_bytes: int) -> None:
        if not token:
            raise ValueError("Discord bot credential is unavailable")
        if max_response_bytes < 1:
            raise ValueError("Discord REST response bound is invalid")
        self._token = token
        self._max_response_bytes = max_response_bytes
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())
        self.rate_limit_evidence: list[dict[str, str | None]] = []

    def __repr__(self) -> str:
        return "DiscordOfficialRestClientV1(token=**********)"

    def execute(self, request: DiscordNativeRequestV1) -> DiscordNativeExchangeV1:
        specification = _REST_PATHS.get(request.operation)
        if specification is None:
            raise DiscordNativeIngestionError("Discord REST operation is outside read authority")
        template, query_names = specification
        arguments = dict(request.arguments)
        try:
            path = template.format(**arguments)
        except KeyError as error:
            raise DiscordNativeIngestionError("Discord REST operation omitted authority") from error
        query = {name: arguments[name] for name in query_names if name in arguments}
        suffix = f"?{urlencode(query)}" if query else ""
        provider_request = Request(
            f"{DISCORD_API_BASE}{path}{suffix}",
            method="GET",
            headers={
                "Authorization": f"Bot {self._token}",
                "User-Agent": "Fyralis-Discord-Qualification/1",
            },
        )
        try:
            with self._opener.open(provider_request, timeout=30) as response:
                body = response.read(self._max_response_bytes + 1)
                headers = response.headers
                status = response.status
        except HTTPError as error:
            body = error.read(self._max_response_bytes + 1)
            headers = error.headers
            status = error.code
        except (OSError, URLError) as error:
            raise DiscordNativeIngestionError("Discord REST transport failed") from error
        if len(body) > self._max_response_bytes:
            raise DiscordNativeIngestionError("Discord REST response byte ceiling exceeded")
        if any(name.lower().startswith("x-ratelimit-") for name in headers):
            bucket = headers.get("X-RateLimit-Bucket")
            self.rate_limit_evidence.append(
                {
                    "bucket_digest": None
                    if bucket is None
                    else hashlib.sha256(bucket.encode()).hexdigest(),
                    "global": headers.get("X-RateLimit-Global"),
                    "limit": headers.get("X-RateLimit-Limit"),
                    "remaining": headers.get("X-RateLimit-Remaining"),
                    "reset_after": headers.get("X-RateLimit-Reset-After"),
                    "scope": headers.get("X-RateLimit-Scope"),
                }
            )
        retry_after = None
        if status == 429:
            try:
                payload = json.loads(body)
                value = payload.get("retry_after") if type(payload) is dict else None
                if type(value) not in {int, float}:
                    raise ValueError("retry_after is not numeric")
                retry_after = float(cast(int | float, value))
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                raise DiscordNativeIngestionError("Discord rate response is malformed") from error
        return DiscordNativeExchangeV1(
            status_code=status,
            body=body,
            retry_after_seconds=retry_after,
        )


class _GatewayTransport(Protocol):
    def receive(self, timeout: float) -> bytes: ...
    def send_control(self, payload: bytes) -> None: ...
    def close(self) -> None: ...


class DiscordOfficialGatewayTransportV1:
    def __init__(self, url: str, max_response_bytes: int) -> None:
        if max_response_bytes < 1:
            raise ValueError("Discord Gateway frame bound is invalid")
        self._max_response_bytes = max_response_bytes
        try:
            self._connection = connect(
                url,
                open_timeout=30,
                close_timeout=10,
                max_size=max_response_bytes,
            )
        except WebSocketException as error:
            raise DiscordNativeIngestionError("Discord Gateway transport failed") from error

    def receive(self, timeout: float) -> bytes:
        try:
            value = self._connection.recv(timeout=timeout)
        except WebSocketException as error:
            raise DiscordNativeIngestionError("Discord Gateway transport failed") from error
        raw = value.encode() if type(value) is str else cast(bytes, value)
        if len(raw) > self._max_response_bytes:
            raise DiscordNativeIngestionError("Discord Gateway frame byte ceiling exceeded")
        return raw

    def send_control(self, payload: bytes) -> None:
        value = json.loads(payload)
        if type(value) is not dict or value.get("op") not in {1, 2, 6}:
            raise ValueError("Discord Gateway control is outside qualification authority")
        try:
            self._connection.send(payload.decode())
        except WebSocketException as error:
            raise DiscordNativeIngestionError("Discord Gateway transport failed") from error

    def close(self) -> None:
        self._connection.close()


class _FileRawObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def put_if_absent(self, key: str, content: bytes, content_digest: str) -> RawObjectReceiptV3:
        if not key.startswith("raw/v3/") or hashlib.sha256(content).hexdigest() != content_digest:
            raise RawCustodyConflict("Discord qualification raw object is invalid")
        path = self.root / key
        _atomic_write(path, content, replace=False)
        return RawObjectReceiptV3(
            object_key=key,
            content_digest=content_digest,
            content_length=len(content),
        )

    def object_digests(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                hashlib.sha256(path.read_bytes()).hexdigest()
                for path in self.root.glob("raw/v3/**/*")
                if path.is_file()
            )
        )


class _FileRawBroker:
    def __init__(self, root: Path, after_publish) -> None:  # type: ignore[no-untyped-def]
        self.root = root
        self.after_publish = after_publish

    def publish_confirmed(
        self,
        *,
        stream_name: str,
        message_key: str,
        message: bytes,
        partition_key: str | None = None,
    ) -> RawBrokerReceiptV1:
        del partition_key
        digest = hashlib.sha256(message).hexdigest()
        path = self.root / "broker" / f"{message_key}.json"
        receipt_path = self.root / "broker" / f"{message_key}.receipt.json"
        if receipt_path.exists():
            receipt = RawBrokerReceiptV1.model_validate_json(receipt_path.read_bytes(), strict=True)
            if path.read_bytes() != message or receipt.message_digest != digest:
                raise RawCustodyConflict("Discord qualification broker identity conflicted")
        else:
            offset = len(tuple((self.root / "broker").glob("*.receipt.json")))
            receipt = RawBrokerReceiptV1(
                stream_name=stream_name,
                partition=0,
                offset=offset,
                message_key=message_key,
                message_digest=digest,
            )
            _atomic_write(path, message, replace=False)
            _atomic_write(
                receipt_path, _canonical_bytes(receipt.model_dump(mode="json")), replace=False
            )
        self.after_publish()
        return receipt


class _RestJournalClient:
    def __init__(self, root: Path, live: DiscordNativeClientV1 | None) -> None:
        self.root = root
        self.live = live
        self.entries = tuple(sorted(root.glob("*.json")))
        self.position = 0
        self.pending: tuple[DiscordNativeRequestV1, DiscordNativeExchangeV1] | None = None

    def execute(self, request: DiscordNativeRequestV1) -> DiscordNativeExchangeV1:
        if self.pending is not None:
            raise RuntimeError("Discord REST exchange was not custodied")
        if self.position < len(self.entries):
            value = json.loads(self.entries[self.position].read_bytes())
            self.position += 1
            expected = {"operation": request.operation, "arguments": dict(request.arguments)}
            if value["request"] != expected:
                raise ValueError("Discord REST restart request changed")
            return DiscordNativeExchangeV1(
                status_code=value["status_code"],
                body=base64.b64decode(value["body_base64"]),
                retry_after_seconds=value["retry_after_seconds"],
            )
        if self.live is None:
            raise ValueError("Discord provider-off replay requires a complete REST journal")
        exchange = self.live.execute(request)
        self.pending = (request, exchange)
        return exchange

    def commit_pending(self) -> None:
        if self.pending is None:
            return
        request, exchange = self.pending
        self.pending = None
        if exchange.status_code == 429:
            return
        value = {
            "request": {"operation": request.operation, "arguments": dict(request.arguments)},
            "status_code": exchange.status_code,
            "retry_after_seconds": exchange.retry_after_seconds,
            "body_base64": base64.b64encode(exchange.body).decode(),
        }
        path = self.root / f"{len(self.entries):012d}.json"
        _atomic_write(path, _canonical_bytes(value), replace=False)
        self.entries = (*self.entries, path)
        self.position += 1


def _cursor(path: Path) -> DiscordGatewayCursorV1 | None:
    if not path.exists():
        return None
    return DiscordGatewayCursorV1.model_validate_json(path.read_bytes(), strict=True)


def _gateway_control(
    opcode: int,
    token: str,
    configuration: DiscordLiveQualificationConfigV1,
    cursor: DiscordGatewayCursorV1 | None,
) -> bytes:
    if opcode == 1:
        return _canonical_bytes({"op": 1, "d": None if cursor is None else cursor.sequence})
    if cursor is not None:
        return _canonical_bytes(
            {
                "op": 6,
                "d": {"token": token, "session_id": cursor.session_id, "seq": cursor.sequence},
            }
        )
    intents = sum(_INTENT_BITS[item] for item in configuration.authority.granted_intents)
    return _canonical_bytes(
        {
            "op": 2,
            "d": {
                "token": token,
                "intents": intents,
                "properties": {"os": sys.platform, "browser": "fyralis", "device": "fyralis"},
            },
        }
    )


def _capture_gateway(
    configuration: DiscordLiveQualificationConfigV1,
    output: Path,
    objects: _FileRawObjectStore,
    broker: _FileRawBroker,
    transport: _GatewayTransport,
    token: str,
) -> DiscordGatewayCursorV1:
    cursor_path = output / "gateway-cursor.json"
    cursor = _cursor(cursor_path)
    existing_frames = tuple(sorted((output / "gateway-frames").glob("*.json")))
    frame_index = len(existing_frames)
    dispatches = sum(
        bool(json.loads(path.read_bytes()).get("dispatch")) for path in existing_frames
    )
    hello = False
    heartbeat_interval = 30.0
    next_heartbeat = time.monotonic() + heartbeat_interval
    started = time.monotonic()
    try:
        while dispatches < configuration.gateway_dispatch_limit:
            if time.monotonic() - started > configuration.gateway_duration_seconds:
                raise ValueError("Discord Gateway qualification duration bound reached")
            timeout = max(0.1, min(5.0, next_heartbeat - time.monotonic()))
            try:
                raw = transport.receive(timeout)
            except TimeoutError:
                transport.send_control(_gateway_control(1, token, configuration, cursor))
                next_heartbeat = time.monotonic() + heartbeat_interval
                continue
            observed_at = datetime.now(UTC)
            frame = capture_discord_gateway_frame_v1(
                configuration.authority,
                raw,
                observed_at=observed_at,
                prior_cursor=cursor,
                current_authority=lambda: configuration.authority,
                objects=objects,
                broker=broker,
            )
            frame_path = output / "gateway-frames" / f"{frame_index:012d}.json"
            _atomic_write(
                frame_path,
                _canonical_bytes(
                    {
                        "observed_at": observed_at.isoformat(),
                        "raw_base64": base64.b64encode(raw).decode(),
                        "dispatch": frame.dispatch is not None,
                    }
                ),
                replace=False,
            )
            frame_index += 1
            dispatches += frame.dispatch is not None
            if frame.opcode == 10:
                if hello:
                    raise ValueError("Discord Gateway sent duplicate HELLO")
                hello = True
                assert frame.heartbeat_interval_milliseconds is not None
                heartbeat_interval = frame.heartbeat_interval_milliseconds / 1000
                next_heartbeat = time.monotonic() + heartbeat_interval
                transport.send_control(_gateway_control(2, token, configuration, cursor))
            elif not hello:
                raise ValueError("Discord Gateway did not begin with HELLO")
            elif frame.dispatch is not None:
                cursor = frame.dispatch.next_cursor
                if cursor is not None:
                    _atomic_write(
                        cursor_path, _canonical_bytes(cursor.model_dump(mode="json")), replace=True
                    )
            elif frame.opcode == 1:
                transport.send_control(_gateway_control(1, token, configuration, cursor))
            elif frame.opcode in {7, 9}:
                raise ValueError("Discord Gateway requested a bounded reconnect")
        if cursor is None:
            raise ValueError("Discord Gateway qualification did not establish a resumable cursor")
        _atomic_write(output / "gateway-complete", b"complete\n", replace=False)
        return cursor
    finally:
        transport.close()


def _replay_gateway(
    configuration: DiscordLiveQualificationConfigV1,
    output: Path,
    objects: _FileRawObjectStore,
    broker: _FileRawBroker,
) -> DiscordGatewayCursorV1:
    cursor = None
    paths = tuple(sorted((output / "gateway-frames").glob("*.json")))
    if (
        sum(bool(json.loads(path.read_bytes()).get("dispatch")) for path in paths)
        != configuration.gateway_dispatch_limit
    ):
        raise ValueError("Discord provider-off replay requires complete Gateway custody")
    for path in paths:
        value = json.loads(path.read_bytes())
        raw = base64.b64decode(value["raw_base64"])
        observed_at = datetime.fromisoformat(value["observed_at"])
        frame = capture_discord_gateway_frame_v1(
            configuration.authority,
            raw,
            observed_at=observed_at,
            prior_cursor=cursor,
            current_authority=lambda: configuration.authority,
            objects=objects,
            broker=broker,
        )
        if frame.dispatch is not None:
            cursor = frame.dispatch.next_cursor
    if cursor is None:
        raise ValueError("Discord Gateway replay did not recover a cursor")
    return cursor


def _run(args: argparse.Namespace) -> DiscordLiveQualificationReceiptV1:
    configuration, configuration_raw = _protected_configuration(args.configuration)
    output = _external_directory(args.output_root)
    digest = hashlib.sha256(configuration_raw).hexdigest()
    profile_digest = discord_qualification_profile_digest_v1(configuration)
    run_path = output / "run.json"
    if run_path.exists():
        run = json.loads(run_path.read_bytes())
        if run["configuration_digest"] != digest or run["profile_digest"] != profile_digest:
            raise ValueError("Discord qualification configuration changed across restart")
        observed_at = datetime.fromisoformat(run["observed_at"])
    else:
        observed_at = datetime.now(UTC)
        _atomic_write(
            run_path,
            _canonical_bytes(
                {
                    "configuration_digest": digest,
                    "observed_at": observed_at.isoformat(),
                    "profile_digest": profile_digest,
                }
            ),
            replace=False,
        )

    objects = _FileRawObjectStore(output / "custody")
    journal_root = output / "rest-journal"
    rest_complete = (output / "rest-complete").exists()
    gateway_complete = (output / "gateway-complete").exists()
    token: str | None = None
    live_rest: DiscordOfficialRestClientV1 | None = None
    transport: DiscordOfficialGatewayTransportV1 | None = None
    if not args.replay_only and (not rest_complete or not gateway_complete):
        if not args.acknowledge_live_read:
            raise ValueError("live Discord read was not acknowledged")
        reference = configuration.authority.bot_token_reference.variable_name
        token = os.environ.get(reference)
        if not token:
            raise ValueError("Discord bot credential reference is unavailable")
        if not rest_complete:
            live_rest = DiscordOfficialRestClientV1(
                token, configuration.authority.limits.maximum_response_bytes
            )

    journal = _RestJournalClient(journal_root, live_rest)
    broker = _FileRawBroker(output / "custody", journal.commit_pending)
    connector = build_discord_native_connector_v1(
        configuration.authority,
        lambda: journal,
        current_authority=lambda: configuration.authority,
        objects=objects,
        broker=broker,
    )
    run = connector.snapshot_guild(observed_at=observed_at)
    if journal.position != len(journal.entries):
        raise ValueError("Discord REST replay left unconsumed exchanges")
    if not rest_complete:
        assert live_rest is not None
        _atomic_write(
            output / "rate-limit-observations.json",
            _canonical_bytes(live_rest.rate_limit_evidence),
            replace=False,
        )
        _atomic_write(output / "rest-complete", b"complete\n", replace=False)

    replay_journal = _RestJournalClient(journal_root, None)
    replay_broker = _FileRawBroker(output / "custody", replay_journal.commit_pending)
    replay_connector = build_discord_native_connector_v1(
        configuration.authority,
        lambda: replay_journal,
        current_authority=lambda: configuration.authority,
        objects=objects,
        broker=replay_broker,
    )
    replay_run = replay_connector.snapshot_guild(observed_at=observed_at)
    if replay_run != run or replay_journal.position != len(replay_journal.entries):
        raise ValueError("Discord REST provider-off replay changed normalized results")

    if args.replay_only or gateway_complete:
        cursor = _replay_gateway(configuration, output, objects, broker)
    else:
        assert token is not None
        prior = _cursor(output / "gateway-cursor.json")
        url = _GATEWAY_URL if prior is None else f"{prior.resume_gateway_url}/?v=10&encoding=json"
        transport = DiscordOfficialGatewayTransportV1(
            url, configuration.authority.limits.maximum_response_bytes
        )
        cursor = _capture_gateway(configuration, output, objects, broker, transport, token)
        replay_cursor = _replay_gateway(configuration, output, objects, broker)
        if replay_cursor != cursor:
            raise ValueError("Discord Gateway provider-off replay changed the cursor")

    object_digests = objects.object_digests()
    if not object_digests:
        raise ValueError("Discord qualification produced no raw custody")
    dispositions = [item.disposition.value for item in run.coverage.items]
    receipt = DiscordLiveQualificationReceiptV1(
        configuration_digest=digest,
        profile_digest=profile_digest,
        authorization_reference_digest=discord_identity_digest_v1(
            configuration.authorization_reference
        ),
        application_id_digest=discord_identity_digest_v1(configuration.authority.application_id),
        bot_user_id_digest=discord_identity_digest_v1(configuration.authority.bot_user_id),
        guild_id_digest=discord_identity_digest_v1(configuration.authority.guild_id),
        admitted_channel_count=len(configuration.authority.admitted_channel_ids),
        granted_intent_count=len(configuration.authority.granted_intents),
        rest_exchange_count=len(journal.entries),
        rest_record_count=len(run.records),
        inaccessible_count=dispositions.count("inaccessible"),
        excluded_count=dispositions.count("excluded"),
        unsupported_count=dispositions.count("unsupported"),
        gateway_frame_count=len(tuple((output / "gateway-frames").glob("*.json"))),
        gateway_cursor_digest=hashlib.sha256(
            _canonical_bytes(cursor.model_dump(mode="json"))
        ).hexdigest(),
        raw_object_count=len(object_digests),
        raw_object_digest=hashlib.sha256("".join(object_digests).encode()).hexdigest(),
        provider_off_replay=True,
        rate_limit_observations=len(
            json.loads((output / "rate-limit-observations.json").read_bytes())
        ),
    )
    _atomic_write(
        output / "qualification-receipt.json",
        _canonical_bytes(receipt.model_dump(mode="json")),
        replace=False,
    )
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        DiscordNativeIngestionError,
        OSError,
        RawCustodyConflict,
        ValidationError,
        ValueError,
        WebSocketException,
    ) as error:
        print(f"Discord qualification failed: {error}", file=sys.stderr)
        return 1
    print(
        f"discord_qualification_receipt={receipt.model_dump_json()} "
        "credential_logged=false company_content_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
