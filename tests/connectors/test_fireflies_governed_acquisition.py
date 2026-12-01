from __future__ import annotations

import hashlib
import hmac
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.fireflies_documents import (
    FirefliesMeetingAccessService,
    FirefliesMeetingAnalysisProjectionService,
    FirefliesMeetingProjectionService,
)
from fyralis.connectors import (
    FirefliesAccessOrExistenceUnknown,
    FirefliesAcquisitionLimitsV1,
    FirefliesCoverageModeV1,
    FirefliesGovernedAcquisitionWorker,
    FirefliesGraphQLClientV1,
    FirefliesInstallationConfigV1,
    FirefliesResourceClientV1,
    adapt_fireflies_analysis_v1,
    adapt_fireflies_meeting_v1,
    derive_fireflies_meeting_access_v1,
    fireflies_acquisition_installation_v1,
    fireflies_poll_resource_v1,
    normalize_fireflies_transcript_capture_v1,
)
from fyralis.connectors import (
    accept_fireflies_webhook_v2 as _accept_fireflies_webhook_v2,
)
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCustodyError,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.objects import ObjectRegistry
from tests.connectors.test_fireflies_access import _policy

FIXTURES = Path(__file__).parent / "fixtures" / "fireflies" / "contracts_v1"
NOW = datetime(2026, 10, 29, 12, 0, tzinfo=UTC)


