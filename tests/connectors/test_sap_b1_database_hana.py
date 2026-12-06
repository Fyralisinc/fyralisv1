"""Official-client API construction via mocks; not an actual driver/ENGINE test."""

import hashlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.database import items_query
from fyralis.connectors.sap_b1.database_hana import (
    CLIENT_VERSION,
    IDENTITY_SQL,
    SCHEMA_SQL,
    HdbcliFactory,
)
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure

from .test_sap_b1_database import db_config


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def hana(monkeypatch, tmp_path):
    root = tmp_path / "hdbcli"
    root.mkdir()
    for name in ("__init__.py", "dbapi.py", "resultrow.py"):
        (root / name).write_text("# fabricated instrumented module\n")
    native, trust, key = (tmp_path / name for name in ("pyhdbcli.abi3.so", "trust.pem", "key.pem"))
    native.write_bytes(b"fabricated native extension")
    trust.write_bytes(b"fabricated trust store")
    key.write_bytes(b"fabricated key store")
    config = db_config("hana").model_copy(
        update={
            "driver_profile": db_config("hana").driver_profile.model_copy(
                update={"version": CLIENT_VERSION, "artifact_sha256": sha(native)}
            )
        }
    )
    factory = HdbcliFactory(
        tuple((p.name, sha(p)) for p in sorted(root.iterdir())),
        config.tls.ca_ref,
        str(trust),
        sha(trust),
        str(key),
        sha(key),
    )
    trace = []
    state = SimpleNamespace(
        identity=((config.database, config.schema_name),),
        result=(),
        cancel=True,
        metadata=(
            ("ItemCode", "NVARCHAR", 256, None, "FALSE", None, 1),
            ("ItemName", "NVARCHAR", 4096, None, "TRUE", None, 1),
            ("Valid", "NVARCHAR", 4, None, "FALSE", None, 1),
            ("UpdateDate", "DATE", 10, None, "TRUE", None, 1),
            ("UpdateTime", "TIME", 8, 0, "TRUE", None, 1),
            ("AvgPrice", "DECIMAL", 38, 12, "TRUE", None, 1),
        ),
    )

    class Cursor:
        def execute(self, sql, parameters):
            trace.append(("execute", sql, parameters))
            self.sql = sql

        def fetchmany(self, limit):
            trace.append(("fetch", limit))
            return (
                state.identity
                if self.sql == IDENTITY_SQL
                else state.metadata
                if self.sql == SCHEMA_SQL
                else state.result
            )

        def close(self):
            trace.append("cursor_close")

    cursor = Cursor()

    def cancel():
        trace.append("cancel")
        return state.cancel

    connection = SimpleNamespace(
        cursor=lambda: cursor, cancel=cancel, close=lambda: trace.append("close")
    )

    def connect(**options):
        trace.append(("connect", options))
        return connection

    modules = {
        "hdbcli": SimpleNamespace(__file__=str(root / "__init__.py"), __version__=CLIENT_VERSION),
        "pyhdbcli": SimpleNamespace(__file__=str(native)),
        "hdbcli.dbapi": SimpleNamespace(__file__=str(root / "dbapi.py"), connect=connect),
    }

    def spec(name):
        assert name in ("hdbcli", "pyhdbcli")
        trace.append(("find_spec", name))
        return SimpleNamespace(origin=modules[name].__file__)

    def load(name):
        trace.append(("import", name))
        return modules[name]

    monkeypatch.setattr("fyralis.connectors.sap_b1.database_hana.find_spec", spec)
    monkeypatch.setattr("fyralis.connectors.sap_b1.database_hana.importlib.import_module", load)
    return SimpleNamespace(
        factory=factory,
        config=config,
        root=root,
        native=native,
        trust=trust,
        key=key,
        credentials=SapB1CredentialsV1(config.company_db, "reader", "secret"),
        trace=trace,
        state=state,
        modules=modules,
    )


def test_hana_factory_pins_tls_retry_and_lifecycle_with_independent_metadata(hana):
    session = hana.factory(hana.config, hana.credentials)
    options = next(item[1] for item in hana.trace if item[0] == "connect")
    assert options == {
        "address": "db.invalid",
        "port": 1433,
        "user": "reader",
        "password": "secret",
        "databaseName": "TENANTDB",
        "currentSchema": "FIXTURE_ALPHA",
        "autocommit": True,
        "encrypt": True,
        "sslValidateCertificate": True,
        "sslHostNameInCertificate": "db.invalid",
        "sslCryptoProvider": "openssl",
        "sslTrustStore": str(hana.trust),
        "sslKeyStore": str(hana.key),
        "sslUseDefaultTrustStore": False,
        "sslMinProtocolVersion": "TLS12",
        "connectTimeout": 2000,
        "nodeConnectTimeout": 2000,
        "communicationTimeout": 2000,
        "reconnect": False,
        "allowReconnectOnSelect": False,
        "distribution": "OFF",
        "ignoreTopology": True,
        "secondarySessionFallback": False,
        "prefetch": False,
        "statementCacheSize": 0,
        "chopBlanks": False,
        "chopBlanksInput": False,
        "emptyTimestampIsNull": False,
    }
    assert session.identity() == ("TENANTDB", "FIXTURE_ALPHA")
    assert session.schema() == (
        ("ItemCode", "NVARCHAR", 256, 0, 0, False),
        ("ItemName", "NVARCHAR", 4096, 0, 0, True),
        ("Valid", "NVARCHAR", 4, 0, 0, False),
        ("UpdateDate", "DATE", 0, 0, 0, True),
        ("UpdateTime", "TIME", 0, 0, 0, True),
        ("AvgPrice", "DECIMAL", 0, 38, 12, True),
    )
    assert session.select(*items_query(hana.config, "x';DROP TABLE OITM;--")) == ()
    assert [entry[1] for entry in hana.trace if entry[0] == "fetch"] == [2, 7, 8]
    session.cancel()
    session.close()
    assert hana.trace[-3:] == ["cancel", "cursor_close", "close"]


