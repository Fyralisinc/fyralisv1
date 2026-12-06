"""Independent V2 DB/HANA OFFLINE witnesses; never imports SAP clients or fixtures."""

import hashlib
import json
import multiprocessing
import os
import time as clock
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.database_metadata_v2 import (
    RealDatabaseSessionV2,
    metadata_query_v2,
    validate_metadata_v2,
)
from fyralis.connectors.sap_b1.database_v2 import read_database_page_v2
from fyralis.connectors.sap_b1.extraction_v2 import (
    decode_native_extraction_v2,
    encode_native_cursor_v2,
)
from fyralis.connectors.sap_b1.real_types import SapB1DatabaseConfigV2
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure

# Independent literal contract witnesses: no resource_manifest/mapper/test fixture imports.
ITEM_COLUMNS = ("ItemCode", "ItemName", "validFor", "UpdateDate", "UpdateTS", "AvgPrice")
BP_COLUMNS = ("CardCode", "CardName", "CardType", "UpdateDate", "UpdateTS")
DOC_COLUMNS = (
    "DocEntry",
    "DocNum",
    "DocType",
    "CardCode",
    "DocDate",
    "DocCur",
    "DocTotal",
    "DocTotalFC",
    "DocTotalSy",
    "CANCELED",
    "UpdateDate",
    "UpdateTS",
)
LINE_COLUMNS = (
    "DocEntry",
    "LineNum",
    "ItemCode",
    "Dscription",
    "Quantity",
    "PriceBefDi",
    "Currency",
)
TABLES = {
    "Items": ("OITM", None),
    "BusinessPartners": ("OCRD", None),
    "Orders": ("ORDR", "RDR1"),
    "Invoices": ("OINV", "INV1"),
}


def config(resource="Items", engine="sqlserver"):
    return SapB1DatabaseConfigV2.model_validate(
        {
            "schema_version": "sap-b1-database-config-v2",
            "method": "database",
            "profile_version": "sap-b1-real-schema-v2",
            "projection_version": "sap-b1-four-resource-core-v2",
            "query_set_version": "sap-b1-four-resource-select-v2",
            "udf_policy": "exclude_all_v2",
            "engine": engine,
            "company_db": "QA_COMPANY",
            "resource": resource,
            "host": "qa.invalid",
            "port": 1433,
            "database": "QA_COMPANY",
            "schema_name": "QA_COMPANY",
            "driver_profile": {
                "name": "odbc18" if engine == "sqlserver" else "hdbcli",
                "version": "18.5.1" if engine == "sqlserver" else "2.28.22",
                "artifact_sha256": "a" * 64,
            },
            "tls": {"ca_ref": "qa/trust"},
            "credential_ref": "secret://qa/db",
            "authentication": "database_credentials",
            "visibility_policy_ref": "qa/visible",
            "independent_control_ref": "qa/independent",
            "stable_extract_id": "qa/extract-1",
            "cutoff_ref": "qa/cutoff-1",
            "consistency": "immutable_fixture",
        }
    )


def credentials(_):
    return SapB1CredentialsV1("QA_COMPANY", "fabricated-user", "fabricated-password")


def metadata(resource, engine):
    # Nine-tuple values are authored here, not read from production manifest.
    integer = "INT" if engine == "sqlserver" else "INTEGER"
    table, child = TABLES[resource]
    if resource == "Items":
        fields = (
            ("ItemCode", "NVARCHAR", 50, 0, 0, False),
            ("ItemName", "NVARCHAR", 200, 0, 0, True),
            ("validFor", "VARCHAR", 1, 0, 0, True),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTS", integer, 0, 0, 0, True),
            ("AvgPrice", "DECIMAL", 0, 19, 6, True),
        )
    elif resource == "BusinessPartners":
        fields = (
            ("CardCode", "NVARCHAR", 15, 0, 0, False),
            ("CardName", "NVARCHAR", 200, 0, 0, True),
            ("CardType", "VARCHAR", 1, 0, 0, True),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTS", integer, 0, 0, 0, True),
        )
    else:
        fields = (
            ("DocEntry", integer, 0, 0, 0, False),
            ("DocNum", integer, 0, 0, 0, True),
            ("DocType", "VARCHAR", 1, 0, 0, True),
            ("CardCode", "NVARCHAR", 15, 0, 0, True),
            ("DocDate", "DATE", 0, 0, 0, True),
            ("DocCur", "NVARCHAR", 3, 0, 0, True),
            ("DocTotal", "DECIMAL", 0, 19, 6, True),
            ("DocTotalFC", "DECIMAL", 0, 19, 6, True),
            ("DocTotalSy", "DECIMAL", 0, 19, 6, True),
            ("CANCELED", "VARCHAR", 1, 0, 0, True),
            ("UpdateDate", "DATE", 0, 0, 0, True),
            ("UpdateTS", integer, 0, 0, 0, True),
        )
    result = tuple((table, *field, True, False) for field in fields)
    if child:
        result += tuple(
            (child, *field, True, False)
            for field in (
                ("DocEntry", integer, 0, 0, 0, False),
                ("LineNum", integer, 0, 0, 0, False),
                ("ItemCode", "NVARCHAR", 50, 0, 0, True),
                ("Dscription", "NVARCHAR", 200, 0, 0, True),
                ("Quantity", "DECIMAL", 0, 19, 6, True),
                ("PriceBefDi", "DECIMAL", 0, 19, 6, True),
                ("Currency", "NVARCHAR", 3, 0, 0, True),
            )
        )
    return result


