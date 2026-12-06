"""Declared coverage through actual TLS, encrypted custody and ordinary app reads."""

import hashlib
import json
import uuid
from dataclasses import dataclass, replace
from datetime import date, time
from decimal import Decimal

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


# Independent native-test input: relational rows, not mapper/codec output.
# SQL Server's declared VARBINARY UTF-16LE order puts U+0100 before ASCII A.
DATABASE_ROWS = tuple(
    (
        f"{prefix}-{number:03}",
        None if number in (4, 8) else "नाम " + str(number),
        "tNO" if number in (3, 6) else "tYES",
        None if number in (4, 8) else date(2026, 12, 6),
        None if number in (4, 8) else time(10, 20, 30),
        None if number in (4, 8) else Decimal("12345678901234567890.123456789012"),
    )
    for prefix in ("A", "B", "Ω", "Ā")
    for number in range(1, 9)
)


def database_expected_originals():
    """Independent literal JSON oracle; never calls a production encoder or mapper."""
    result = []
    for prefix in ("Ā", "A", "B", "Ω"):
        for number in range(1, 9):
            key = f"{prefix}-{number:03}"
            optional = number not in (4, 8)
            content = (
                '{"AvgPrice":'
                + ("12345678901234567890.123456789012" if optional else "null")
                + ',"ItemCode":'
                + json.dumps(key, ensure_ascii=False)
                + ',"ItemName":'
                + (json.dumps("नाम " + str(number), ensure_ascii=False) if optional else "null")
                + ',"UpdateDate":'
                + ('"2026-12-06"' if optional else "null")
                + ',"UpdateTime":'
                + ('"10:20:30"' if optional else "null")
                + ',"Valid":'
                + ('"tNO"' if number in (3, 6) else '"tYES"')
                + "}"
            )
            result.append((key, content))
    return tuple(result)


@dataclass
class NativeDatabaseFactory:
    trace_path: str

    def __call__(self, config, credentials):
        assert config.engine == "sqlserver" and config.database == "FIXTURE_ALPHA"
        assert credentials.company_db == "FIXTURE_ALPHA"
        session = NativeDatabaseSession(self.trace_path)
        session.event("connect")
        return session


@dataclass
class NativeDatabaseSession:
    trace_path: str

    def event(self, phase):
        with open(self.trace_path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(phase) + "\n")

    def identity(self):
        self.event("identity")
        return "FIXTURE_ALPHA", "dbo"

    def schema(self):
        self.event("schema")
        # Independent fabricated engine metadata, not the production SCHEMA constant.
        return (
            ("ItemCode", "NVARCHAR", 256, 0, 0, False),
            ("ItemName", "NVARCHAR", 4096, 0, 0, True),
            ("Valid", "NVARCHAR", 4, 0, 0, False),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTime", "TIME", 0, 0, 0, True),
            ("AvgPrice", "DECIMAL", 0, 38, 12, True),
        )

    def select(self, sql, parameters):
        prefix = (
            "SELECT TOP (8) [ItemCode], [ItemName], [Valid], [UpdateDate], [UpdateTime], "
            "[AvgPrice] FROM [dbo].[OITM]"
        )
        predicate = " WHERE CONVERT(VARBINARY(512), [ItemCode]) > ?" if parameters else ""
        assert sql == prefix + predicate + " ORDER BY CONVERT(VARBINARY(512), [ItemCode])"
        assert type(parameters) is tuple and len(parameters) <= 1
        assert not parameters or type(parameters[0]) is bytes
        self.event("query")
        ordered = sorted(DATABASE_ROWS, key=lambda row: row[0].encode("utf-16-le"))
        return tuple(
            row for row in ordered if not parameters or row[0].encode("utf-16-le") > parameters[0]
        )[:8]

    def cancel(self):
        raise AssertionError("successful native fixture must never cancel")

    def close(self):
        self.event("cleanup")


