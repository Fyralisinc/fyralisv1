"""Declared coverage through actual TLS, encrypted custody and ordinary app reads."""

import hashlib
import json
import uuid
from dataclasses import replace

from fyralis.app.sap_b1_sync import SapB1SyncRunnerV1
from fyralis.connectors import (
    SapB1CloudExecutorV1,
    SapB1ConfigV1,
    SapB1CoverageControlV1,
    SapB1CoverageVerifierV1,
)
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1
from fyralis.foundation import FrozenClock
from tests.deployment.test_sap_b1_app_flow_postgres import _query
from tests.deployment.test_sap_b1_demo import demo
from tests.e2e.test_sap_b1_backbone import NOW, approved, native_pipeline, tls
from tests.e2e.test_sap_b1_backbone import pytestmark as pytestmark
from tests.support.erp_synthetic import kafka_config, s3_config
from tests.support.sap_b1_simulator import RESOURCE_KEYS, SapB1Simulator


def independent_members(records, key):
    """Hash independent fixture values using standard JSON, not the production normalizer."""
    return tuple(
        (
            str(row[key]),
            hashlib.sha256(
                json.dumps(
                    row, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                ).encode()
            ).hexdigest(),
        )
        for row in records
    )


def test_four_resource_verified_cycle_and_corrected_controls_have_native_app_lineage(
    connection_factory,
):
    server, client = tls()
    broker_config = kafka_config()
    provision_ingestion_topics_v1(broker_config)
    publisher = KafkaConfirmedPublisher(broker_config)
    try:
        with (
            SapB1Simulator(server, service_path="/proxy/b1s/v2") as service,
            S3RawObjectStore(s3_config()) as objects,
        ):
            executors, controls, configured = [], [], []
            installation_id = "sap-lab-verified-" + uuid.uuid4().hex
            credentials = service.credentials()
            clock = FrozenClock(NOW)
            for collection, key in RESOURCE_KEYS.items():
                binding = SapB1ConfigV1(
                    service_root=service.service_root,
                    company_db="FIXTURE_ALPHA",
                    resource=collection,
                )
                state, installation, resource = approved(
                    connection_factory, binding, installation_id=installation_id
                )
                configured.append(binding)
                executors.append(
                    SapB1CloudExecutorV1(
                        state,
                        installation,
                        binding,
                        lambda _: SapB1CredentialsV1(
                            credentials["CompanyDB"],
                            credentials["UserName"],
                            credentials["Password"],
                        ),
                        objects,
                        objects,
                        publisher,
                        clock.now,
                        provider_ssl_context=client,
                    )
                )
                controls.append(
                    SapB1CoverageControlV1(
                        installation,
                        resource,
                        0,
                        NOW,
                        "fabricated-stable-extract-v1",
                        "independent-checked-in-fixture-controls",
                        independent_members(service.records("FIXTURE_ALPHA", collection), key),
                    )
                )
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): tuple(
                    configured
                )
            }
            with native_pipeline(
                connection_factory,
                (installation,),
                bindings,
                objects,
                publisher,
                "sap-lab-verified-" + uuid.uuid4().hex,
            ) as pipeline:
                runner = SapB1SyncRunnerV1(
                    tuple(executors),
                    lambda: demo.drain_sync_deliveries(
                        pipeline, connection_factory, installation, objects
                    ),
                    lambda: demo.ground_pending(connection_factory, installation, clock=clock),
                )
                result = runner.run_verified_cycle(tuple(controls))
            assert result.transport.pages == 16
            assert set(result.transport.completed_resources) == set(RESOURCE_KEYS)
            assert result.coverage.state == "verified_under_declared_controls"
            assert result.coverage.verified_collection_eligible
            assert [row.member_count for row in result.coverage.resources] == [32] * 4
            assert service.contact_count == 48 and service.active_sessions == 0
            app = demo.read_existing_app(connection_factory, installation, clock=clock)
            assert len(app["originals"]) == 128 and app["next_after_evidence_id"] is None
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(128,)]
            assert _query(
                connection_factory,
                "SELECT count(*) FROM evidence.route_outbox WHERE status='pending' AND attempts=0",
            ) == [(128,)]
            contacts = service.contact_count
            verifier = SapB1CoverageVerifierV1(tuple(executors))
            original_members = controls[0].expected_members
            assert original_members
            wrong = replace(
                controls[0],
                expected_members=((original_members[0][0], "0" * 64), *original_members[1:]),
            )
            rejected = verifier.verify((wrong, *controls[1:]))
            assert rejected.state == "unreconciled" and not rejected.verified_collection_eligible
            corrected = verifier.verify(tuple(controls))
            assert corrected.verified_collection_eligible
            assert service.contact_count == contacts
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(128,)]
    finally:
        publisher.close()
