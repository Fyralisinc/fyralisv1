"""Independent DB-01..03 OFFLINE subprocess/driver-boundary witnesses."""

import hashlib
import json
import multiprocessing
import time as clock
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.alternate_types import SapB1DatabaseConfigV1
from fyralis.connectors.sap_b1.database import items_query, read_database_page
from fyralis.connectors.sap_b1.database_odbc import Odbc18Factory, _OdbcSession
from fyralis.connectors.sap_b1.extraction import encode_key_cursor
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure

# Authored independently, not imported from the implementation's SCHEMA/fixture.
METADATA = (
    ("ItemCode", "NVARCHAR", 256, 0, 0, False),
    ("ItemName", "NVARCHAR", 4096, 0, 0, True),
    ("Valid", "NVARCHAR", 4, 0, 0, False),
    ("UpdateDate", "DATE", 0, 0, 0, True),
    ("UpdateTime", "TIME", 0, 0, 0, True),
    ("AvgPrice", "DECIMAL", 0, 38, 12, True),
)
SQL_FIRST = "SELECT TOP (8) [ItemCode], [ItemName], [Valid], [UpdateDate], [UpdateTime], [AvgPrice] FROM [QA_COMPANY].[OITM] ORDER BY CONVERT(VARBINARY(512), [ItemCode])"
SQL_NEXT = "SELECT TOP (8) [ItemCode], [ItemName], [Valid], [UpdateDate], [UpdateTime], [AvgPrice] FROM [QA_COMPANY].[OITM] WHERE CONVERT(VARBINARY(512), [ItemCode]) > ? ORDER BY CONVERT(VARBINARY(512), [ItemCode])"
HANA_FIRST = 'SELECT "ItemCode", "ItemName", "Valid", "UpdateDate", "UpdateTime", "AvgPrice" FROM "QA_COMPANY"."OITM" ORDER BY STRTOBIN("ItemCode", \'UTF-16BE\') LIMIT 8'
HANA_NEXT = 'SELECT "ItemCode", "ItemName", "Valid", "UpdateDate", "UpdateTime", "AvgPrice" FROM "QA_COMPANY"."OITM" WHERE STRTOBIN("ItemCode", \'UTF-16BE\') > ? ORDER BY STRTOBIN("ItemCode", \'UTF-16BE\') LIMIT 8'


def config(engine="sqlserver"):
    return SapB1DatabaseConfigV1.model_validate(
        {
            "method": "database",
            "engine": engine,
            "company_db": "QA_COMPANY",
            "host": "reader-qa.invalid",
            "port": 1433,
            "database": "QA_COMPANY",
            "schema_name": "QA_COMPANY",
            "credential_ref": "secret://qa/db",
            "driver_profile": {
                "name": "odbc18" if engine == "sqlserver" else "hdbcli",
                "version": "18.5.1",
                "artifact_sha256": "a" * 64,
            },
            "tls": {"ca_ref": "qa/ca"},
            "visibility_policy_ref": "qa/visible-items",
            "independent_control_ref": "qa/control-items",
            "stable_extract_id": "qa/extract-1",
            "cutoff_ref": "qa/cutoff-1",
            "consistency": "immutable_fixture",
        }
    )


def credentials(_):
    return SapB1CredentialsV1("QA_COMPANY", "fabricated-user", "fabricated-password")


def record(key):
    return (
        key,
        "नेपाली 雪",
        "tYES",
        date(2026, 12, 6),
        time(1, 2, 3),
        Decimal("12345678901234567890123456.123456789012"),
    )


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@dataclass
class IndependentFactory:
    path: str
    rows: tuple = ()
    fault: str = ""
    metadata: tuple = METADATA

    def log(self, phase, **extra):
        with open(self.path, "a") as stream:
            stream.write(json.dumps({"phase": phase, **extra}) + "\n")

    def step(self, phase):
        self.log(phase)
        if self.fault == phase + "_hang":
            clock.sleep(30)
        if self.fault == phase + "_error":
            raise RuntimeError("fabricated-vendor-secret-must-not-escape")

    def __call__(self, cfg, creds):
        self.cfg = cfg
        self.step("connect")
        return self

    def identity(self):
        self.step("identity")
        return (
            ("WRONG_COMPANY", "QA_COMPANY")
            if self.fault == "wrong_identity"
            else ("QA_COMPANY", "QA_COMPANY")
        )

    def schema(self):
        self.step("schema")
        return self.metadata

    def select(self, sql, parameters):
        self.step("query")
        self.log("query_args", sql=sql, parameters=[p.hex() for p in parameters])
        return self.rows

    def cancel(self):
        self.step("cancel")

    def close(self):
        self.step("cleanup")


