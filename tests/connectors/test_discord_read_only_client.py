from __future__ import annotations

import io
from email.message import Message
from typing import Any
from urllib.error import HTTPError

import pytest
from pydantic import SecretStr

from fyralis.connectors.discord import (
    DiscordNativeIngestionError,
    DiscordNativeRequestV1,
    DiscordReadOnlyClientV1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1


class Response:
    def __init__(self, body: bytes, *, status: int = 200) -> None:
        self.body = body
        self.status = status

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int) -> bytes:
        return self.body[:size]


class Opener:
    def __init__(self, responses: list[Response | Exception]) -> None:
        self.responses = list(responses)
        self.requests: list[Any] = []

    def open(self, request: Any, *, timeout: int) -> Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def client(opener: Opener) -> DiscordReadOnlyClientV1:
    return DiscordReadOnlyClientV1(
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")), opener=opener
    )


def test_executes_only_closed_read_operations_without_leaking_token() -> None:
    opener = Opener([Response(b'[{"id":"200000000000000002"}]')])
    response = client(opener).execute(
        DiscordNativeRequestV1("get_guild_channels", {"guild_id": "200000000000000002"})
    )

    assert response.status_code == 200
    request = opener.requests[0]
    assert request.full_url.endswith("/guilds/200000000000000002/channels")
    assert request.get_header("Authorization") == "Bot synthetic-token"
    assert "synthetic-token" not in repr(response)

    with pytest.raises(DiscordNativeIngestionError, match="outside"):
        client(Opener([])).execute(DiscordNativeRequestV1("delete_guild", {}))


def test_discovers_every_accessible_guild_page_and_validates_bot_identity() -> None:
    first = (
        b"["
        + b",".join(f'{{"id":"{300000000000000000 + value}"}}'.encode() for value in range(200))
        + b"]"
    )
    opener = Opener(
        [
            Response(b'{"id":"100000000000000001"}'),
            Response(b'{"id":"110000000000000001","bot":true}'),
            Response(first),
            Response(b'[{"id":"200000000000000002"}]'),
        ]
    )
    discord = client(opener)

    assert discord.discover_application_and_bot() == (
        "100000000000000001",
        "110000000000000001",
    )
    guilds = discord.discover_guild_ids()

    assert len(guilds) == 201
    assert opener.requests[-1].full_url.endswith(
        "/users/@me/guilds?limit=200&before=300000000000000000"
    )


def test_retains_bounded_rate_limit_and_access_response_for_raw_custody() -> None:
    headers = Message()
    headers["Retry-After"] = "2.5"
    rate_limit = HTTPError(
        "https://discord.com/api/v10/users/@me",
        429,
        "rate limited",
        headers,
        io.BytesIO(b'{"retry_after":2.5}'),
    )
    response = client(Opener([rate_limit])).execute(DiscordNativeRequestV1("get_current_user", {}))

    assert response.status_code == 429
    assert response.retry_after_seconds == 2.5
    assert response.body == b'{"retry_after":2.5}'


def test_rejects_malformed_or_oversized_provider_shapes() -> None:
    with pytest.raises(DiscordNativeIngestionError, match="arguments"):
        client(Opener([])).execute(
            DiscordNativeRequestV1("get_guild", {"guild_id": "200000000000000002", "extra": True})
        )
    with pytest.raises(DiscordNativeIngestionError, match="byte ceiling"):
        DiscordReadOnlyClientV1(
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
            opener=Opener([Response(b"x" * 1025)]),
            maximum_response_bytes=1024,
        ).execute(DiscordNativeRequestV1("get_current_user", {}))
