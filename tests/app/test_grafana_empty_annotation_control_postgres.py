"""Managed empty annotation custody is terminal work, without canonical Evidence."""

import hashlib
import json

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.grafana_ingestion_capability import GRAFANA_MANAGED_PRODUCER_VERSIONS
from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.connectors.grafana import (
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    capture_grafana_raw_page_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
    normalize_grafana_raw_capture_v1,
)
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawDeliveryV1,
)
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.ingestion.test_grafana_adapter import NOW, _configuration


@pytest.mark.postgres
def test_managed_empty_annotation_worker_control_terminal_ack_restart_and_faults():
    config = _configuration()
    page = GrafanaRawPageV1(
        installation_generation=config.installation_generation,
        authority_digest=grafana_authority_digest_v1(config),
        kind=GrafanaRawPageKindV1.ANNOTATIONS,
        resource_id=grafana_annotation_scope_resource_id_v1(config.annotation_scopes[0]),
        window_from_milliseconds=1793699000000,
        window_to_milliseconds=1793701000000,
        item_count=0,
        raw_response=b"[]",
        raw_digest=hashlib.sha256(b"[]").hexdigest(),
    )
    objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_grafana_raw_page_v1(
        config, page, current_configuration=lambda: config, objects=objects, broker=raw_broker
    )
    raw = RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=0,
        offset=0,
        message=raw_broker.messages[0],
    )

    def normalize(message, body, delivery):
        return normalize_grafana_raw_capture_v1(
            message,
            body,
            delivery,
            configuration=config,
            producer_versions=GRAFANA_MANAGED_PRODUCER_VERSIONS,
            normalized_at=NOW,
        )

    consumer, broker = _RawConsumer(raw), InMemoryNormalizationBroker()
    outcome = RawNormalizerWorker(
        consumer=consumer,
        objects=objects,
        broker=broker,
        registry=StaticRawNormalizerRegistry(
            (
                RawNormalizerRegistrationV1(
                    source="grafana",
                    ingress_kinds=frozenset({"grafana_poll"}),
                    normalizer=normalize,
                ),
            )
        ),
    ).process_one()
    assert outcome.outcome == "control"
    assert len(consumer.commits) == 1
    assert len(broker.messages) == 1
    output = broker.messages[0]
    assert output.stream_name == "fyralis.v1.control.grafana"
    payload = json.loads(output.payload)
    assert payload["schema_version"] == "grafana-empty-annotation-custodied-v1"
    assert payload["resource_kind"] == "grafana_annotation_page"
    assert "raw_response" not in payload
    # V1 is historical: preserve its original empty tuple contract.
    from fyralis.connectors.runtime import deserialize_raw_capture_message

    assert (
        normalize_grafana_raw_capture_v1(
            deserialize_raw_capture_message(raw.message),
            objects.read(payload["raw_object_key"]),
            raw,
            configuration=config,
            producer_versions=GRAFANA_MANAGED_PRODUCER_VERSIONS.model_copy(
                update={"normalizer_version": "grafana-normalizer-v1"}
            ),
            normalized_at=NOW,
        )
        == ()
    )

    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            c = psycopg.connect(
                dsn, user=roles["evidence-coordinator"], password=passwords["evidence-coordinator"]
            )
            bind_tenant_session(c, "tenant-synthetic")
            assert c.info.transaction_status.name == "IDLE"
            return c

        with connect() as c:
            assert c.execute("SELECT current_user").fetchone() == (roles["evidence-coordinator"],)

        def unused(*_):
            pytest.fail("metadata control must not grant serving authority")

        registry = StaticEvidenceCapabilityRegistry(
            (
                EvidenceCapabilityRegistrationV1(
                    source="grafana",
                    accepted_normalizer_version="grafana-normalizer-v2",
                    authority_loader=unused,
                    descriptor_loader=unused,
                    coordinator=unused,
                ),
            )
        )
        store = PostgresPipelineDeliveryStore(connect, clock=lambda: NOW)
        delivery = RawDeliveryV1(
            stream_name=output.stream_name, partition=0, offset=0, message=output.payload
        )

        def worker(c, journal=store):
            return EvidenceCoordinatorWorker(
                consumer=c,
                registry=registry,
                non_evidence_store=journal,
                cluster_id="grafana-empty-native",
            )

        class LostAck(_EvidenceConsumer):
            def commit_durable(self, receipt):
                raise RuntimeError("synthetic lost ACK")

        lost = LostAck(delivery)
        with pytest.raises(RuntimeError, match="lost ACK"):
            worker(lost).process_one()
        assert lost.commits == []
        restarted = _EvidenceConsumer(delivery)
        assert worker(restarted).process_one().outcome == "CONTROL_COMPLETE"
        assert len(restarted.commits) == 1
        with connect() as c:
            assert c.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                "WHERE cluster_id='grafana-empty-native'"
            ).fetchone() == (1,)
        invalids = [
            dict(payload, schema_version="unknown"),
            dict(payload, schema_version="grafana-configuration-custodied-v1"),
            dict(payload, resource_kind="grafana_dashboard_page"),
            dict(payload, object_content_digest="invalid"),
            dict(payload, raw_object_key="raw/v2/invalid"),
        ]
        for offset, value in enumerate(invalids, 1):
            bad = _EvidenceConsumer(
                delivery.model_copy(
                    update={"offset": offset, "message": json.dumps(value).encode()}
                )
            )
            assert worker(bad).process_one().outcome == "QUARANTINED"
            assert len(bad.commits) == 1
        bad = _EvidenceConsumer(
            delivery.model_copy(update={"stream_name": "fyralis.v1.control.figma", "offset": 20})
        )
        assert worker(bad).process_one().outcome == "QUARANTINED"

        class FailedJournal(PostgresPipelineDeliveryStore):
            def complete_control(self, *args, **kwargs):
                raise RuntimeError("synthetic persistence failure")

        pending = _EvidenceConsumer(delivery.model_copy(update={"offset": 21}))
        with pytest.raises(RuntimeError, match="persistence failure"):
            worker(pending, FailedJournal(connect, clock=lambda: NOW)).process_one()
        assert pending.commits == []
        corrected = _EvidenceConsumer(delivery.model_copy(update={"offset": 21}))
        assert worker(corrected).process_one().outcome == "CONTROL_COMPLETE"
        assert len(corrected.commits) == 1

        configuration_control = dict(
            payload,
            schema_version="grafana-configuration-custodied-v1",
            resource_kind="grafana_dashboard_page",
        )
        preserved = _EvidenceConsumer(
            delivery.model_copy(
                update={"offset": 22, "message": json.dumps(configuration_control).encode()}
            )
        )
        assert worker(preserved).process_one().outcome == "CONTROL_COMPLETE"
        assert len(preserved.commits) == 1