def header(resource, key):
    if resource == "Items":
        return (key, "नेपाली 雪", "Y", date(2026, 12, 6), 123456, Decimal("9999999999999.123456"))
    if resource == "BusinessPartners":
        return (key, None, "S", None, None)
    return (
        key,
        7001,
        "I",
        "C-雪",
        date(2026, 12, 6),
        "USD",
        Decimal("19.123456"),
        Decimal("20.123456"),
        Decimal("21.123456"),
        "Y" if resource == "Orders" else "C",
        None,
        235959,
    )


def line(key, number=0, description="रेखा"):
    return (key, number, "I-雪", description, Decimal("2.123456"), Decimal("3.123456"), "EUR")


def expected(resource, key):
    # Separate literal semantic JSON shape, never zip(header)/mapper-produced output.
    if resource == "Items":
        return {
            "ItemCode": key,
            "ItemName": "नेपाली 雪",
            "validFor": "Y",
            "UpdateDate": "2026-12-06",
            "UpdateTS": 123456,
            "AvgPrice": Decimal("9999999999999.123456"),
        }
    if resource == "BusinessPartners":
        return {
            "CardCode": key,
            "CardName": None,
            "CardType": "S",
            "UpdateDate": None,
            "UpdateTS": None,
        }
    return {
        "DocEntry": key,
        "DocNum": 7001,
        "DocType": "I",
        "CardCode": "C-雪",
        "DocDate": "2026-12-06",
        "DocCur": "USD",
        "DocTotal": Decimal("19.123456"),
        "DocTotalFC": Decimal("20.123456"),
        "DocTotalSy": Decimal("21.123456"),
        "CANCELED": "Y" if resource == "Orders" else "C",
        "UpdateDate": None,
        "UpdateTS": 235959,
        "DocumentLines": [
            {
                "DocEntry": key,
                "LineNum": 0,
                "ItemCode": "I-雪",
                "Dscription": "रेखा",
                "Quantity": Decimal("2.123456"),
                "PriceBefDi": Decimal("3.123456"),
                "Currency": "EUR",
            }
        ],
    }


def sql(resource, engine, *, after=False, children=0):
    table, child = TABLES[resource]
    columns = (
        ITEM_COLUMNS
        if resource == "Items"
        else BP_COLUMNS
        if resource == "BusinessPartners"
        else DOC_COLUMNS
    )
    key = columns[0]
    if children:
        table, columns = child, LINE_COLUMNS
    quote = (lambda name: f"[{name}]") if engine == "sqlserver" else (lambda name: f'"{name}"')
    order = quote(key)
    if not children and resource in ("Items", "BusinessPartners"):
        order = (
            f"CONVERT(VARBINARY(100), {quote(key)})"
            if engine == "sqlserver"
            else f"STRTOBIN({quote(key)}, 'UTF-16BE')"
        )
    limit = 129 if children else 9
    text = (
        (f"SELECT TOP ({limit}) " if engine == "sqlserver" else "SELECT ")
        + ", ".join(quote(n) for n in columns)
        + f" FROM {quote('QA_COMPANY')}.{quote(table)}"
    )
    if children:
        text += f" WHERE {quote('DocEntry')} IN ({', '.join('?' for _ in range(children))}) ORDER BY {quote('DocEntry')}, {quote('LineNum')}"
    else:
        text += (f" WHERE {order} > ?" if after else "") + f" ORDER BY {order}"
    return text + (f" LIMIT {limit}" if engine == "hana" else "")