def accept_fireflies_webhook_v2(*args, **kwargs):  # type: ignore[no-untyped-def]
    return _accept_fireflies_webhook_v2(*args, captured_at=NOW, **kwargs)


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@contextmanager
def _mock_graphql(
    responses: list[tuple[int, dict[str, str], bytes]],
) -> Iterator[tuple[str, list[dict[str, object]]]]:
    requests: list[dict[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            requests.append(json.loads(self.rfile.read(length)))
            status, headers, body = responses.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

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
        "limits": FirefliesAcquisitionLimitsV1(page_size=2, max_requests=100),
        "http_limits": SourceHttpLimitsV1(max_attempts=1),
    }
    values.update(changes)
    return FirefliesInstallationConfigV1.model_validate(values, strict=True)


def _credential() -> SourceRuntimeCredentialV1:
    return SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token-never-log"))


def _worker(
    configuration: FirefliesInstallationConfigV1,
    state: PostgresAcquisitionState,
    objects: InMemoryRawObjectStore,
    broker: InMemoryRawBroker,
    *,
    after_stage=None,
) -> FirefliesGovernedAcquisitionWorker:
    installation = fireflies_acquisition_installation_v1(configuration)
    return FirefliesGovernedAcquisitionWorker(
        state=state,
        installation=installation,
        client=FirefliesResourceClientV1(
            FirefliesGraphQLClientV1(configuration, _credential()),
            current_configuration=lambda: configuration,
        ),
        objects=objects,
        broker=broker,
        owner_id="fireflies-governed",
        lease_ttl=timedelta(minutes=1),
        live_poll_interval=timedelta(minutes=5),
        live_overlap=timedelta(minutes=15),
        after_stage=after_stage,
    )


def test_live_work_precedes_backfill_and_defers_after_cycle(connection_factory) -> None:
    empty = b'{"data":{"transcripts":[]}}'
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (200, {}, empty),
            (200, {}, _fixture("user.json")),
            (200, {}, empty),
        ]
    ) as (base_url, requests):
        configuration = _configuration(base_url)
        installation = fireflies_acquisition_installation_v1(configuration)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        live = fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE)
        backfill = fireflies_poll_resource_v1(
            installation,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        state.register_resource(backfill, now=NOW)
        state.register_resource(live, now=NOW)
        worker = _worker(configuration, state, InMemoryRawObjectStore(), InMemoryRawBroker())

        first = worker.process_one(now=NOW)
        second = worker.process_one(now=NOW + timedelta(seconds=1))

    assert first is not None and first.attempt.lane is AcquisitionLaneV1.LIVE
    assert second is not None and second.attempt.lane is AcquisitionLaneV1.BACKFILL
    assert [request["operationName"] for request in requests] == [
        "FyralisFirefliesPrincipalV1",
        "FyralisFirefliesTranscriptsV1",
        "FyralisFirefliesPrincipalV1",
        "FyralisFirefliesTranscriptsV1",
    ]


def test_restart_after_discovery_custody_hydrates_without_refetching_page(
    connection_factory,
) -> None:
    page = b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"}]}}'
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (200, {}, page),
            (200, {}, _fixture("user.json")),
            (200, {}, _fixture("transcript_full.json")),
        ]
    ) as (base_url, requests):
        configuration = _configuration(base_url)
        installation = fireflies_acquisition_installation_v1(configuration)
        resource = fireflies_poll_resource_v1(
            installation,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop(stage: str) -> None:
            if stage == "discovery_custody_recorded":
                raise RuntimeError("injected after discovery custody")

        with pytest.raises(RuntimeError, match="discovery custody"):
            _worker(
                configuration,
                state,
                objects,
                broker,
                after_stage=stop,
            ).process_one(now=NOW)
        assert state.cursor(installation, resource).cursor_version == 0

        result = _worker(
            configuration,
            PostgresAcquisitionState(connection_factory),
            objects,
            broker,
        ).process_one(now=NOW + timedelta(seconds=1))

    assert result is not None and result.cursor.cursor_version == 1
    assert [request["operationName"] for request in requests].count(
        "FyralisFirefliesTranscriptsV1"
    ) == 1
    assert objects.write_count == broker.publish_count == 2
    messages = tuple(deserialize_raw_capture_message(value) for value in broker.messages)
    assert {message.resource_kind for message in messages} == {
        "fireflies_transcript_index",
        "fireflies_transcript",
    }
    index_message = next(
        message for message in messages if message.resource_kind == "fireflies_transcript_index"
    )
    index_custody = json.loads(objects.read(index_message.object_key))
    assert index_custody["schema_version"] == "fireflies-raw-transcript-index-capture-v1"
    assert index_custody["operation_name"] == "FyralisFirefliesTranscriptsV1"
    assert index_custody["variables"] == {
        "channelId": None,
        "fromDate": "2026-10-28T12:00:00.000Z",
        "limit": 2,
        "organizers": [],
        "participants": [],
        "skip": 0,
        "toDate": "2026-10-29T12:00:00.000Z",
    }
    assert "synthetic-token" not in json.dumps(index_custody)


def test_live_pagination_keeps_one_half_open_window_and_overlap(connection_factory) -> None:
    first_page = (
        b'{"data":{"transcripts":['
        b'{"date":1793274300000,"id":"meeting-synthetic-001"},'
        b'{"date":1793274360000,"id":"meeting-synthetic-002"}]}}'
    )
    final_page = b'{"data":{"transcripts":[]}}'
    transcript = _fixture("transcript_full.json")
    transcript_2 = transcript.replace(b"meeting-synthetic-001", b"meeting-synthetic-002").replace(
        b"1793214000000", b"1793274360000"
    )
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (200, {}, first_page),
            (200, {}, _fixture("user.json")),
            (200, {}, transcript.replace(b"1793214000000", b"1793274300000")),
            (200, {}, _fixture("user.json")),
            (200, {}, transcript_2),
            (200, {}, _fixture("user.json")),
            (200, {}, final_page),
        ]
    ) as (base_url, requests):
        configuration = _configuration(base_url)
        installation = fireflies_acquisition_installation_v1(configuration)
        resource = fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        worker = _worker(configuration, state, InMemoryRawObjectStore(), InMemoryRawBroker())

        first = worker.process_one(now=NOW)
        second = worker.process_one(now=NOW + timedelta(microseconds=1))

    assert first is not None and first.cursor.cursor_value is not None
    assert second is not None and second.cursor.cycle_complete is True
    pages = [
        request
        for request in requests
        if request["operationName"] == "FyralisFirefliesTranscriptsV1"
    ]
    assert [page["variables"]["skip"] for page in pages] == [0, 2]
    assert pages[0]["variables"]["fromDate"] == pages[1]["variables"]["fromDate"]
    assert pages[0]["variables"]["toDate"] == pages[1]["variables"]["toDate"]
    assert pages[0]["variables"]["fromDate"] == "2026-10-29T11:45:00.000Z"
    assert pages[0]["variables"]["toDate"] == "2026-10-29T12:00:00.000Z"


