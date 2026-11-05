from __future__ import annotations

import builtins
import hashlib
import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from fyralis.connectors.runtime import (
    RawBroker,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    RawObjectStore,
    capture_raw_page_v3,
)

from .parsing import (
    DiscordNativeIngestionError,
    parse_gateway_dispatch_v1,
    parse_json_array_v1,
    parse_json_object_v1,
    parse_message_v1,
)
from .types import (
    DiscordCoverageDispositionV1,
    DiscordCoverageItemV1,
    DiscordCoverageReceiptV1,
    DiscordGatewayCursorV1,
    DiscordGatewayFrameV1,
    DiscordGatewayIngestionV1,
    DiscordNativeAuthorityV1,
    DiscordNativeRunV1,
    DiscordNormalizedRecordV1,
)


@dataclass(frozen=True)
class DiscordNativeRequestV1:
    operation: str
    arguments: Mapping[str, str | int | bool]


@dataclass(frozen=True)
class DiscordNativeExchangeV1:
    status_code: int
    body: bytes
    retry_after_seconds: float | None = None

    def __post_init__(self) -> None:
        if not 100 <= self.status_code <= 599:
            raise ValueError("Discord native HTTP status is invalid")
        if self.status_code == 429:
            if (
                self.retry_after_seconds is None
                or not math.isfinite(self.retry_after_seconds)
                or self.retry_after_seconds < 0
            ):
                raise ValueError("Discord 429 requires a finite non-negative retry delay")
        elif self.retry_after_seconds is not None:
            raise ValueError("Discord retry delay is valid only for a 429 response")


class DiscordNativeAccessError(DiscordNativeIngestionError):
    pass


class DiscordNativeRateLimitError(DiscordNativeIngestionError):
    def __init__(self, retry_after_seconds: float) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__("Discord native rate limit requires bounded reschedule")


class DiscordNativeClientV1(Protocol):
    def execute(self, request: DiscordNativeRequestV1) -> DiscordNativeExchangeV1: ...


@dataclass
class _RawExchangePage:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


_CHANNEL_KINDS = {
    0: "text",
    5: "announcement",
    10: "announcement_thread",
    11: "public_thread",
    12: "private_thread",
    15: "forum",
    16: "media",
}
_MESSAGE_CHANNEL_TYPES = frozenset({0, 5, 10, 11, 12})