def run(factory, cfg=None, cursor="", authority=lambda: None):
    return read_database_page(
        cfg or config(), cursor, credentials, check_authority=authority, driver_factory=factory
    )


@pytest.mark.parametrize(
    "engine,keys",
    [
        ("sqlserver", ("Ā", "😀", "A", "A ", "A  ", "a", "é", "雪")),
        ("hana", ("A", "A ", "A  ", "a", "é", "Ā", "雪", "😀")),
    ],
)
def test_db01_subprocess_two_pages_exact_keys_money_iso_nulls(tmp_path, engine, keys):
    # Literal binary-order expectations intentionally differ for UTF16LE and UTF16BE.
    cfg = config(engine)
    path = tmp_path / "trace"
    first = run(IndependentFactory(str(path), tuple(record(k) for k in keys)), cfg)
    assert tuple(r["ItemCode"] for r in first.records) == keys
    assert first.records[0]["AvgPrice"] == Decimal("12345678901234567890123456.123456789012")
    assert first.records[0]["UpdateDate"] == "2026-12-06"
    assert first.records[0]["UpdateTime"] == "01:02:03"
    assert first.records[0]["ItemName"] == "नेपाली 雪"
    assert not first.cycle_complete
    assert (first.physical_contacts, first.read_contacts, first.logout_contacts) == (5, 3, 1)
    last = run(
        IndependentFactory(str(path), (("\uffff", None, "tNO", None, None, None),)),
        cfg,
        first.cursor_after,
    )
    assert last.records == (
        {
            "ItemCode": "\uffff",
            "ItemName": None,
            "Valid": "tNO",
            "UpdateDate": None,
            "UpdateTime": None,
            "AvgPrice": None,
        },
    )
    assert last.cycle_complete and last.cursor_after == FINAL_CURSOR
    trace = events(path)
    assert [e["phase"] for e in trace] == [
        "connect",
        "identity",
        "schema",
        "query",
        "query_args",
        "cleanup",
    ] * 2
    assert trace[4]["sql"] == (SQL_FIRST if engine == "sqlserver" else HANA_FIRST)
    assert trace[4]["parameters"] == []
    assert trace[10]["sql"] == (SQL_NEXT if engine == "sqlserver" else HANA_NEXT)
    assert trace[10]["parameters"] == [
        keys[-1].encode("utf-16-le" if engine == "sqlserver" else "utf-16-be").hex()
    ]


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_db02_hostile_continuation_is_bound_value_not_sql(tmp_path, engine):
    cfg = config(engine)
    key = "A'; DROP TABLE OITM;--"
    path = tmp_path / "trace"
    page = run(IndependentFactory(str(path), (record("Z"),)), cfg, encode_key_cursor(cfg, key))
    query = events(path)[4]
    assert key not in query["sql"]
    assert query["sql"] == (SQL_NEXT if engine == "sqlserver" else HANA_NEXT)
    assert query["parameters"] == [
        key.encode("utf-16-le" if engine == "sqlserver" else "utf-16-be").hex()
    ]
    assert page.cycle_complete


@pytest.mark.parametrize(
    "fault,expected,phases",
    [
        ("connect_error", "database_connect_failed", ["connect"]),
        ("identity_error", "database_identity_failed", ["connect", "identity", "cleanup"]),
        ("wrong_identity", "database_identity_mismatch", ["connect", "identity", "cleanup"]),
        ("schema_error", "database_schema_failed", ["connect", "identity", "schema", "cleanup"]),
        (
            "query_error",
            "database_query_failed",
            ["connect", "identity", "schema", "query", "cleanup"],
        ),
    ],
)
def test_db03_source_fault_is_safe_no_retry_and_corrects(tmp_path, fault, expected, phases):
    path = tmp_path / "trace"
    with pytest.raises(SapB1Failure) as caught:
        run(IndependentFactory(str(path), fault=fault))
    assert caught.value.kind == expected
    assert "fabricated-vendor-secret" not in str(caught.value)
    assert [e["phase"] for e in events(path)] == phases
    assert run(IndependentFactory(str(tmp_path / "corrected"))).cycle_complete


