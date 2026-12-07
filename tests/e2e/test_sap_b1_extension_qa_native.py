"""Independent literal V2 readers through real encrypted native owners; OFFLINE only."""

import hashlib
import json
import os
import uuid
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    KafkaConfirmedPublisher,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
)
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.connectors.sap_b1.coverage import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from fyralis.connectors.sap_b1.database_v2 import read_database_page_v2
from fyralis.connectors.sap_b1.di_api_v2 import DiApiHelperCommandV2, read_di_api_page_v2
from fyralis.connectors.sap_b1.mapping import (
    compare_semantic_records_v2,
    projection_loss_paths_v2,
    require_projection_compatibility_v2,
)
from fyralis.connectors.sap_b1.real_types import SapB1DatabaseConfigV2, SapB1DiApiConfigV2
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure
from fyralis.foundation import FrozenClock
from tests.deployment.test_sap_b1_demo import demo
from tests.e2e.test_sap_b1_backbone import NOW, approved, native_pipeline
from tests.support.erp_synthetic import kafka_config, s3_config

RESOURCES = ("Items", "BusinessPartners", "Orders", "Invoices")
COMPANY = "FIXTURE_ALPHA"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def expected(resource, index):
    """Literal semantic oracle, separately authored from ordinal driver inputs."""
    if resource == "Items":
        return dict(
            ItemCode=f"N{index:02}",
            ItemName=None if index == 0 else "धातु 🦊",
            validFor="N",
            UpdateDate="2024-02-29",
            UpdateTS=30405,
            AvgPrice=Decimal("123.500000"),
        )
    if resource == "BusinessPartners":
        return dict(
            CardCode=f"N{index:02}", CardName="साझेदार", CardType="S", UpdateDate=None, UpdateTS=None
        )
    return dict(
        DocEntry=100 + index,
        DocNum=900 + index,
        DocType="I",
        CardCode="N00",
        DocDate="2024-02-29",
        DocCur="NPR",
        DocTotal=Decimal("12.500000"),
        DocTotalFC=None,
        DocTotalSy=Decimal("0.000001"),
        CANCELED="Y" if resource == "Orders" else "C",
        UpdateDate=None,
        UpdateTS=None,
        DocumentLines=[
            dict(
                DocEntry=100 + index,
                LineNum=0,
                ItemCode="N00",
                Dscription="रेखा 🦊",
                Quantity=Decimal("2.000000"),
                PriceBefDi=Decimal("6.250000"),
                Currency="NPR",
            )
        ],
    )


def source_header(resource, index):
    if resource == "Items":
        return (
            f"N{index:02}",
            None if index == 0 else "धातु 🦊",
            "N",
            date(2024, 2, 29),
            30405,
            Decimal("123.500000"),
        )
    if resource == "BusinessPartners":
        return (f"N{index:02}", "साझेदार", "S", None, None)
    return (
        100 + index,
        900 + index,
        "I",
        "N00",
        date(2024, 2, 29),
        "NPR",
        Decimal("12.500000"),
        None,
        Decimal("0.000001"),
        "Y" if resource == "Orders" else "C",
        None,
        None,
    )


def source_child(index):
    return (100 + index, 0, "N00", "रेखा 🦊", Decimal("2.000000"), Decimal("6.250000"), "NPR")


def sl_literal(resource, index):
    if resource == "Items":
        return dict(
            ItemCode=f"N{index:02}",
            ItemName=None if index == 0 else "धातु 🦊",
            Valid="tNO",
            UpdateDate="2024-02-29",
            UpdateTime="03:04:05",
            AvgStdPrice=123.5,
        )
    if resource == "BusinessPartners":
        return dict(
            CardCode=f"N{index:02}",
            CardName="साझेदार",
            CardType="cSupplier",
            UpdateDate=None,
            UpdateTime=None,
        )
    return dict(
        DocEntry=100 + index,
        DocNum=900 + index,
        DocType="dDocument_Items",
        CardCode="N00",
        DocDate="2024-02-29",
        DocCurrency="NPR",
        DocTotal=12.5,
        DocTotalFc=None,
        DocTotalSys=0.000001,
        CancelStatus="csYes" if resource == "Orders" else "csCancellation",
        UpdateDate=None,
        UpdateTime=None,
        DocumentLines=[
            dict(
                LineNum=0,
                ItemCode="N00",
                ItemDescription="रेखा 🦊",
                Quantity=2,
                UnitPrice=6.25,
                Currency="NPR",
            )
        ],
    )


