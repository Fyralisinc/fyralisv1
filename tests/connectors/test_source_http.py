import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
    SourceUnauthenticatedDownloadClient,
    validate_trial_base_url,
)


@contextmanager
def mock_source(responses: list[tuple[int, dict[str, str], bytes]]) -> Iterator[tuple[str, list]]:
    requests: list[tuple[str, str | None]] = []

    class Handler(BaseHTTPRequestHandler):
        def respond(self) -> None:
            requests.append((self.path, self.headers.get("Authorization")))
            status, headers, body = responses.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self.respond()

        def do_POST(self) -> None:
            # Consume the request before HTTP/1.0 close; unread bytes can cause an RST.
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.respond()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_bounded_http_retries_429_and_5xx_without_leaking_secret() -> None:
    sleeps: list[float] = []
    token = "synthetic-secret-never-log"
    responses = [
        (429, {"Retry-After": "2"}, b'{"private":"do not log"}'),
        (503, {}, b"temporary"),
        (200, {}, b'{"ok":true}'),
    ]
    with mock_source(responses) as (base_url, requests):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr(token)),
            limits=SourceHttpLimitsV1(max_attempts=3),
            sleep=sleeps.append,
        )
        response = client.get("/v1/items")

    assert response.payload == {"ok": True}
    assert sleeps == [2.0, 2.0]
    assert requests == [("/v1/items", f"Bearer {token}")] * 3
    assert token not in repr(client)


def test_binary_get_is_bounded_and_authenticated() -> None:
    token = "synthetic-secret-never-log"
    body = b"bounded synthetic file\n"
    with mock_source([(200, {"Content-Type": "text/plain"}, body)]) as (base_url, requests):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr(token)),
            limits=SourceHttpLimitsV1(max_response_bytes=1024),
        )

        response = client.get_bytes("/files/F-SYNTHETIC/download")

    assert response.raw == body
    assert response.content_type == "text/plain"
    assert requests == [("/files/F-SYNTHETIC/download", f"Bearer {token}")]


def test_pre_authorized_download_is_bounded_and_never_sends_source_authorization() -> None:
    body = b"bounded signed download\n"
    with mock_source([(200, {"Content-Type": "text/plain"}, body)]) as (
        base_url,
        requests,
    ):
        response = SourceUnauthenticatedDownloadClient(
            url=f"{base_url}/signed/file?signature=synthetic",
            limits=SourceHttpLimitsV1(max_response_bytes=1024),
        ).get()

    assert response.raw == body
    assert response.content_type == "text/plain"
    assert requests == [("/signed/file?signature=synthetic", None)]


def test_binary_get_encodes_query_without_allowing_query_in_path() -> None:
    body = b"synthetic pdf bytes"
    with mock_source([(200, {"Content-Type": "application/pdf"}, body)]) as (
        base_url,
        requests,
    ):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(max_attempts=1),
        )

        response = client.get_bytes(
            "/drive/v3/files/pdf-child",
            query={"alt": "media", "supportsAllDrives": "true"},
        )

    assert response.raw == body
    assert response.content_type == "application/pdf"
    assert requests == [
        (
            "/drive/v3/files/pdf-child?alt=media&supportsAllDrives=true",
            "Bearer synthetic",
        )
    ]


def test_json_post_uses_canonical_body_and_never_places_secret_in_url() -> None:
    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, limit: int) -> bytes:
            return b'{"ok":true}'

    class CapturingOpener:
        request: object | None = None

        def open(self, request: object, timeout: int) -> Response:
            self.request = request
            return Response()

    token = "synthetic-secret-never-log"
    opener = CapturingOpener()
    client = SourceHttpClient(
        base_url="https://api.notion.com",
        credential=SourceRuntimeCredentialV1(secret=SecretStr(token)),
        limits=SourceHttpLimitsV1(),
    )
    client._opener = opener  # type: ignore[assignment]

    response = client.post_json("/v1/search", {"z": 1, "a": "caf\u00e9"})

    request = opener.request
    assert request is not None
    assert request.get_method() == "POST"  # type: ignore[union-attr]
    assert request.full_url == "https://api.notion.com/v1/search"  # type: ignore[union-attr]
    assert request.data == b'{"a":"caf\\u00e9","z":1}'  # type: ignore[union-attr]
    assert request.headers["Authorization"] == f"Bearer {token}"  # type: ignore[union-attr]
    assert request.headers["Content-type"] == "application/json"  # type: ignore[union-attr]
    assert token not in request.full_url  # type: ignore[union-attr]
    assert response.payload == {"ok": True}