def test_live_cycle_covers_downtime_from_previous_durable_end(connection_factory) -> None:
    empty = b'{"data":{"transcripts":[]}}'
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (200, {}, empty),
            (200, {}, _fixture("user.json")),
            (200, {}, empty),
        ]
    ) as (base_url, requests):
        configuration = _configuration(base_url)
        installation = fireflies_acquisition_installation_v1(configuration)
        resource = fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        worker = _worker(configuration, state, InMemoryRawObjectStore(), InMemoryRawBroker())

        assert worker.process_one(now=NOW) is not None
        assert worker.process_one(now=NOW + timedelta(hours=2)) is not None

    pages = [
        request
        for request in requests
        if request["operationName"] == "FyralisFirefliesTranscriptsV1"
    ]
    assert pages[0]["variables"]["fromDate"] == "2026-10-29T11:45:00.000Z"
    assert pages[0]["variables"]["toDate"] == "2026-10-29T12:00:00.000Z"
    assert pages[1]["variables"]["fromDate"] == "2026-10-29T11:45:00.000Z"
    assert pages[1]["variables"]["toDate"] == "2026-10-29T14:00:00.000Z"


def test_ambiguous_absence_never_advances_or_implies_deletion(connection_factory) -> None:
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (404, {}, b'{"private":"not found or not visible"}'),
        ]
    ) as (base_url, _):
        configuration = _configuration(base_url)
        installation = fireflies_acquisition_installation_v1(configuration)
        resource = fireflies_poll_resource_v1(
            installation,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        broker = InMemoryRawBroker()

        with pytest.raises(FirefliesAccessOrExistenceUnknown):
            _worker(configuration, state, InMemoryRawObjectStore(), broker).process_one(now=NOW)
        assert (
            _worker(configuration, state, InMemoryRawObjectStore(), broker).process_one(
                now=NOW + timedelta(seconds=1)
            )
            is None
        )

    assert state.cursor(installation, resource).cursor_version == 0
    assert broker.messages == ()


def test_webhook_is_verified_and_durable_before_acknowledgement() -> None:
    raw = _fixture("webhook_transcribed.json")
    secret = SourceRuntimeCredentialV1(secret=SecretStr("synthetic-webhook-secret"))
    signature = (
        "sha256="
        + hmac.new(secret.secret.get_secret_value().encode(), raw, hashlib.sha256).hexdigest()
    )
    configuration = _configuration(
        "http://127.0.0.1:43123",
        webhook_enabled=True,
        webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_WEBHOOK_SECRET"
        ),
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    first = accept_fireflies_webhook_v2(
        configuration,
        raw,
        signature,
        secret,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )
    replay = accept_fireflies_webhook_v2(
        configuration,
        raw,
        signature,
        secret,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert first == replay
    assert first.receipt.resource_kind == "fireflies_webhook_v2"
    assert objects.read(first.receipt.object_receipt.object_key) == raw
    assert objects.write_count == broker.publish_count == 1
    message = deserialize_raw_capture_message(broker.messages[0])
    assert message.object_content_digest == hashlib.sha256(raw).hexdigest()
    assert "secret" not in first.model_dump_json()


def test_webhook_generation_change_fails_before_custody() -> None:
    raw = _fixture("webhook_transcribed.json")
    secret = SourceRuntimeCredentialV1(secret=SecretStr("synthetic-webhook-secret"))
    signature = (
        "sha256="
        + hmac.new(secret.secret.get_secret_value().encode(), raw, hashlib.sha256).hexdigest()
    )
    configuration = _configuration(
        "http://127.0.0.1:43123",
        webhook_enabled=True,
        webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_WEBHOOK_SECRET"
        ),
    )
    changed = configuration.model_copy(update={"installation_generation": 4})
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(Exception, match="authority changed"):
        accept_fireflies_webhook_v2(
            configuration,
            raw,
            signature,
            secret,
            current_configuration=lambda: changed,
            objects=objects,
            broker=broker,
        )

    assert objects.write_count == broker.publish_count == 0


def test_webhook_partial_publish_resumes_without_duplicate_object() -> None:
    raw = _fixture("webhook_transcribed.json")
    secret = SourceRuntimeCredentialV1(secret=SecretStr("synthetic-webhook-secret"))
    signature = (
        "sha256="
        + hmac.new(secret.secret.get_secret_value().encode(), raw, hashlib.sha256).hexdigest()
    )
    configuration = _configuration(
        "http://127.0.0.1:43123",
        webhook_enabled=True,
        webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_FIREFLIES_WEBHOOK_SECRET"
        ),
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker(fail_publishes=True)

    with pytest.raises(RawCustodyError, match="broker publish"):
        accept_fireflies_webhook_v2(
            configuration,
            raw,
            signature,
            secret,
            current_configuration=lambda: configuration,
            objects=objects,
            broker=broker,
        )
    broker.fail_publishes = False
    accepted = accept_fireflies_webhook_v2(
        configuration,
        raw,
        signature,
        secret,
        current_configuration=lambda: configuration,
        objects=objects,
        broker=broker,
    )

    assert objects.read(accepted.receipt.object_receipt.object_key) == raw
    assert objects.write_count == broker.publish_count == 1


def test_provider_free_poll_reaches_authorized_evidence_with_think_still_off(
    connection_factory,
) -> None:
    page = b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"}]}}'
    with _mock_graphql(
        [
            (200, {}, _fixture("user.json")),
            (200, {}, page),
            (200, {}, _fixture("user.json")),
            (200, {}, _fixture("transcript_full.json")),
        ]
    ) as (base_url, _):
        configuration = _configuration(base_url)
        installation = fireflies_acquisition_installation_v1(configuration)
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        state.register_resource(
            fireflies_poll_resource_v1(
                installation,
                lane=AcquisitionLaneV1.BACKFILL,
                range_start=NOW - timedelta(days=1),
                range_end=NOW,
            ),
            now=NOW,
        )
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        assert _worker(configuration, state, objects, broker).process_one(now=NOW) is not None

    transcript_message = next(
        deserialize_raw_capture_message(value)
        for value in broker.messages
        if deserialize_raw_capture_message(value).resource_kind == "fireflies_transcript"
    )
    dossier = normalize_fireflies_transcript_capture_v1(objects.read(transcript_message.object_key))
    transcript = adapt_fireflies_meeting_v1(dossier, configuration, revision_order=1)
    analysis = adapt_fireflies_analysis_v1(dossier, configuration, revision_order=1)
    assert analysis is not None
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    evidence.register_source(
        SourceDescriptor(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            descriptor_version=1,
            source_type="fireflies",
            semantic_role="source-grounded meeting transcript and attributed analysis",
            authority_notes="provider-free exact custody",
            freshness_notes="bounded complete meeting revision",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    objects_registry = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(NOW))
    principal = PrincipalContext(
        tenant_id=configuration.tenant_id,
        principal_id=PrincipalId(transcript.grounding_principal_id),
        policy_version=1,
    )
    transcript_projection = FirefliesMeetingProjectionService(evidence, objects_registry).project(
        transcript, principal=principal, command_id="ff8-transcript-project"
    )
    analysis_projection = FirefliesMeetingAnalysisProjectionService(
        evidence, objects_registry
    ).project(analysis, principal=principal, command_id="ff8-analysis-project")
    access = derive_fireflies_meeting_access_v1(
        dossier,
        configuration,
        _policy(configuration),
        observed_at=NOW,
    )
    access_service = FirefliesMeetingAccessService(evidence)
    access_service.apply(transcript, access, command_id="ff8-transcript-access")
    access_service.apply_analysis(analysis, access, command_id="ff8-analysis-access")
    evidence_ids = frozenset(
        item.evidence_id
        for item in (
            *transcript_projection.document.inserted_evidence,
            *analysis_projection.document.inserted_evidence,
        )
    )
    operator = PrincipalContext(
        tenant_id=configuration.tenant_id,
        principal_id=PrincipalId("person-operator"),
        policy_version=1,
    )

    assert (
        evidence.visible_evidence_ids(configuration.tenant_id, evidence_ids, operator)
        == evidence_ids
    )
    assert (
        evidence.claim_outbox(
            configuration.tenant_id,
            "think-worker",
            100,
            NOW + timedelta(minutes=1),
        )
        == ()
    )
