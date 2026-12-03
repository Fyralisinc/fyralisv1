"""SAP HTTPS -> encrypted native custody -> real grounding -> native app, no Think."""

import json
import os
import subprocess
import sys
import uuid

from psycopg.conninfo import conninfo_to_dict, make_conninfo

from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1CredentialsV1
from fyralis.foundation import FrozenClock
from tests.deployment.test_sap_b1_app_flow_postgres import _query, assert_native_app_controls
from tests.deployment.test_sap_b1_demo import PATH, demo
from tests.e2e.test_sap_b1_backbone import NOW, approved, native_pipeline, tls
from tests.e2e.test_sap_b1_backbone import pytestmark as pytestmark
from tests.support.erp_synthetic import await_result, kafka_config, s3_config
from tests.support.sap_b1_simulator import SapB1Simulator


def test_sap_native_page_grounding_app_and_credential_free_replay(connection_factory, tmp_path):
    server, client = tls()
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    publisher = KafkaConfirmedPublisher(config)
    try:
        with (
            SapB1Simulator(server, service_path="/proxy/b1s/v2") as service,
            S3RawObjectStore(s3_config()) as objects,
        ):
            binding = SapB1ConfigV1(
                service_root=service.service_root, company_db="FIXTURE_ALPHA", resource="Items"
            )
            state, installation, _ = approved(connection_factory, binding)
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): (binding,)
            }
            group = "sap-app-" + uuid.uuid4().hex
            with native_pipeline(
                connection_factory, (installation,), bindings, objects, publisher, group
            ) as pipeline:
                credentials = service.credentials()
                executor = SapB1CloudExecutorV1(
                    state,
                    installation,
                    binding,
                    lambda _: SapB1CredentialsV1(
                        credentials["CompanyDB"], credentials["UserName"], credentials["Password"]
                    ),
                    objects,
                    objects,
                    publisher,
                    lambda: NOW,
                    provider_ssl_context=client,
                )
                captured = executor.process_one()
                assert objects.read(
                    captured.receipt.object_receipt.object_key
                ) == service.expected_page("FIXTURE_ALPHA", "Items")
                assert len(await_result(pipeline.raw_worker.process_one).publish_receipts) == 8
                for _ in range(8):
                    assert (
                        await_result(pipeline.canonical_worker.process_one).outcome
                        == "EVIDENCE_STORED_PENDING_GROUNDING"
                    )
            before = _query(
                connection_factory,
                "SELECT evidence_id, raw_lineage, outcome, stream_name, partition_id, offset_id FROM ingestion.normalized_delivery_receipts ORDER BY evidence_id, offset_id",
            )
            assert len(before) == 8
            clock = FrozenClock(NOW)
            grounded = demo.ground_existing(connection_factory, installation, clock=clock)
            assert len(grounded["decisions"]) == 8
            app = demo.read_existing_app(connection_factory, installation, clock=clock)
            assert len(app["originals"]) == 8
            assert _query(
                connection_factory,
                "SELECT count(*) FROM evidence.route_outbox WHERE status='pending' AND attempts=0",
            ) == [(8,)]
            contacts = list(service.contacts)
            # Fresh workers reconsume original encrypted raw and normalized messages;
            # there is no executor, credential resolver or SAP call on this path.
            with native_pipeline(
                connection_factory,
                (installation,),
                bindings,
                objects,
                publisher,
                group + "-replay",
                canonical_group=group + "-canonical",
            ) as replay:
                assert len(await_result(replay.raw_worker.process_one).publish_receipts) == 8
                for _ in range(8):
                    assert (
                        await_result(replay.canonical_worker.process_one).outcome
                        == "EVIDENCE_STORED_PENDING_GROUNDING"
                    )
            assert service.contacts == contacts
            after = _query(
                connection_factory,
                "SELECT evidence_id, raw_lineage, outcome, stream_name, partition_id, offset_id FROM ingestion.normalized_delivery_receipts ORDER BY evidence_id, offset_id",
            )
            assert len(after) == 16
            assert all(row in after for row in before)
            assert {row[0] for row in after} == {row[0] for row in before}
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(8,)]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (8,)
            ]
            repeated = demo.ground_existing(connection_factory, installation, clock=clock)
            assert all(batch["claimed"] == 0 for batch in repeated["batches"])
            assert [row["route_event_id"] for row in repeated["decisions"]] == [
                row["route_event_id"] for row in grounded["decisions"]
            ]
            # A new interpreter reconstructs only the app tool and its native stores.
            with connection_factory() as connection:
                # libpq's reported DSN omits the effective password. The isolated
                # child intentionally inherits no PostgreSQL credential environment.
                dsn = make_conninfo(connection.info.dsn, password=connection.info.password)
                if not conninfo_to_dict(dsn).get("password"):
                    raise RuntimeError("cold native app bundle lacks explicit authentication")
            bundle = tmp_path / "cold-native-app.json"
            demo.write_json(
                bundle, {"dsn": dsn, "installation": installation.model_dump(mode="json")}
            )
            assert bundle.stat().st_mode & 0o777 == 0o600
            script = (
                "import importlib.util,json,sys,psycopg;"
                "from fyralis.connectors.runtime import AcquisitionInstallationV1;"
                "spec=importlib.util.spec_from_file_location('sap_demo',sys.argv[1]);"
                "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);"
                "b=m.load(__import__('pathlib').Path(sys.argv[2]));"
                "i=AcquisitionInstallationV1.model_validate(b['installation']);"
                "r=m.read_existing_app(lambda:psycopg.connect(b['dsn']),i);"
                "print(json.dumps(r,sort_keys=True))"
            )
            cold = subprocess.run(
                [sys.executable, "-c", script, str(PATH), str(bundle)],
                capture_output=True,
                text=True,
                timeout=30,
                env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
            )
            assert cold.returncode == 0, (
                "cold native app boundary failed; private stderr retained locally"
            )
            assert json.loads(cold.stdout) == app
            assert service.contacts == contacts and len(contacts) == 3
            assert_native_app_controls(connection_factory, installation, clock=clock)
            assert _query(connection_factory, "SELECT count(*) FROM semantic_runs.runs") == [(0,)]
    finally:
        publisher.close()
