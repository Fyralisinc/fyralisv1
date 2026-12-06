"""Strict local SAP simulator through the actual encrypted native ingestion owners."""

import hashlib
import json
import os
import ssl
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    KafkaConfirmedPublisher,
    PostgresAcquisitionState,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1, sap_b1_authority_digest
from fyralis.connectors.sap_b1.alternate_types import (
    alternate_ingress,
    sap_b1_alternate_authority_digest,
)
from fyralis.connectors.sap_b1.real_types import (
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV2,
    sap_b1_real_authority_digest,
)
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1CredentialsV1
from fyralis.foundation import SourceInstanceId, TenantId
from tests.support.erp_synthetic import kafka_config, s3_config
from tests.support.sap_b1_simulator import SapB1Simulator

pytestmark = pytest.mark.skipif(
    not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="actual encrypted native harness required",
)
NOW = datetime(2026, 11, 26, 1, tzinfo=UTC)


def tls():
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(
        os.environ["FYRALIS_ERP_TLS_SERVER_CERTIFICATE"], os.environ["FYRALIS_ERP_TLS_SERVER_KEY"]
    )
    client = ssl.create_default_context(cafile=os.environ["FYRALIS_ERP_TLS_CA"])
    return server, client


def approved(
    connect,
    config,
    *,
    generation=1,
    tenant="sap_fixture_tenant",
    installation_id=None,
    source_id=None,
):
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId(tenant),
        source_instance_id=SourceInstanceId(
            source_id
            or {"FIXTURE_ALPHA": "sap-fixture-source-a", "FIXTURE_BETA": "sap-fixture-source-b"}[
                config.company_db
            ]
        ),
        connector_installation_id=installation_id or "sap-fixture-" + uuid.uuid4().hex,
        installation_generation=generation,
        source_type="sap_b1",
        authority_digest=(
            sap_b1_authority_digest(config)
            if isinstance(config, SapB1ConfigV1)
            else sap_b1_real_authority_digest(config)
            if isinstance(config, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
            else sap_b1_alternate_authority_digest(config)
        ),
        credential_reference=config.credential_ref,
        enabled=True,
    )
    state = PostgresAcquisitionState(connect)
    state.register_installation(installation, now=NOW)
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=generation,
        resource_id=config.resource,
        lane=AcquisitionLaneV1.LIVE,
    )
    state.register_resource(resource, now=NOW)
    return state, installation, resource


def test_smallest_sap_page_native_exact_custody(connection_factory):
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
                service_root=service.service_root,
                company_db="FIXTURE_ALPHA",
                resource="Items",
                credential_ref="secret://sap-b1",
            )
            state, installation, resource = approved(connection_factory, binding)
            creds = service.credentials()
            executor = SapB1CloudExecutorV1(
                state,
                installation,
                binding,
                lambda _: SapB1CredentialsV1(
                    creds["CompanyDB"], creds["UserName"], creds["Password"]
                ),
                objects,
                objects,
                publisher,
                lambda: NOW,
                provider_ssl_context=client,
            )
            captured = executor.process_one()
            assert captured.cursor.cursor_version == 1
            assert not captured.cursor.cycle_complete
            receipt = captured.receipt
            raw = objects.read(receipt.object_receipt.object_key)
            assert raw == service.expected_page("FIXTURE_ALPHA", "Items")
            assert hashlib.sha256(raw).hexdigest() == service.expected_digest(
                "FIXTURE_ALPHA", "Items"
            )
            assert receipt.page_digest == hashlib.sha256(raw).hexdigest()
            assert len([c for c in service.contacts if c["operation"] == "Items"]) == 1
            assert state.cursor(installation, resource).cursor_value == captured.cursor.cursor_value
            output = os.environ.get("FYRALIS_SAP_PAGE_RECEIPT")
            if output:
                Path(output).write_text(
                    json.dumps(
                        {
                            "schema_version": "sap-b1-native-page-proof-v1",
                            "status": "passed",
                            "raw_sha256": hashlib.sha256(raw).hexdigest(),
                            "raw_length": len(raw),
                            "cursor_version": 1,
                            "physical_contacts": len(service.contacts),
                            "provider_reads": 1,
                            "raw_object_key": receipt.object_receipt.object_key,
                            "source": "sap_b1",
                            "protocol": "v2",
                            "scope": "local-simulator-native-TLS-PostgreSQL-S3-KMS-Kafka",
                        },
                        indent=2,
                    )
                    + "\n"
                )
    finally:
        publisher.close()