def events(path):
    return (
        [json.loads(x) for x in Path(path).read_text().splitlines()] if Path(path).exists() else []
    )


@dataclass
class Vendor:
    path: str
    headers: tuple
    children: tuple = ()
    fault: str = ""
    schema_rows: tuple | None = None

    def log(self, phase, **kw):
        with open(self.path, "a") as out:
            out.write(json.dumps({"phase": phase, **kw}) + "\n")

    def __call__(self, cfg, creds):
        self.cfg = cfg
        self.log("connect")
        return self

    def identity(self):
        self.log("identity")
        return "QA_COMPANY", "QA_COMPANY"

    def schema(self):
        self.log("schema")
        return (
            metadata(self.cfg.resource, self.cfg.engine)
            if self.schema_rows is None
            else self.schema_rows
        )

    def select(self, statement, parameters):
        child = " IN (" in statement
        phase = "children" if child else "query"
        self.log(
            phase, sql=statement, params=[p.hex() if type(p) is bytes else p for p in parameters]
        )
        if self.fault == phase + "_hang":
            clock.sleep(40)
        return self.children if child else self.headers

    def cancel(self):
        self.log("cancel")

    def close(self):
        self.log("cleanup")
        if self.fault == "cleanup_hang":
            clock.sleep(40)
        if self.fault == "cleanup_eof":
            os._exit(0)


def read(cfg, vendor, cursor="", authority=lambda: None):
    return read_database_page_v2(
        cfg, cursor, credentials, check_authority=authority, driver_factory=vendor
    )


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_db01_v2_all_resources_ninth_sentinel_and_exact_semantics(tmp_path, resource, engine):
    cfg = config(resource, engine)
    keys = (
        tuple(range(1, 10))
        if resource in ("Orders", "Invoices")
        else (
            ("Ā", "😀", "A", "A ", "A  ", "a", "é", "雪", "\uffff")
            if engine == "sqlserver"
            else ("A", "A ", "A  ", "a", "é", "Ā", "雪", "😀", "\uffff")
        )
    )
    child = TABLES[resource][1]
    vendor = Vendor(
        str(tmp_path / "first"),
        tuple(header(resource, k) for k in keys),
        tuple(line(k) for k in keys[:8]) if child else (),
    )
    page = read(cfg, vendor)
    assert page.records == tuple(expected(resource, k) for k in keys[:8])
    assert not page.cycle_complete and page.physical_contacts == (6 if child else 5)
    assert len(page.raw_response) <= 65536
    trace = events(vendor.path)
    assert trace[3]["sql"] == sql(resource, engine)
    if child:
        assert trace[4]["sql"] == sql(resource, engine, children=8)
        assert trace[4]["params"] == list(range(1, 9))  # excludes sentinel9
    final_vendor = Vendor(
        str(tmp_path / "last"), (header(resource, keys[8]),), (line(keys[8]),) if child else ()
    )
    final = read(cfg, final_vendor, page.cursor_after)
    assert final.records == (expected(resource, keys[8]),)
    assert final.cycle_complete and final.cursor_after == FINAL_CURSOR
    query = events(final_vendor.path)[3]
    assert query["sql"] == sql(resource, engine, after=True)
    assert query["params"] == (
        [8]
        if child
        else [keys[7].encode("utf-16-le" if engine == "sqlserver" else "utf-16-be").hex()]
    )


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_db02_hostile_keys_and_fixed_scope(tmp_path, engine):
    cfg = config("BusinessPartners", engine)
    key = "A';--雪"
    vendor = Vendor(str(tmp_path / "trace"), (header("BusinessPartners", "Z"),))
    page = read(cfg, vendor, encode_native_cursor_v2(cfg, key))
    query = events(vendor.path)[3]
    assert query["sql"] == sql("BusinessPartners", engine, after=True) and key not in query["sql"]
    assert query["params"] == [
        key.encode("utf-16-le" if engine == "sqlserver" else "utf-16-be").hex()
    ]
    assert page.cycle_complete
    session = RealDatabaseSessionV2(
        SimpleNamespace(cursor=lambda: pytest.fail("unsafe SQL submitted")), cfg
    )
    for statement in (
        "SELECT * FROM OCRD",
        query["sql"] + "; DELETE FROM OCRD",
        query["sql"].replace("OCRD", "OITM"),
    ):
        with pytest.raises(SapB1Failure, match="database_query_not_approved"):
            session.select(statement, ())