@pytest.mark.parametrize(
    "badrows,expected",
    [
        ((record("a"), record("A")), "database_key_order_mismatch"),
        ((record("A"), record("A")), "database_key_order_mismatch"),
        ((record("A"),) * 9, "database_invalid_result"),
        ((("A",),), "database_invalid_result"),
        ((("A", None, "tYES", "2026-12-06", None, None),), "database_invalid_result"),
        ((("A", None, "tYES", None, None, 0.1),), "invalid_extraction"),
    ],
)
def test_db03_bad_rows_rejected_and_corrected(tmp_path, badrows, expected):
    with pytest.raises(SapB1Failure) as caught:
        run(IndependentFactory(str(tmp_path / "bad"), badrows))
    assert caught.value.kind == expected
    assert run(IndependentFactory(str(tmp_path / "good"), (record("A"),))).cycle_complete


def test_db03_metadata_drift_and_exact_types_correct(tmp_path):
    bad = list(METADATA)
    bad[5] = ("AvgPrice", "DECIMAL", 0, 38, 11, True)
    for metadata in (
        tuple(bad),
        METADATA[:-1],
        (("ItemCode", "NVARCHAR", 256, 0, 0, 0), *METADATA[1:]),
    ):
        with pytest.raises(SapB1Failure, match="database_schema_mismatch"):
            run(IndependentFactory(str(tmp_path / "bad"), metadata=metadata))
    assert run(IndependentFactory(str(tmp_path / "good"))).cycle_complete


@pytest.mark.parametrize("at", [1, 2, 3, 4, 5, 6])
def test_db03_authority_withdrawal_prevents_next_phase_and_restores(tmp_path, at):
    count = 0

    def authority():
        nonlocal count
        count += 1
        if count >= at:
            raise SapB1Failure("qa_authority_withdrawn")

    path = tmp_path / "trace"
    with pytest.raises(SapB1Failure, match="qa_authority_withdrawn"):
        run(IndependentFactory(str(path)), authority=authority)
    phases = [e["phase"] for e in events(path)]
    assert (
        phases
        == (
            [],
            [],
            ["connect", "cleanup"],
            ["connect", "identity", "cleanup"],
            ["connect", "identity", "schema", "cleanup"],
            ["connect", "identity", "schema", "query", "query_args", "cleanup"],
        )[at - 1]
    )
    assert run(IndependentFactory(str(tmp_path / "restored"))).cycle_complete


@pytest.mark.parametrize("phase", ["connect", "identity", "schema", "query", "cleanup"])
def test_db03_hung_phase_is_bounded_and_worker_terminated(tmp_path, phase):
    before = {p.pid for p in multiprocessing.active_children()}
    start = clock.monotonic()
    factory = IndependentFactory(str(tmp_path / "hung"), fault=phase + "_hang")
    if phase == "cleanup":
        page = run(factory)
        assert page.session_cleanup_required and page.physical_contacts == 5
    else:
        with pytest.raises(SapB1Failure, match="database_timeout"):
            run(factory)
    assert clock.monotonic() - start < 12.0
    assert {p.pid for p in multiprocessing.active_children()} <= before
    assert run(IndependentFactory(str(tmp_path / "corrected"))).cycle_complete


def test_db03_cleanup_error_retains_acknowledged_bytes_action_required(tmp_path):
    page = run(IndependentFactory(str(tmp_path / "bad"), (record("A"),), "cleanup_error"))
    assert page.session_cleanup_required and page.records[0]["ItemCode"] == "A"
    assert page.physical_contacts == 5
    fixed = run(IndependentFactory(str(tmp_path / "good"), (record("A"),)))
    assert not fixed.session_cleanup_required and fixed.raw_response == page.raw_response