def native_pipeline(
    connect, installations, bindings, objects, publisher, group, *, canonical_group=None
):
    from contextlib import ExitStack, contextmanager
    from types import SimpleNamespace

    from fyralis.app.sap_b1_ingestion_capability import sap_b1_broker_for_delivery_v1
    from fyralis.app.sap_b1_runtime import (
        build_sap_b1_evidence_worker_v1,
        build_sap_b1_raw_worker_v1,
    )
    from fyralis.connectors.runtime import KafkaManualConsumer, KafkaNormalizationBroker
    from tests.support.erp_capacity import RecordedConsumer, canonical_failure_evidence
    from tests.support.sap_b1_trace import NativeSapTrace

    @contextmanager
    def opened():
        with ExitStack() as stack:
            config = kafka_config()
            raw = KafkaManualConsumer(
                config, topics=("fyralis.v1.raw.sap_b1",), group_id=group + "-raw"
            )
            stack.callback(raw.close)
            canonical = KafkaManualConsumer(
                config,
                topics=("fyralis.v1.normalized.sap_b1", "fyralis.v1.control.sap_b1"),
                group_id=canonical_group or group + "-canonical",
                accepted_stages=("normalized", "control"),
            )
            stack.callback(canonical.close)
            trace = NativeSapTrace(
                connect,
                group,
                approved_ingresses=frozenset(
                    "sap_b1_poll"
                    if isinstance(binding, SapB1ConfigV1)
                    else {"database": "sap_b1_database_poll", "di_api": "sap_b1_di_api_poll"}[
                        binding.method
                    ]
                    if isinstance(binding, (SapB1DatabaseConfigV2, SapB1DiApiConfigV2))
                    else alternate_ingress(binding)
                    for configs in bindings.values()
                    for binding in configs
                ),
            )
            raw_recorded = RecordedConsumer(raw)
            raw_worker = build_sap_b1_raw_worker_v1(
                bindings=bindings,
                consumer=raw_recorded,
                objects=objects,
                broker=KafkaNormalizationBroker(publisher),
                broker_for_delivery=lambda d: sap_b1_broker_for_delivery_v1(
                    publisher, d, topic_partitions=config.topic_partitions
                ),
            )
            recorded = RecordedConsumer(canonical)
            canonical_worker = build_sap_b1_evidence_worker_v1(
                connect=connect,
                authority_connect=connect,
                installations=installations,
                consumer=recorded,
                cluster_id="sap-b1-native",
                clock=lambda: NOW,
                bindings=bindings,
            )

            def observed_canonical():
                with canonical_failure_evidence(
                    connect,
                    recorded,
                    profile="sap-b1-simulator",
                    capture_id="0" * 32,
                    raw_partition=0,
                    raw_offset=0,
                    raw_delivery_order=[],
                ):
                    return canonical_worker.process_one()

            status = "complete"
            try:
                yield SimpleNamespace(
                    raw_worker=trace.wrap_raw_worker(raw_worker, raw_recorded),
                    canonical_worker=trace.wrap_canonical_worker(
                        SimpleNamespace(process_one=observed_canonical), recorded
                    ),
                    raw_consumer=raw,
                    canonical_consumer=canonical,
                )
            except BaseException:
                status = "failed"
                raise
            finally:
                trace.persist(status)

    return opened()


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_complete_sap_collections_native_canonical_and_cold_replay(
    connection_factory, version, tmp_path
):
    import time

    from fyralis.connectors.runtime.types import RawDeliveryV1, deserialize_raw_capture_message
    from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
    from tests.support.erp_synthetic import await_result

    server, client = tls()
    config = kafka_config()
    start = time.monotonic()
    provision_ingestion_topics_v1(config)
    publisher = KafkaConfirmedPublisher(config)
    captures = []
    expected = []
    normalized = []
    try:
        with (
            SapB1Simulator(server, service_path="/proxy/b1s/" + version) as service,
            S3RawObjectStore(s3_config()) as objects,
        ):
            installations = []
            bindings = {}
            configured = []
            for company in ("FIXTURE_ALPHA", "FIXTURE_BETA"):
                current_configs = []
                for resource in ("Items", "BusinessPartners", "Orders", "Invoices"):
                    binding = SapB1ConfigV1(
                        service_root=service.service_root,
                        company_db=company,
                        resource=resource,
                        credential_ref="secret://sap-b1",
                    )
                    state, installation, _ = approved(
                        connection_factory, binding, installation_id="sap-complete-" + company
                    )
                    current_configs.append(binding)
                    configured.append((state, installation, binding))
                    expected.extend(service.records(company, resource))
                installations.append(installation)
                bindings[(str(installation.tenant_id), str(installation.source_instance_id))] = (
                    tuple(current_configs)
                )
            group = "sap-complete-" + uuid.uuid4().hex
            with native_pipeline(
                connection_factory, tuple(installations), bindings, objects, publisher, group
            ) as pipeline:
                for state, installation, binding in configured:
                    creds = service.credentials(binding.company_db)
                    executor = SapB1CloudExecutorV1(
                        state,
                        installation,
                        binding,
                        lambda _, v=creds: SapB1CredentialsV1(
                            v["CompanyDB"], v["UserName"], v["Password"]
                        ),
                        objects,
                        objects,
                        publisher,
                        lambda: NOW,
                        provider_ssl_context=client,
                    )
                    for page_index in range(4):
                        result = executor.process_one()
                        assert result.cursor.cursor_version == page_index + 1
                        assert result.cursor.cycle_complete == (page_index == 3)
                        assert objects.read(
                            result.receipt.object_receipt.object_key
                        ) == service.expected_page(
                            binding.company_db, binding.resource, skip=page_index * 8
                        )
                        captures.append(result)
                        raw_outcome = await_result(pipeline.raw_worker.process_one)
                        assert len(raw_outcome.publish_receipts) == 8
                        normalized.extend(raw_outcome.publish_receipts)
                        for _ in range(8):
                            assert (
                                await_result(pipeline.canonical_worker.process_one).outcome
                                == "EVIDENCE_STORED_PENDING_GROUNDING"
                            )
            assert len(captures) == 32 and len(normalized) == 256
            assert len(service.contacts) == 96 and service.active_sessions == 0
            with connection_factory() as connection:
                rows = connection.execute(
                    "SELECT content FROM evidence.items ORDER BY content"
                ).fetchall()
                assert len(rows) == 256
                actual = sorted(
                    (json.loads(row[0]) for row in rows),
                    key=lambda r: json.dumps(r, sort_keys=True),
                )
                wanted = sorted(expected, key=lambda r: json.dumps(r, sort_keys=True))
                assert actual == wanted
                assert connection.execute(
                    "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE outcome='EVIDENCE_STORED_PENDING_GROUNDING'"
                ).fetchone() == (256,)
            # Cold replay uses only immutable raw objects/config, no provider/session/credential.
            normalizer = SapB1RawNormalizerV1(bindings)
            replay_hashes = []
            cold_deliveries = []
            for captured in captures:
                receipt = captured.receipt
                command = state.capture_command(
                    next(
                        i
                        for i in installations
                        if i.source_instance_id == receipt.source_instance_id
                    ),
                    receipt.capture_id,
                )
                # Reload the canonical raw broker message from its exact immutable command/receipt.
                from fyralis.connectors.runtime.types import raw_broker_message_for_capture_v3

                wire = raw_broker_message_for_capture_v3(command, receipt.object_receipt)
                delivery = RawDeliveryV1(
                    stream_name=command.stream_name,
                    partition=receipt.broker_receipt.partition,
                    offset=receipt.broker_receipt.offset,
                    message=wire,
                )
                message = deserialize_raw_capture_message(wire)
                replay = normalizer(
                    message, objects.read(receipt.object_receipt.object_key), delivery
                )
                replay_hashes.extend(hashlib.sha256(o.payload).hexdigest() for o in replay)
                import base64

                cold_deliveries.append(
                    {
                        "message": base64.b64encode(wire).decode(),
                        "raw": base64.b64encode(
                            objects.read(receipt.object_receipt.object_key)
                        ).decode(),
                        "partition": delivery.partition,
                        "offset": delivery.offset,
                    }
                )
            assert sorted(replay_hashes) == sorted(o.message_digest for o in normalized)
            cold_bundle = tmp_path / (version + "-cold.json")
            cold_bundle.write_text(
                json.dumps(
                    {
                        "bindings": [
                            {
                                "tenant_id": key[0],
                                "source_instance_id": key[1],
                                "configs": [c.model_dump(mode="json") for c in values],
                            }
                            for key, values in bindings.items()
                        ],
                        "deliveries": cold_deliveries,
                    }
                )
            )
            import subprocess
            import sys

            cold = subprocess.run(
                [sys.executable, "-m", "fyralis.connectors.sap_b1.replay", str(cold_bundle)],
                capture_output=True,
                text=True,
                timeout=30,
                env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
            )
            assert cold.returncode == 0, cold.stderr
            assert json.loads(cold.stdout) == replay_hashes
            assert len(service.contacts) == 96 and service.active_sessions == 0
            output = os.environ.get("FYRALIS_SAP_NATIVE_RECEIPT")
            if output:
                path = Path(output).with_name(Path(output).stem + "-" + version + ".json")
                path.write_text(
                    json.dumps(
                        {
                            "schema_version": "sap-b1-native-collections-v1",
                            "status": "passed",
                            "protocol": version,
                            "pages": 32,
                            "records": 256,
                            "physical_contacts": 96,
                            "sessions_remaining": 0,
                            "raw_digests": [r.receipt.page_digest for r in captures],
                            "normalized_digests": sorted(replay_hashes),
                            "canonical_content_digest": hashlib.sha256(
                                json.dumps(wanted, sort_keys=True, separators=(",", ":")).encode()
                            ).hexdigest(),
                            "operation_wall_seconds": time.monotonic() - start,
                            "scope": "strict-local-simulator-native-only",
                        },
                        indent=2,
                    )
                    + "\n"
                )
    finally:
        publisher.close()