def oracle_json(value):
    """Independent JSON encoding of literal values, never production canonical output."""
    if type(value) is Decimal:
        return str(value)
    if type(value) is dict:
        return (
            "{"
            + ",".join(
                json.dumps(k, ensure_ascii=False) + ":" + oracle_json(value[k])
                for k in sorted(value)
            )
            + "}"
        )
    if type(value) in (tuple, list):
        return "[" + ",".join(oracle_json(x) for x in value) + "]"
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def metadata(resource):
    table = {"Items": "OITM", "BusinessPartners": "OCRD", "Orders": "ORDR", "Invoices": "OINV"}[
        resource
    ]
    if resource == "Items":
        columns = [
            ("ItemCode", "NVARCHAR", 50, 0, 0, False),
            ("ItemName", "NVARCHAR", 200, 0, 0, True),
            ("validFor", "VARCHAR", 1, 0, 0, True),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTS", "INT", 0, 0, 0, True),
            ("AvgPrice", "DECIMAL", 0, 19, 6, True),
        ]
    elif resource == "BusinessPartners":
        columns = [
            ("CardCode", "NVARCHAR", 15, 0, 0, False),
            ("CardName", "NVARCHAR", 200, 0, 0, True),
            ("CardType", "VARCHAR", 1, 0, 0, True),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTS", "INT", 0, 0, 0, True),
        ]
    else:
        columns = [
            ("DocEntry", "INT", 0, 0, 0, False),
            ("DocNum", "INT", 0, 0, 0, True),
            ("DocType", "VARCHAR", 1, 0, 0, True),
            ("CardCode", "NVARCHAR", 15, 0, 0, True),
            ("DocDate", "DATE", 0, 0, 0, True),
            ("DocCur", "NVARCHAR", 3, 0, 0, True),
            ("DocTotal", "DECIMAL", 0, 19, 6, True),
            ("DocTotalFC", "DECIMAL", 0, 19, 6, True),
            ("DocTotalSy", "DECIMAL", 0, 19, 6, True),
            ("CANCELED", "VARCHAR", 1, 0, 0, True),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTS", "INT", 0, 0, 0, True),
        ]
    rows = [(table, *column, True, False) for column in columns]
    if resource in ("Orders", "Invoices"):
        child = "RDR1" if resource == "Orders" else "INV1"
        rows += [
            (child, *column, True, False)
            for column in [
                ("DocEntry", "INT", 0, 0, 0, False),
                ("LineNum", "INT", 0, 0, 0, False),
                ("ItemCode", "NVARCHAR", 50, 0, 0, True),
                ("Dscription", "NVARCHAR", 200, 0, 0, True),
                ("Quantity", "DECIMAL", 0, 19, 6, True),
                ("PriceBefDi", "DECIMAL", 0, 19, 6, True),
                ("Currency", "NVARCHAR", 3, 0, 0, True),
            ]
        ]
    return tuple(rows)


def common(resource):
    return dict(
        company_db=COMPANY,
        resource=resource,
        credential_ref="secret://qa/native-v2",
        profile_version="sap-b1-real-schema-v2",
        projection_version="sap-b1-four-resource-core-v2",
        udf_policy="exclude_all_v2",
        visibility_policy_ref="qa:visible-four",
        independent_control_ref="qa:literal-four",
        stable_extract_id="qa:stable-four",
        cutoff_ref="qa:opaque-cutoff-four",
        consistency="immutable_fixture",
    )


def db_config(resource):
    return SapB1DatabaseConfigV2(
        **common(resource),
        schema_version="sap-b1-database-config-v2",
        method="database",
        engine="sqlserver",
        host="qa-native.invalid",
        port=1433,
        database=COMPANY,
        schema_name="dbo",
        authentication="database_credentials",
        query_set_version="sap-b1-four-resource-select-v2",
        driver_profile=dict(name="odbc18", version="18.5.1", artifact_sha256="c" * 64),
        tls=dict(ca_ref="qa:trust"),
    )


@dataclass
class Vendor:
    trace: str

    def log(self, phase, **values):
        with open(self.trace, "a") as out:
            out.write(json.dumps(dict(phase=phase, **values)) + "\n")

    def __call__(self, config, creds):
        assert creds.company_db == COMPANY
        self.config = config
        self.log("connect", resource=config.resource)
        return self

    def identity(self):
        self.log("identity")
        return COMPANY, "dbo"

    def schema(self):
        self.log("schema")
        return metadata(self.config.resource)

    def select(self, sql, parameters):
        self.log("children" if " IN (" in sql else "query")
        if " IN (" in sql:
            return tuple(source_child(i) for i in range(9) if 100 + i in parameters)
        rows = tuple(source_header(self.config.resource, i) for i in range(9))
        if parameters:
            after = parameters[0]
            rows = tuple(
                row
                for row in rows
                if (row[0].encode("utf-16le") if isinstance(row[0], str) else row[0]) > after
            )
        return rows[:9]

    def close(self):
        self.log("cleanup")

    def cancel(self):
        self.log("cancel")


def credentials(ref):
    assert ref == "secret://qa/native-v2"
    return SapB1CredentialsV1(COMPANY, "qa-fabricated", "qa-fabricated-only")


