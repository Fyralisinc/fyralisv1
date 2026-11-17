"""Official Gateway discovery before any socket or Identify, using fake HTTP only."""

import io
import json
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler

import pytest
from pydantic import SecretStr

from fyralis.app.discord_gateway_discovery import DiscordGatewayDiscoveryHttpV1
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceMalformedResponse,
)
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, _authority
from tests.connectors.test_source_http import mock_source


def client(base_url, **overrides):
    selection = CurrentDiscordSelectionV1(
        _authority().model_copy(update={"enabled": True}), (ENGINEERING,)
    )
    arguments = dict(
        selection=selection,
        load_current=lambda: selection,
        resolve_token=lambda _: SecretStr("synthetic-discovery-token"),
        limits=SourceHttpLimitsV1(),
        base_url=base_url,
    )
    arguments.update(overrides)
    return DiscordGatewayDiscoveryHttpV1(**arguments)


def payload(**changes):
    return (
        dict(
            url="wss://gateway.discord.gg/",
            shards=1,
            session_start_limit=dict(
                total=1000, remaining=999, reset_after=14400000, max_concurrency=1
            ),
        )
        | changes
    )


def test_get_gateway_bot_discovery_returns_official_url_and_exact_quota():
    with mock_source([(200, {}, json.dumps(payload()).encode())]) as (base_url, requests):
        facts = client(base_url).fetch()
        assert facts.gateway_url == "wss://gateway.discord.gg/"
        assert facts.shards == 1
        assert facts.session_start_limit.total == 1000
        assert facts.session_start_limit.remaining == 999
        assert facts.session_start_limit.reset_after == 14400000
        assert facts.session_start_limit.max_concurrency == 1
        assert requests == [("/gateway/bot", "Bot synthetic-discovery-token")]


@pytest.mark.parametrize(
    "field,value",
    [
        ("total", True),
        ("total", 0),
        ("total", -1),
        ("remaining", 1001),
        ("remaining", -1),
        ("remaining", "1"),
        ("reset_after", 1.5),
        ("reset_after", 2**31),
        ("max_concurrency", 0),
        ("max_concurrency", 2**31),
    ],
)
def test_gateway_discovery_rejects_malformed_quota_and_same_instance_correction(field, value):
    wrong = payload()
    wrong["session_start_limit"][field] = value
    with mock_source(
        [(200, {}, json.dumps(wrong).encode()), (200, {}, json.dumps(payload()).encode())]
    ) as (base_url, requests):
        http = client(base_url)
        with pytest.raises(SourceMalformedResponse):
            http.fetch()
        assert http.fetch().session_start_limit.remaining == 999
        assert len(requests) == 2


@pytest.mark.parametrize(
    "url",
    [
        "ws://gateway.discord.gg/",
        "wss://evil.test/",
        "wss://gateway.discord.gg.evil.test/",
        "wss://token@gateway.discord.gg/",
        "wss://gateway.discord.gg:444/",
        "wss://gateway.discord.gg/path",
        "wss://gateway.discord.gg/?token=secret",
    ],
)
def test_gateway_discovery_rejects_nonofficial_url_without_exposing_body(url):
    with mock_source([(200, {}, json.dumps(payload(url=url)).encode())]) as (base_url, _):
        with pytest.raises(SourceMalformedResponse) as caught:
            client(base_url).fetch()
        assert url not in str(caught.value) and "secret" not in str(caught.value)


def test_gateway_discovery_reports_exhausted_quota_without_claiming_an_identify_allowance():
    value = payload()
    value["session_start_limit"]["remaining"] = 0
    with mock_source([(200, {}, json.dumps(value).encode())]) as (base_url, requests):
        assert client(base_url).fetch().session_start_limit.remaining == 0
        assert len(requests) == 1


def test_gateway_discovery_preserves_independent_provider_concurrency_fact():
    value = payload()
    value["session_start_limit"].update(total=1, remaining=1, max_concurrency=16)
    with mock_source([(200, {}, json.dumps(value).encode())]) as (base_url, _):
        assert client(base_url).fetch().session_start_limit.max_concurrency == 16