@pytest.mark.parametrize(
    "fault", ["orphan", "duplicate", "order", "document17", "page129", "bytes64k", "bad_sentinel"]
)
def test_db03_children_bounds_refuse_then_correct(tmp_path, fault):
    cfg = config("Orders")
    headers, children = (header("Orders", 1),), (line(1),)
    if fault == "orphan":
        children = (line(2),)
    if fault == "duplicate":
        children = (line(1), line(1))
    if fault == "order":
        children = (line(1, 1), line(1, 0))
    if fault == "document17":
        children = tuple(line(1, i) for i in range(17))
    if fault in ("page129", "bytes64k"):
        headers = tuple(header("Orders", i) for i in range(1, 9))
        children = tuple(
            line(i, n, "雪" * 200 if fault == "bytes64k" else "रेखा")
            for i in range(1, 9)
            for n in range(16)
        )
        if fault == "page129":
            children += (line(8, 16),)
    if fault == "bad_sentinel":
        headers = (
            *tuple(header("Orders", i) for i in range(1, 9)),
            (
                9,
                7,
                "BAD",
                "C",
                date(2026, 1, 1),
                "USD",
                Decimal(1),
                Decimal(1),
                Decimal(1),
                "N",
                None,
                0,
            ),
        )
    vendor = Vendor(str(tmp_path / "bad"), headers, children)
    with pytest.raises(SapB1Failure) as caught:
        read(cfg, vendor)
    assert caught.value.kind in (
        "invalid_real_children",
        "invalid_real_projection",
        "invalid_extraction",
    )
    if fault == "bad_sentinel":
        assert "children" not in [e["phase"] for e in events(vendor.path)]
    fixed = read(cfg, Vendor(str(tmp_path / "fixed"), (header("Orders", 1),), (line(1),)))
    assert fixed.records == (expected("Orders", 1),)


def test_db03_exact_128_lines_and_16_per_doc_succeed(tmp_path):
    vendor = Vendor(
        str(tmp_path / "trace"),
        tuple(header("Invoices", i) for i in range(1, 9)),
        tuple(line(i, n) for i in range(1, 9) for n in range(16)),
    )
    page = read(config("Invoices"), vendor)
    assert page.cycle_complete and sum(len(r["DocumentLines"]) for r in page.records) == 128
    assert all(len(r["DocumentLines"]) == 16 for r in page.records)


@pytest.mark.parametrize("field,value", [(2, "VARCHAR"), (3, 51), (6, True), (7, False), (8, True)])
def test_db03_selected_metadata_key_invariants_and_nonkey_nullable(tmp_path, field, value):
    cfg = config()
    rows = list(metadata("Items", "sqlserver"))
    first = list(rows[0])
    first[field] = value
    rows[0] = tuple(first)
    with pytest.raises(SapB1Failure, match="database_schema_mismatch"):
        read(cfg, Vendor(str(tmp_path / "bad"), (header("Items", "A"),), schema_rows=tuple(rows)))
    fixed = read(cfg, Vendor(str(tmp_path / "fixed"), (header("Items", "A"),)))
    assert fixed.records == (expected("Items", "A"),)
    for resource in TABLES:
        for engine in ("sqlserver", "hana"):
            validate_metadata_v2(config(resource, engine), metadata(resource, engine))
    query, parameters = metadata_query_v2(cfg)
    assert parameters == ("QA_COMPANY",) and "SELECT *" not in query
    assert (
        "ItemCode" in query and "ItemName" in query
    )  # selected catalog projection, not every wide-table column


def test_db03_children_require_fresh_authority_and_restore(tmp_path):
    count = 0

    def authority():
        nonlocal count
        count += 1
        if count >= 6:
            raise SapB1Failure("qa_withdrawn")

    cfg = config("Orders")
    vendor = Vendor(str(tmp_path / "denied"), (header("Orders", 1),), (line(1),))
    with pytest.raises(SapB1Failure, match="qa_withdrawn"):
        read(cfg, vendor, authority=authority)
    assert [e["phase"] for e in events(vendor.path)] == [
        "connect",
        "identity",
        "schema",
        "query",
        "cleanup",
    ]
    assert read(cfg, replace(vendor, path=str(tmp_path / "restored"))).records == (
        expected("Orders", 1),
    )