def com_setup(root):
    dotnet = Path(os.environ["FYRALIS_DI_TEST_DOTNET"])
    dll = Path(os.environ["FYRALIS_QA_DI_COM_DLL"])
    registration = dict(
        schema_version="sap-b1-sdk-registration-v2",
        progid="SAPbobsCOM.Company",
        clsid="92847af0-209c-4b33-a17e-b6053b1e2201",
        dll_path="C:\\QA\\SAPbobsCOM.dll",
        dll_sha256="c" * 64,
        file_version="10.0.270.0",
        sdk_version="qa-sdk",
        windows_version="qa-windows",
        os_version="10.0.26100.0",
        bitness=64,
        threading_model="Apartment",
        windows_identity_ref="qa:identity",
        windows_identity_sid="S-1-5-21-987-654-321-1001",
    )
    registration_raw = json.dumps(registration, separators=(",", ":"))
    observation = {
        k: registration[k]
        for k in (
            "clsid",
            "dll_path",
            "dll_sha256",
            "file_version",
            "os_version",
            "threading_model",
            "windows_identity_sid",
        )
    }
    observation.update(
        process_bitness=64,
        dll_bitness=64,
        per_user_override=False,
        redirected=False,
        reparse_path=False,
    )
    public = root / "sdk.json"
    public.write_text(
        '{"registration":' + registration_raw + ',"observation":' + json.dumps(observation) + "}"
    )
    trace = root / "com-trace.jsonl"
    command = DiApiHelperCommandV2(
        (str(dotnet), str(dll), "--automation-v2", str(public), str(root), "--trace", str(trace)),
        str(dll),
        sha(dll),
        sha(dotnet),
        sha(dll.with_suffix(".runtimeconfig.json")),
        sha(dll.with_suffix(".deps.json")),
    )
    configs = []
    for resource in RESOURCES:
        config = SapB1DiApiConfigV2(
            **common(resource),
            schema_version="sap-b1-di-api-config-v2",
            method="di_api",
            server=dict(db_server_type="dst_MSSQL2019", host="qa-native.invalid"),
            sld_server="qa-sld.invalid",
            sld_port=40000,
            windows_identity_ref="qa:identity",
            authentication="sld_company_credentials",
            enumeration_version="sap-b1-four-resource-select-v2",
            sdk_profile=dict(
                b1_patch="qa-patch",
                sdk_version="qa-sdk",
                bitness=64,
                windows_version="qa-windows",
                expected_company_version=1000270,
                approved_manifest_sha256=hashlib.sha256(registration_raw.encode()).hexdigest(),
            ),
        )
        configs.append(config)

        def text(value):
            if value is None:
                return None
            if type(value) is date:
                return value.isoformat()
            return str(value)

        def pairs(row):
            return [cell for v in row for cell in (text(v), "1" if v is None else "0")]

        meta = [
            [str(v).upper() if type(v) is bool else str(v) for v in row]
            for row in metadata(resource)
        ]
        data = dict(
            company_db=COMPANY,
            tenant_database=COMPANY,
            company_version=1000270,
            metadata=meta,
            headers=[pairs(source_header(resource, i)) for i in range(9)],
            children=[pairs(source_child(i)) for i in range(9)]
            if resource in ("Orders", "Invoices")
            else [],
        )
        (root / (resource + ".json")).write_text(json.dumps(data, ensure_ascii=False))
    return tuple(configs), command, trace


def control(installation, resource, config):
    key = (
        "ItemCode"
        if config.resource == "Items"
        else "CardCode"
        if config.resource == "BusinessPartners"
        else "DocEntry"
    )
    return SapB1CoverageControlV1(
        installation,
        resource,
        0,
        NOW,
        config.stable_extract_id,
        config.independent_control_ref,
        tuple(
            (
                str(expected(config.resource, i)[key]),
                hashlib.sha256(oracle_json(expected(config.resource, i)).encode()).hexdigest(),
            )
            for i in range(9)
        ),
    )


@pytest.fixture(autouse=True)
def owned_db_identity(connection_factory):
    assert os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"), (
        "real encrypted native harness required; no silent skip"
    )
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT datname,oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    print("QA_EXTENSION_DATABASE " + json.dumps(dict(name=row[0], oid=row[1])))