def configured_environment(database_url):
    from fyralis import __version__
    from fyralis.app.commands import ROLE_SPECS, RuntimeRole

    return {
        "FYRALIS_ROLE": "poll-backfill",
        "FYRALIS_RELEASE_VERSION": __version__,
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "true",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(
            ROLE_SPECS[RuntimeRole.POLL_BACKFILL].database_connections_per_pod
        ),
        "FYRALIS_DATABASE_URL": database_url,
        "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": os.environ["FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"],
        "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        "FYRALIS_RAW_KAFKA_SSL_CA_LOCATION": os.environ["FYRALIS_ERP_KAFKA_SSL_CA_LOCATION"],
        "FYRALIS_RAW_KAFKA_SSL_CERTIFICATE_LOCATION": os.environ[
            "FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION"
        ],
        "FYRALIS_RAW_KAFKA_SSL_KEY_LOCATION": os.environ["FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION"],
        "FYRALIS_RAW_S3_BUCKET": os.environ["FYRALIS_ERP_RAW_BUCKET"],
        "FYRALIS_RAW_S3_ENDPOINT_URL": os.environ["FYRALIS_ERP_S3_ENDPOINT"],
        "FYRALIS_RAW_S3_REGION": "us-east-1",
        "FYRALIS_RAW_S3_RETENTION_CLASS": "sap-simulator",
        "FYRALIS_RAW_S3_SERVER_SIDE_ENCRYPTION": "aws:kms",
        "FYRALIS_RAW_S3_KMS_KEY_ID": os.environ["FYRALIS_ERP_S3_KMS_KEY_ID"],
    }