@pytest.mark.parametrize("fault", ["children_hang", "cleanup_hang", "cleanup_eof", "cleanup_send"])
def test_db03_cleanup_transport_deadline_retains_only_acknowledged_bytes(
    tmp_path, monkeypatch, fault
):
    cfg = config("Orders")
    vendor = Vendor(str(tmp_path / "trace"), (header("Orders", 1),), (line(1),), fault)
    if fault == "cleanup_send":
        import fyralis.connectors.sap_b1.database as owner

        context = multiprocessing.get_context("spawn")

        class Parent:
            def __init__(self, parent):
                self.parent = parent

            def __getattr__(self, name):
                return getattr(self.parent, name)

            def send(self, value):
                if value == "cleanup":
                    raise BrokenPipeError()
                return self.parent.send(value)

        class Context:
            Process = context.Process

            def Pipe(self):
                parent, child = context.Pipe()
                return Parent(parent), child

        monkeypatch.setattr(owner.multiprocessing, "get_context", lambda _: Context())
    start = clock.monotonic()
    if fault == "children_hang":
        with pytest.raises(SapB1Failure, match="database_timeout"):
            read(cfg, vendor)
        assert events(vendor.path)[-1]["phase"] == "cleanup"
    else:
        page = read(cfg, vendor)
        assert page.session_cleanup_required and page.records == (expected("Orders", 1),)
        assert decode_native_extraction_v2(cfg, page.raw_response).records == page.records
    assert clock.monotonic() - start < 16
    monkeypatch.undo()
    fixed = read(cfg, replace(vendor, path=str(tmp_path / "fixed"), fault=""))
    assert not fixed.session_cleanup_required and fixed.records == (expected("Orders", 1),)


def test_db02_hana_local_readiness_pins_origin_version_tls_before_connect(tmp_path, monkeypatch):
    import fyralis.connectors.sap_b1.database_hana as owner

    package = tmp_path / "hdbcli"
    package.mkdir()
    wrappers = ("__init__.py", "dbapi.py", "resultrow.py")
    for name in wrappers:
        (package / name).write_bytes(b"# independent inert wrapper\n")
    native = tmp_path / "pyhdbcli.abi3.so"
    native.write_bytes(b"independent inert native bytes")
    trust, key = tmp_path / "trust.pem", tmp_path / "key.pem"
    trust.write_bytes(b"independent inert trust")
    key.write_bytes(b"independent inert identity")

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    cfg = config("Items", "hana")
    cfg = cfg.model_copy(
        update={
            "driver_profile": cfg.driver_profile.model_copy(
                update={"artifact_sha256": digest(native)}
            )
        }
    )
    factory = owner.HdbcliFactory(
        tuple((name, digest(package / name)) for name in wrappers),
        "qa/trust",
        str(trust),
        digest(trust),
        str(key),
        digest(key),
    )
    imports, connections = [], []
    version = ["2.28.22"]
    wrong_origin = [False]

    def discover(name):
        assert name in ("hdbcli", "pyhdbcli")  # no nested find_spec executes SAP package
        return SimpleNamespace(origin=str(package / "__init__.py" if name == "hdbcli" else native))

    def load(name):
        imports.append(name)
        if name == "hdbcli":
            return SimpleNamespace(__file__=str(package / "__init__.py"), __version__=version[0])
        if name == "pyhdbcli":
            return SimpleNamespace(__file__=str(trust if wrong_origin[0] else native))
        assert name == "hdbcli.dbapi"
        return SimpleNamespace(
            __file__=str(package / "dbapi.py"), connect=lambda **kw: connections.append(kw)
        )

    monkeypatch.setattr(owner, "find_spec", discover)
    monkeypatch.setattr(owner.importlib, "import_module", load)
    # Readiness reads only fabricated files/specs; never asks for credentials/imports.
    factory.verify_local_artifacts(cfg)
    assert imports == connections == []
    for bad in (
        replace(factory, trust_store_sha256="0" * 64),
        replace(factory, key_store_sha256="0" * 64),
        replace(factory, package_pins=(("__init__.py", "0" * 64),)),
    ):
        with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
            bad(cfg, credentials(None))
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory(config("Items", "hana"), credentials(None))
    assert imports == connections == []
    version[0] = "2.28.21"
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory(cfg, credentials(None))
    version[0], wrong_origin[0] = "2.28.22", True
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory(cfg, credentials(None))
    assert connections == []
    wrong_origin[0] = False
    assert type(factory(cfg, credentials(None))) is RealDatabaseSessionV2
    assert len(connections) == 1
    options = connections[0]
    for name in ("encrypt", "sslValidateCertificate", "ignoreTopology"):
        assert options[name] is True
    for name in (
        "reconnect",
        "allowReconnectOnSelect",
        "sslUseDefaultTrustStore",
        "chopBlanks",
        "chopBlanksInput",
        "secondarySessionFallback",
    ):
        assert options[name] is False
    assert options["sslHostNameInCertificate"] == "qa.invalid"
    assert options["sslTrustStore"] == str(trust) and options["sslKeyStore"] == str(key)
    assert options["connectTimeout"] == options["communicationTimeout"] == 2000
    session = RealDatabaseSessionV2(SimpleNamespace(cancel=lambda: False), cfg)
    with pytest.raises(SapB1Failure, match="database_cleanup_failed"):
        session.cancel()
    session.connection = SimpleNamespace(cancel=lambda: True)
    session.cancel()


