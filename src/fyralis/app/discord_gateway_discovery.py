"""One current-token GET /gateway/bot before Gateway connection or Identify.

Official contract: https://docs.discord.com/developers/events/gateway#get-gateway-bot
This helper owns no session starts, sockets, retries, scheduler or persistence.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors import (
    DISCORD_API_BASE,
    DiscordNativeIngestionError,
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
    parse_json_object_v1,
)
from fyralis.connectors import (
    DiscordNoRedirects as _NoRedirects,
)
from fyralis.connectors import (
    DiscordReadableResponse as _ReadableResponse,
)
from fyralis.connectors import (
    discord_api_origin as _discord_api_origin,
)
from fyralis.connectors import (
    discord_retry_after as _retry_after,
)

_MAX_INTEGER = 2_147_483_647


@dataclass(frozen=True)
class DiscordGatewaySessionStartLimitV1:
    total: int
    remaining: int
    reset_after: int
    max_concurrency: int


@dataclass(frozen=True)
class DiscordGatewayDiscoveryV1:
    gateway_url: str
    shards: int
    session_start_limit: DiscordGatewaySessionStartLimitV1


def _facts(raw: bytes) -> DiscordGatewayDiscoveryV1:
    try:
        value = parse_json_object_v1(raw)
    except DiscordNativeIngestionError:
        raise SourceMalformedResponse("Discord Gateway discovery is malformed") from None
    quota = value.get("session_start_limit")
    shards = value.get("shards")
    if (
        set(value) != {"url", "shards", "session_start_limit"}
        or type(value.get("url")) is not str
        or value["url"] not in {"wss://gateway.discord.gg", "wss://gateway.discord.gg/"}
        or type(shards) is not int
        or not 1 <= shards <= _MAX_INTEGER
        or type(quota) is not dict
        or set(quota) != {"total", "remaining", "reset_after", "max_concurrency"}
        or any(type(item) is not int or not 0 <= item <= _MAX_INTEGER for item in quota.values())
        or quota["total"] < 1
        or quota["max_concurrency"] < 1
        or quota["remaining"] > quota["total"]
    ):
        raise SourceMalformedResponse("Discord Gateway URL or session-start quota is invalid")
    return DiscordGatewayDiscoveryV1(
        gateway_url=value["url"],
        shards=shards,
        session_start_limit=DiscordGatewaySessionStartLimitV1(**quota),
    )


class DiscordGatewayDiscoveryHttpV1:
    """Exactly one HTTP attempt per fetch; typed faults leave retry to the caller.

    A fresh per-call timeout/deadline and bounded body apply even when the caller
    reuses this helper after an explicit correction or provider backoff. There is
    no pod-lifetime counter and no implicit allowance or Identify operation.
    """

    def __init__(
        self,
        *,
        selection: CurrentDiscordSelectionV1,
        load_current: Callable[[], CurrentDiscordSelectionV1 | None],
        resolve_token: Callable[[CurrentDiscordSelectionV1], SecretStr],
        limits: SourceHttpLimitsV1,
        base_url: str = DISCORD_API_BASE,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.selection, self.load_current, self.resolve_token = (
            selection,
            load_current,
            resolve_token,
        )
        self.limits, self.base_url = limits, _discord_api_origin(base_url)
        self._clock = monotonic
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def __repr__(self) -> str:
        return "DiscordGatewayDiscoveryHttpV1(credentials=**********)"

    def _current(self, expected: SecretStr | None = None) -> SecretStr:
        if not self.selection.authority.enabled or self.load_current() != self.selection:
            raise SourceAuthenticationError("Discord Gateway discovery selection changed")
        token = self.resolve_token(self.selection)
        if not isinstance(token, SecretStr):
            raise SourceAuthenticationError("Discord Gateway discovery credential is unavailable")
        value = token.get_secret_value()
        if not value or len(value) > 8192 or not value.isascii() or any(c.isspace() for c in value):
            raise SourceAuthenticationError("Discord Gateway discovery credential is invalid")
        if expected is not None and token != expected:
            raise SourceAuthenticationError(
                "Discord Gateway discovery credential projection changed"
            )
        return token

    def fetch(self) -> DiscordGatewayDiscoveryV1:
        token = self._current()
        deadline = self._clock() + self.limits.request_timeout_seconds
        bound = min(
            self.limits.max_response_bytes, self.selection.authority.limits.maximum_response_bytes
        )

        def remaining() -> float:
            left = deadline - self._clock()
            if left <= 0:
                raise SourceHttpUnavailable("Discord Gateway discovery deadline expired")
            return left

        def read(response: _ReadableResponse) -> bytes:
            remaining()
            raw = response.read(bound + 1)
            remaining()
            if not isinstance(raw, bytes) or len(raw) > bound:
                raise SourceMalformedResponse(
                    "Discord Gateway discovery response exceeds byte bound"
                )
            return raw

        request = Request(
            self.base_url + "/gateway/bot",
            method="GET",
            headers={
                "Authorization": "Bot " + token.get_secret_value(),
                "Accept": "application/json",
                "User-Agent": "Fyralis/1 DiscordGatewayDiscovery",
            },
        )
        try:
            self._current(token)
            with self._opener.open(request, timeout=remaining()) as response:
                if response.status != 200:
                    raise SourceMalformedResponse(
                        "Discord Gateway discovery HTTP status is invalid"
                    )
                raw = read(response)
        except HTTPError as error:
            if error.code == 401:
                raise SourceAuthenticationError(
                    "Discord Gateway discovery token was rejected"
                ) from None
            if error.code in {403, 404}:
                raise SourceAccessOrExistenceUnknown(error.code) from None
            if error.code == 429:
                error_body = read(error)
                try:
                    delay = _retry_after(error_body, error.headers.get("Retry-After"))
                except RuntimeError:
                    raise SourceMalformedResponse(
                        "Discord discovery retry delay is invalid"
                    ) from None
                raise SourceHttpUnavailable(
                    "Discord Gateway discovery requires provider backoff", retry_after_seconds=delay
                ) from None
            if 500 <= error.code < 600:
                raise SourceHttpUnavailable(
                    "Discord Gateway discovery provider is unavailable"
                ) from None
            raise SourceMalformedResponse(
                "Discord Gateway discovery HTTP status is invalid"
            ) from None
        except (TimeoutError, URLError):
            raise SourceHttpUnavailable(
                "Discord Gateway discovery bounded transport failed"
            ) from None
        finally:
            self._current(token)
        facts = _facts(raw)
        remaining()
        self._current(token)
        return facts


__all__ = [
    "DiscordGatewayDiscoveryHttpV1",
    "DiscordGatewayDiscoveryV1",
    "DiscordGatewaySessionStartLimitV1",
]
