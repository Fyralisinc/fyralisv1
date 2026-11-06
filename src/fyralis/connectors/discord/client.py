from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, cast
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from fyralis.connectors.http import SourceRuntimeCredentialV1

from .connector import DiscordNativeExchangeV1, DiscordNativeRequestV1
from .parsing import DiscordNativeIngestionError, parse_json_array_v1, parse_json_object_v1
from .types import DISCORD_API_BASE


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


_OPERATIONS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "get_current_application": ("/oauth2/applications/@me", (), ()),
    "get_current_user": ("/users/@me", (), ()),
    "get_guild": ("/guilds/{guild_id}", ("guild_id",), ()),
    "get_guild_channels": ("/guilds/{guild_id}/channels", ("guild_id",), ()),
    "get_guild_roles": ("/guilds/{guild_id}/roles", ("guild_id",), ()),
    "list_guild_members": ("/guilds/{guild_id}/members", ("guild_id",), ("limit", "after")),
    "get_guild_scheduled_events": (
        "/guilds/{guild_id}/scheduled-events",
        ("guild_id",),
        ("with_user_count",),
    ),
    "list_active_guild_threads": ("/guilds/{guild_id}/threads/active", ("guild_id",), ()),
    "list_public_archived_threads": (
        "/channels/{channel_id}/threads/archived/public",
        ("channel_id",),
        ("limit", "before"),
    ),
    "list_private_archived_threads": (
        "/channels/{channel_id}/threads/archived/private",
        ("channel_id",),
        ("limit", "before"),
    ),
    "list_joined_private_archived_threads": (
        "/channels/{channel_id}/users/@me/threads/archived/private",
        ("channel_id",),
        ("limit", "before"),
    ),
    "list_thread_members": (
        "/channels/{channel_id}/thread-members",
        ("channel_id",),
        ("limit", "with_member", "after"),
    ),
    "get_channel_messages": (
        "/channels/{channel_id}/messages",
        ("channel_id",),
        ("limit", "before"),
    ),
    "get_guild_audit_log": (
        "/guilds/{guild_id}/audit-logs",
        ("guild_id",),
        ("limit", "before"),
    ),
}


