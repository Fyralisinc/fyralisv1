from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from fyralis.connectors import (
    FirefliesAcquisitionError,
    FirefliesAcquisitionLimitsV1,
    FirefliesCoverageModeV1,
    FirefliesGraphQLClientV1,
    FirefliesGraphQLError,
    FirefliesInstallationConfigV1,
    FirefliesMalformedResponse,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)

FIXTURES = Path(__file__).parent / "fixtures" / "fireflies" / "contracts_v1"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _configuration(base_url: str, **changes: object) -> FirefliesInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "fireflies:synthetic",
        "connector_installation_id": "fireflies-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "api_url": base_url,
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_API_TOKEN"
        ),
        "expected_user_id": "user-1042",
        "coverage_mode": FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
        "limits": FirefliesAcquisitionLimitsV1(),
        "http_limits": SourceHttpLimitsV1(max_attempts=1),
    }
    values.update(changes)
    return FirefliesInstallationConfigV1.model_validate(values, strict=True)


@contextmanager
def _mock_graphql(
    responses: list[tuple[int, dict[str, str], bytes]],
) -> Iterator[tuple[str, list[tuple[str, str | None, bytes]]]]:
    requests: list[tuple[str, str | None, bytes]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            requests.append((self.path, self.headers.get("Authorization"), body))
            status, headers, response = responses.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(response)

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


def test_installation_is_disabled_by_default_strict_and_secret_reference_only() -> None:
    config = FirefliesInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="fireflies:synthetic",
        connector_installation_id="fireflies-installation-synthetic",
        installation_generation=3,
        api_url="https://api.fireflies.ai",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_API_TOKEN"
        ),
        expected_user_id="user-1042",
        coverage_mode=FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
    )

    assert config.enabled is False
    assert config.limits.page_size == 50
    assert config.limits.max_pages == 10_000
    assert config.limits.max_transcripts == 1_000_000
    assert config.api_url == "https://api.fireflies.ai"
    assert not hasattr(config, "credential")

    values = config.model_dump(mode="python")
    values["unexpected"] = True
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        FirefliesInstallationConfigV1.model_validate(values, strict=True)


@pytest.mark.parametrize(
    "api_url",
    [
        "https://example.invalid",
        "http://10.0.0.4:8080",
        "http://localhost:8080",
        "http://user:password@127.0.0.1:8080",
        "http://127.0.0.1:8080/graphql",
        "https://api.fireflies.ai?token=secret",
    ],
)
def test_api_origin_is_exact_production_or_literal_loopback(api_url: str) -> None:
    with pytest.raises(ValidationError, match=r"Fireflies API|loopback"):
        _configuration(api_url)


def test_coverage_mode_and_acquisition_bounds_are_explicit() -> None:
    enterprise = _configuration(
        "http://127.0.0.1:43123",
        coverage_mode=FirefliesCoverageModeV1.ENTERPRISE_SUPER_ADMIN_TEAM,
    )
    assert enterprise.coverage_mode is FirefliesCoverageModeV1.ENTERPRISE_SUPER_ADMIN_TEAM

    with pytest.raises(ValidationError):
        FirefliesAcquisitionLimitsV1(page_size=51)
    with pytest.raises(ValidationError):
        FirefliesAcquisitionLimitsV1(max_pages=0)
    with pytest.raises(ValidationError):
        FirefliesAcquisitionLimitsV1(max_transcripts=0)


def test_disabled_connector_rejects_before_http_and_credentials_never_render() -> None:
    token = "synthetic-fireflies-token-never-log"
    credential = SourceRuntimeCredentialV1(secret=SecretStr(token))
    with _mock_graphql([]) as (base_url, requests):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url, enabled=False),
            credential,
        )
        with pytest.raises(FirefliesAcquisitionError, match="disabled"):
            client.verify_principal()

    assert requests == []
    assert token not in repr(client)
    assert token not in credential.model_dump_json()