def test_db02_odbc_v2_local_readiness_and_safe_factory_without_client(tmp_path, monkeypatch):
    import fyralis.connectors.sap_b1.database_odbc as owner

    native, bridge = tmp_path / "odbc.so", tmp_path / "bridge.so"
    native.write_bytes(b"independent native")
    bridge.write_bytes(b"independent bridge")

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    cfg = config().model_copy(
        update={
            "driver_profile": config().driver_profile.model_copy(
                update={"artifact_sha256": digest(native)}
            )
        }
    )
    factory = owner.Odbc18Factory(
        str(native), digest(bridge), "qa/trust", digest(Path("/etc/ssl/certs/ca-certificates.crt"))
    )
    imports, connects = [], []
    monkeypatch.setattr(owner, "find_spec", lambda _: SimpleNamespace(origin=str(bridge)))

    def load(name):
        imports.append(name)
        return SimpleNamespace(
            __file__=str(bridge), connect=lambda *args, **kw: connects.append((args, kw))
        )

    monkeypatch.setattr(owner.importlib, "import_module", load)
    factory.verify_local_artifacts(cfg)
    for bad in (
        replace(factory, bridge_sha256="0" * 64),
        replace(factory, system_ca_sha256="0" * 64),
    ):
        with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
            bad(cfg, credentials(None))
    assert imports == connects == []
    assert type(factory(cfg, credentials(None))) is RealDatabaseSessionV2
    assert imports == ["pyodbc"] and len(connects) == 1
    assert "Encrypt=yes;TrustServerCertificate=no;ConnectRetryCount=0;" in connects[0][0][0]
    assert connects[0][1] == {"timeout": 2, "readonly": True, "autocommit": True}


@pytest.mark.parametrize("bad", [Decimal("0.0000001"), Decimal("10000000000000"), 1.5, "1.0"])
def test_db03_decimal19_6_refuses_precision_scale_or_coercion(tmp_path, bad):
    cfg = config()
    invalid = (*header("Items", "A")[:-1], bad)
    with pytest.raises(SapB1Failure, match="invalid_real_projection"):
        read(cfg, Vendor(str(tmp_path / "bad"), (invalid,)))
    fixed = read(cfg, Vendor(str(tmp_path / "fixed"), (header("Items", "A"),)))
    assert fixed.records == (expected("Items", "A"),)


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_db03_wide_table_catalog_selects_only_approved_metadata(engine):
    # A wide native table has an unrelated column; the catalog SQL must exclude it.
    cfg = config("Items", engine)
    selected = metadata("Items", engine)
    extra = ("OITM", "U_Unselected", "NVARCHAR", 500, 0, 0, True, True, False)
    observed = []

    class Cursor:
        def execute(self, statement, parameters):
            observed.append((statement, parameters))

        def fetchmany(self, limit):
            assert limit == 20
            name = "c.name" if engine == "sqlserver" else "c.COLUMN_NAME"
            clause = (
                name
                + " IN ('ItemCode', 'ItemName', 'validFor', 'UpdateDate', 'UpdateTS', 'AvgPrice')"
            )
            rows = selected if clause in observed[-1][0] else (*selected, extra)
            return tuple(
                (
                    *r[:6],
                    r[6] if engine == "sqlserver" else "TRUE" if r[6] else "FALSE",
                    1,
                    False if engine == "sqlserver" else None,
                )
                for r in rows
            )

    session = RealDatabaseSessionV2(SimpleNamespace(cursor=lambda: Cursor()), cfg)
    assert session.schema() == selected
    assert observed[0][1] == ("QA_COMPANY",)
    assert "U_Unselected" not in observed[0][0]
