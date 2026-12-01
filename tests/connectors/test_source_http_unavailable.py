"""Finite typed outage producers preserve terminal bounds and provider wait metadata."""

from urllib.error import URLError

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import (
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceRuntimeCredentialV1,
    SourceUnauthenticatedDownloadClient,
)
from fyralis.connectors.notion.client import (
    NotionAcquisitionError,
    NotionAcquisitionUnavailable,
    NotionClientV1,
)
from tests.app.test_source_activation_notion import _artifact
from tests.connectors.test_source_http import mock_source


def client_for(mode, origin, *, limits=None, budget=None):
    limits = limits or SourceHttpLimitsV1(max_attempts=2)
    if mode == "download":
        client = SourceUnauthenticatedDownloadClient(
            url=origin + "/file", limits=limits, sleep=lambda _: None
        )
        return client, client.get
    client = SourceHttpClient(
        base_url=origin,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-secret")),
        limits=limits,
        request_budget=budget,
        sleep=lambda _: None,
    )
    return client, (lambda: client.get_bytes("/file")) if mode == "binary" else (
        lambda: client.get("/file")
    )


@pytest.mark.parametrize("mode", ["json", "binary", "download"])
@pytest.mark.parametrize("status,headers,wait", [(503, {}, 2), (429, {"Retry-After": "10"}, 10)])
def test_exhausted_retryable_http_is_typed_and_next_explicit_request_recovers(
    mode, status, headers, wait
):
    responses = [(status, headers, b"PRIVATE-FAILED-BODY")] * 2 + [(200, {}, b'{"ok":true}')]
    with mock_source(responses) as (origin, requests):
        _, fetch = client_for(mode, origin)
        with pytest.raises(SourceHttpUnavailable) as failure:
            fetch()
        assert failure.value.retry_after_seconds == wait
        assert "PRIVATE" not in str(failure.value)
        assert isinstance(failure.value, SourceHttpError)  # Existing provider catch compatibility.
        assert fetch().raw == b'{"ok":true}'
        assert len(requests) == 3


@pytest.mark.parametrize("mode", ["binary", "download"])
@pytest.mark.parametrize("failure", [TimeoutError, URLError])
def test_exhausted_transport_has_explicit_type_without_message_or_cause_inference(mode, failure):
    client, fetch = client_for(mode, "http://127.0.0.1:7001")
    calls = []

    class Offline:
        def open(self, *_args, **_kwargs):
            calls.append(True)
            raise failure("PRIVATE-TRANSPORT")

    client._opener = Offline()
    with pytest.raises(SourceHttpUnavailable) as error:
        fetch()
    assert calls == [True, True] and error.value.retry_after_seconds == 2
    assert "PRIVATE" not in str(error.value)


@pytest.mark.parametrize("mode", ["binary", "download"])
@pytest.mark.parametrize(
    "status,headers",
    [
        (400, {}),
        (401, {}),
        (403, {}),
        (404, {}),
        (410, {}),
        (429, {}),
        (429, {"Retry-After": "999999"}),
    ],
)
def test_terminal_provider_and_invalid_retry_after_never_become_unavailable(mode, status, headers):
    with mock_source([(status, headers, b"PRIVATE-BODY")]) as (origin, requests):
        _, fetch = client_for(mode, origin)
        with pytest.raises(SourceHttpError) as error:
            fetch()
        assert not isinstance(error.value, SourceHttpUnavailable)
        assert len(requests) == 1


def test_budget_json_and_size_failures_remain_terminal():
    for body, maximum in ((b"not-json", 1024), (b"x" * 1025, 1024)):
        with mock_source([(200, {}, body)]) as (origin, _requests):
            _, fetch = client_for(
                "json", origin, limits=SourceHttpLimitsV1(max_response_bytes=maximum)
            )
            with pytest.raises(SourceHttpError) as error:
                fetch()
            assert not isinstance(error.value, SourceHttpUnavailable)
    with mock_source([(503, {}, b"failed")]) as (origin, requests):
        _, fetch = client_for("json", origin, budget=1)
        with pytest.raises(SourceHttpError, match="budget") as error:
            fetch()
        assert not isinstance(error.value, SourceHttpUnavailable) and len(requests) == 1


def test_legacy_notion_sdk_preserves_typed_outage_and_corrected_provider_read():
    responses = [(429, {"Retry-After": "10"}, b"PRIVATE")] * 2 + [
        (200, {}, b'{"ok":true}'),
        (401, {}, b"PRIVATE"),
    ]
    with mock_source(responses) as (origin, requests):
        config = _artifact().model_copy(
            update={"base_url": origin, "http_limits": SourceHttpLimitsV1(max_attempts=2)}
        )
        client = NotionClientV1(
            config, SourceRuntimeCredentialV1(secret=SecretStr("fixture")), sleep=lambda _: None
        )
        with pytest.raises(NotionAcquisitionUnavailable) as error:
            client._get("/v1/users/me")
        assert error.value.retry_after_seconds == 10
        assert client._get("/v1/users/me").payload == {"ok": True}
        with pytest.raises(NotionAcquisitionError) as error:
            client._get("/v1/users/me")
        assert not isinstance(error.value, NotionAcquisitionUnavailable) and len(requests) == 4