def test_http_client_rejects_an_unrecognized_authorization_scheme() -> None:
    with pytest.raises(ValueError, match="authorization scheme"):
        SourceHttpClient(
            base_url="http://127.0.0.1:7001",
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(),
            authorization_scheme="Basic\r\nX-Injected: value",  # type: ignore[arg-type]
        )


def test_auth_malformed_json_and_retry_after_fail_safely() -> None:
    with mock_source([(401, {}, b'{"token":"visible-only-in-body"}')]) as (base_url, _):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(),
        )
        with pytest.raises(SourceAuthenticationError, match="authentication failed") as caught:
            client.get("/me")
        assert "visible-only-in-body" not in str(caught.value)

    with mock_source([(200, {}, b'{"broken":')]) as (base_url, _):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(),
        )
        with pytest.raises(SourceMalformedResponse, match="malformed JSON"):
            client.get("/me")

    with mock_source([(429, {"Retry-After": "999"}, b"rate")]) as (base_url, _):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(max_retry_after_seconds=5),
        )
        with pytest.raises(SourceHttpError, match="Retry-After"):
            client.get("/me")


def test_authentication_failure_refreshes_once_and_rebuilds_authorization() -> None:
    refreshed: list[bool] = []
    with mock_source(
        [(401, {}, b"expired"), (200, {}, b'{"ok":true}')]
    ) as (base_url, requests):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("expired-token")),
            credential_refresh=lambda: (
                refreshed.append(True)
                or SourceRuntimeCredentialV1(secret=SecretStr("fresh-token"))
            ),
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=2,
        )

        assert client.get("/me").payload == {"ok": True}

    assert refreshed == [True]
    assert requests == [
        ("/me", "Bearer expired-token"),
        ("/me", "Bearer fresh-token"),
    ]
    assert "fresh-token" not in repr(client)


def test_authentication_refresh_is_bounded_to_one_attempt() -> None:
    refreshes: list[bool] = []
    with mock_source([(401, {}, b"expired"), (401, {}, b"rejected")]) as (
        base_url,
        requests,
    ):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("expired-token")),
            credential_refresh=lambda: (
                refreshes.append(True)
                or SourceRuntimeCredentialV1(secret=SecretStr("fresh-token"))
            ),
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=2,
        )

        with pytest.raises(SourceAuthenticationError, match="authentication failed"):
            client.get("/me")

    assert refreshes == [True]
    assert len(requests) == 2


def test_authentication_refresh_consumes_the_shared_request_budget() -> None:
    with mock_source([(401, {}, b"expired")]) as (base_url, requests):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("expired-token")),
            credential_refresh=lambda: SourceRuntimeCredentialV1(
                secret=SecretStr("fresh-token")
            ),
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=1,
        )

        with pytest.raises(SourceHttpError, match="request budget"):
            client.get("/me")

    assert len(requests) == 1


def test_transport_failure_retries_are_bounded() -> None:
    class FailingOpener:
        def open(self, request: object, timeout: int) -> None:
            raise URLError("synthetic transport failure")

    sleeps: list[float] = []
    client = SourceHttpClient(
        base_url="http://127.0.0.1:7001",
        credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        limits=SourceHttpLimitsV1(max_attempts=3),
        sleep=sleeps.append,
    )
    client._opener = FailingOpener()  # type: ignore[assignment]
    with pytest.raises(SourceHttpError, match="transport retry limit"):
        client.get("/me")
    assert sleeps == [1.0, 2.0]


def test_retry_attempts_cannot_exceed_total_request_budget() -> None:
    with mock_source(
        [(503, {}, b"temporary"), (503, {}, b"temporary"), (200, {}, b'{"ok":true}')]
    ) as (base_url, requests):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(max_attempts=3),
            request_budget=2,
            sleep=lambda _: None,
        )
        with pytest.raises(SourceHttpError, match="request budget"):
            client.get("/me")
    assert len(requests) == 2