class DiscordReadOnlyClientV1:
    """Closed, bounded Discord REST executor for source-generated native operations."""

    def __init__(
        self,
        credential: SourceRuntimeCredentialV1,
        *,
        opener: OpenerDirector | Any | None = None,
        timeout_seconds: int = 30,
        maximum_response_bytes: int = 67_108_864,
    ) -> None:
        if not 1 <= timeout_seconds <= 300 or not 1024 <= maximum_response_bytes <= 67_108_864:
            raise ValueError("Discord HTTP limits are outside the allowed boundary")
        self._credential = credential
        self._opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
        self._timeout_seconds = timeout_seconds
        self._maximum_response_bytes = maximum_response_bytes

    def execute(self, request: DiscordNativeRequestV1) -> DiscordNativeExchangeV1:
        try:
            template, path_fields, query_fields = _OPERATIONS[request.operation]
        except KeyError as error:
            raise DiscordNativeIngestionError(
                "Discord native operation is outside the read-only client"
            ) from error
        expected = frozenset((*path_fields, *query_fields))
        supplied = frozenset(request.arguments)
        if not frozenset(path_fields) <= supplied or not supplied <= expected:
            raise DiscordNativeIngestionError("Discord native operation arguments are malformed")
        path_values: dict[str, str] = {}
        for field in path_fields:
            value = request.arguments[field]
            if type(value) is not str or not value.isascii() or not value.isdigit():
                raise DiscordNativeIngestionError("Discord native path identity is malformed")
            path_values[field] = value
        path = template.format(**path_values)
        query = {
            key: _query_value(request.arguments[key])
            for key in query_fields
            if key in request.arguments
        }
        return self._get(path, query)

    def discover_guild_ids(self, *, maximum_pages: int = 100) -> tuple[str, ...]:
        if not 1 <= maximum_pages <= 100:
            raise ValueError("Discord guild discovery page bound is invalid")
        discovered: list[str] = []
        seen: set[str] = set()
        before: str | None = None
        for _ in range(maximum_pages):
            query: dict[str, str] = {"limit": "200"}
            if before is not None:
                query["before"] = before
            exchange = self._get("/users/@me/guilds", query)
            if exchange.status_code != 200:
                raise DiscordNativeIngestionError("Discord guild discovery was rejected")
            guilds = parse_json_array_v1(exchange.body)
            page_ids: list[str] = []
            for value in guilds:
                guild = _object(value, "discovered guild")
                guild_id = _snowflake(guild.get("id"))
                if guild_id in seen:
                    raise DiscordNativeIngestionError("Discord guild discovery repeated an item")
                seen.add(guild_id)
                page_ids.append(guild_id)
                discovered.append(guild_id)
            if len(guilds) < 200:
                return tuple(discovered)
            before = min(page_ids, key=int)
        raise DiscordNativeIngestionError("Discord guild discovery page bound exceeded")

    def discover_application_and_bot(self) -> tuple[str, str]:
        application = self.execute(DiscordNativeRequestV1("get_current_application", {}))
        bot = self.execute(DiscordNativeRequestV1("get_current_user", {}))
        if application.status_code != 200 or bot.status_code != 200:
            raise DiscordNativeIngestionError("Discord credential validation was rejected")
        application_payload = parse_json_object_v1(application.body)
        bot_payload = parse_json_object_v1(bot.body)
        if bot_payload.get("bot") is not True:
            raise DiscordNativeIngestionError("Discord credential is not a bot credential")
        return _snowflake(application_payload.get("id")), _snowflake(bot_payload.get("id"))

    def _get(self, path: str, query: Mapping[str, str]) -> DiscordNativeExchangeV1:
        if not path.startswith("/") or "?" in path or "#" in path:
            raise DiscordNativeIngestionError("Discord native path is malformed")
        encoded_query = urlencode(query)
        url = f"{DISCORD_API_BASE}{path}"
        if encoded_query:
            url = f"{url}?{encoded_query}"
        request = Request(
            url,
            method="GET",
            headers={
                "Accept": "application/json",
                "Authorization": f"Bot {self._credential.secret.get_secret_value()}",
                "User-Agent": "Fyralis-Native-Ingestion/1.0",
            },
        )
        try:
            with self._opener.open(request, timeout=self._timeout_seconds) as response:
                return DiscordNativeExchangeV1(
                    status_code=response.status,
                    body=self._read(response),
                )
        except HTTPError as error:
            body = self._read(error)
            retry_after = _retry_after(body, error.headers) if error.code == 429 else None
            return DiscordNativeExchangeV1(
                status_code=error.code,
                body=body,
                retry_after_seconds=retry_after,
            )
        except (TimeoutError, URLError) as error:
            raise DiscordNativeIngestionError("Discord native transport failed") from error

    def _read(self, response: Any) -> bytes:
        raw = cast(bytes, response.read(self._maximum_response_bytes + 1))
        if len(raw) > self._maximum_response_bytes:
            raise DiscordNativeIngestionError("Discord native response byte ceiling exceeded")
        return raw


def _query_value(value: str | int | bool) -> str:
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int:
        if value < 0:
            raise DiscordNativeIngestionError("Discord native query value is malformed")
        return str(value)
    if type(value) is str and value and value.isascii():
        return value
    raise DiscordNativeIngestionError("Discord native query value is malformed")


def _retry_after(body: bytes, headers: Any) -> float:
    header = headers.get("Retry-After")
    if header is not None:
        try:
            value = float(header)
        except ValueError:
            value = math.nan
        if math.isfinite(value) and value >= 0:
            return value
    try:
        payload = parse_json_object_v1(body)
    except DiscordNativeIngestionError as error:
        raise DiscordNativeIngestionError(
            "Discord rate limit omitted a bounded retry delay"
        ) from error
    raw_value = payload.get("retry_after")
    if type(raw_value) not in {int, float}:
        raise DiscordNativeIngestionError("Discord rate limit omitted a bounded retry delay")
    numeric_value = cast(int | float, raw_value)
    if not math.isfinite(float(numeric_value)) or float(numeric_value) < 0:
        raise DiscordNativeIngestionError("Discord rate limit omitted a bounded retry delay")
    return float(numeric_value)


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise DiscordNativeIngestionError(f"Discord {label} is malformed")
    return value


def _snowflake(value: object) -> str:
    if type(value) is not str or not value.isdigit() or value.startswith("0") or len(value) > 20:
        raise DiscordNativeIngestionError("Discord discovered identity is malformed")
    return value
