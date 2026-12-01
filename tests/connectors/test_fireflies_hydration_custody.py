from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    FirefliesAcquisitionError,
    FirefliesAcquisitionLimitsV1,
    FirefliesCoverageModeV1,
    FirefliesGraphQLClientV1,
    FirefliesInstallationConfigV1,
    FirefliesMalformedResponse,
    FirefliesTranscriptReferenceV1,
)
from fyralis.connectors import (
    capture_fireflies_transcript_v1 as _capture_fireflies_transcript_v1,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    RawCustodyError,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)

FIXTURES = Path(__file__).parent / "fixtures" / "fireflies" / "contracts_v1"
NOW = datetime(2026, 11, 7, tzinfo=UTC)


def capture_fireflies_transcript_v1(*args, **kwargs):  # type: ignore[no-untyped-def]
    return _capture_fireflies_transcript_v1(*args, captured_at=NOW, **kwargs)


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
        "limits": FirefliesAcquisitionLimitsV1(max_requests=100),
        "http_limits": SourceHttpLimitsV1(max_attempts=1),
    }
    values.update(changes)
    return FirefliesInstallationConfigV1.model_validate(values, strict=True)


@contextmanager
def _mock_graphql(
    responses: list[bytes],
) -> Iterator[tuple[str, list[dict[str, object]]]]:
    requests: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            requests.append(json.loads(raw))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(responses.pop(0))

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


def _reference() -> FirefliesTranscriptReferenceV1:
    return FirefliesTranscriptReferenceV1(
        transcript_id="meeting-synthetic-001",
        created_at_milliseconds=1_793_214_000_000,
    )


def _client(configuration: FirefliesInstallationConfigV1) -> FirefliesGraphQLClientV1:
    return FirefliesGraphQLClientV1(
        configuration,
        SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token-never-log")),
    )


def test_full_transcript_hydration_is_exact_bounded_and_omits_volatile_media() -> None:
    raw_transcript = _fixture("transcript_full.json")
    with _mock_graphql([_fixture("user.json"), raw_transcript]) as (base_url, requests):
        configuration = _configuration(base_url)
        result = _client(configuration).hydrate_transcript(_reference())

    assert result.transcript_id == "meeting-synthetic-001"
    assert result.provider_response == raw_transcript
    assert result.provider_response_digest == hashlib.sha256(raw_transcript).hexdigest()
    assert result.installation_generation == 3
    assert [request["operationName"] for request in requests] == [
        "FyralisFirefliesPrincipalV1",
        "FyralisFirefliesTranscriptV1",
    ]
    transcript_request = requests[1]
    assert transcript_request["variables"] == {"transcriptId": "meeting-synthetic-001"}
    query = str(transcript_request["query"])
    for field in (
        "sentences",
        "raw_text",
        "meeting_attendance",
        "meeting_attendees",
        "summary",
        "workspace_users",
        "privacy",
        "channels",
    ):
        assert field in query
    assert "audio_url" not in query
    assert "video_url" not in query
    assert "analytics" not in query
    assert "apps_preview" not in query


def test_webhook_wakeup_hydrates_by_id_and_recovers_provider_meeting_date() -> None:
    raw_transcript = _fixture("transcript_full.json")
    with _mock_graphql([_fixture("user.json"), raw_transcript]) as (base_url, requests):
        configuration = _configuration(base_url)
        result = _client(configuration).hydrate_transcript_id("meeting-synthetic-001")

    assert result.transcript_id == "meeting-synthetic-001"
    assert result.discovered_created_at_milliseconds == 1_793_214_000_000
    assert result.provider_response == raw_transcript
    assert [request["operationName"] for request in requests] == [
        "FyralisFirefliesPrincipalV1",
        "FyralisFirefliesTranscriptV1",
    ]


def test_hydration_rejects_substituted_or_partial_transcript() -> None:
    substituted = _fixture("transcript_full.json").replace(
        b'"id":"meeting-synthetic-001"', b'"id":"meeting-substituted"'
    )
    with (
        _mock_graphql([_fixture("user.json"), substituted]) as (base_url, _),
        pytest.raises(FirefliesMalformedResponse, match="transcript ID"),
    ):
        _client(_configuration(base_url)).hydrate_transcript(_reference())

    partial = b'{"data":{"transcript":{"id":"meeting-synthetic-001"}}}'
    with (
        _mock_graphql([_fixture("user.json"), partial]) as (base_url, _),
        pytest.raises(FirefliesMalformedResponse, match="transcript fields"),
    ):
        _client(_configuration(base_url)).hydrate_transcript(_reference())