def test_sqlserver_items_native_custody_coverage_app_and_credential_free_replay(
    connection_factory, tmp_path
):
    import base64
    import os
    import subprocess
    import sys

    from fyralis.connectors.runtime import raw_broker_message_bytes_v3
    from fyralis.connectors.sap_b1.alternate_types import SapB1DatabaseConfigV1
    from fyralis.connectors.sap_b1.database import read_database_page
    from fyralis.connectors.sap_b1.extraction import decode_extraction
    from tests.support.erp_synthetic import await_result

    binding = SapB1DatabaseConfigV1.model_validate(
        {
            "method": "database",
            "engine": "sqlserver",
            "host": "db.fixture.test",
            "port": 1433,
            "database": "FIXTURE_ALPHA",
            "company_db": "FIXTURE_ALPHA",
            "schema_name": "dbo",
            "credential_ref": "secret://fixture/database",
            "driver_profile": {
                "name": "odbc18",
                "version": "18.5.1.1",
                "artifact_sha256": "a" * 64,
            },
            "tls": {"ca_ref": "fixture:ca"},
            "visibility_policy_ref": "fixture:items-visible",
            "independent_control_ref": "fixture:items32-literal-controls",
            "stable_extract_id": "fixture:items32-stable-extract",
            "cutoff_ref": "fixture:2026-11-26-cutoff",
            "consistency": "immutable_fixture",
        }
    )
    expected = database_expected_originals()
    assert len(expected) == 32 and tuple(key for key, _ in expected) != tuple(
        sorted(key for key, _ in expected)
    )
    calls = []
    factory = NativeDatabaseFactory(str(tmp_path / "native-database-phases.jsonl"))

    def credential(reference):
        assert reference == binding.credential_ref
        calls.append("credential")
        return SapB1CredentialsV1("FIXTURE_ALPHA", "fabricated_reader", "fabricated_only")

    broker_config = kafka_config()
    provision_ingestion_topics_v1(broker_config)
    publisher = KafkaConfirmedPublisher(broker_config)
    try:
        storage_config = s3_config()
        assert storage_config.server_side_encryption == "aws:kms" and storage_config.kms_key_id
        with S3RawObjectStore(storage_config) as objects:
            state, installation, resource = approved(connection_factory, binding)
            clock = FrozenClock(NOW)
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): (binding,)
            }
            executor = SapB1CloudExecutorV1(
                state,
                installation,
                binding,
                credential,
                objects,
                objects,
                publisher,
                clock.now,
                alternate_page_reader=lambda cursor, check: read_database_page(
                    binding,
                    cursor,
                    credential,
                    binding.bounds,
                    check_authority=check,
                    driver_factory=factory,
                ),
            )
            control = SapB1CoverageControlV1(
                installation,
                resource,
                0,
                NOW,
                binding.stable_extract_id,
                binding.independent_control_ref,
                tuple(
                    (key, hashlib.sha256(content.encode()).hexdigest()) for key, content in expected
                ),
            )
            group = "sap-database-native-" + uuid.uuid4().hex
            with native_pipeline(
                connection_factory, (installation,), bindings, objects, publisher, group
            ) as pipeline:
                runner = SapB1SyncRunnerV1(
                    (executor,),
                    lambda: demo.drain_sync_deliveries(
                        pipeline,
                        connection_factory,
                        installation,
                        objects,
                        page_record_count=lambda raw: len(decode_extraction(binding, raw).records),
                    ),
                    lambda: demo.ground_pending(connection_factory, installation, clock=clock),
                )
                result = runner.run_verified_cycle((control,))
            assert result.transport.pages == 5 and result.transport.completed_resources == (
                "Items",
            )
            assert result.coverage.verified_collection_eligible
            assert result.coverage.resources[0].member_count == 32
            assert state.cursor(installation, resource).cursor_version == 5
            phases = (tmp_path / "native-database-phases.jsonl").read_bytes()
            assert [json.loads(line) for line in phases.splitlines()] == [
                "connect",
                "identity",
                "schema",
                "query",
                "cleanup",
            ] * 5
            assert calls == ["credential"] * 5
            attempts = state.completed_cycle_attempts(installation, resource)
            assert len(attempts) == 5
            raw_pages = [
                objects.read(attempt.receipt.object_receipt.object_key) for attempt in attempts
            ]
            assert [len(decode_extraction(binding, raw).records) for raw in raw_pages] == [
                8,
                8,
                8,
                8,
                0,
            ]
            assert all(
                0 < len(raw) <= 65536 and hashlib.sha256(raw).hexdigest() == attempt.page_digest
                for raw, attempt in zip(raw_pages, attempts, strict=True)
            )
            app = demo.read_existing_app(connection_factory, installation, clock=clock)
            assert len(app["originals"]) == 32 and app["next_after_evidence_id"] is None
            assert {
                json.loads(original["candidate"]["content"])["ItemCode"]: original["candidate"][
                    "content"
                ]
                for original in app["originals"]
            } == dict(expected)
            assert (
                app["observed_handoff"]["tenant_semantic_runs"] == 0
                and app["outbox_consumed"] is False
            )
            assert app["observed_handoff"]["routes"] == [
                {"status": "pending", "count": 32, "attempts": 0}
            ]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(32,)]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (32,)
            ]
            lineage = _query(
                connection_factory,
                "SELECT raw_lineage, normalized_wire_digest FROM ingestion.normalized_delivery_receipts WHERE outcome='EVIDENCE_STORED_PENDING_GROUNDING'",
            )
            assert len(lineage) == 32
            assert {row[0]["raw_content_digest"] for row in lineage} == {
                attempt.page_digest for attempt in attempts[:-1]
            }
            assert all(
                row[0]["ingress_kind"] == "sap_b1_database_poll"
                and row[0]["raw_topic"] == "fyralis.v1.raw.sap_b1"
                for row in lineage
            )
            verifier = SapB1CoverageVerifierV1((executor,))
            wrong = replace(
                control,
                expected_members=((expected[0][0], "0" * 64), *control.expected_members[1:]),
            )
            assert verifier.verify((wrong,)).state == "unreconciled"
            assert verifier.verify((control,)).verified_collection_eligible
            assert (tmp_path / "native-database-phases.jsonl").read_bytes() == phases and calls == [
                "credential"
            ] * 5
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(32,)]
            # A new interpreter owns only approved configuration and exact retained bytes.
            bundle = tmp_path / "database-cold-replay.json"
            bundle.write_text(
                json.dumps(
                    {
                        "bindings": [
                            {
                                "tenant_id": str(installation.tenant_id),
                                "source_instance_id": str(installation.source_instance_id),
                                "configs": [binding.model_dump(mode="json")],
                            }
                        ],
                        "deliveries": [
                            {
                                "message": base64.b64encode(
                                    raw_broker_message_bytes_v3(attempt.receipt)
                                ).decode(),
                                "raw": base64.b64encode(raw).decode(),
                                "partition": attempt.receipt.broker_receipt.partition,
                                "offset": attempt.receipt.broker_receipt.offset,
                            }
                            for attempt, raw in zip(attempts, raw_pages, strict=True)
                        ],
                    }
                )
            )
            cold = subprocess.run(
                [sys.executable, "-m", "fyralis.connectors.sap_b1.replay", str(bundle)],
                capture_output=True,
                text=True,
                timeout=20,
                env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
            )
            assert cold.returncode == 0, cold.stderr
            control_hashes = _query(
                connection_factory,
                "SELECT payload_digest FROM ingestion.pipeline_delivery_receipts WHERE outcome='CONTROL_COMPLETE'",
            )
            assert len(control_hashes) == 1
            assert len(json.loads(cold.stdout)) == 33
            assert set(json.loads(cold.stdout)) == {row[1] for row in lineage} | {
                row[0] for row in control_hashes
            }
            # Fresh raw consumer, original canonical group: replay the new broker copies.
            with native_pipeline(
                connection_factory,
                (installation,),
                bindings,
                objects,
                publisher,
                group + "-replay",
                canonical_group=group + "-canonical",
            ) as replay:
                for _ in range(5):
                    assert await_result(replay.raw_worker.process_one).outcome in {
                        "normalized",
                        "control",
                    }
                for _ in range(33):
                    assert await_result(replay.canonical_worker.process_one).outcome in {
                        "EVIDENCE_STORED_PENDING_GROUNDING",
                        "CONTROL_COMPLETE",
                    }
            assert (tmp_path / "native-database-phases.jsonl").read_bytes() == phases and calls == [
                "credential"
            ] * 5
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(32,)]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (32,)
            ]
            assert _query(
                connection_factory,
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE outcome='EVIDENCE_STORED_PENDING_GROUNDING'",
            ) == [(64,)]
            repeated = demo.read_existing_app(connection_factory, installation, clock=clock)
            assert repeated["originals"] == app["originals"]
            assert repeated["observed_handoff"] == app["observed_handoff"]
    finally:
        publisher.close()


