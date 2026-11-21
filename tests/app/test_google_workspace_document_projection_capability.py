from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.document_projection_worker import (
    DocumentProjectionWorkerV1,
    StaticDocumentProjectionRegistryV1,
)
from fyralis.app.google_workspace_document_projection import (
    gmail_document_ingestion_capability_v1,
    google_calendar_document_ingestion_capability_v1,
    google_drive_document_ingestion_capability_v1,
)
from fyralis.connectors import SourceHttpLimitsV1
from fyralis.connectors.document_projection import DocumentRawNormalizerV1
from fyralis.connectors.google_drive import GoogleDriveProviderFreeConfigV1
from fyralis.connectors.google_drive.transport import replay_google_drive_adaptation_v1
from fyralis.connectors.runtime import DurableDeliveryReceiptV1, RawDeliveryV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.ingestion import ProducerVersionsV1
from fyralis.objects import ObjectRegistry
from tests.connectors.test_document_source_replay import _case as document_case
from tests.connectors.test_google_drive_transport import _case as drive_case


def _versions(source: str) -> ProducerVersionsV1:
    return ProducerVersionsV1(
        connector_version=f"{source}-native-v1",
        parser_version=f"{source}-parser-v1",
        normalizer_version=(
            "google-calendar-document-v1"
            if source == "google_calendar"
            else f"{source}-document-v1"
        ),
    )


@pytest.mark.parametrize("source", ("gmail", "google_calendar"))
def test_google_document_capability_projects_normalized_custody_to_canonical_evidence(
    source: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    configuration, raw, message, replay = document_case(source)
    normalizer = DocumentRawNormalizerV1(
        source=source,
        replay=lambda raw_message, payload, _delivery: replay(
            raw_message, payload, configuration=configuration, revision_order=1
        ),
        projection_contract=lambda _adaptation: (
            "gmail.message.document.v1"
            if source == "gmail"
            else "google_calendar.event.document.v1"
        ),
        producer_versions=_versions(source),
        normalized_at=lambda: instant,
    )
    output = normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=1,
            message=message.model_dump_json().encode(),
        ),
    )[0]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    objects = ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant))
    if source == "gmail":
        capability = gmail_document_ingestion_capability_v1(
            configuration=configuration,
            current_configuration=lambda: configuration,
            producer_versions=_versions(source),
            evidence=evidence,
            objects=objects,
        )
    else:
        capability = google_calendar_document_ingestion_capability_v1(
            configuration=configuration,
            current_configuration=lambda: configuration,
            producer_versions=_versions(source),
            evidence=evidence,
            objects=objects,
        )
    commits: list[DurableDeliveryReceiptV1] = []
    delivery = RawDeliveryV1(
        stream_name=f"fyralis.v1.normalized.{source}",
        partition=0,
        offset=1,
        message=output.payload,
    )

    class Consumer:
        def poll(self) -> RawDeliveryV1:
            return delivery

        def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
            commits.append(receipt)

    outcome = DocumentProjectionWorkerV1(
        consumer=Consumer(),
        registry=StaticDocumentProjectionRegistryV1((capability.document_projection,)),
    ).process_one()

    assert outcome is not None and outcome.retrieval_ready
    assert outcome.evidence_count > 0
    assert commits[0].outcome == "DOCUMENT_PROJECTED"
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] > 0
        assert connection.execute(
            "SELECT source_type FROM evidence.source_descriptors"
        ).fetchone() == (source,)


def test_drive_document_capability_projects_permission_fenced_custody(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
) -> None:
    authority, _adaptation, raw, message = drive_case()
    configuration = GoogleDriveProviderFreeConfigV1(
        authority=authority,
        drive_base_url="https://www.googleapis.com",
        docs_base_url="https://docs.googleapis.com",
        sheets_base_url="https://sheets.googleapis.com",
        http_limits=SourceHttpLimitsV1(),
    )
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    capability = google_drive_document_ingestion_capability_v1(
        configuration=configuration,
        current_configuration=lambda: configuration,
        producer_versions=_versions("google_drive"),
        evidence=evidence,
    )
    normalizer = DocumentRawNormalizerV1(
        source="google_drive",
        replay=lambda raw_message, payload, _delivery: (
            replay_google_drive_adaptation_v1(
                raw_message, payload, authority=authority
            )[0],
        ),
        projection_contract=lambda _adaptation: "google_drive.document.v1",
        producer_versions=_versions("google_drive"),
        normalized_at=lambda: instant,
    )
    output = normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=7,
            message=json.dumps(message.model_dump(mode="json")).encode(),
        ),
    )[0]
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.normalized.google_drive",
        partition=0,
        offset=7,
        message=output.payload,
    )

    class Consumer:
        def poll(self) -> RawDeliveryV1:
            return delivery

        def commit_durable(self, _receipt: DurableDeliveryReceiptV1) -> None:
            return None

    outcome = DocumentProjectionWorkerV1(
        consumer=Consumer(),
        registry=StaticDocumentProjectionRegistryV1((capability.document_projection,)),
    ).process_one()

    assert outcome is not None and outcome.retrieval_ready
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0] > 0


def test_authority_drift_rejects_before_google_document_canonical_writes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
) -> None:
    configuration, raw, message, replay = document_case("gmail")
    normalizer = DocumentRawNormalizerV1(
        source="gmail",
        replay=lambda raw_message, payload, _delivery: replay(
            raw_message, payload, configuration=configuration, revision_order=1
        ),
        projection_contract=lambda _adaptation: "gmail.message.document.v1",
        producer_versions=_versions("gmail"),
        normalized_at=lambda: instant,
    )
    output = normalizer(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=1,
            message=message.model_dump_json().encode(),
        ),
    )[0]
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    capability = gmail_document_ingestion_capability_v1(
        configuration=configuration,
        current_configuration=lambda: configuration.model_copy(
            update={"installation_generation": configuration.installation_generation + 1}
        ),
        producer_versions=_versions("gmail"),
        evidence=evidence,
        objects=ObjectRegistry(connection_factory, evidence, clock=FrozenClock(instant)),
    )
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.normalized.gmail",
        partition=0,
        offset=1,
        message=output.payload,
    )

    class Consumer:
        def poll(self) -> RawDeliveryV1:
            return delivery

        def commit_durable(self, _receipt: DurableDeliveryReceiptV1) -> None:
            raise AssertionError("stale authority cannot commit")

    with pytest.raises(ValueError, match="authority is no longer current"):
        DocumentProjectionWorkerV1(
            consumer=Consumer(),
            registry=StaticDocumentProjectionRegistryV1(
                (capability.document_projection,)
            ),
        ).process_one()

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.source_descriptors"
        ).fetchone() == (0,)
