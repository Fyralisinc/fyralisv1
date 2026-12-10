"""Independent selected catalog fixtures. No engine or actual SAP claim."""

from types import SimpleNamespace

import pytest

from fyralis.connectors.sap_b1.database_metadata_v2 import (
    RealDatabaseSessionV2,
    metadata_query_for_resource_v2,
    metadata_query_v2,
    validate_metadata_v2,
)
from fyralis.connectors.sap_b1.mapping import fixed_query_v2, manifest_bytes_v2
from fyralis.connectors.sap_b1.real_types import SapB1DatabaseConfigV2
from fyralis.connectors.sap_b1.types import SapB1Failure

from .test_sap_b1_database_hana import hana as hana
from .test_sap_b1_real_contracts import profile


def config_v2(resource="Items", engine="sqlserver"):
    value = profile(resource=resource)
    if engine == "hana":
        value.update(
            engine="hana",
            database="TENANTDB",
            schema_name="FIXTURE_ALPHA",
            driver_profile={"name": "hdbcli", "version": "2.28.22", "artifact_sha256": "a" * 64},
        )
    return SapB1DatabaseConfigV2.model_validate(value)


# name,type,length,precision,scale,nullable. Independent of production manifest.
ITEM = (
    ("ItemCode", "NVARCHAR", 50, 0, 0, False),
    ("ItemName", "NVARCHAR", 200, 0, 0, True),
    ("validFor", "VARCHAR", 1, 0, 0, True),
    ("UpdateDate", "DATETIME", 8, 0, 0, True),
    ("UpdateTS", "INT", 4, 10, 0, True),
    ("AvgPrice", "DECIMAL", 17, 19, 6, True),
)
BP = (
    ("CardCode", "NVARCHAR", 15, 0, 0, False),
    ("CardName", "NVARCHAR", 200, 0, 0, True),
    ("CardType", "VARCHAR", 1, 0, 0, True),
    *ITEM[3:5],
)
DOCUMENT = (
    ("DocEntry", "INT", 4, 10, 0, False),
    ("DocNum", "INT", 4, 10, 0, True),
    ("DocType", "VARCHAR", 1, 0, 0, True),
    ("CardCode", "NVARCHAR", 15, 0, 0, True),
    ("DocDate", "DATETIME", 8, 0, 0, True),
    ("DocCur", "NVARCHAR", 3, 0, 0, True),
    *((name, "DECIMAL", 17, 19, 6, True) for name in ("DocTotal", "DocTotalFC", "DocTotalSy")),
    ("CANCELED", "VARCHAR", 1, 0, 0, True),
    *ITEM[3:5],
)
LINES = (
    ("DocEntry", "INT", 4, 10, 0, False),
    ("LineNum", "INT", 4, 10, 0, False),
    ("ItemCode", "NVARCHAR", 50, 0, 0, True),
    ("Dscription", "NVARCHAR", 200, 0, 0, True),
    ("Quantity", "DECIMAL", 17, 19, 6, True),
    ("PriceBefDi", "DECIMAL", 17, 19, 6, True),
    ("Currency", "NVARCHAR", 3, 0, 0, True),
)