def native_di_inputs(tmp_path):
    """Independent provider data and exact managed artifact pins, with no native I/O."""
    import os
    from pathlib import Path

    from fyralis.connectors.sap_b1.alternate_types import SapB1DiApiConfigV1
    from fyralis.connectors.sap_b1.di_api import DiApiHelperCommand

    binding = SapB1DiApiConfigV1.model_validate(
        {
            "method": "di_api",
            "company_db": "DI_FIXTURE_ALPHA",
            "server": "sap.fixture.test",
            "sld_server": "sld.fixture.test",
            "sld_port": 40000,
            "db_server_type": "dst_MSSQL2019",
            "windows_identity_ref": "fixture:managed-worker",
            "credential_ref": "secret://fixture/di",
            "sdk_profile": {
                "b1_patch": "fake-offline",
                "sdk_version": "fake-offline",
                "bitness": 64,
                "windows_version": "fake-offline",
            },
            "visibility_policy_ref": "fixture:items-visible",
            "independent_control_ref": "fixture:di-items32-literal-controls",
            "stable_extract_id": "fixture:di-items32-stable-extract",
            "cutoff_ref": "fixture:2026-11-26-cutoff",
            "consistency": "immutable_fixture",
        }
    )
    expected = database_expected_originals()
    assert len(expected) == 32 and tuple(key for key, _ in expected) != tuple(
        sorted(key for key, _ in expected)
    )
    calls = []
    # Provider fixture is authored from independent relational inputs. The literal
    # expected semantic projection above is never used to make provider data.
    provider_rows = []
    fields = ("ItemCode", "ItemName", "Valid", "UpdateDate", "UpdateTime", "AvgPrice")
    for row in DATABASE_ROWS:
        tokens = []
        for field_name, value in zip(fields, row, strict=True):
            if isinstance(value, Decimal):
                token = str(value)
            elif isinstance(value, (date, time)):
                token = json.dumps(value.isoformat())
            else:
                token = json.dumps(value, ensure_ascii=False)
            tokens.append(json.dumps(field_name) + ":" + token)
        provider_rows.append("{" + ",".join(tokens) + "}")
    fixture = tmp_path / "native-di-provider.json"
    fixture.write_text('{"company":"DI_FIXTURE_ALPHA","records":[' + ",".join(provider_rows) + "]}")
    executable = Path(os.environ["FYRALIS_DI_TEST_DOTNET"]).resolve()
    artifact = (
        Path(__file__).resolve().parents[2]
        / "services/sap-b1-di-helper/bin/Debug/net10.0/SapB1DiHelper.dll"
    )
    trace = tmp_path / "native-di-phases.jsonl"
    helper = DiApiHelperCommand(
        (str(executable), str(artifact), "--fake", str(fixture), "--trace", str(trace)),
        str(artifact),
        hashlib.sha256(artifact.read_bytes()).hexdigest(),
        hashlib.sha256(executable.read_bytes()).hexdigest(),
        hashlib.sha256(artifact.with_suffix(".runtimeconfig.json").read_bytes()).hexdigest(),
        hashlib.sha256(artifact.with_suffix(".deps.json").read_bytes()).hexdigest(),
    )

    def credential(reference):
        assert reference == binding.credential_ref
        calls.append("credential")
        return SapB1CredentialsV1("DI_FIXTURE_ALPHA", "fabricated_reader", "fabricated_only")

    return binding, expected, calls, credential, trace, helper