def test_configured_cli_two_live_cycles_update_without_reset_and_no_implicit_reads(
    connection_factory, postgres_database_url, tmp_path, monkeypatch
):
    from fyralis.app.sap_b1_runtime import main
    from tests.support.erp_synthetic import await_result

    server, _client = tls()
    provision_ingestion_topics_v1(kafka_config())
    publisher = KafkaConfirmedPublisher(kafka_config())
    try:
        with (
            SapB1Simulator(server, service_path="/proxy/b1s/v2") as service,
            S3RawObjectStore(s3_config()) as objects,
        ):
            binding = SapB1ConfigV1(
                service_root=service.service_root, company_db="FIXTURE_ALPHA", resource="Items"
            )
            state, installation, resource = approved(connection_factory, binding)
            public = tmp_path / "approved.json"
            public.write_text(
                json.dumps(
                    {
                        "installation": installation.model_dump(mode="json"),
                        "configs": [binding.model_dump(mode="json")],
                    }
                )
            )
            secret = tmp_path / "mounted.json"
            secret.write_text(
                json.dumps(
                    {"credential_reference": binding.credential_ref, **service.credentials()}
                )
            )
            secret.chmod(0o600)
            for key, value in configured_environment(postgres_database_url).items():
                monkeypatch.setenv(key, value)
            args = [
                "--role",
                "poll-backfill",
                "--config",
                str(public),
                "--credential-file",
                str(secret),
                "--ca-file",
                os.environ["FYRALIS_ERP_TLS_CA"],
                "--once",
            ]
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): (binding,)
            }
            with native_pipeline(
                connection_factory,
                (installation,),
                bindings,
                objects,
                publisher,
                "sap-refresh-" + uuid.uuid4().hex,
            ) as pipeline:
                for cycle in range(2):
                    if cycle:
                        service._records["FIXTURE_ALPHA"]["Items"][0]["ItemName"] = (
                            "Explicitly updated fabricated item"
                        )
                    for page in range(4):
                        assert main(args + (["--refresh"] if cycle and page == 0 else [])) == 0
                        assert (
                            len(await_result(pipeline.raw_worker.process_one).publish_receipts) == 8
                        )
                        for _ in range(8):
                            assert (
                                await_result(pipeline.canonical_worker.process_one).outcome
                                == "EVIDENCE_STORED_PENDING_GROUNDING"
                            )
                    assert state.cursor(installation, resource).cycle_complete
                    contacts = len(service.contacts)
                    assert main(args) == 0
                    assert len(service.contacts) == contacts
            assert len(service.contacts) == 24 and service.active_sessions == 0
            assert state.cursor(installation, resource).cursor_version == 8
            with connection_factory() as connection:
                assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (64,)
                assert connection.execute(
                    "SELECT count(*) FROM evidence.source_items"
                ).fetchone() == (32,)
                changed = connection.execute(
                    "SELECT item.content FROM evidence.source_items source JOIN evidence.items item ON item.evidence_id=source.current_head_evidence_id WHERE item.content LIKE %s",
                    ("%Explicitly updated fabricated item%",),
                ).fetchall()
                assert len(changed) == 1
    finally:
        publisher.close()


