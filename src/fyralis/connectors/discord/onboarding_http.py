"""Bounded Discord REST transport used only during disabled onboarding."""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Mapping
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1, validate_trial_base_url

from .connector import DiscordNativeExchangeV1, DiscordNativeRequestV1
from .types import DISCORD_API_BASE


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class _ReadableResponse(Protocol):
    def read(self, amount: int) -> bytes: ...


class DiscordOnboardingRestClientV1:
    """Implement the small official REST subset required before activation.

    This is deliberately not the full acquisition client. It verifies the configured application,
    bot, guild and channel inventory, then permits a bounded current-history canary. Gateway
    lifecycle ingestion remains outside onboarding.
    """

    def __init__(
        self,
        token: SecretStr,
        *,
        base_url: str = DISCORD_API_BASE,
        limits: SourceHttpLimitsV1 | None = None,
        request_budget: int = 100,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not isinstance(token, SecretStr) or not token.get_secret_value():
            raise ValueError("Discord onboarding token is unavailable")
        self._base_url = _discord_api_origin(base_url)
        if type(request_budget) is not int or request_budget < 1:
            raise ValueError("Discord onboarding request budget must be positive")
        self._token = token
        self._limits = limits or SourceHttpLimitsV1()
        self._request_budget = request_budget
        self._requests = 0
        self._sleep = sleep
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def __repr__(self) -> str:
        return f"DiscordOnboardingRestClientV1(base_url={self._base_url!r}, token=**********)"

    def execute(self, request: DiscordNativeRequestV1) -> DiscordNativeExchangeV1:
        path, query = _route(request)
        url = self._base_url + path
        if query:
            url += "?" + urlencode(query)
        attempt = 1
        while True:
            if self._requests >= self._request_budget:
                raise RuntimeError("Discord onboarding request budget exhausted")
            self._requests += 1
            provider_request = Request(
                url,
                method="GET",
                headers={
                    "Accept": "application/json",
                    "Authorization": "Bot " + self._token.get_secret_value(),
                    "User-Agent": "Fyralis/1 DiscordOnboarding",
                },
            )
            try:
                with self._opener.open(
                    provider_request, timeout=self._limits.request_timeout_seconds
                ) as response:
                    return DiscordNativeExchangeV1(
                        status_code=int(response.status), body=self._read(response)
                    )
            except HTTPError as error:
                body = self._read(error)
                if error.code == 429:
                    return DiscordNativeExchangeV1(
                        status_code=429,
                        body=body,
                        retry_after_seconds=_retry_after(body, error.headers.get("Retry-After")),
                    )
                if 500 <= error.code <= 599 and attempt < self._limits.max_attempts:
                    delay = min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                    self._sleep(float(delay))
                    attempt += 1
                    continue
                return DiscordNativeExchangeV1(status_code=error.code, body=body)
            except (TimeoutError, URLError) as error:
                if attempt >= self._limits.max_attempts:
                    raise RuntimeError(
                        "Discord onboarding transport retry limit exhausted"
                    ) from error
                delay = min(2 ** (attempt - 1), self._limits.max_retry_after_seconds)
                self._sleep(float(delay))
                attempt += 1

    def _read(self, response: _ReadableResponse) -> bytes:
        raw = response.read(self._limits.max_response_bytes + 1)
        if len(raw) > self._limits.max_response_bytes:
            raise RuntimeError("Discord onboarding response exceeded the byte bound")
        return raw


def _discord_api_origin(value: str) -> str:
    if value == DISCORD_API_BASE:
        return value
    normalized = validate_trial_base_url(value)
    parsed = urlsplit(normalized)
    if parsed.scheme != "http":
        raise ValueError("Discord onboarding API must be official or literal loopback HTTP")
    return normalized


def _route(request: DiscordNativeRequestV1) -> tuple[str, Mapping[str, str | int]]:
    arguments = dict(request.arguments)
    if request.operation == "get_current_application":
        _exact_arguments(arguments, set())
        return "/oauth2/applications/@me", {}
    if request.operation == "get_current_user":
        _exact_arguments(arguments, set())
        return "/users/@me", {}
    if request.operation == "get_current_user_guilds":
        _exact_arguments(arguments, {"limit"})
        limit = arguments["limit"]
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError("Discord onboarding server limit is invalid")
        return "/users/@me/guilds", {"limit": limit}
    if request.operation == "get_guild":
        _exact_arguments(arguments, {"guild_id"})
        return "/guilds/" + quote(_snowflake(arguments["guild_id"]), safe=""), {}
    if request.operation == "get_guild_channels":
        _exact_arguments(arguments, {"guild_id"})
        return "/guilds/" + quote(_snowflake(arguments["guild_id"]), safe="") + "/channels", {}
    if request.operation == "list_active_guild_threads":
        _exact_arguments(arguments, {"guild_id"})
        path = "/guilds/" + quote(_snowflake(arguments["guild_id"]), safe="")
        return path + "/threads/active", {}
    if request.operation == "get_channel_messages":
        required = {"channel_id", "limit"}
        allowed = required | {"before"}
        if set(arguments) != required and set(arguments) != allowed:
            raise ValueError("Discord onboarding operation arguments differ")
        limit = arguments["limit"]
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Discord onboarding message limit is invalid")
        query: dict[str, str | int] = {"limit": limit}
        if "before" in arguments:
            query["before"] = _snowflake(arguments["before"])
        return (
            "/channels/" + quote(_snowflake(arguments["channel_id"]), safe="") + "/messages",
            query,
        )
    raise ValueError("Discord onboarding REST operation is unsupported")


def _exact_arguments(arguments: Mapping[str, object], expected: set[str]) -> None:
    if set(arguments) != expected:
        raise ValueError("Discord onboarding operation arguments differ")


def _snowflake(value: object) -> str:
    if (
        type(value) is not str
        or not value.isascii()
        or not value.isdigit()
        or value.startswith("0")
    ):
        raise ValueError("Discord onboarding snowflake is invalid")
    if len(value) > 20:
        raise ValueError("Discord onboarding snowflake is invalid")
    return value


def _retry_after(body: bytes, header: str | None) -> float:
    value: object = None
    try:
        payload = json.loads(body)
        if type(payload) is dict:
            value = payload.get("retry_after")
    except (UnicodeDecodeError, json.JSONDecodeError):
        pass
    if (isinstance(value, bool) or not isinstance(value, (int, float))) and header is not None:
        try:
            value = float(header)
        except ValueError:
            value = None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) < 0
    ):
        raise RuntimeError("Discord onboarding rate limit did not provide a valid delay")
    return float(value)


__all__ = ["DiscordOnboardingRestClientV1"]
