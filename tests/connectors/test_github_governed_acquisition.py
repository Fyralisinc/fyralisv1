from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.connectors.github import (
    GitHubAccessOrExistenceUnknown,
    GitHubAcquisitionConflict,
    GitHubCollectionV1,
    GitHubGovernedAcquisitionWorker,
    GitHubResourceClientV1,
    github_acquisition_installation_v1,
    github_collection_resource_v1,
    github_initial_work_resources_v1,
    normalize_github_resource_page_v1,
    normalize_github_resource_page_v3,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    PostgresAcquisitionState,
    RawCaptureMessageV2,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.connectors.test_github_acquisition_runtime import (
    authority,
    config,
    credential,
    mock_github,
)
from tests.connectors.test_github_normalization_adapter import trusted, versions

NOW = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
NORMALIZATION_FIXTURES = Path(__file__).parent / "fixtures" / "github" / "normalization_v1"


def _message(raw: bytes, *, resource_id: str = "repository/501/work_items/none"):
    return RawCaptureMessageV2(
        schema_version="raw-capture-message-v2",
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id="1" * 32,
        ingress_kind="github_poll",
        resource_kind="github_work_items",
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.github",
        object_key=f"raw/v2/{'2' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )


def _delivery() -> RawDeliveryV1:
    return RawDeliveryV1(
        stream_name="fyralis.v1.raw.github", partition=3, offset=41, message=b"message"
    )


def _message_v3(raw: bytes, *, captured_at: datetime = NOW) -> RawCaptureMessageV3:
    return RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        capture_id="1" * 32,
        captured_at=captured_at,
        ingress_kind="github_poll",
        resource_kind="github_work_items",
        resource_id="repository/501/work_items/none",
        stream_name="fyralis.v1.raw.github",
        object_key=f"raw/v3/{'2' * 64}",
        object_content_digest=hashlib.sha256(raw).hexdigest(),
        object_content_length=len(raw),
    )


def test_governed_raw_page_normalizes_with_durable_lineage_and_manifest_topic() -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()

    outputs = normalize_github_resource_page_v1(
        _message(raw),
        raw,
        _delivery(),
        authority=trusted(),
        producer_versions=versions(),
        normalized_at=NOW,
    )

    assert len(outputs) == 4
    assert {output.stream_name for output in outputs} == {"fyralis.v1.normalized.github"}
    envelope = deserialize_normalized_envelope(outputs[0].payload).root
    assert envelope.raw_lineage.raw_topic == "fyralis.v1.raw.github"
    assert envelope.raw_lineage.partition == 3
    assert envelope.raw_lineage.offset == 41
    assert envelope.raw_lineage.delivery_id == "fyralis.v1.raw.github:3:41"


def test_current_governed_page_derives_normalization_time_only_from_v3_custody() -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    captured_at = NOW - timedelta(days=3)

    outputs = normalize_github_resource_page_v3(
        _message_v3(raw, captured_at=captured_at),
        raw,
        _delivery(),
        authority=trusted(),
        producer_versions=versions(),
    )

    assert len(outputs) == 4
    envelopes = tuple(deserialize_normalized_envelope(item.payload).root for item in outputs)
    assert {item.normalized_at for item in envelopes} == {captured_at}
    with pytest.raises(ValueError, match="V3"):
        normalize_github_resource_page_v3(
            _message(raw),
            raw,
            _delivery(),
            authority=trusted(),
            producer_versions=versions(),
        )


def test_current_empty_page_completes_as_a_control_instead_of_dlq() -> None:
    raw = b"[]"

    outputs = normalize_github_resource_page_v3(
        _message_v3(raw),
        raw,
        _delivery(),
        authority=trusted(),
        producer_versions=versions(),
    )

    assert len(outputs) == 1
    assert outputs[0].kind is NormalizationOutputKindV1.CONTROL
    assert outputs[0].stream_name == "fyralis.v1.control.github"
    assert json.loads(outputs[0].payload) == {
        "capture_id": "1" * 32,
        "reason": "empty_provider_page",
        "resource_id": "repository/501/work_items/none",
        "schema_version": "github-resource-normalization-control-v1",
    }


def test_governed_normalizer_rejects_resource_context_mismatch() -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    with pytest.raises(ValueError, match="resource context"):
        normalize_github_resource_page_v1(
            _message(raw, resource_id="repository/999/work_items/none"),
            raw,
            _delivery(),
            authority=trusted(),
            producer_versions=versions(),
            normalized_at=NOW,
        )


def test_two_repositories_are_custodied_fairly_and_resume_without_refetch(
    connection_factory,
) -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    with mock_github([(200, {}, raw), (200, {}, raw)]) as (base_url, server):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="a" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        state.register_installation(installation, now=NOW)
        for repository_id in (501, 902):
            state.register_resource(
                github_collection_resource_v1(
                    installation,
                    authority=configuration.authority,
                    repository_id=repository_id,
                    collection=GitHubCollectionV1.WORK_ITEMS,
                ),
                now=NOW,
            )
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        worker = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=objects,
            broker=broker,
            owner_id="github-governed",
            lease_ttl=timedelta(minutes=1),
        )

        first = worker.process_one(now=NOW)
        second = worker.process_one(now=NOW + timedelta(seconds=1))

    assert first is not None and second is not None
    assert {first.attempt.resource_id, second.attempt.resource_id} == {
        "repository/501/work_items/none",
        "repository/902/work_items/none",
    }
    assert objects.write_count == broker.publish_count == 2
    assert len(server.requests) == 2
    assert all(
        isinstance(deserialize_raw_capture_message(message), RawCaptureMessageV3)
        and deserialize_raw_capture_message(message).stream_name == "fyralis.v1.raw.github"
        for message in broker.messages
    )
    assert all(
        isinstance(result.attempt.receipt, RawCustodyReceiptV3) for result in (first, second)
    )