def test_actual_vendor_and_compiled_production_com_all_resources_native_app(
    connection_factory, tmp_path
):
    broker_config = kafka_config()
    provision_ingestion_topics_v1(broker_config)
    publisher = KafkaConfirmedPublisher(broker_config)
    db_configs = tuple(db_config(r) for r in RESOURCES)
    com_configs, helper, com_trace = com_setup(tmp_path)
    installations = []
    executors = []
    controls = []
    bindings = {}
    provider_calls = []
    db_trace = tmp_path / "database-trace.jsonl"
    state = None
    try:
        with S3RawObjectStore(s3_config()) as objects:
            assert s3_config().server_side_encryption == "aws:kms"
            for method, configs in (("database", db_configs), ("di_api", com_configs)):
                current = None
                for config in configs:
                    state, installation, resource = approved(
                        connection_factory,
                        config,
                        installation_id="qa-" + method,
                        source_id="qa-source-" + method,
                    )
                    current = installation

                    def read(cursor, check, config=config, method=method):
                        provider_calls.append((method, config.resource))
                        if method == "database":
                            return read_database_page_v2(
                                config,
                                cursor,
                                credentials,
                                check_authority=check,
                                driver_factory=Vendor(str(db_trace)),
                            )
                        return read_di_api_page_v2(
                            config,
                            cursor,
                            credentials,
                            check_authority=check,
                            helper_command=helper,
                        )

                    executors.append(
                        SapB1CloudExecutorV1(
                            state,
                            installation,
                            config,
                            credentials,
                            objects,
                            objects,
                            publisher,
                            lambda: NOW,
                            alternate_page_reader=read,
                        )
                    )
                    controls.append(control(installation, resource, config))
                installations.append(current)
                bindings[(str(current.tenant_id), str(current.source_instance_id))] = configs
            group = "qa-v2-native-" + uuid.uuid4().hex
            with native_pipeline(
                connection_factory, tuple(installations), bindings, objects, publisher, group
            ) as pipeline:
                for executor in executors:
                    # Actual first source page reaches immutable custody before this injected crash.
                    if executor.config.resource == "Items":

                        def crash(stage):
                            if stage == "receipt_persisted":
                                raise RuntimeError("qa-v2-receipt-crash")

                        with pytest.raises(RuntimeError, match="qa-v2-receipt-crash"):
                            replace(executor, after_stage=crash).process_one()

                        def no_source(*_):
                            raise AssertionError("receipt recovery source refetch")

                        class NoRead:
                            def read(self, _):
                                raise AssertionError("receipt recovery object refetch")

                        before = tuple(provider_calls)
                        executor.state.set_paused(
                            executor.installation,
                            paused=True,
                            operator_id="qa",
                            reason="receipt authority withdrawal",
                            now=NOW,
                        )
                        recovery = replace(
                            executor, alternate_page_reader=no_source, reader=NoRead()
                        )
                        with pytest.raises(AcquisitionStateConflict):
                            recovery.process_one()
                        executor.state.set_paused(
                            executor.installation,
                            paused=False,
                            operator_id="qa",
                            reason="explicit authorized restore",
                            now=NOW,
                        )
                        first = recovery.process_one()
                        assert first.cursor.cursor_version == 1 and not first.cursor.cycle_complete
                        assert tuple(provider_calls) == before
                    while True:
                        result = executor.process_one()
                        if result is None or result.cursor.cycle_complete:
                            break
                for installation in installations:
                    demo.drain_sync_deliveries(
                        pipeline,
                        connection_factory,
                        installation,
                        objects,
                        page_record_count=lambda raw: len(json.loads(raw)["records"]),
                    )
                    demo.ground_pending(connection_factory, installation, clock=FrozenClock(NOW))
            for installation in installations:
                chosen = tuple(e for e in executors if e.installation == installation)
                selected = tuple(c for c in controls if c.installation == installation)
                assert SapB1CoverageVerifierV1(chosen).verify(selected).verified_collection_eligible
                app = demo.read_existing_app(
                    connection_factory, installation, clock=FrozenClock(NOW)
                )
                assert len(app["originals"]) == 36 and not app["outbox_consumed"]
                assert app["observed_handoff"]["tenant_semantic_runs"] == 0
                actual = {r: [] for r in RESOURCES}
                for original in app["originals"]:
                    candidate = original["candidate"]
                    resource = dict(candidate["attributes"])["sap_b1_resource"]
                    actual[resource].append(json.loads(candidate["content"], parse_float=Decimal))
                for resource in RESOURCES:
                    key = (
                        "ItemCode"
                        if resource == "Items"
                        else "CardCode"
                        if resource == "BusinessPartners"
                        else "DocEntry"
                    )
                    wanted = tuple(expected(resource, i) for i in range(9))
                    assert sorted(actual[resource], key=lambda r: r[key]) == list(wanted)
                    sl = tuple(
                        json.loads(
                            json.dumps(sl_literal(resource, i), ensure_ascii=False),
                            parse_float=Decimal,
                        )
                        for i in range(9)
                    )
                    assert compare_semantic_records_v2(
                        resource, wanted, sl, right_format="service_layer"
                    )
                    richer = {**sl[0], "U_Keep": {"meaning": "do not silently drop"}}
                    assert projection_loss_paths_v2(
                        resource, richer, source_format="service_layer"
                    ) == ("/U_Keep",)
                    with pytest.raises(SapB1Failure, match="projection_loss"):
                        require_projection_compatibility_v2(
                            resource, (richer,), (wanted[0],), current_format="service_layer"
                        )
                    require_projection_compatibility_v2(
                        resource,
                        (richer,),
                        (wanted[0],),
                        current_format="service_layer",
                        approved_loss_paths=("/U_Keep",),
                    )
            assert len(provider_calls) == 16
            events = [json.loads(line) for line in db_trace.read_text().splitlines()]
            assert {
                phase: sum(e["phase"] == phase for e in events)
                for phase in ("connect", "identity", "schema", "query", "children", "cleanup")
            } == dict(connect=8, identity=8, schema=8, query=8, children=4, cleanup=8)
            assert com_trace.exists() and com_trace.stat().st_size > 0
            com_events = [
                json.loads(line)["operation"] for line in com_trace.read_text().splitlines()
            ]
            assert {
                phase: com_events.count(phase)
                for phase in (
                    "connect",
                    "identity",
                    "schema",
                    "headers",
                    "children",
                    "read",
                    "cleanup",
                )
            } == dict(connect=8, identity=8, schema=8, headers=8, children=4, read=36, cleanup=8)
            with connection_factory() as connection:
                assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (72,)
                assert connection.execute(
                    "SELECT count(*) FROM connector_runtime.raw_capture_attempts"
                ).fetchone() == (16,)
                assert connection.execute(
                    "SELECT count(*) FROM evidence.route_outbox WHERE published_at IS NOT NULL"
                ).fetchone() == (0,)
    finally:
        publisher.close()