def metadata_rows(config):
    sets = {
        "Items": (("OITM", ITEM),),
        "BusinessPartners": (("OCRD", BP),),
        "Orders": (("ORDR", DOCUMENT), ("RDR1", LINES)),
        "Invoices": (("OINV", DOCUMENT), ("INV1", LINES)),
    }[config.resource]
    return tuple(
        (
            table,
            name,
            {"DATETIME": "DATE", "INT": "INTEGER"}.get(kind, kind)
            if config.engine == "hana"
            else kind,
            length,
            precision,
            scale,
            nullable,
            True,
            False,
        )
        for table, columns in sets
        for name, kind, length, precision, scale, nullable in columns
    )


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_selected_metadata_and_fixed_single_scope_query(engine, resource):
    config = config_v2(resource, engine)
    rows = metadata_rows(config)
    validate_metadata_v2(config, rows)
    sql, parameters = metadata_query_v2(config)
    assert parameters == (config.schema_name,) and sql.count("?") == 1
    assert ("TOP (20)" in sql) if engine == "sqlserver" else sql.endswith("LIMIT 20")
    assert len(rows) <= 19 and "U_Unselected" not in sql and "SELECT *" not in sql
    assert "key_ordinal = 1" in sql if engine == "sqlserver" else "kc.POSITION = 1" in sql
    if resource in ("Orders", "Invoices"):
        assert "key_ordinal = 2" in sql if engine == "sqlserver" else "kc.POSITION = 2" in sql
    # Storage nullability is independent of projected null/enum policy.
    stricter = tuple((*row[:6], False, *row[7:]) for row in rows)
    validate_metadata_v2(config, stricter)


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "duplicate",
        "unselected",
        "type",
        "length",
        "precision",
        "scale",
        "key_nullable",
        "unique",
        "generated",
        "bool_type",
    ],
)
def test_metadata_refusal_and_corrected_same_projection(fault):
    config = config_v2("Orders")
    rows = list(metadata_rows(config))
    if fault == "missing":
        rows.pop()
    elif fault == "duplicate":
        rows[-1] = rows[0]
    elif fault == "unselected":
        rows[-1] = ("RDR1", "U_Unselected", *rows[-1][2:])
    else:
        position = {
            "type": 2,
            "length": 3,
            "precision": 4,
            "scale": 5,
            "key_nullable": 6,
            "unique": 7,
            "generated": 8,
            "bool_type": 7,
        }[fault]
        target = 6 if fault in ("precision", "scale") else 0
        if fault == "length":
            target = 3
        row = list(rows[target])
        row[position] = {
            "type": "FLOAT",
            "length": 14,
            "precision": 18,
            "scale": 5,
            "key_nullable": True,
            "unique": False,
            "generated": True,
            "bool_type": 1,
        }[fault]
        rows[target] = tuple(row)
    with pytest.raises(SapB1Failure, match="database_schema_mismatch"):
        validate_metadata_v2(config, tuple(rows))
    validate_metadata_v2(config, metadata_rows(config))


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_real_session_uses_same_connection_and_exact_header_child_limits(engine):
    config, calls = config_v2("Orders", engine), []
    rows = metadata_rows(config)

    class Cursor:
        def execute(self, sql, parameters):
            self.sql = sql
            calls.append((sql, parameters))

        def fetchmany(self, limit):
            calls.append(limit)
            if self.sql == metadata_query_v2(config)[0]:
                return (
                    tuple((*r[:6], "TRUE" if r[6] else "FALSE", int(r[7]), None) for r in rows)
                    if engine == "hana"
                    else tuple((*r[:7], int(r[7]), r[8]) for r in rows)
                )
            if "DB_NAME()" in self.sql or "DATABASE_NAME" in self.sql:
                return ((config.database, config.schema_name),)
            return ()

        def close(self):
            calls.append("cursor_close")

        def cancel(self):
            calls.append("cancel")

    cursor = Cursor()
    connection = SimpleNamespace(
        cursor=lambda: cursor,
        getinfo=lambda _: "18.5.1",
        cancel=lambda: True,
        close=lambda: calls.append("close"),
    )
    session = RealDatabaseSessionV2(connection, config, SimpleNamespace(SQL_DRIVER_VER=7))
    assert session.identity() == (config.database, config.schema_name)
    assert session.schema() == rows
    assert session.select(*fixed_query_v2(config.resource, engine, config.schema_name)) == ()
    assert (
        session.select(
            *fixed_query_v2(config.resource, engine, config.schema_name, child_keys=(1, 2))
        )
        == ()
    )
    assert [call for call in calls if type(call) is int] == [2, 20, 9, 129]
    before = list(calls)
    with pytest.raises(SapB1Failure, match="database_query_not_approved"):
        session.select("SELECT * FROM ORDR", ())
    assert calls == before
    session.cancel()
    session.close()
    assert calls[-2:] == ["cursor_close", "close"]


def test_hana_pinned_factory_selects_real_session_after_existing_connection(hana):
    config = config_v2("Orders", "hana").model_copy(
        update={"driver_profile": hana.config.driver_profile, "tls": hana.config.tls}
    )
    session = hana.factory(config, hana.credentials)
    options = next(item[1] for item in hana.trace if item[0] == "connect")
    assert (
        options["connectTimeout"],
        options["nodeConnectTimeout"],
        options["communicationTimeout"],
    ) == (20_000, 20_000, 20_000)
    assert options["reconnect"] is options["allowReconnectOnSelect"] is False
    assert type(session) is RealDatabaseSessionV2
    assert session.identity() == (config.database, config.schema_name)
    assert session.select(*fixed_query_v2(config.resource, config.engine, config.schema_name)) == ()