def test_principal_verification_is_strict_and_bound_to_expected_user() -> None:
    token = "synthetic-fireflies-token-never-log"
    with _mock_graphql([(200, {}, _fixture("user.json"))]) as (base_url, requests):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
        )
        principal = client.verify_principal()

    assert principal.user_id == "user-1042"
    assert principal.name == "Synthetic Operator"
    assert principal.email == "operator@example.invalid"
    assert principal.is_admin is True
    assert len(requests) == 1
    path, authorization, raw_body = requests[0]
    body = json.loads(raw_body)
    assert path == "/graphql"
    assert authorization == f"Bearer {token}"
    assert body["operationName"] == "FyralisFirefliesPrincipalV1"
    assert body["variables"] == {}
    assert "user_id" in body["query"]
    assert token.encode() not in raw_body

    with _mock_graphql([(200, {}, _fixture("user.json"))]) as (base_url, _):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url, expected_user_id="user-other"),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(FirefliesAcquisitionError, match="principal"):
            client.verify_principal()


def test_bounded_transcript_pagination_uses_current_filters_and_stops_on_short_page() -> None:
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (200, {}, _fixture("transcripts_page_1.json")),
            (200, {}, _fixture("transcripts_page_2.json")),
        ]
    ) as (base_url, requests):
        client = FirefliesGraphQLClientV1(
            _configuration(
                base_url,
                limits=FirefliesAcquisitionLimitsV1(page_size=2),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        result = client.discover_transcripts(
            from_date=datetime(2026, 10, 28, tzinfo=UTC),
            to_date=datetime(2026, 10, 29, tzinfo=UTC),
            organizers=("organizer@example.invalid",),
            participants=("participant@example.invalid",),
            channel_id="channel-synthetic",
        )

    assert [item.transcript_id for item in result.transcripts] == [
        "meeting-synthetic-001",
        "meeting-synthetic-002",
        "meeting-synthetic-003",
    ]
    assert result.pages == 2
    assert json.loads(requests[0][2])["operationName"] == "FyralisFirefliesPrincipalV1"
    bodies = [json.loads(item[2]) for item in requests[1:]]
    assert [body["variables"]["skip"] for body in bodies] == [0, 2]
    assert all(body["variables"]["limit"] == 2 for body in bodies)
    assert all(body["variables"]["organizers"] == ["organizer@example.invalid"] for body in bodies)
    assert all(
        body["variables"]["participants"] == ["participant@example.invalid"] for body in bodies
    )
    assert all(body["variables"]["channelId"] == "channel-synthetic" for body in bodies)
    query = bodies[0]["query"]
    assert "fromDate" in query and "toDate" in query
    assert "organizers" in query and "participants" in query
    assert "host_email" not in query
    assert "participant_email" not in query
    assert "organizer_email:" not in query


def test_discovery_rejects_unbounded_time_and_conflicting_duplicates() -> None:
    with _mock_graphql([]) as (base_url, requests):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(ValueError, match="timezone-aware"):
            client.discover_transcripts(
                from_date=datetime(2026, 10, 28),
                to_date=datetime(2026, 10, 29, tzinfo=UTC),
            )
        with pytest.raises(ValueError, match="ordered"):
            client.discover_transcripts(
                from_date=datetime(2026, 10, 29, tzinfo=UTC),
                to_date=datetime(2026, 10, 28, tzinfo=UTC),
            )
    assert requests == []

    duplicate = b'{"data":{"transcripts":[{"date":1,"id":"same"},{"date":1,"id":"same"}]}}'
    with _mock_graphql([(200, {}, _fixture("user.json")), (200, {}, duplicate)]) as (
        base_url,
        _,
    ):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        result = client.discover_transcripts(
            from_date=datetime(2026, 10, 28, tzinfo=UTC),
            to_date=datetime(2026, 10, 29, tzinfo=UTC),
        )
    assert [item.transcript_id for item in result.transcripts] == ["same"]

    conflict = b'{"data":{"transcripts":[{"date":1,"id":"same"},{"date":2,"id":"same"}]}}'
    with _mock_graphql([(200, {}, _fixture("user.json")), (200, {}, conflict)]) as (
        base_url,
        _,
    ):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(FirefliesMalformedResponse, match="conflicting duplicate"):
            client.discover_transcripts(
                from_date=datetime(2026, 10, 28, tzinfo=UTC),
                to_date=datetime(2026, 10, 29, tzinfo=UTC),
            )


def test_page_and_transcript_ceilings_fail_closed_instead_of_returning_partial_results() -> None:
    full_page = b'{"data":{"transcripts":[{"date":1,"id":"meeting-1"}]}}'
    with _mock_graphql([(200, {}, _fixture("user.json")), (200, {}, full_page)]) as (
        base_url,
        _,
    ):
        client = FirefliesGraphQLClientV1(
            _configuration(
                base_url,
                limits=FirefliesAcquisitionLimitsV1(page_size=1, max_pages=1),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(FirefliesAcquisitionError, match="page bound"):
            client.discover_transcripts(
                from_date=datetime(2026, 10, 28, tzinfo=UTC),
                to_date=datetime(2026, 10, 29, tzinfo=UTC),
            )

    two_items = (
        b'{"data":{"transcripts":[{"date":1,"id":"meeting-1"},{"date":2,"id":"meeting-2"}]}}'
    )
    with _mock_graphql([(200, {}, _fixture("user.json")), (200, {}, two_items)]) as (
        base_url,
        _,
    ):
        client = FirefliesGraphQLClientV1(
            _configuration(
                base_url,
                limits=FirefliesAcquisitionLimitsV1(
                    page_size=2,
                    max_transcripts=1,
                ),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(FirefliesAcquisitionError, match="transcript bound"):
            client.discover_transcripts(
                from_date=datetime(2026, 10, 28, tzinfo=UTC),
                to_date=datetime(2026, 10, 29, tzinfo=UTC),
            )


def test_graphql_errors_partial_data_and_unknown_fields_fail_closed() -> None:
    with _mock_graphql(
        [(200, {}, _fixture("user.json")), (200, {}, _fixture("graphql_error.json"))]
    ) as (base_url, _):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(FirefliesGraphQLError, match="too_many_requests") as caught:
            client.discover_transcripts(
                from_date=datetime(2026, 10, 28, tzinfo=UTC),
                to_date=datetime(2026, 10, 29, tzinfo=UTC),
            )
        assert "Synthetic provider error" not in str(caught.value)

    unknown = b'{"data":{"transcripts":[]},"extensions":{"trace":"private"}}'
    with _mock_graphql([(200, {}, _fixture("user.json")), (200, {}, unknown)]) as (
        base_url,
        _,
    ):
        client = FirefliesGraphQLClientV1(
            _configuration(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
        )
        with pytest.raises(FirefliesMalformedResponse, match="top-level"):
            client.discover_transcripts(
                from_date=datetime(2026, 10, 28, tzinfo=UTC),
                to_date=datetime(2026, 10, 29, tzinfo=UTC),
            )


def test_http_rate_limit_retries_are_bounded_by_shared_source_client() -> None:
    sleeps: list[float] = []
    with _mock_graphql(
        [
            (429, {"Retry-After": "2"}, b'{"private":"not logged"}'),
            (200, {}, _fixture("user.json")),
        ]
    ) as (base_url, requests):
        client = FirefliesGraphQLClientV1(
            _configuration(
                base_url,
                http_limits=SourceHttpLimitsV1(max_attempts=2, max_retry_after_seconds=5),
            ),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            sleep=sleeps.append,
        )
        assert client.verify_principal().user_id == "user-1042"

    assert sleeps == [2.0]
    assert len(requests) == 2


def test_sanitized_fixtures_are_digest_locked() -> None:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    for filename, expected_digest in manifest["files"].items():
        assert hashlib.sha256((FIXTURES / filename).read_bytes()).hexdigest() == expected_digest
    joined = b"".join((FIXTURES / name).read_bytes() for name in sorted(manifest["files"]))
    assert b"fireflies.ai" not in joined
    assert b"tenant-acme" not in joined
    assert b'@example.com"' not in joined