def test_db02_invalid_profile_cursor_credentials_stop_before_child(tmp_path):
    cfg = config()
    factory = IndependentFactory(str(tmp_path / "trace"))
    resolved = []

    def resolve(ref):
        resolved.append(ref)
        return credentials(ref)

    for bad in (
        cfg.model_copy(update={"schema_name": "dbo]; DROP TABLE OITM--"}),
        cfg.model_copy(update={"database": "OTHER"}),
    ):
        with pytest.raises(SapB1Failure, match="database_profile_mismatch"):
            read_database_page(
                bad, "", resolve, check_authority=lambda: None, driver_factory=factory
            )
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        read_database_page(
            cfg, FINAL_CURSOR, resolve, check_authority=lambda: None, driver_factory=factory
        )
    assert not resolved and not events(Path(factory.path))
    for bad in (
        SapB1CredentialsV1("OTHER", "user", "pass"),
        SapB1CredentialsV1("QA_COMPANY", "", "pass"),
    ):
        with pytest.raises(SapB1Failure, match="database_credentials_mismatch"):
            read_database_page(
                cfg,
                "",
                lambda _, bad=bad: bad,
                check_authority=lambda: None,
                driver_factory=factory,
            )
    assert not events(Path(factory.path))
    assert run(factory).cycle_complete


def test_db02_odbc_pins_before_import_and_corrected_safe_connect(tmp_path, monkeypatch):
    import fyralis.connectors.sap_b1.database_odbc as owner

    native = tmp_path / "driver.so"
    bridge = tmp_path / "bridge.so"
    native.write_bytes(b"independent-fabricated-native")
    bridge.write_bytes(b"independent-fabricated-bridge")

    def digest(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    cfg = config().model_copy(
        update={
            "driver_profile": config().driver_profile.model_copy(
                update={"artifact_sha256": digest(native)}
            )
        }
    )
    imported, connected = [], []

    def load(name):
        imported.append(name)
        return SimpleNamespace(
            __file__=str(bridge), connect=lambda *a, **kw: connected.append((a, kw))
        )

    monkeypatch.setattr(owner, "find_spec", lambda _: SimpleNamespace(origin=str(bridge)))
    monkeypatch.setattr(owner.importlib, "import_module", load)
    ca = digest(Path("/etc/ssl/certs/ca-certificates.crt"))
    good = {
        "driver_path": str(native),
        "bridge_sha256": digest(bridge),
        "ca_ref": "qa/ca",
        "system_ca_sha256": ca,
    }
    for key in ("bridge_sha256", "system_ca_sha256"):
        bad = {**good, key: "0" * 64}
        with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
            Odbc18Factory(**bad)(cfg, credentials(None))
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        Odbc18Factory(**good)(config(), credentials(None))
    assert imported == connected == []
    Odbc18Factory(**good)(cfg, SapB1CredentialsV1("QA_COMPANY", "user};x=y", "pass};z=w"))
    assert imported == ["pyodbc"] and len(connected) == 1
    connection_string = connected[0][0][0]
    assert "UID={user}};x=y};PWD={pass}};z=w};" in connection_string
    assert "Encrypt=yes;TrustServerCertificate=no;ConnectRetryCount=0;" in connection_string
    assert connected[0][1] == {"timeout": 2, "readonly": True, "autocommit": True}


def test_db02_odbc_session_rejects_scope_expansion_before_execute():
    class Connection:
        def cursor(self):
            pytest.fail("unapproved query reached driver")

    session = _OdbcSession(Connection(), None, config())
    for sql in (
        "SELECT * FROM OITM",
        SQL_FIRST + "; DELETE FROM OITM",
        SQL_FIRST.replace("OITM", "OCRD"),
        "EXEC x",
    ):
        with pytest.raises(SapB1Failure, match="database_query_not_approved"):
            session.select(sql, ())
    assert items_query(config(), None) == (SQL_FIRST, ())


def test_db02_odbc_session_corrected_fixed_select_executes_once():
    calls = []

    class Cursor:
        def execute(self, sql, parameters):
            calls.append((sql, parameters))

        def fetchmany(self, limit):
            assert limit == 8
            return (record("A"),)

    connection = SimpleNamespace(cursor=lambda: Cursor())
    session = _OdbcSession(connection, None, config())
    assert session.select(SQL_FIRST, ()) == (record("A"),)
    assert calls == [(SQL_FIRST, ())]
    assert connection.timeout == 2