def test_odbc_pinned_factory_selects_real_session_after_existing_connection(monkeypatch, tmp_path):
    import hashlib
    from pathlib import Path

    from fyralis.connectors.sap_b1.database_odbc import Odbc18Factory
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1

    native, bridge = tmp_path / "native.so", tmp_path / "bridge.so"
    native.write_bytes(b"native")
    bridge.write_bytes(b"bridge")
    config = config_v2().model_copy(
        update={
            "driver_profile": config_v2().driver_profile.model_copy(
                update={"artifact_sha256": hashlib.sha256(native.read_bytes()).hexdigest()}
            )
        }
    )
    cursor = SimpleNamespace(
        execute=lambda *_: None, fetchmany=lambda _: ((config.database, config.schema_name),)
    )
    connection = SimpleNamespace(cursor=lambda: cursor, getinfo=lambda _: "18.5.1")
    module = SimpleNamespace(
        __file__=str(bridge), connect=lambda *_, **__: connection, pooling=True, SQL_DRIVER_VER=7
    )
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.find_spec",
        lambda _: SimpleNamespace(origin=str(bridge)),
    )
    monkeypatch.setattr(
        "fyralis.connectors.sap_b1.database_odbc.importlib.import_module", lambda _: module
    )
    factory = Odbc18Factory(
        str(native),
        hashlib.sha256(bridge.read_bytes()).hexdigest(),
        config.tls.ca_ref,
        hashlib.sha256(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes()).hexdigest(),
    )
    session = factory(config, SapB1CredentialsV1(config.company_db, "reader", "secret"))
    assert type(session) is RealDatabaseSessionV2
    assert session.connection is connection and session.identity() == (
        config.database,
        config.schema_name,
    )


def test_shared_metadata_manifest_addition_preserves_every_prior_business_byte():
    import hashlib
    import json

    original = json.loads(manifest_bytes_v2())
    for spec in original["resources"].values():
        assert set(spec.pop("metadata_queries")) == {"sqlserver", "hana"}
    before = (json.dumps(original, ensure_ascii=False, indent=2) + "\n").encode()
    assert (
        hashlib.sha256(before).hexdigest()
        == "6fbc8bb09cfc0f314b81e78775ff6e94eb522eb5c1cc6e647c5c923a3dd0eaa0"
    )


@pytest.mark.parametrize(
    "resource,engine,expected",
    [
        ("Items", "sqlserver", "64e8d6952b3ace27f4e2875b83733869f0aa88f5a81835ba8e399d1abb129e4b"),
        ("Items", "hana", "2d294e6c2e42330eab9219f2997f00fcc6512eb60630637847d362511ba565af"),
        (
            "BusinessPartners",
            "sqlserver",
            "9b6c934ad1b8ada86fb440780583267a5d8d82821753532cdbfa9307da007034",
        ),
        (
            "BusinessPartners",
            "hana",
            "8a37234dd6693f8816446f01d058bab5435ea4bd70ff8fcccb983569784176eb",
        ),
        ("Orders", "sqlserver", "ef44fa3bf75d44c0b1d1e26cea3060ccdd974b9ccd2bc2048d9b5e111dc24fc5"),
        ("Orders", "hana", "30469ef58c9e832260f7c9621672291d025a622e1ea74248c2303da82c761862"),
        (
            "Invoices",
            "sqlserver",
            "d73fa03a3411c536fd93297b6344b7459f5288b2aae43d8f78f6381ea468e978",
        ),
        ("Invoices", "hana", "b7c41ff531e506b0f934c2b3476cfc3644287017959c2d54286d5e73e1743044"),
    ],
)
def test_database_metadata_templates_match_original_reviewed_builder_and_sdk_scope(
    resource, engine, expected
):
    import hashlib

    sql, values = metadata_query_for_resource_v2(
        resource, engine, "dbo" if engine == "sqlserver" else "FIXTURE_ALPHA"
    )
    assert hashlib.sha256(sql.encode()).hexdigest() == expected
    assert len(values) == 1
    sdk, values = metadata_query_for_resource_v2(
        resource, engine, "dbo" if engine == "sqlserver" else "FIXTURE_ALPHA", sdk_text=True
    )
    assert not values and "?" not in sdk and "{schema}" not in sdk
    assert "THEN 'TRUE' ELSE 'FALSE' END" in sdk and "SELECT *" not in sdk
    assert "TOP (20)" in sdk if engine == "sqlserver" else sdk.endswith("LIMIT 20")


@pytest.mark.parametrize(
    "engine,schema,sdk_text",
    [
        ("sqlite", "dbo", False),
        ("hana", "X';DROP TABLE OITM--", True),
        ("sqlserver", "OTHER", True),
        ("hana", "Company", 1),
    ],
)
def test_shared_metadata_builder_rejects_unknown_scope_before_sql(engine, schema, sdk_text):
    with pytest.raises(SapB1Failure, match="invalid_real_query"):
        metadata_query_for_resource_v2("Items", engine, schema, sdk_text=sdk_text)
