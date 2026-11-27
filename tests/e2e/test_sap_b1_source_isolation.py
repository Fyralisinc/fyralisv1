"""Same remote company/key at two approved opaque sources stays isolated natively.

The completed-primary setup below isolates the actual release owner; it does not
claim that a production SAP grounding policy has been configured or qualified.
"""

import hashlib
import os
import uuid

import pytest

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.sap_b1_authority import current_sap_b1_authority_v1
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    KafkaConfirmedPublisher,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1CredentialsV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion.sap_b1 import sap_compartments
from tests.app.test_sap_b1_authority_postgres import completed_grounding_fixture
from tests.e2e.test_sap_b1_backbone import NOW, approved, native_pipeline, tls
from tests.support.erp_synthetic import await_result, kafka_config, s3_config
from tests.support.sap_b1_simulator import SapB1Simulator

pytestmark = pytest.mark.skipif(
    not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="actual encrypted native harness required",
)
TENANT = "sap-source-isolation-fixture"
SOURCE_IDS = ("sap-fixture-source-a", "sap-fixture-source-b")


def test_same_company_and_item_keys_at_two_opaque_sources_are_isolated_natively(
    connection_factory,
):
    server, client = tls()
    provision_ingestion_topics_v1(kafka_config())
    publisher = KafkaConfirmedPublisher(kafka_config())
    credential_reads = []
    try:
        with (
            SapB1Simulator(server, service_path="/proxy/b1s/v2") as first,
            SapB1Simulator(server, service_path="/proxy/b1s/v2") as second,
            S3RawObjectStore(s3_config()) as objects,
        ):
            services = (first, second)
            assert first.service_root != second.service_root
            assert first.records("FIXTURE_ALPHA", "Items") == second.records(
                "FIXTURE_ALPHA", "Items"
            )
            assert len(first.records("FIXTURE_ALPHA", "Items")) == 32
            configs = tuple(
                SapB1ConfigV1(
                    service_root=service.service_root, company_db="FIXTURE_ALPHA", resource="Items"
                )
                for service in services
            )
            configured = tuple(
                approved(
                    connection_factory,
                    config,
                    tenant=TENANT,
                    installation_id="opaque-installation-" + str(index),
                    source_id=source,
                )
                for index, (source, config) in enumerate(zip(SOURCE_IDS, configs, strict=True))
            )
            installations = tuple(entry[1] for entry in configured)
            assert tuple(str(current.source_instance_id) for current in installations) == SOURCE_IDS
            assert installations[0].authority_digest != installations[1].authority_digest

            def credential(index):
                def resolve(_):
                    credential_reads.append(index)
                    value = services[index].credentials("FIXTURE_ALPHA")
                    return SapB1CredentialsV1(
                        value["CompanyDB"], value["UserName"], value["Password"]
                    )

                return resolve

            # A valid installation cannot be transplanted to the other approved root.
            # This actual native executor rejection must precede credential and HTTP I/O.
            wrong = SapB1CloudExecutorV1(
                configured[0][0],
                installations[0],
                configs[1],
                credential(0),
                objects,
                objects,
                publisher,
                lambda: NOW,
                provider_ssl_context=client,
            )
            with pytest.raises(AcquisitionStateConflict):
                wrong.process_one()
            assert credential_reads == []
            assert all(
                not service.contacts and service.active_sessions == 0 for service in services
            )
            assert all(
                state.cursor(current, resource).cursor_version == 0
                for state, current, resource in configured
            )

            bindings = {
                (str(current.tenant_id), str(current.source_instance_id)): (config,)
                for current, config in zip(installations, configs, strict=True)
            }
            outcomes_by_source = {}
            captures = []
            with native_pipeline(
                connection_factory,
                installations,
                bindings,
                objects,
                publisher,
                "sap-opaque-" + uuid.uuid4().hex,
            ) as pipeline:
                for index, ((state, current, _resource), config) in enumerate(
                    zip(configured, configs, strict=True)
                ):
                    executor = SapB1CloudExecutorV1(
                        state,
                        current,
                        config,
                        credential(index),
                        objects,
                        objects,
                        publisher,
                        lambda: NOW,
                        provider_ssl_context=client,
                    )
                    captured = executor.process_one()
                    captures.append(captured)
                    assert (
                        captured.cursor.cursor_version == 1 and not captured.cursor.cycle_complete
                    )
                    raw = objects.read(captured.receipt.object_receipt.object_key)
                    assert raw == services[index].expected_page("FIXTURE_ALPHA", "Items")
                    assert captured.receipt.page_digest == hashlib.sha256(raw).hexdigest()
                    assert len(await_result(pipeline.raw_worker.process_one).publish_receipts) == 8
                    outcomes = [
                        await_result(pipeline.canonical_worker.process_one) for _ in range(8)
                    ]
                    assert all(
                        outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
                        for outcome in outcomes
                    )
                    with connection_factory() as connection:
                        assert connection.execute(
                            "SELECT count(*) FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s AND evidence_id=ANY(%s)",
                            (
                                current.tenant_id,
                                current.source_instance_id,
                                [outcome.evidence_id for outcome in outcomes],
                            ),
                        ).fetchone() == (8,)
                    outcomes_by_source[str(current.source_instance_id)] = outcomes
            assert credential_reads == [0, 1]
            assert all(
                len(service.contacts) == 3 and service.active_sessions == 0 for service in services
            )
            assert [entry["operation"] for service in services for entry in service.contacts] == [
                "Login",
                "Items",
                "Logout",
            ] * 2
            assert captures[0].receipt.page_digest == captures[1].receipt.page_digest
            assert (
                captures[0].receipt.object_receipt.object_key
                != captures[1].receipt.object_receipt.object_key
            )

            with connection_factory() as connection:
                rows = connection.execute(
                    """SELECT item.source_instance_id,item.source_item_key,item.source_locator,
                    work.primary_object_claim->>'reference_value',item.content::jsonb->>'ItemCode'
                    FROM evidence.source_items source
                    JOIN evidence.items item ON item.tenant_id=source.tenant_id
                        AND item.evidence_id=source.current_head_evidence_id
                    JOIN ingestion.grounding_readiness_work work ON work.tenant_id=item.tenant_id
                        AND work.evidence_id=item.evidence_id
                    WHERE source.tenant_id=%s ORDER BY item.source_instance_id,item.source_item_key""",
                    (TENANT,),
                ).fetchall()
                assert len(rows) == 16
                assert connection.execute(
                    "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE tenant_id=%s AND outcome='EVIDENCE_STORED_PENDING_GROUNDING'",
                    (TENANT,),
                ).fetchone() == (16,)
            per_source = {
                source: [row for row in rows if row[0] == source] for source in SOURCE_IDS
            }
            for source, records in per_source.items():
                prefix = hashlib.sha256(source.encode()).hexdigest()
                assert len(records) == 8
                assert {record[4] for record in records} == {
                    f"A-{index:03}" for index in range(1, 9)
                }
                assert all(record[1] == f"{prefix}/Items/{record[4]}" for record in records)
                assert all(
                    record[2] == f"sap-b1://{prefix}/Items/{record[4]}" for record in records
                )
                assert {record[3] for record in records} == {f"{prefix}/Items"}
            assert not {row[1] for row in per_source[SOURCE_IDS[0]]} & {
                row[1] for row in per_source[SOURCE_IDS[1]]
            }
            assert not {row[2] for row in per_source[SOURCE_IDS[0]]} & {
                row[2] for row in per_source[SOURCE_IDS[1]]
            }
            assert not {row[3] for row in per_source[SOURCE_IDS[0]]} & {
                row[3] for row in per_source[SOURCE_IDS[1]]
            }

            # Explicit completed-primary fixtures prove actual release/principal isolation,
            # while the other fourteen canonical snapshots remain pending grounding.
            ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
            authorization = AuthorizationCoordinator(connection_factory, clock=FrozenClock(NOW))
            selected = []
            principals = []
            for current in installations:
                source = str(current.source_instance_id)
                authority = current_sap_b1_authority_v1(connection_factory, current)
                expected_compartments = frozenset(
                    {"sap_b1.source:" + hashlib.sha256(source.encode()).hexdigest()}
                )
                assert (
                    authority.required_compartments
                    == sap_compartments(source)
                    == expected_compartments
                )
                outcome = outcomes_by_source[source][0]
                completed_grounding_fixture(connection_factory, outcome, current=current)
                principal = PrincipalContext(
                    tenant_id=current.tenant_id,
                    principal_id=PrincipalId("opaque-source-reader"),
                    compartments=expected_compartments,
                    policy_version=1,
                )
                ready = authorization.evaluate(
                    tenant_id=current.tenant_id,
                    grounding_work_id=outcome.grounding_work_id,
                    principal=principal,
                )
                assert ready.decision == "READY_FOR_THINK"
                assert authorization.route_is_currently_authorized(
                    tenant_id=current.tenant_id,
                    route_event_id=ready.route_event_id,
                    principal=principal,
                )
                selected.append(ready)
                principals.append(principal)
            evidence_ids = tuple(ready.evidence_id for ready in selected)
            for index, principal in enumerate(principals):
                own, other = selected[index], selected[1 - index]
                assert ledger.get(TENANT, own.evidence_id, principal) is not None
                assert ledger.get(TENANT, other.evidence_id, principal) is None
                visible = ledger.get_many(TENANT, evidence_ids, principal)
                assert len(visible) == 1 and visible[0].evidence_id == own.evidence_id
                visible = ledger.through_sequence(TENANT, 100, principal)
                assert len(visible) == 1 and visible[0].evidence_id == own.evidence_id
                assert not authorization.route_is_currently_authorized(
                    tenant_id=TENANT, route_event_id=other.route_event_id, principal=principal
                )
            assert all(
                len(service.contacts) == 3 and service.active_sessions == 0 for service in services
            )
    finally:
        publisher.close()