def test_logout_fault_retains_page_pauses_and_explicit_resume_replays_to_canonical(
    connection_factory,
):
    from fyralis.connectors.runtime import AcquisitionStateConflict
    from tests.support.erp_synthetic import await_result

    server, client = tls()
    provision_ingestion_topics_v1(kafka_config())
    publisher = KafkaConfirmedPublisher(kafka_config())
    try:
        with (
            SapB1Simulator(
                server, service_path="/proxy/b1s/v2", fault="logout_failure", session_limit=1
            ) as service,
            S3RawObjectStore(s3_config()) as objects,
        ):
            binding = SapB1ConfigV1(
                service_root=service.service_root, company_db="FIXTURE_ALPHA", resource="Items"
            )
            state, installation, resource = approved(connection_factory, binding)
            creds = service.credentials()
            credential_reads = []

            def credential(_):
                credential_reads.append(1)
                return SapB1CredentialsV1(creds["CompanyDB"], creds["UserName"], creds["Password"])

            executor = SapB1CloudExecutorV1(
                state,
                installation,
                binding,
                credential,
                objects,
                objects,
                publisher,
                lambda: NOW,
                provider_ssl_context=client,
            )
            result = executor.process_one()
            assert result.attempt.provider_condition == "sap_session_cleanup_required"
            assert (
                result.cursor.cursor_version == 1
                and state.cursor(installation, resource) == result.cursor
            )
            assert objects.read(result.receipt.object_receipt.object_key) == service.expected_page(
                "FIXTURE_ALPHA", "Items"
            )
            assert len(service.contacts) == 3 and service.active_sessions == 1
            with pytest.raises(AcquisitionStateConflict):
                executor.process_one()
            assert len(credential_reads) == 1 and len(service.contacts) == 3
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): (binding,)
            }
            group = "sap-cleanup-" + uuid.uuid4().hex
            with native_pipeline(
                connection_factory, (installation,), bindings, objects, publisher, group
            ) as pipeline:
                assert len(await_result(pipeline.raw_worker.process_one).publish_receipts) == 8
                for _ in range(8):
                    assert (
                        await_result(pipeline.canonical_worker.process_one).outcome == "QUARANTINED"
                    )
            with connection_factory() as connection:
                assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
                assert connection.execute(
                    "SELECT count(*) FROM ingestion.pipeline_delivery_receipts WHERE outcome='QUARANTINED'"
                ).fetchone() == (8,)
            # Local simulator operator repairs its retained remote session; no automatic HTTP retry.
            service.fault = None
            # Explicit simulator operator session lifecycle contact; distinct from native read budget.
            import http.client
            from urllib.parse import urlsplit

            endpoint = urlsplit(service.service_root)
            connection = http.client.HTTPSConnection(
                endpoint.hostname, endpoint.port, context=client, timeout=2
            )
            try:
                connection.request(
                    "POST",
                    endpoint.path + "/Logout",
                    body=b"",
                    headers={
                        "Cookie": "B1SESSION="
                        + next(iter(service._sessions))
                        + "; ROUTEID=.fixture"
                    },
                )
                cleanup = connection.getresponse()
                assert cleanup.status == 204 and cleanup.read() == b""
            finally:
                connection.close()
            assert service.active_sessions == 0
            state.set_paused(
                installation,
                paused=False,
                operator_id="fabricated-operator",
                reason="explicit session cleanup completed",
                now=NOW,
            )
            # Existing broker replay: fresh raw consumer group, same canonical committed group.
            with native_pipeline(
                connection_factory,
                (installation,),
                bindings,
                objects,
                publisher,
                group + "-operator-replay",
                canonical_group=group + "-canonical",
            ) as pipeline:
                assert len(await_result(pipeline.raw_worker.process_one).publish_receipts) == 8
                for _ in range(8):
                    assert (
                        await_result(pipeline.canonical_worker.process_one).outcome
                        == "EVIDENCE_STORED_PENDING_GROUNDING"
                    )
                assert len(service.contacts) == 4 and len(credential_reads) == 1
                next_page = executor.process_one()
                assert (
                    next_page.cursor.cursor_version == 2
                    and next_page.attempt.provider_condition is None
                )
                assert len(await_result(pipeline.raw_worker.process_one).publish_receipts) == 8
                for _ in range(8):
                    assert (
                        await_result(pipeline.canonical_worker.process_one).outcome
                        == "EVIDENCE_STORED_PENDING_GROUNDING"
                    )
            assert len(service.contacts) == 7 and service.active_sessions == 0
            with connection_factory() as connection:
                assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (16,)
                assert connection.execute(
                    "SELECT count(*) FROM connector_runtime.ingestion_operator_events WHERE reason='sap_session_cleanup_required'"
                ).fetchone() == (1,)
    finally:
        publisher.close()