def build_discord_native_connector_v1(
    authority: DiscordNativeAuthorityV1,
    client_factory: Callable[[], DiscordNativeClientV1],
    *,
    current_authority: Callable[[], DiscordNativeAuthorityV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> DiscordNativeConnectorV1:
    if not authority.enabled:
        raise DiscordNativeIngestionError("Discord native connector is disabled")
    if current_authority() != authority:
        raise DiscordNativeIngestionError("Discord native authority changed before client creation")
    return DiscordNativeConnectorV1(
        authority,
        client_factory(),
        current_authority=current_authority,
        objects=objects,
        broker=broker,
    )


class DiscordNativeConnectorV1:
    def __init__(
        self,
        authority: DiscordNativeAuthorityV1,
        client: DiscordNativeClientV1,
        *,
        current_authority: Callable[[], DiscordNativeAuthorityV1],
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.enabled:
            raise DiscordNativeIngestionError("Discord native connector is disabled")
        self._authority = authority
        self._client = client
        self._current = current_authority
        self._objects = objects
        self._broker = broker

    def snapshot_guild(self, *, observed_at: datetime) -> DiscordNativeRunV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Discord observation time must be timezone-aware")
        session = _Session(
            self._authority, self._client, self._current, self._objects, self._broker, observed_at
        )
        application = session.object(
            "get_current_application", {}, "application", self._authority.application_id
        )
        if application.get("id") != self._authority.application_id:
            raise DiscordNativeIngestionError("Discord application identity escaped authority")
        bot = session.object("get_current_user", {}, "bot_user", self._authority.bot_user_id)
        if bot.get("id") != self._authority.bot_user_id or bot.get("bot") is not True:
            raise DiscordNativeIngestionError("Discord bot identity escaped authority")
        guild = session.object(
            "get_guild", {"guild_id": self._authority.guild_id}, "guild", self._authority.guild_id
        )
        if guild.get("id") != self._authority.guild_id:
            raise DiscordNativeIngestionError("Discord guild identity escaped authority")

        coverage: list[DiscordCoverageItemV1] = []
        if self._authority.admitted_channel_ids:
            channels: list[object] = []
            for channel_id in self._authority.admitted_channel_ids:
                try:
                    channel = session.object(
                        "get_channel",
                        {"channel_id": channel_id},
                        "channel",
                        channel_id,
                    )
                except DiscordNativeAccessError:
                    coverage.append(
                        _coverage(
                            "channel",
                            channel_id,
                            "inaccessible",
                            "permission_or_visibility",
                        )
                    )
                    continue
                channels.append(channel)
        else:
            channels = session.array(
                "get_guild_channels",
                {"guild_id": self._authority.guild_id},
                "guild_channels",
                self._authority.guild_id,
            )
        channel_map: dict[str, tuple[int, str | None]] = {}
        for value in channels:
            channel = _object(value, "channel")
            channel_id = _snowflake(channel.get("id"), "channel")
            guild_id = channel.get("guild_id")
            guild_mismatch = (
                guild_id != self._authority.guild_id
                if self._authority.admitted_channel_ids
                else guild_id not in {None, self._authority.guild_id}
            )
            if guild_mismatch or channel_id in channel_map:
                raise DiscordNativeIngestionError(
                    "Discord channel inventory has conflicting authority"
                )
            kind = _integer(channel.get("type"), "channel type")
            if kind not in _CHANNEL_KINDS:
                coverage.append(
                    _coverage("channel", channel_id, "unsupported", f"channel_type_{kind}")
                )
                continue
            parent = _optional_snowflake(channel.get("parent_id"), "channel parent")
            channel_map[channel_id] = (kind, parent)
            disposition = "observed" if self._authority.admits_channel(channel_id) else "excluded"
            coverage.append(_coverage("channel", channel_id, disposition, _CHANNEL_KINDS[kind]))

        self._bounded_inventory(session, "get_guild_roles", "guild_roles", "role", coverage)
        if "GUILD_MEMBERS" in self._authority.granted_intents:
            self._members(session, coverage)
        else:
            coverage.append(
                _coverage(
                    "members",
                    self._authority.guild_id,
                    "unsupported",
                    "GUILD_MEMBERS intent not granted",
                )
            )
        self._bounded_inventory(
            session,
            "get_guild_scheduled_events",
            "scheduled_events",
            "scheduled_event",
            coverage,
            arguments={"with_user_count": True},
        )

        thread_values = self._thread_inventory(session, channel_map, coverage)
        for thread in thread_values:
            thread_id = _snowflake(thread.get("id"), "thread")
            parent = _optional_snowflake(thread.get("parent_id"), "thread parent")
            kind = _integer(thread.get("type"), "thread type")
            if kind not in {10, 11, 12} or parent is None:
                raise DiscordNativeIngestionError("Discord thread inventory is malformed")
            prior = channel_map.get(thread_id)
            if prior is not None and prior != (kind, parent):
                raise DiscordNativeIngestionError(
                    "Discord thread identity changed across inventories"
                )
            channel_map[thread_id] = (kind, parent)
            if not any(
                item.category == "channel" and item.resource_id == thread_id for item in coverage
            ):
                disposition = (
                    "observed" if self._authority.admits_channel(thread_id) else "excluded"
                )
                coverage.append(_coverage("channel", thread_id, disposition, _CHANNEL_KINDS[kind]))

        records: list[DiscordNormalizedRecordV1] = []
        for channel_id, (kind, parent) in channel_map.items():
            if not self._authority.admits_channel(channel_id) or kind not in _MESSAGE_CHANNEL_TYPES:
                continue
            if kind in {10, 11, 12}:
                self._thread_members(session, channel_id, coverage)
            self._messages(session, channel_id, parent, records, coverage)

        if self._authority.include_audit_log:
            self._audit_log(session, coverage)
        else:
            coverage.append(
                _coverage(
                    "audit_log", self._authority.guild_id, "excluded", "not selected by authority"
                )
            )
        return DiscordNativeRunV1(
            observed_at=observed_at,
            custody=tuple(session.receipts),
            records=tuple(records),
            coverage=DiscordCoverageReceiptV1(
                guild_id=self._authority.guild_id,
                observed_at=observed_at,
                items=tuple(coverage),
                accessible_inventory_complete=False,
                limitations=(
                    "REST exposes current accessible state, not complete historical deletions "
                    "or permission history",
                    "Gateway lifecycle is complete only within Discord resume retention and "
                    "the connected event horizon",
                    "audit logs require VIEW_AUDIT_LOG and retain entries for 45 days",
                    "private archived threads are explicit permission-scoped observations",
                    "attachment bytes and voice media are not acquired; attachment metadata only",
                    "message content and member coverage depend on separately approved "
                    "privileged intents",
                    "rate limits and permission failures terminate or disposition the affected "
                    "scope without absence claims",
                ),
            ),
        )

    def _bounded_inventory(
        self,
        session: _Session,
        operation: str,
        resource_kind: str,
        category: str,
        coverage: list[DiscordCoverageItemV1],
        *,
        arguments: Mapping[str, str | int | bool] | None = None,
    ) -> None:
        values = session.array(
            operation,
            {"guild_id": self._authority.guild_id, **dict(arguments or {})},
            resource_kind,
            self._authority.guild_id,
        )
        session.count_items(len(values))
        for value in values:
            item = _object(value, category)
            coverage.append(
                _coverage(
                    category,
                    _snowflake(item.get("id"), category),
                    "observed",
                    "current accessible object",
                )
            )

    def _members(self, session: _Session, coverage: list[DiscordCoverageItemV1]) -> None:
        after: str | None = None
        seen: set[str] = set()
        while True:
            arguments: dict[str, str | int | bool] = {
                "guild_id": self._authority.guild_id,
                "limit": self._authority.limits.member_page_size,
            }
            if after is not None:
                arguments["after"] = after
            values = session.array(
                "list_guild_members",
                arguments,
                "guild_members",
                f"{self._authority.guild_id}/{after or 'start'}",
            )
            session.count_items(len(values))
            page_ids: list[str] = []
            for value in values:
                member = _object(value, "member")
                user = _object(member.get("user"), "member user")
                user_id = _snowflake(user.get("id"), "member user")
                if user_id in seen:
                    raise DiscordNativeIngestionError("Discord member pagination repeated an item")
                seen.add(user_id)
                page_ids.append(user_id)
                coverage.append(
                    _coverage("member", user_id, "observed", "current member and role assignment")
                )
            if len(values) < self._authority.limits.member_page_size:
                return
            after = max(page_ids, key=int)

    def _thread_inventory(
        self,
        session: _Session,
        channels: dict[str, tuple[int, str | None]],
        coverage: list[DiscordCoverageItemV1],
    ) -> list[dict[str, object]]:
        if self._authority.admitted_channel_ids:
            coverage.append(
                _coverage(
                    "thread_discovery",
                    self._authority.guild_id,
                    "excluded",
                    "exact admitted channels require explicit thread IDs",
                )
            )
            return []
        active = session.object(
            "list_active_guild_threads",
            {"guild_id": self._authority.guild_id},
            "active_threads",
            self._authority.guild_id,
        )
        results = [
            _object(value, "active thread")
            for value in _list(active.get("threads"), "active threads")
        ]
        coverage.append(
            _coverage(
                "active_threads",
                self._authority.guild_id,
                "observed",
                f"current_accessible:{len(results)}",
            )
        )
        for channel_id, (kind, _) in tuple(channels.items()):
            if kind not in {0, 5, 15, 16} or not self._authority.admits_channel(channel_id):
                continue
            self._archived_threads(
                session,
                channel_id,
                "list_public_archived_threads",
                "public_archived_threads",
                results,
                coverage,
                snowflake_cursor=False,
            )
            if kind in {0, 5}:
                self._archived_threads(
                    session,
                    channel_id,
                    "list_private_archived_threads",
                    "private_archived_threads",
                    results,
                    coverage,
                    snowflake_cursor=False,
                )
                self._archived_threads(
                    session,
                    channel_id,
                    "list_joined_private_archived_threads",
                    "joined_private_archived_threads",
                    results,
                    coverage,
                    snowflake_cursor=True,
                )
        session.count_items(len(results))
        return results

    def _archived_threads(
        self,
        session: _Session,
        channel_id: str,
        operation: str,
        category: str,
        results: list[dict[str, object]],
        coverage: list[DiscordCoverageItemV1],
        *,
        snowflake_cursor: bool,
    ) -> None:
        before: str | None = None
        seen_before: set[str] = set()
        total = 0
        while True:
            arguments: dict[str, str | int | bool] = {"channel_id": channel_id, "limit": 100}
            if before is not None:
                arguments["before"] = before
            try:
                page = session.object(
                    operation,
                    arguments,
                    category,
                    f"{channel_id}/{before or 'start'}",
                )
            except DiscordNativeAccessError:
                coverage.append(
                    _coverage(category, channel_id, "inaccessible", "permission_or_visibility")
                )
                return
            page_threads = [
                _object(value, "archived thread")
                for value in _list(page.get("threads"), "archived threads")
            ]
            results.extend(page_threads)
            total += len(page_threads)
            if page.get("has_more") is not True:
                coverage.append(_coverage(category, channel_id, "observed", f"exhausted:{total}"))
                return
            if not page_threads:
                raise DiscordNativeIngestionError(
                    "Discord archived thread pagination made no progress"
                )
            if snowflake_cursor:
                next_before = _snowflake(page_threads[-1].get("id"), "archived thread")
            else:
                metadata = _object(page_threads[-1].get("thread_metadata"), "thread metadata")
                next_before = _string(metadata.get("archive_timestamp"), "archive timestamp")
            if next_before in seen_before:
                raise DiscordNativeIngestionError(
                    "Discord archived thread pagination repeated a cursor"
                )
            seen_before.add(next_before)
            before = next_before

    def _thread_members(
        self,
        session: _Session,
        thread_id: str,
        coverage: list[DiscordCoverageItemV1],
    ) -> None:
        after: str | None = None
        total = 0
        seen: set[str] = set()
        while True:
            arguments: dict[str, str | int | bool] = {
                "channel_id": thread_id,
                "limit": 100,
                "with_member": True,
            }
            if after is not None:
                arguments["after"] = after
            try:
                values = session.array(
                    "list_thread_members",
                    arguments,
                    "thread_members",
                    f"{thread_id}/{after or 'start'}",
                )
            except DiscordNativeAccessError:
                coverage.append(
                    _coverage(
                        "thread_members",
                        thread_id,
                        "inaccessible",
                        "permission_or_visibility",
                    )
                )
                return
            session.count_items(len(values))
            page_ids: list[str] = []
            for value in values:
                member = _object(value, "thread member")
                user_id = _snowflake(member.get("user_id"), "thread member user")
                if user_id in seen:
                    raise DiscordNativeIngestionError(
                        "Discord thread member pagination repeated an item"
                    )
                seen.add(user_id)
                page_ids.append(user_id)
                total += 1
            if len(values) < 100:
                coverage.append(
                    _coverage(
                        "thread_members",
                        thread_id,
                        "observed",
                        f"exhausted_current_accessible:{total}",
                    )
                )
                return
            after = max(page_ids, key=int)

    def _messages(
        self,
        session: _Session,
        channel_id: str,
        parent: str | None,
        records: list[DiscordNormalizedRecordV1],
        coverage: list[DiscordCoverageItemV1],
    ) -> None:
        before: str | None = None
        seen: set[str] = set()
        count = 0
        while True:
            arguments: dict[str, str | int | bool] = {
                "channel_id": channel_id,
                "limit": self._authority.limits.page_size,
            }
            if before is not None:
                arguments["before"] = before
            try:
                values = session.array(
                    "get_channel_messages",
                    arguments,
                    "channel_messages",
                    f"{channel_id}/{before or 'start'}",
                )
            except DiscordNativeAccessError:
                coverage.append(
                    _coverage(
                        "message_history",
                        channel_id,
                        "inaccessible",
                        "permission_or_visibility",
                    )
                )
                return
            session.count_items(len(values))
            ids: list[str] = []
            for value in values:
                item = _object(value, "message")
                item.setdefault("guild_id", self._authority.guild_id)
                item.setdefault("channel_id", channel_id)
                record = parse_message_v1(
                    item,
                    self._authority,
                    expected_channel_id=channel_id,
                    thread_parent_channel_id=parent,
                )
                if record.message_id in seen:
                    raise DiscordNativeIngestionError("Discord message pagination repeated an item")
                seen.add(record.message_id)
                ids.append(record.message_id)
                records.append(record)
                count += 1
            if len(values) < self._authority.limits.page_size:
                coverage.append(
                    _coverage(
                        "message_history",
                        channel_id,
                        "observed",
                        f"exhausted_current_accessible:{count}",
                    )
                )
                return
            before = min(ids, key=int)

    def _audit_log(self, session: _Session, coverage: list[DiscordCoverageItemV1]) -> None:
        before: str | None = None
        total = 0
        while True:
            arguments: dict[str, str | int | bool] = {
                "guild_id": self._authority.guild_id,
                "limit": self._authority.limits.audit_log_page_size,
            }
            if before is not None:
                arguments["before"] = before
            try:
                page = session.object(
                    "get_guild_audit_log",
                    arguments,
                    "audit_log",
                    f"{self._authority.guild_id}/{before or 'start'}",
                )
            except DiscordNativeAccessError:
                coverage.append(
                    _coverage(
                        "audit_log",
                        self._authority.guild_id,
                        "inaccessible",
                        "VIEW_AUDIT_LOG not available",
                    )
                )
                return
            entries = [
                _object(value, "audit log entry")
                for value in _list(page.get("audit_log_entries"), "audit log entries")
            ]
            session.count_items(len(entries))
            total += len(entries)
            if len(entries) < self._authority.limits.audit_log_page_size:
                coverage.append(
                    _coverage(
                        "audit_log",
                        self._authority.guild_id,
                        "observed",
                        f"exhausted_45_day_window:{total}",
                    )
                )
                return
            before = min(
                (_snowflake(item.get("id"), "audit log entry") for item in entries), key=int
            )


def capture_discord_gateway_dispatch_v1(
    authority: DiscordNativeAuthorityV1,
    raw: bytes,
    *,
    observed_at: datetime,
    prior_cursor: DiscordGatewayCursorV1 | None,
    current_authority: Callable[[], DiscordNativeAuthorityV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> DiscordGatewayIngestionV1:
    frame = capture_discord_gateway_frame_v1(
        authority,
        raw,
        observed_at=observed_at,
        prior_cursor=prior_cursor,
        current_authority=current_authority,
        objects=objects,
        broker=broker,
    )
    if frame.dispatch is None:
        raise DiscordNativeIngestionError("Discord Gateway payload is not a dispatch")
    return frame.dispatch


def capture_discord_gateway_frame_v1(
    authority: DiscordNativeAuthorityV1,
    raw: bytes,
    *,
    observed_at: datetime,
    prior_cursor: DiscordGatewayCursorV1 | None,
    current_authority: Callable[[], DiscordNativeAuthorityV1],
    objects: RawObjectStore,
    broker: RawBroker,
) -> DiscordGatewayFrameV1:
    if not authority.enabled or current_authority() != authority:
        raise DiscordNativeIngestionError("Discord Gateway authority is disabled or stale")
    prior_session = prior_cursor.session_id if prior_cursor else "unbound"
    prior_sequence = prior_cursor.sequence if prior_cursor else -1
    command = _command(
        authority,
        observed_at,
        "discord_gateway",
        "discord_gateway_dispatch",
        f"session/{prior_session}/after/{prior_sequence}",
        {"prior_session": prior_session, "prior_sequence": prior_sequence},
    )
    receipt = capture_raw_page_v3(
        command,
        _RawExchangePage(authority.installation_generation, raw, hashlib.sha256(raw).hexdigest()),
        objects=objects,
        broker=broker,
        partition_key=hashlib.sha256(authority.guild_id.encode()).hexdigest(),
    )
    if current_authority() != authority:
        raise DiscordNativeIngestionError("Discord Gateway authority changed during custody")
    envelope = parse_json_object_v1(raw)
    opcode = _integer(envelope.get("op"), "Gateway opcode")
    if opcode != 0:
        if opcode == 10:
            hello_data = _object(envelope.get("d"), "Gateway HELLO")
            interval = _integer(hello_data.get("heartbeat_interval"), "Gateway heartbeat interval")
            if interval > 300_000:
                raise DiscordNativeIngestionError("Discord Gateway heartbeat interval is invalid")
            return DiscordGatewayFrameV1(
                opcode=opcode,
                custody=receipt,
                heartbeat_interval_milliseconds=interval,
            )
        if opcode == 9:
            resumable = envelope.get("d")
            if type(resumable) is not bool:
                raise DiscordNativeIngestionError(
                    "Discord Gateway invalid-session payload is malformed"
                )
            return DiscordGatewayFrameV1(opcode=opcode, custody=receipt, resumable=resumable)
        if opcode in {1, 7, 11}:
            return DiscordGatewayFrameV1(opcode=opcode, custody=receipt)
        raise DiscordNativeIngestionError("Discord Gateway opcode is outside native authority")
    event_type, sequence, record, envelope = parse_gateway_dispatch_v1(
        raw, authority, observed_at=observed_at
    )
    if prior_cursor is not None and sequence <= prior_cursor.sequence:
        raise DiscordNativeIngestionError("Discord Gateway sequence did not advance")
    if event_type == "RESUMED" and prior_cursor is None:
        raise DiscordNativeIngestionError("Discord RESUMED event has no resumable session")
    next_cursor = prior_cursor
    data = envelope["d"]
    if event_type == "READY" and type(data) is dict:
        next_cursor = DiscordGatewayCursorV1(
            session_id=_string(data.get("session_id"), "Gateway session"),
            sequence=sequence,
            resume_gateway_url=_string(data.get("resume_gateway_url"), "Gateway resume URL"),
        )
    elif prior_cursor is not None:
        next_cursor = prior_cursor.model_copy(update={"sequence": sequence})
    dispatch = DiscordGatewayIngestionV1(
        event_type=event_type,
        sequence=sequence,
        custody=receipt,
        record=record,
        next_cursor=next_cursor,
    )
    return DiscordGatewayFrameV1(opcode=opcode, custody=receipt, dispatch=dispatch)


class _Session:
    def __init__(
        self,
        authority: DiscordNativeAuthorityV1,
        client: DiscordNativeClientV1,
        current: Callable[[], DiscordNativeAuthorityV1],
        objects: RawObjectStore,
        broker: RawBroker,
        observed_at: datetime,
    ) -> None:
        self.authority, self.client, self.current = authority, client, current
        self.objects, self.broker, self.observed_at = objects, broker, observed_at
        self.calls = self.items = self.total_bytes = 0
        self.receipts: list[RawCustodyReceiptV3] = []

    def object(
        self,
        operation: str,
        arguments: Mapping[str, str | int | bool],
        resource_kind: str,
        resource_id: str,
    ) -> dict[str, object]:
        return parse_json_object_v1(self.call(operation, arguments, resource_kind, resource_id))

    def array(
        self,
        operation: str,
        arguments: Mapping[str, str | int | bool],
        resource_kind: str,
        resource_id: str,
    ) -> list[builtins.object]:
        return parse_json_array_v1(self.call(operation, arguments, resource_kind, resource_id))

    def call(
        self,
        operation: str,
        arguments: Mapping[str, str | int | bool],
        resource_kind: str,
        resource_id: str,
    ) -> bytes:
        if self.current() != self.authority:
            raise DiscordNativeIngestionError(
                "Discord native authority changed before provider call"
            )
        if self.calls >= self.authority.limits.maximum_calls:
            raise DiscordNativeIngestionError("Discord native call ceiling exceeded")
        self.calls += 1
        try:
            exchange = self.client.execute(DiscordNativeRequestV1(operation, dict(arguments)))
        except Exception as error:
            raise DiscordNativeIngestionError("Discord native provider call failed") from error
        if len(exchange.body) > self.authority.limits.maximum_response_bytes:
            raise DiscordNativeIngestionError("Discord native response byte ceiling exceeded")
        self.total_bytes += len(exchange.body)
        if self.total_bytes > self.authority.limits.maximum_total_bytes:
            raise DiscordNativeIngestionError("Discord native aggregate byte ceiling exceeded")
        command = _command(
            self.authority,
            self.observed_at,
            "discord_rest",
            resource_kind,
            resource_id,
            {"operation": operation, "arguments": dict(arguments)},
        )
        receipt = capture_raw_page_v3(
            command,
            _RawExchangePage(
                self.authority.installation_generation,
                exchange.body,
                hashlib.sha256(exchange.body).hexdigest(),
            ),
            objects=self.objects,
            broker=self.broker,
            partition_key=hashlib.sha256(self.authority.guild_id.encode()).hexdigest(),
        )
        self.receipts.append(receipt)
        if self.current() != self.authority:
            raise DiscordNativeIngestionError("Discord native authority changed during custody")
        if exchange.status_code == 429:
            assert exchange.retry_after_seconds is not None
            raise DiscordNativeRateLimitError(exchange.retry_after_seconds)
        if exchange.status_code in {401, 403, 404}:
            raise DiscordNativeAccessError("Discord native resource is inaccessible")
        if not 200 <= exchange.status_code < 300:
            raise DiscordNativeIngestionError(
                "Discord native provider returned an unsuccessful status"
            )
        return exchange.body

    def count_items(self, count: int) -> None:
        self.items += count
        if self.items > self.authority.limits.maximum_items:
            raise DiscordNativeIngestionError("Discord native item ceiling exceeded")


def _command(
    authority: DiscordNativeAuthorityV1,
    observed_at: datetime,
    ingress_kind: str,
    resource_kind: str,
    resource_id: str,
    identity: object,
) -> RawCaptureCommandV3:
    encoded = json.dumps(
        {
            "generation": authority.installation_generation,
            "identity": identity,
            "resource_id": resource_id,
            "source": str(authority.source_instance_id),
            "tenant": str(authority.tenant_id),
            "time": observed_at.astimezone(UTC).isoformat(),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(encoded).hexdigest()[:32],
        captured_at=observed_at,
        ingress_kind=ingress_kind,
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.discord",
    )


def _coverage(
    category: str, resource_id: str, disposition: str, detail: str
) -> DiscordCoverageItemV1:
    return DiscordCoverageItemV1(
        category=category,
        resource_id=resource_id,
        disposition=DiscordCoverageDispositionV1(disposition),
        detail=detail,
    )


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _list(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _snowflake(value: object, label: str) -> str:
    text = _string(value, label)
    if not text.isdigit() or text.startswith("0") or len(text) > 20:
        raise DiscordNativeIngestionError(f"Discord {label} snowflake is malformed")
    return text


def _optional_snowflake(value: object, label: str) -> str | None:
    return None if value is None else _snowflake(value, label)


def _integer(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value