def test_restart_after_custody_advances_without_refetch(connection_factory) -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    with mock_github([(200, {}, raw)]) as (base_url, server):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="b" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
        )
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop(stage: str) -> None:
            if stage == "custody_recorded":
                raise RuntimeError("injected after custody")

        first = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=objects,
            broker=broker,
            owner_id="github-crash-a",
            after_stage=stop,
        )
        with pytest.raises(RuntimeError, match="after custody"):
            first.process_one(now=NOW)

        restarted = GitHubGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(connection_factory),
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=objects,
            broker=broker,
            owner_id="github-crash-b",
        )
        result = restarted.process_one(now=NOW + timedelta(seconds=1))

    assert result is not None and result.cursor.cursor_version == 1
    assert len(server.requests) == 1
    assert objects.write_count == broker.publish_count == 1


def test_restart_after_prepare_reuses_first_capture_time_and_retry_schedule(
    connection_factory,
) -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    with mock_github([(200, {}, raw), (200, {}, raw)]) as (base_url, server):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="f" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
        )
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()

        def stop(stage: str) -> None:
            if stage == "capture_prepared":
                raise RuntimeError("injected after prepare")

        first = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=objects,
            broker=broker,
            owner_id="github-prepare-a",
            live_poll_interval=timedelta(minutes=7),
            after_stage=stop,
        )
        with pytest.raises(RuntimeError, match="after prepare"):
            first.process_one(now=NOW)

        restarted = GitHubGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(connection_factory),
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=objects,
            broker=broker,
            owner_id="github-prepare-b",
            live_poll_interval=timedelta(minutes=7),
        )
        result = restarted.process_one(now=NOW + timedelta(seconds=5))

    assert result is not None
    assert isinstance(result.receipt, RawCustodyReceiptV3)
    assert result.receipt.captured_at == NOW
    assert result.attempt.next_eligible_at == NOW + timedelta(microseconds=1)
    assert len(server.requests) == 2
    message = deserialize_raw_capture_message(broker.messages[0])
    assert isinstance(message, RawCaptureMessageV3)
    assert message.captured_at == NOW


def test_ambiguous_provider_absence_never_advances_or_emits_deletion(
    connection_factory,
) -> None:
    with mock_github([(404, {}, b'{"message":"Not Found"}')]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="c" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
        )
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        broker = InMemoryRawBroker()
        worker = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=InMemoryRawObjectStore(),
            broker=broker,
            owner_id="github-404",
        )

        with pytest.raises(GitHubAccessOrExistenceUnknown):
            worker.process_one(now=NOW)

    assert state.cursor(installation, resource).cursor_version == 0
    assert broker.messages == ()