def test_capture_preserves_request_lineage_and_exact_provider_bytes() -> None:
    raw_transcript = _fixture("transcript_full.json")
    with _mock_graphql([_fixture("user.json"), raw_transcript]) as (base_url, _):
        configuration = _configuration(base_url)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        result = capture_fireflies_transcript_v1(
            configuration,
            _reference(),
            _client(configuration),
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    receipt = result.receipt
    assert receipt.resource_kind == "fireflies_transcript"
    assert receipt.resource_id == "meeting-synthetic-001"
    assert receipt.stream_name == "fyralis.v1.raw.fireflies"
    assert receipt.captured_at == NOW
    assert receipt.object_receipt.object_key.startswith("raw/v3/")
    custody = json.loads(objects.read(receipt.object_receipt.object_key))
    assert custody["schema_version"] == "fireflies-raw-transcript-capture-v1"
    assert custody["operation_name"] == "FyralisFirefliesTranscriptV1"
    assert custody["transcript_id"] == "meeting-synthetic-001"
    assert custody["installation_generation"] == 3
    assert custody["variables"] == {"transcriptId": "meeting-synthetic-001"}
    assert custody["query_sha256"] == result.hydration.query_digest
    assert custody["provider_response_sha256"] == hashlib.sha256(raw_transcript).hexdigest()
    assert base64.b64decode(custody["provider_response_base64"]) == raw_transcript
    assert "synthetic-token" not in json.dumps(custody)


def test_duplicate_and_partial_broker_failure_resume_idempotently() -> None:
    raw_transcript = _fixture("transcript_full.json")
    responses = [
        _fixture("user.json"),
        raw_transcript,
        _fixture("user.json"),
        raw_transcript,
        _fixture("user.json"),
        raw_transcript,
    ]
    with _mock_graphql(responses) as (base_url, _):
        configuration = _configuration(base_url)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker(fail_publishes=True)
        with pytest.raises(RawCustodyError, match="broker publish"):
            capture_fireflies_transcript_v1(
                configuration,
                _reference(),
                _client(configuration),
                current_configuration=lambda: configuration,
                objects=objects,
                broker=broker,
            )
        assert objects.write_count == 1
        assert broker.publish_count == 0

        broker.fail_publishes = False
        resumed = capture_fireflies_transcript_v1(
            configuration,
            _reference(),
            _client(configuration),
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
        duplicate = capture_fireflies_transcript_v1(
            configuration,
            _reference(),
            _client(configuration),
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )

    assert duplicate.receipt == resumed.receipt
    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_generation_change_fails_closed_before_and_after_hydration() -> None:
    with _mock_graphql([]) as (base_url, requests):
        configuration = _configuration(base_url)
        changed = configuration.model_copy(update={"installation_generation": 4})
        with pytest.raises(FirefliesAcquisitionError, match="authority changed"):
            capture_fireflies_transcript_v1(
                configuration,
                _reference(),
                _client(configuration),
                current_configuration=lambda: changed,
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
            )
    assert requests == []

    raw_transcript = _fixture("transcript_full.json")
    with _mock_graphql([_fixture("user.json"), raw_transcript]) as (base_url, requests):
        configuration = _configuration(base_url)
        changed = configuration.model_copy(update={"installation_generation": 4})
        current = iter((configuration, changed))
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        with pytest.raises(FirefliesAcquisitionError, match="authority changed"):
            capture_fireflies_transcript_v1(
                configuration,
                _reference(),
                _client(configuration),
                current_configuration=lambda: next(current),
                objects=objects,
                broker=broker,
            )
    assert len(requests) == 2
    assert objects.write_count == 0
    assert broker.publish_count == 0


def test_capture_rejects_client_from_another_installation_before_provider_io() -> None:
    with _mock_graphql([]) as (base_url, requests):
        configuration = _configuration(base_url)
        other = _configuration(base_url, tenant_id="tenant-other")
        with pytest.raises(FirefliesAcquisitionError, match="client authority"):
            capture_fireflies_transcript_v1(
                configuration,
                _reference(),
                _client(other),
                current_configuration=lambda: configuration,
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
            )
    assert requests == []


@pytest.mark.skipif(
    not {
        "FYRALIS_C4_S3_ENDPOINT",
        "FYRALIS_C4_KAFKA_BOOTSTRAP_SERVERS",
    }.issubset(os.environ),
    reason="set disposable S3 and Kafka endpoints for Fireflies custody integration",
)
def test_disposable_s3_kafka_fireflies_custody_round_trip() -> None:
    raw_transcript = _fixture("transcript_full.json")
    with _mock_graphql([_fixture("user.json"), raw_transcript]) as (base_url, _):
        configuration = _configuration(base_url)
        objects = S3RawObjectStore(
            S3RawObjectStoreConfig(
                bucket="fyralis-v1-raw",
                endpoint_url=os.environ["FYRALIS_C4_S3_ENDPOINT"],
                allow_insecure_http=True,
                region="us-east-1",
                retention_class="raw-30d",
            )
        )
        broker = KafkaConfirmedPublisher(
            KafkaRuntimeConfig(
                bootstrap_servers=os.environ["FYRALIS_C4_KAFKA_BOOTSTRAP_SERVERS"],
                client_id="fyralis-fireflies-ff2-local",
                security_protocol="PLAINTEXT",
                allow_insecure_plaintext=True,
            )
        )
        try:
            result = capture_fireflies_transcript_v1(
                configuration,
                _reference(),
                _client(configuration),
                current_configuration=lambda: configuration,
                objects=objects,
                broker=broker,
            )
            stored = objects.read(result.receipt.object_receipt.object_key)
            assert hashlib.sha256(stored).hexdigest() == result.receipt.page_digest
            assert result.receipt.broker_receipt.stream_name == "fyralis.v1.raw.fireflies"
        finally:
            broker.close()
            objects.close()