def hana_db_config(resource):
    value = db_config(resource).model_dump(mode="python")
    value.update(
        engine="hana",
        database="QA_TENANT",
        schema_name=COMPANY,
        port=30015,
        driver_profile=dict(name="hdbcli", version="2.28.22", artifact_sha256="d" * 64),
    )
    return SapB1DatabaseConfigV2.model_validate(value)


@dataclass
class HanaVendor(Vendor):
    def identity(self):
        self.log("identity")
        return "QA_TENANT", COMPANY

    def schema(self):
        self.log("schema")
        return tuple(
            (row[0], row[1], "INTEGER" if row[2] == "INT" else row[2], *row[3:])
            for row in metadata(self.config.resource)
        )

    def select(self, sql, parameters):
        self.log("children" if " IN (" in sql else "query")
        if " IN (" in sql:
            return tuple(source_child(i) for i in range(9) if 100 + i in parameters)
        rows = tuple(source_header(self.config.resource, i) for i in range(9))
        if parameters:
            rows = tuple(
                row
                for row in rows
                if (row[0].encode("utf-16be") if isinstance(row[0], str) else row[0])
                > parameters[0]
            )
        return rows[:9]


def hana_com_setup(root):
    configs, command, trace = com_setup(root)
    result = []
    for config in configs:
        data = config.model_dump(mode="python")
        data["server"] = dict(
            db_server_type="dst_HANADB",
            host="hana-qa.invalid",
            system_port=30013,
            tenant_database="QA_TENANT",
        )
        result.append(SapB1DiApiConfigV2.model_validate(data))
        path = root / (config.resource + ".json")
        provider = json.loads(path.read_text())
        provider["tenant_database"] = "QA_TENANT"
        provider["metadata"] = [
            [row[0], row[1], "INTEGER" if row[2] == "INT" else row[2], *row[3:]]
            for row in provider["metadata"]
        ]
        path.write_text(json.dumps(provider, ensure_ascii=False))
    return tuple(result), command, trace