@pytest.mark.parametrize(
    "fault", ["package", "native", "extra_file", "bytecode", "trust", "key", "duplicate_pin"]
)
def test_unapproved_artifacts_are_rejected_before_any_hana_import_then_corrected(hana, fault):
    factory = hana.factory
    if fault in ("package", "native", "trust", "key"):
        path = hana.root / "dbapi.py" if fault == "package" else getattr(hana, fault)
        old = path.read_bytes()
        path.write_bytes(b"UNAPPROVED execution marker")
    elif fault == "duplicate_pin":
        factory = replace(factory, package_pins=factory.package_pins + factory.package_pins[:1])
    else:
        path = hana.root / (
            "extra.py" if fault == "extra_file" else "__pycache__/dbapi.cpython-311.pyc"
        )
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"UNAPPROVED execution marker")
        old = None
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        factory(hana.config, hana.credentials)
    assert all(entry[0] not in ("import", "connect") for entry in hana.trace)
    if fault != "duplicate_pin":
        path.unlink() if old is None else path.write_bytes(old)
    assert hana.factory(hana.config, hana.credentials).identity() == ("TENANTDB", "FIXTURE_ALPHA")


@pytest.mark.parametrize("module", ["hdbcli", "pyhdbcli", "hdbcli.dbapi"])
def test_loaded_origin_mismatch_refuses_connection(hana, monkeypatch, module):
    actual = hana.modules[module]

    def load(name):
        return SimpleNamespace(__file__="/unapproved.so") if name == module else hana.modules[name]

    monkeypatch.setattr("fyralis.connectors.sap_b1.database_hana.importlib.import_module", load)
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        hana.factory(hana.config, hana.credentials)
    assert not any(entry[0] == "connect" for entry in hana.trace)
    assert actual.__file__


def test_wrong_client_version_refuses_connect_and_corrected_version_succeeds(hana):
    hana.modules["hdbcli"].__version__ = "2.28.21"
    with pytest.raises(SapB1Failure, match="database_driver_profile_mismatch"):
        hana.factory(hana.config, hana.credentials)
    assert not any(entry[0] == "connect" for entry in hana.trace)
    hana.modules["hdbcli"].__version__ = CLIENT_VERSION
    assert hana.factory(hana.config, hana.credentials).identity()


def test_hana_identity_metadata_and_sql_refusals_preserve_corrected_path(hana):
    session = hana.factory(hana.config, hana.credentials)
    hana.state.identity = (("WRONG", "FIXTURE_ALPHA"),)
    with pytest.raises(SapB1Failure, match="database_identity_mismatch"):
        session.identity()
    hana.state.identity = (("TENANTDB", "FIXTURE_ALPHA"),)
    assert session.identity() == hana.state.identity[0]
    original = hana.state.metadata
    hana.state.metadata = ((*original[0][:-1], 0),)
    with pytest.raises(SapB1Failure, match="database_schema_mismatch"):
        session.schema()
    hana.state.metadata = original
    assert len(session.schema()) == 6
    before = list(hana.trace)
    for sql in ("DELETE FROM OITM", "SELECT * FROM OITM", 'SELECT "ItemCode" FROM "OTHER"."OITM"'):
        with pytest.raises(SapB1Failure, match="database_query_not_approved"):
            session.select(sql, ())
    assert hana.trace == before
    assert session.select(*items_query(hana.config, None)) == ()
    hana.state.cancel = False
    with pytest.raises(SapB1Failure, match="database_cleanup_failed"):
        session.cancel()
    hana.state.cancel = True
    session.cancel()
    session.close()


def test_connect_vendor_error_is_safe_and_explicit_correction_succeeds(hana):
    original = hana.modules["hdbcli.dbapi"].connect

    def denied(**options):
        raise RuntimeError("secret-password@private-host")

    hana.modules["hdbcli.dbapi"].connect = denied
    with pytest.raises(SapB1Failure) as caught:
        hana.factory(hana.config, hana.credentials)
    assert str(caught.value) == "sap_b1 database_connect_failed"
    hana.modules["hdbcli.dbapi"].connect = original
    assert hana.factory(hana.config, hana.credentials).identity() == ("TENANTDB", "FIXTURE_ALPHA")