def test_installation_generation_and_repository_scope_are_fenced() -> None:
    configuration = config("http://127.0.0.1:43123")
    installation = github_acquisition_installation_v1(
        configuration.authority,
        authority_digest="d" * 64,
        credential_reference="secret://synthetic/github/installation-token",
    )
    with pytest.raises(ValueError, match="allowlisted"):
        github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=777,
            collection=GitHubCollectionV1.WORK_ITEMS,
        )

    changed = config(
        "http://127.0.0.1:43123",
        authority=authority(installation_generation=8),
    )
    resource = github_collection_resource_v1(
        installation,
        authority=configuration.authority,
        repository_id=501,
        collection=GitHubCollectionV1.WORK_ITEMS,
    )
    with pytest.raises(Exception, match="authority"):
        GitHubResourceClientV1(
            changed, credential(), current_authority=lambda: changed.authority
        ).fetch(resource, cursor=None)


def test_governed_page_digest_is_exact() -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    with mock_github([(200, {}, raw)]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="e" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
        )
        page = GitHubResourceClientV1(
            configuration, credential(), current_authority=lambda: configuration.authority
        ).fetch(resource, cursor=None)

    assert page.raw_response == raw
    assert page.raw_digest == hashlib.sha256(raw).hexdigest()
    assert page.resource_kind == "github_work_items"
    assert page.complete is False
    assert page.next_cursor == "2"


def test_open_work_resource_rejects_closed_rows() -> None:
    values = json.loads((NORMALIZATION_FIXTURES / "work_items.json").read_bytes())
    raw = json.dumps([{**item, "state": "closed"} for item in values]).encode()
    with mock_github([(200, {}, raw)]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="3" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.OPEN_WORK_ITEMS,
        )
        with pytest.raises(GitHubAcquisitionConflict, match="unexpected state"):
            GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ).fetch(resource, cursor=None)


def test_bounded_work_resource_rejects_rows_outside_approved_range() -> None:
    values = json.loads((NORMALIZATION_FIXTURES / "work_items.json").read_bytes())
    raw = json.dumps(
        [{**item, "state": "closed", "updated_at": "2020-01-01T00:00:00Z"} for item in values]
    ).encode()
    with mock_github([(200, {}, raw)]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="4" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.CLOSED_WORK_ITEMS,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=365),
            range_end=NOW,
        )
        with pytest.raises(GitHubAcquisitionConflict, match="predates its approved range"):
            GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ).fetch(resource, cursor=None)


def test_initial_work_inventory_is_deterministic_and_bounded() -> None:
    configuration = config("http://127.0.0.1:43123")
    installation = github_acquisition_installation_v1(
        configuration.authority,
        authority_digest="f" * 64,
        credential_reference="secret://synthetic/github/installation-token",
    )

    resources = github_initial_work_resources_v1(
        installation, authority=configuration.authority, as_of=NOW
    )

    assert tuple(resource.resource_id for resource in resources) == (
        "repository/501/closed_work_items/none",
        "repository/501/issue_comments/none",
        "repository/501/open_work_items/none",
        "repository/501/review_comments/none",
        "repository/501/work_items/none",
        "repository/902/closed_work_items/none",
        "repository/902/issue_comments/none",
        "repository/902/open_work_items/none",
        "repository/902/review_comments/none",
        "repository/902/work_items/none",
    )
    closed = resources[0]
    assert closed.range_end == NOW
    assert closed.range_start == NOW - timedelta(days=365)


def test_work_page_registers_pull_review_resource_before_cursor_advance(
    connection_factory,
) -> None:
    raw = (NORMALIZATION_FIXTURES / "work_items.json").read_bytes()
    with mock_github([(200, {}, raw)]) as (base_url, _):
        configuration = config(base_url)
        installation = github_acquisition_installation_v1(
            configuration.authority,
            authority_digest="1" * 64,
            credential_reference="secret://synthetic/github/installation-token",
        )
        state = PostgresAcquisitionState(connection_factory)
        resource = github_collection_resource_v1(
            installation,
            authority=configuration.authority,
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
        )
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        worker = GitHubGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            client=GitHubResourceClientV1(
                configuration, credential(), current_authority=lambda: configuration.authority
            ),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            owner_id="github-child",
        )
        worker.process_one(now=NOW)

    with connection_factory() as connection:
        rows = connection.execute(
            """SELECT resource_id FROM connector_runtime.ingestion_resources
               WHERE tenant_id=%s AND source_instance_id=%s ORDER BY resource_id""",
            ("tenant-synthetic", "github:synthetic"),
        ).fetchall()
    assert ("repository/501/pull_reviews/94",) in rows