@pytest.mark.parametrize("status", [401, 403, 404, 429, 503, 302])
def test_gateway_discovery_one_attempt_typed_error_then_same_instance_retry_succeeds(status):
    error = b'{"retry_after":0.125}' if status == 429 else b'{"private":"never expose"}'
    headers = {"Location": "https://evil.test/"} if status == 302 else {}
    with mock_source([(status, headers, error), (200, {}, json.dumps(payload()).encode())]) as (
        base_url,
        requests,
    ):
        http = client(base_url, limits=SourceHttpLimitsV1(max_attempts=3))
        expected = (
            SourceAuthenticationError
            if status == 401
            else (
                SourceAccessOrExistenceUnknown
                if status in {403, 404}
                else (SourceHttpUnavailable if status in {429, 503} else SourceMalformedResponse)
            )
        )
        with pytest.raises(expected) as caught:
            http.fetch()
        assert len(requests) == 1
        assert "never expose" not in str(caught.value)
        assert "synthetic-discovery-token" not in str(caught.value)
        if status == 429:
            assert caught.value.retry_after_seconds == 0.125
        assert http.fetch().shards == 1 and len(requests) == 2


@pytest.mark.parametrize("mistake", ["not_current", "missing", "invalid", "pending"])
def test_gateway_discovery_credentials_reject_before_http_and_can_be_corrected(mistake):
    with mock_source([(200, {}, json.dumps(payload()).encode())]) as (base_url, requests):
        http = client(base_url)
        original_load, original_resolve = http.load_current, http.resolve_token
        if mistake == "not_current":
            http.load_current = lambda: None
        elif mistake == "pending":

            def pending(_):
                raise SourceAuthenticationError("credential projection is pending")

            http.resolve_token = pending
        else:
            http.resolve_token = lambda _: SecretStr("" if mistake == "missing" else "bad\nvalue")
        with pytest.raises(SourceAuthenticationError):
            http.fetch()
        assert requests == []
        http.load_current, http.resolve_token = original_load, original_resolve
        assert http.fetch().shards == 1 and len(requests) == 1


def test_gateway_discovery_rechecks_projected_token_after_http_and_disables_proxy():
    http = client("http://127.0.0.1:12345")
    token = [SecretStr("synthetic-discovery-token")]
    http.resolve_token = lambda _: token[0]
    assert any(
        isinstance(h, ProxyHandler) and h.proxies == {} for h in http._opener.handlers
    ) or not any(isinstance(h, ProxyHandler) for h in http._opener.handlers)

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, bound):
            token[0] = SecretStr("corrected-projection-token")
            return json.dumps(payload()).encode()

    http._opener = SimpleNamespace(open=lambda *args, **kwargs: Response())
    with pytest.raises(SourceAuthenticationError, match="projection changed") as caught:
        http.fetch()
    assert "corrected-projection-token" not in str(caught.value)
    assert "synthetic-discovery-token" not in repr(http)


@pytest.mark.parametrize(
    "fault",
    ["bytes", "timeout", "urlerror", "deadline", "rate_deadline", "invalid_retry", "duplicate"],
)
def test_gateway_discovery_bounded_response_transport_and_deadline(fault):
    http = client("http://127.0.0.1:12345", limits=SourceHttpLimitsV1(max_response_bytes=1024))
    clock = [0.0]
    http._clock = lambda: clock[0]

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, bound):
            assert bound == 1025
            if fault == "bytes":
                return b"x" * bound
            if fault in {"deadline", "rate_deadline"}:
                clock[0] = 31.0
            if fault == "duplicate":
                return b'{"url":"secret","url":"other"}'
            return json.dumps(payload()).encode()

    def open_response(request, timeout):
        assert 0 < timeout <= 30
        if fault == "timeout":
            raise TimeoutError("private transport failure")
        if fault == "urlerror":
            raise URLError("private transport failure")
        if fault == "invalid_retry":
            raise HTTPError(
                request.full_url, 429, "private", {}, io.BytesIO(b'{"retry_after":true}')
            )
        if fault == "rate_deadline":
            raise HTTPError(request.full_url, 429, "private", {}, Response())
        return Response()

    http._opener = SimpleNamespace(open=open_response)
    expected = (
        SourceHttpUnavailable
        if fault in {"timeout", "urlerror", "deadline", "rate_deadline"}
        else SourceMalformedResponse
    )
    with pytest.raises(expected) as caught:
        http.fetch()
    assert "private" not in str(caught.value) and "secret" not in str(caught.value)