def test_di_api_items_native_helper_custody_coverage_app_and_credential_free_replay(
    connection_factory, tmp_path
):
    import base64
    import os
    import subprocess
    import sys

    from fyralis.connectors.runtime import raw_broker_message_bytes_v3
    from fyralis.connectors.sap_b1.di_api import read_di_api_page
    from fyralis.connectors.sap_b1.extraction import decode_extraction
    from tests.support.erp_synthetic import await_result

    binding, expected, calls, credential, trace, helper = native_di_inputs(tmp_path)

    broker_config = kafka_config()
    provision_ingestion_topics_v1(broker_config)
    publisher = KafkaConfirmedPublisher(broker_config)
    try:
        storage_config = s3_config()
        assert storage_config.server_side_encryption == "aws:kms" and storage_config.kms_key_id
        with S3RawObjectStore(storage_config) as objects:
            state, installation, resource = approved(
                connection_factory, binding, source_id="sap-di-fixture-source-a"
            )
            clock = FrozenClock(NOW)
            bindings = {
                (str(installation.tenant_id), str(installation.source_instance_id)): (binding,)
            }
            executor = SapB1CloudExecutorV1(
                state,
                installation,
                binding,
                credential,
                objects,
                objects,
                publisher,
                clock.now,
                alternate_page_reader=lambda cursor, check: read_di_api_page(
                    binding,
                    cursor,
                    credential,
                    check_authority=check,
                    helper_command=helper,
                ),
            )
            control = SapB1CoverageControlV1(
                installation,
                resource,
                0,
                NOW,
                binding.stable_extract_id,
                binding.independent_control_ref,
                tuple(
                    (key, hashlib.sha256(content.encode()).hexdigest()) for key, content in expected
                ),
            )
            group = "sap-di-native-" + uuid.uuid4().hex
            with native_pipeline(
                connection_factory, (installation,), bindings, objects, publisher, group
            ) as pipeline:
                runner = SapB1SyncRunnerV1(
                    (executor,),
                    lambda: demo.drain_sync_deliveries(
                        pipeline,
                        connection_factory,
                        installation,
                        objects,
                        page_record_count=lambda raw: len(decode_extraction(binding, raw).records),
                    ),
                    lambda: demo.ground_pending(connection_factory, installation, clock=clock),
                )
                result = runner.run_verified_cycle((control,))
            assert result.transport.pages == 5 and result.transport.completed_resources == (
                "Items",
            )
            assert result.coverage.verified_collection_eligible
            assert result.coverage.resources[0].member_count == 32
            assert state.cursor(installation, resource).cursor_version == 5
            phases = trace.read_bytes()
            events = [json.loads(line) for line in phases.splitlines()]
            expected_operations = {
                "connect": 5,
                "identity": 5,
                "enumerate": 5,
                "read": 32,
                "cleanup": 5,
                "release": 5,
                "property_reads": 192,
                "iterator_steps": 160,
                "key_property_reads": 160,
                "selected_keys": 32,
                "lookup_steps": 1024,
                "lookup_key_property_reads": 1024,
                "projection_serializations": 32,
                "fixture_preparation_records": 160,
                "owner_exit": 5,
            }
            assert {event["operation"] for event in events} == set(expected_operations)
            assert {
                operation: sum(
                    event["count"] for event in events if event["operation"] == operation
                )
                for operation in expected_operations
            } == expected_operations
            assert (
                sum(
                    event["count"]
                    for event in events
                    if event["operation"] in {"connect", "identity", "enumerate", "read", "cleanup"}
                )
                == 52
            )
            assert calls == ["credential"] * 5
            attempts = state.completed_cycle_attempts(installation, resource)
            assert len(attempts) == 5
            raw_pages = [
                objects.read(attempt.receipt.object_receipt.object_key) for attempt in attempts
            ]
            assert [len(decode_extraction(binding, raw).records) for raw in raw_pages] == [
                8,
                8,
                8,
                8,
                0,
            ]
            assert all(
                0 < len(raw) <= 65536 and hashlib.sha256(raw).hexdigest() == attempt.page_digest
                for raw, attempt in zip(raw_pages, attempts, strict=True)
            )
            app = demo.read_existing_app(connection_factory, installation, clock=clock)
            assert len(app["originals"]) == 32 and app["next_after_evidence_id"] is None
            assert {
                json.loads(original["candidate"]["content"])["ItemCode"]: original["candidate"][
                    "content"
                ]
                for original in app["originals"]
            } == dict(expected)
            assert (
                app["observed_handoff"]["tenant_semantic_runs"] == 0
                and app["outbox_consumed"] is False
            )
            assert app["observed_handoff"]["routes"] == [
                {"status": "pending", "count": 32, "attempts": 0}
            ]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(32,)]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (32,)
            ]
            lineage = _query(
                connection_factory,
                "SELECT raw_lineage, normalized_wire_digest FROM ingestion.normalized_delivery_receipts WHERE outcome='EVIDENCE_STORED_PENDING_GROUNDING'",
            )
            assert len(lineage) == 32
            assert {row[0]["raw_content_digest"] for row in lineage} == {
                attempt.page_digest for attempt in attempts[:-1]
            }
            assert all(
                row[0]["ingress_kind"] == "sap_b1_di_api_poll"
                and row[0]["raw_topic"] == "fyralis.v1.raw.sap_b1"
                for row in lineage
            )
            verifier = SapB1CoverageVerifierV1((executor,))
            wrong = replace(
                control,
                expected_members=((expected[0][0], "0" * 64), *control.expected_members[1:]),
            )
            assert verifier.verify((wrong,)).state == "unreconciled"
            assert verifier.verify((control,)).verified_collection_eligible
            assert trace.read_bytes() == phases and calls == ["credential"] * 5
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(32,)]
            # A new interpreter owns only approved configuration and exact retained bytes.
            bundle = tmp_path / "di-cold-replay.json"
            bundle.write_text(
                json.dumps(
                    {
                        "bindings": [
                            {
                                "tenant_id": str(installation.tenant_id),
                                "source_instance_id": str(installation.source_instance_id),
                                "configs": [binding.model_dump(mode="json")],
                            }
                        ],
                        "deliveries": [
                            {
                                "message": base64.b64encode(
                                    raw_broker_message_bytes_v3(attempt.receipt)
                                ).decode(),
                                "raw": base64.b64encode(raw).decode(),
                                "partition": attempt.receipt.broker_receipt.partition,
                                "offset": attempt.receipt.broker_receipt.offset,
                            }
                            for attempt, raw in zip(attempts, raw_pages, strict=True)
                        ],
                    }
                )
            )
            cold = subprocess.run(
                [sys.executable, "-m", "fyralis.connectors.sap_b1.replay", str(bundle)],
                capture_output=True,
                text=True,
                timeout=20,
                env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
            )
            assert cold.returncode == 0, cold.stderr
            control_hashes = _query(
                connection_factory,
                "SELECT payload_digest FROM ingestion.pipeline_delivery_receipts WHERE outcome='CONTROL_COMPLETE'",
            )
            assert len(control_hashes) == 1
            assert len(json.loads(cold.stdout)) == 33
            assert set(json.loads(cold.stdout)) == {row[1] for row in lineage} | {
                row[0] for row in control_hashes
            }
            # Fresh raw consumer, original canonical group: replay the new broker copies.
            with native_pipeline(
                connection_factory,
                (installation,),
                bindings,
                objects,
                publisher,
                group + "-replay",
                canonical_group=group + "-canonical",
            ) as replay:
                for _ in range(5):
                    assert await_result(replay.raw_worker.process_one).outcome in {
                        "normalized",
                        "control",
                    }
                for _ in range(33):
                    assert await_result(replay.canonical_worker.process_one).outcome in {
                        "EVIDENCE_STORED_PENDING_GROUNDING",
                        "CONTROL_COMPLETE",
                    }
            assert trace.read_bytes() == phases and calls == ["credential"] * 5
            assert _query(connection_factory, "SELECT count(*) FROM evidence.items") == [(32,)]
            assert _query(connection_factory, "SELECT count(*) FROM evidence.source_items") == [
                (32,)
            ]
            assert _query(
                connection_factory,
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts WHERE outcome='EVIDENCE_STORED_PENDING_GROUNDING'",
            ) == [(64,)]
            repeated = demo.read_existing_app(connection_factory, installation, clock=clock)
            assert repeated["originals"] == app["originals"]
            assert repeated["observed_handoff"] == app["observed_handoff"]
    finally:
        publisher.close()