def test_paused_cutover_actual_readers_hana_and_sl_rollback_exact_loss(
    connection_factory, tmp_path, monkeypatch
):
    from datetime import timedelta

    from fyralis.app.evidence_coordinator import (
        EvidenceCoordinatorWorker,
        PostgresPipelineDeliveryStore,
        StaticEvidenceCapabilityRegistry,
    )
    from fyralis.app.sap_b1_cutover import activate_sap_b1_cutover_v2, assess_sap_b1_cutover_v2
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
    from fyralis.app.sap_b1_runtime import build_sap_b1_evidence_worker_v1
    from fyralis.connectors import raw_broker_message_for_capture_v3
    from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message
    from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest
    from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
    from fyralis.connectors.sap_b1.real_types import sap_b1_real_authority_digest
    from fyralis.connectors.sap_b1.types import SapB1ConfigV1
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import PrincipalContext, PrincipalId
    from fyralis.ingestion import deserialize_normalized_envelope
    from fyralis.ingestion.sap_b1 import sap_compartments
    from tests.e2e.test_sap_b1_backbone import tls
    from tests.support.sap_b1_native import QueueConsumer
    from tests.support.sap_b1_simulator import SapB1Simulator

    server, client = tls()
    com_configs, helper, trace = hana_com_setup(tmp_path)
    db_configs = tuple(db_config(r) for r in RESOURCES)
    hana_configs = tuple(hana_db_config(r) for r in RESOURCES)
    broker_config = kafka_config()
    provision_ingestion_topics_v1(broker_config)
    publisher = KafkaConfirmedPublisher(broker_config)
    source_calls = []
    group = "qa-cutover-" + uuid.uuid4().hex
    source = "qa-stable-cutover-source"
    installation_id = "qa-stable-cutover"
    stage_time = NOW
    with SapB1Simulator(server, service_path="/proxy/b1s/v2") as service:
        for resource in RESOURCES:
            service.replace_records(
                COMPANY,
                resource,
                [
                    {**sl_literal(resource, i), "U_Keep": {"meaning": "reviewed-richer-field"}}
                    for i in range(9)
                ],
            )
        sl_configs = tuple(
            SapB1ConfigV1(
                service_root=service.service_root,
                company_db=COMPANY,
                resource=r,
                credential_ref="secret://qa/sl-cutover",
            )
            for r in RESOURCES
        )

        def resolve(ref):
            if ref == "secret://qa/sl-cutover":
                value = service.credentials(COMPANY)
                return SapB1CredentialsV1(value["CompanyDB"], value["UserName"], value["Password"])
            return credentials(ref)

        try:
            with S3RawObjectStore(s3_config()) as objects:
                state = None
                current = None
                for config in db_configs:
                    state, current, _ = approved(
                        connection_factory,
                        config,
                        source_id=source,
                        installation_id=installation_id,
                    )

                def executors(configs, installation):
                    values = []
                    for config in configs:

                        def read(cursor, check, config=config):
                            source_calls.append(
                                (installation.installation_generation, config.resource)
                            )
                            if isinstance(config, SapB1DatabaseConfigV2):
                                factory = (
                                    HanaVendor(str(tmp_path / "hana-vendor.jsonl"))
                                    if config.engine == "hana"
                                    else Vendor(str(tmp_path / "sql-vendor.jsonl"))
                                )
                                return read_database_page_v2(
                                    config,
                                    cursor,
                                    resolve,
                                    check_authority=check,
                                    driver_factory=factory,
                                )
                            return read_di_api_page_v2(
                                config,
                                cursor,
                                resolve,
                                check_authority=check,
                                helper_command=helper,
                            )

                        values.append(
                            SapB1CloudExecutorV1(
                                state,
                                installation,
                                config,
                                resolve,
                                objects,
                                objects,
                                publisher,
                                lambda: stage_time,
                                provider_ssl_context=client,
                                alternate_page_reader=None
                                if isinstance(config, SapB1ConfigV1)
                                else read,
                            )
                        )
                    return tuple(values)

                def scan(configs, installation, owners, before_drain=None):
                    base = Path(
                        os.environ.get(
                            "FYRALIS_SAP_TRACE_DIRECTORY", str(tmp_path / "native-traces")
                        )
                    )
                    monkeypatch.setenv(
                        "FYRALIS_SAP_TRACE_DIRECTORY",
                        str(
                            base.parent
                            / ("cutover-generation-" + str(installation.installation_generation))
                        ),
                    )
                    bindings = {(str(installation.tenant_id), source): configs}
                    captures = []
                    with native_pipeline(
                        connection_factory, (installation,), bindings, objects, publisher, group
                    ) as pipeline:
                        for executor in owners:
                            while True:
                                capture = executor.process_one()
                                if capture is None:
                                    break
                                captures.append(capture)
                                if capture.cursor.cycle_complete:
                                    break
                        if before_drain is not None:
                            before_drain(captures)
                        demo.drain_sync_deliveries(
                            pipeline,
                            connection_factory,
                            installation,
                            objects,
                            page_record_count=lambda raw: len(
                                json.loads(raw).get("records", json.loads(raw).get("value", []))
                            ),
                        )
                        demo.ground_pending(
                            connection_factory, installation, clock=FrozenClock(stage_time)
                        )
                    app = demo.read_existing_app(
                        connection_factory, installation, clock=FrozenClock(stage_time)
                    )
                    assert len(app["originals"]) == 36 and not app["outbox_consumed"]
                    assert app["observed_handoff"]["tenant_semantic_runs"] == 0
                    keys = {x["candidate"]["source_item_key"] for x in app["originals"]}
                    return captures, app, keys

                configs = db_configs
                owners = executors(configs, current)

                def wrong_topic_is_not_drained(captures):
                    bindings = {(str(current.tenant_id), source): configs}
                    normalizer = SapB1RawNormalizerV1(bindings)
                    registration = sap_b1_evidence_registration_v1(
                        connection_factory,
                        (current,),
                        authority_connect=connection_factory,
                        clock=lambda: stage_time,
                        bindings=bindings,
                    )
                    # Use the actual generic worker to persist wrong-topic quarantines. No
                    # hand-seeded SQL row may impersonate a completed SAP publication.
                    wrong_registration = replace(registration, source="jira")
                    wrong_consumer = QueueConsumer([])
                    wrong_worker = EvidenceCoordinatorWorker(
                        wrong_consumer,
                        StaticEvidenceCapabilityRegistry((wrong_registration,)),
                        PostgresPipelineDeliveryStore(connection_factory, clock=lambda: stage_time),
                        "qa-wrong-normalized-topic",
                    )
                    offset = 0
                    for capture in captures:
                        command = state.capture_command(current, capture.attempt.capture_id)
                        wire = raw_broker_message_for_capture_v3(
                            command, capture.receipt.object_receipt
                        )
                        delivery = RawDeliveryV1(
                            stream_name=command.stream_name,
                            partition=capture.receipt.broker_receipt.partition,
                            offset=capture.receipt.broker_receipt.offset,
                            message=wire,
                        )
                        original = objects.read(capture.receipt.object_receipt.object_key)
                        for output in normalizer(
                            deserialize_raw_capture_message(wire), original, delivery
                        ):
                            wrong_consumer.deliveries.append(
                                RawDeliveryV1(
                                    stream_name="fyralis.v1.normalized.jira",
                                    partition=0,
                                    offset=offset,
                                    message=output.payload,
                                )
                            )
                            denied = wrong_worker.process_one()
                            assert (
                                denied.outcome == "QUARANTINED"
                                and denied.reason == "source_topic_mismatch"
                            )
                            offset += 1
                    assert offset == 36
                    with connection_factory() as connection:
                        assert connection.execute(
                            "SELECT count(*) FROM evidence.items"
                        ).fetchone() == (0,)
                    state.set_paused(
                        current,
                        paused=True,
                        operator_id="qa-cutover",
                        reason="pause before pending SAP publication",
                        now=stage_time,
                    )
                    target = current.model_copy(
                        update=dict(
                            installation_generation=2,
                            authority_digest=sap_b1_real_authority_digest(com_configs[0]),
                            credential_reference=com_configs[0].credential_ref,
                            enabled=False,
                        )
                    )
                    before = list(source_calls)
                    with pytest.raises(AcquisitionStateConflict):
                        assess_sap_b1_cutover_v2(
                            connection_factory,
                            owners,
                            target,
                            com_configs,
                            {r: tuple(expected(r, i) for i in range(9)) for r in RESOURCES},
                            {r: () for r in RESOURCES},
                            scope_equivalence_ref="qa:wrong-topic",
                            approval_ref="qa:pending-refused",
                            target_extract_ref="qa:stable-four",
                            target_cutoff_ref="qa:opaque-cutoff-four",
                            now=stage_time,
                        )
                    assert source_calls == before
                    state.set_paused(
                        current,
                        paused=False,
                        operator_id="qa-cutover",
                        reason="explicit resume to drain exact SAP topic",
                        now=stage_time,
                    )

                captures, app, stable_keys = scan(
                    configs, current, owners, wrong_topic_is_not_drained
                )
                for next_configs, next_method in (
                    (com_configs, "di_api"),
                    (sl_configs, "service_layer"),
                    (hana_configs, "database"),
                ):
                    old = current
                    old_owners = owners
                    command = state.capture_command(old, captures[0].attempt.capture_id)
                    raw_message = raw_broker_message_for_capture_v3(
                        command, captures[0].receipt.object_receipt
                    )
                    raw_delivery = RawDeliveryV1(
                        stream_name=command.stream_name,
                        partition=captures[0].receipt.broker_receipt.partition,
                        offset=captures[0].receipt.broker_receipt.offset,
                        message=raw_message,
                    )
                    retained = objects.read(captures[0].receipt.object_receipt.object_key)
                    previous_outputs = SapB1RawNormalizerV1(
                        {(str(old.tenant_id), source): configs}
                    )(deserialize_raw_capture_message(raw_message), retained, raw_delivery)
                    old_envelope = deserialize_normalized_envelope(previous_outputs[0].payload)
                    assert (
                        old_envelope.authority_assertion.installation_generation
                        == old.installation_generation
                    )
                    state.set_paused(
                        old,
                        paused=True,
                        operator_id="qa-cutover",
                        reason="explicit drain and pause",
                        now=stage_time,
                    )
                    new_digest = (
                        sap_b1_authority_digest(next_configs[0])
                        if next_method == "service_layer"
                        else sap_b1_real_authority_digest(next_configs[0])
                    )
                    successor = old.model_copy(
                        update=dict(
                            installation_generation=old.installation_generation + 1,
                            authority_digest=new_digest,
                            credential_reference=next_configs[0].credential_ref,
                            enabled=False,
                        )
                    )
                    proposed = {
                        r: tuple(
                            {**sl_literal(r, i), "U_Keep": {"meaning": "reviewed-richer-field"}}
                            if next_method == "service_layer"
                            else expected(r, i)
                            for i in range(9)
                        )
                        for r in RESOURCES
                    }
                    losses = {r: () for r in RESOURCES}
                    arguments = dict(
                        scope_equivalence_ref="qa:declared-same-company-and-visibility",
                        approval_ref="qa:explicit-switch-" + str(successor.installation_generation),
                        target_extract_ref="qa:stable-four",
                        target_cutoff_ref="qa:opaque-cutoff-four",
                        now=stage_time,
                    )
                    before_calls = list(source_calls)
                    if isinstance(configs[0], SapB1ConfigV1):
                        with pytest.raises(SapB1Failure, match="projection_loss"):
                            assess_sap_b1_cutover_v2(
                                connection_factory,
                                old_owners,
                                successor,
                                next_configs,
                                proposed,
                                losses,
                                **arguments,
                            )
                        losses = {r: ("/U_Keep",) for r in RESOURCES}
                    assessment = assess_sap_b1_cutover_v2(
                        connection_factory,
                        old_owners,
                        successor,
                        next_configs,
                        proposed,
                        losses,
                        **arguments,
                    )
                    assert source_calls == before_calls
                    # Same-state pause is intentionally idempotent. An explicit resume/pause
                    # produces a new audit and fencing token without a source contact.
                    state.set_paused(
                        old,
                        paused=False,
                        operator_id="qa-cutover",
                        reason="explicit audited reassessment",
                        now=stage_time,
                    )
                    state.set_paused(
                        old,
                        paused=True,
                        operator_id="qa-cutover",
                        reason="new explicit pause audit",
                        now=stage_time,
                    )
                    with pytest.raises(AcquisitionStateConflict):
                        activate_sap_b1_cutover_v2(
                            connection_factory, assessment, operator_id="qa-cutover", now=stage_time
                        )
                    assessment = assess_sap_b1_cutover_v2(
                        connection_factory,
                        old_owners,
                        successor,
                        next_configs,
                        proposed,
                        losses,
                        **arguments,
                    )
                    if old.installation_generation == 1:
                        # Interrupt after a real staged resource INSERT. Atomic rollback must
                        # preserve the paused predecessor/token and permit SAME-assessment retry.
                        state_type = type(state)
                        register = state_type.register_resource

                        def interrupt_staging(owner, resource, *args, _register=register, **kwargs):
                            _register(owner, resource, *args, **kwargs)
                            raise RuntimeError("qa-cutover-stage-interrupted")

                        token = state.paused_installation_state_v1(old)
                        with monkeypatch.context() as patch:
                            patch.setattr(state_type, "register_resource", interrupt_staging)
                            with pytest.raises(RuntimeError, match="qa-cutover-stage-interrupted"):
                                activate_sap_b1_cutover_v2(
                                    connection_factory,
                                    assessment,
                                    operator_id="qa-cutover",
                                    now=stage_time,
                                )
                        assert state.paused_installation_state_v1(old) == token
                        with connection_factory() as connection:
                            assert connection.execute(
                                "SELECT installation_generation FROM connector_runtime.ingestion_installations WHERE connector_installation_id=%s",
                                (installation_id,),
                            ).fetchone() == (old.installation_generation,)
                            assert connection.execute(
                                "SELECT count(*) FROM connector_runtime.ingestion_resources WHERE connector_installation_id=%s AND installation_generation=%s",
                                (installation_id, successor.installation_generation),
                            ).fetchone() == (0,)
                        assert source_calls == before_calls
                    current = activate_sap_b1_cutover_v2(
                        connection_factory, assessment, operator_id="qa-cutover", now=stage_time
                    )
                    assert (
                        current.installation_generation == successor.installation_generation
                        and current.enabled
                    )
                    before_sl_contacts = len(service.contacts)
                    with pytest.raises(AcquisitionStateConflict):
                        old_owners[0].process_one()
                    assert (
                        source_calls == before_calls and len(service.contacts) == before_sl_contacts
                    )
                    bindings = {(str(current.tenant_id), source): next_configs}
                    with pytest.raises(ValueError):
                        SapB1RawNormalizerV1(bindings)(
                            deserialize_raw_capture_message(raw_message), retained, raw_delivery
                        )
                    before_count = None
                    with connection_factory() as connection:
                        before_count = connection.execute(
                            "SELECT count(*) FROM evidence.items"
                        ).fetchone()
                    stale = build_sap_b1_evidence_worker_v1(
                        connect=connection_factory,
                        authority_connect=connection_factory,
                        installations=(current,),
                        consumer=QueueConsumer(
                            [
                                RawDeliveryV1(
                                    stream_name="fyralis.v1.normalized.sap_b1",
                                    partition=0,
                                    offset=900 + current.installation_generation,
                                    message=previous_outputs[0].payload,
                                )
                            ]
                        ),
                        cluster_id="qa-stale-generation",
                        clock=lambda captured_time=stage_time: captured_time,
                        bindings=bindings,
                    )
                    assert stale.process_one().outcome == "QUARANTINED"
                    with connection_factory() as connection:
                        assert (
                            connection.execute("SELECT count(*) FROM evidence.items").fetchone()
                            == before_count
                        )
                    principal = PrincipalContext(
                        tenant_id=current.tenant_id,
                        principal_id=PrincipalId("qa-current-reader"),
                        compartments=sap_compartments(source),
                        policy_version=1,
                    )
                    assert (
                        EvidenceLedger(connection_factory).get(
                            current.tenant_id, app["originals"][0]["evidence_id"], principal
                        )
                        is None
                    )
                    with pytest.raises(RuntimeError, match="unavailable"):
                        demo.read_existing_app(
                            connection_factory, current, clock=FrozenClock(stage_time)
                        )
                    assert objects.read(captures[0].receipt.object_receipt.object_key) == retained
                    stage_time = stage_time + timedelta(seconds=1)
                    configs = next_configs
                    owners = executors(configs, current)
                    captures, app, keys = scan(configs, current, owners)
                    assert keys == stable_keys
                with connection_factory() as connection:
                    assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (
                        144,
                    )
                    assert connection.execute(
                        "SELECT count(*) FROM evidence.source_items"
                    ).fetchone() == (36,)
                    assert connection.execute(
                        "SELECT count(*) FROM connector_runtime.raw_capture_attempts"
                    ).fetchone() == (32,)
                    assert connection.execute(
                        "SELECT count(*) FROM evidence.route_outbox WHERE published_at IS NOT NULL"
                    ).fetchone() == (0,)
                assert len(source_calls) == 24
                assert trace.exists()
        finally:
            publisher.close()