def test_concurrent_calls_share_one_exact_request_budget() -> None:
    with mock_source([(200, {}, b'{"ok":true}')] * 5) as (base_url, requests):
        client = SourceHttpClient(
            base_url=base_url,
            credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            limits=SourceHttpLimitsV1(max_attempts=1),
            request_budget=5,
        )

        def get() -> bool:
            try:
                return client.get("/items").payload == {"ok": True}
            except SourceHttpError:
                return False

        with ThreadPoolExecutor(max_workers=16) as pool:
            outcomes = tuple(pool.map(lambda _: get(), range(20)))

    assert sum(outcomes) == 5
    assert len(requests) == 5


def test_concurrent_calls_are_started_at_the_configured_minimum_interval() -> None:
    now = 100.0
    sleeps: list[float] = []
    starts: list[float] = []
    clock_lock = threading.Lock()

    def monotonic() -> float:
        with clock_lock:
            return now

    def sleep(seconds: float) -> None:
        nonlocal now
        sleeps.append(seconds)
        with clock_lock:
            now += seconds

    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, limit: int) -> bytes:
            return b'{"ok":true}'

    class Opener:
        def open(self, request: object, timeout: int) -> Response:
            starts.append(monotonic())
            return Response()

    client = SourceHttpClient(
        base_url="https://api.notion.com",
        credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        limits=SourceHttpLimitsV1(minimum_request_interval_milliseconds=400),
        sleep=sleep,
        monotonic=monotonic,
    )
    client._opener = Opener()  # type: ignore[assignment]

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert all(pool.map(lambda _: client.get("/items").payload == {"ok": True}, range(3)))

    assert starts == pytest.approx([100.0, 100.4, 100.8])
    assert sleeps == pytest.approx([0.4, 0.4])


def test_retry_attempts_share_the_same_minimum_interval() -> None:
    now = 100.0
    sleeps: list[float] = []
    starts: list[float] = []

    def monotonic() -> float:
        return now

    def sleep(seconds: float) -> None:
        nonlocal now
        sleeps.append(seconds)
        now += seconds

    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, limit: int) -> bytes:
            return b'{"ok":true}'

    class Opener:
        attempts = 0

        def open(self, request: object, timeout: int) -> Response:
            starts.append(monotonic())
            self.attempts += 1
            if self.attempts == 1:
                raise URLError("synthetic transport failure")
            return Response()

    client = SourceHttpClient(
        base_url="https://api.notion.com",
        credential=SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        limits=SourceHttpLimitsV1(
            max_attempts=2,
            minimum_request_interval_milliseconds=3_000,
        ),
        sleep=sleep,
        monotonic=monotonic,
    )
    client._opener = Opener()  # type: ignore[assignment]

    assert client.get("/items").payload == {"ok": True}
    assert starts == [100.0, 103.0]
    assert sleeps == [1.0, 2.0]


def test_config_is_closed_secret_reference_only_and_endpoints_are_unambiguous() -> None:
    reference = EnvironmentSecretReferenceV1(variable_name="FYRALIS_SLACK_TOKEN")
    assert reference.variable_name == "FYRALIS_SLACK_TOKEN"
    with pytest.raises(ValidationError):
        EnvironmentSecretReferenceV1(variable_name="token-value")
    with pytest.raises(ValidationError):
        SourceHttpLimitsV1(max_attempts=9)
    with pytest.raises(ValidationError):
        SourceHttpLimitsV1(minimum_request_interval_milliseconds=60_001)

    assert validate_trial_base_url("http://127.0.0.1:7001") == "http://127.0.0.1:7001"
    assert validate_trial_base_url("https://api.notion.com") == "https://api.notion.com"
    for invalid in (
        "http://example.com",
        "https://user:pass@example.com",
        "https://example.com/path",
        "https://example.com?token=x",
    ):
        with pytest.raises(ValueError):
            validate_trial_base_url(invalid)


@pytest.mark.parametrize("provider", ["slack", "notion"])
def test_sanitized_source_fixtures_match_immutable_manifest(provider: str) -> None:
    root = Path(__file__).parent / "fixtures" / provider / "trial_v1"
    manifest = __import__("json").loads((root / "manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert sha256((root / name).read_bytes()).hexdigest() == digest
    joined = b"".join((root / name).read_bytes() for name in sorted(manifest["files"]))
    assert b"xox" not in joined
    assert b"notion.so" not in joined
