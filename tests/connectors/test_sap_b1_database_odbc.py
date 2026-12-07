"""Driver composition containment only. Mocks cannot qualify TLS or SQL Server."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.database import items_query
from fyralis.connectors.sap_b1.database_odbc import IDENTITY_SQL, SCHEMA_SQL, Odbc18Factory
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure

from .test_sap_b1_database import db_config


def test_offline_pinned_driver_tls_retry_identity_schema_and_fixed_select(monkeypatch, tmp_path):
    native, bridge = tmp_path / "driver.so", tmp_path / "bridge.so"
    native.write_bytes(b"fabricated native artifact")
    bridge.write_bytes(b"fabricated Python bridge")
    config = db_config().model_copy(
        update={
            "driver_profile": db_config().driver_profile.model_copy(
                update={"artifact_sha256": hashlib.sha256(native.read_bytes()).hexdigest()}
            )
        }
    )
    queries, connect_options = [], []

    class Cursor:
        def execute(self, sql, parameters):
            queries.append((sql, parameters))

        def fetchmany(self, limit):
            if queries[-1][0] == IDENTITY_SQL:
                assert limit == 2
                return ((config.database, config.schema_name),)
            if queries[-1][0] == SCHEMA_SQL:
                assert limit == 7
                return (
                    ("ItemCode", "nvarchar", 512, 0, 0, False, 1),
                    ("ItemName", "nvarchar", 8192, 0, 0, True, 1),
                    ("Valid", "nvarchar", 8, 0, 0, False, 1),
                    ("UpdateDate", "date", 3, 10, 0, True, 1),
                    ("UpdateTime", "time", 3, 8, 0, True, 1),
                    ("AvgPrice", "decimal", 17, 38, 12, True, 1),
                )
            assert limit == 8
            return ()

        def cancel(self):
            connect_options.append("cancel")

        def close(self):
            connect_options.append("cursor_close")

    cursor = Cursor()
    connection = SimpleNamespace(
        cursor=lambda: cursor,
        getinfo=lambda _: "18.05.0001.0001",
        close=lambda: connect_options.append("connection_close"),
    )

    def connect(value, **options):
        connect_options.append((value, options))
        return connection

    module = SimpleNamespace(__file__=str(bridge), pooling=True, connect=connect, SQL_DRIVER_VER=7)
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.importlib.import_module", lambda _: module
    )
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.find_spec",
        lambda _: SimpleNamespace(origin=str(bridge)),
    )
    monkeypatch.setenv("SSL_CERT_FILE", "/unapproved/ca")
    monkeypatch.setenv("SSL_CERT_DIR", "/unapproved")
    factory = Odbc18Factory(
        str(native),
        hashlib.sha256(bridge.read_bytes()).hexdigest(),
        "fixture-ca",
        hashlib.sha256(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes()).hexdigest(),
    )
    session = factory(
        config, SapB1CredentialsV1(config.company_db, "reader};PWD=evil", "pw};Encrypt=no")
    )
    assert not module.pooling
    text, options = connect_options[0]
    assert "Encrypt=yes;TrustServerCertificate=no;ConnectRetryCount=0;" in text
    assert "UID={reader}};PWD=evil};PWD={pw}};Encrypt=no};" in text
    assert options == {"timeout": 2, "readonly": True, "autocommit": True}
    assert session.identity() == (config.database, config.schema_name)
    assert session.schema() == (
        ("ItemCode", "NVARCHAR", 256, 0, 0, False),
        ("ItemName", "NVARCHAR", 4096, 0, 0, True),
        ("Valid", "NVARCHAR", 4, 0, 0, False),
        ("UpdateDate", "DATE", 0, 0, 0, True),
        ("UpdateTime", "TIME", 0, 0, 0, True),
        ("AvgPrice", "DECIMAL", 0, 38, 12, True),
    )
    assert session.select(*items_query(config, None)) == ()
    before = list(queries)
    with pytest.raises(SapB1Failure, match="database_query_not_approved"):
        session.select("DELETE FROM OITM", ())
    assert queries == before
    session.cancel()
    session.close()
    assert connect_options[-3:] == ["cancel", "cursor_close", "connection_close"]


def test_offline_driver_pin_mismatch_never_imports_or_connects(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.importlib.import_module", called.append
    )
    factory = Odbc18Factory(str(tmp_path / "absent.so"), "a" * 64, "fixture-ca", "a" * 64)
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory(db_config(), SapB1CredentialsV1("FIXTURE_ALPHA", "reader", "password"))
    assert not called


@pytest.mark.parametrize(
    "bad_spec",
    [
        "wrong_hash",
        "missing_origin",
        "missing_spec",
        "changed_origin",
        "loaded_wrong_origin",
        "loaded_missing_origin",
    ],
)
def test_offline_bridge_pin_and_origin_reject_before_connect(monkeypatch, tmp_path, bad_spec):
    native, bridge = tmp_path / "driver.so", tmp_path / "bridge.so"
    native.write_bytes(b"native")
    bridge.write_bytes(b"unapproved bridge marker")
    config = db_config().model_copy(
        update={
            "driver_profile": db_config().driver_profile.model_copy(
                update={"artifact_sha256": hashlib.sha256(native.read_bytes()).hexdigest()}
            )
        }
    )
    imported = []
    expected_hash = hashlib.sha256(bridge.read_bytes()).hexdigest()
    origin = str(bridge)
    if bad_spec == "wrong_hash":
        expected_hash = "a" * 64
    elif bad_spec == "changed_origin":
        origin = str(tmp_path / "not-installed.so")
    spec = (
        None
        if bad_spec == "missing_spec"
        else SimpleNamespace(origin=None if bad_spec == "missing_origin" else origin)
    )
    monkeypatch.setattr("fyralis.connectors.sap_b1.database_odbc.find_spec", lambda _: spec)

    def import_bridge(name):
        imported.append(name)
        return SimpleNamespace(
            __file__=None if bad_spec == "loaded_missing_origin" else str(tmp_path / "different.so")
        )

    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.importlib.import_module", import_bridge
    )
    factory = Odbc18Factory(
        str(native),
        expected_hash,
        "fixture-ca",
        hashlib.sha256(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes()).hexdigest(),
    )
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory(config, SapB1CredentialsV1(config.company_db, "reader", "secret"))
    assert imported == (["pyodbc"] if bad_spec.startswith("loaded_") else [])
