"""Fabricated V2 declaration proof, separate from engine, SDK and SAP qualification."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.extraction_v2 import (
    decode_native_extraction_v2,
    encode_native_extraction_v2,
)
from fyralis.connectors.sap_b1.mapping import (
    COLLECTIONS_PROFILE_V1,
    WORKFLOWS_PROFILE_V1,
    assemble_native_documents_v2,
    fixed_query_v2,
    resource_manifest_v2,
)
from fyralis.connectors.sap_b1.real_types import (
    REAL_CONFIG_ADAPTER,
    SapB1DatabaseConfigV2,
    SapB1DiApiConfigV2,
    sap_b1_real_authority_digest,
)

from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1ConfigV1, SapB1Failure


def profile(method="database", resource="Items"):
    common = dict(
        method=method,
        resource=resource,
        company_db="FIXTURE_ALPHA",
        credential_ref="secret://fixture/sap",
        profile_version="sap-b1-real-schema-v2",
        projection_version="sap-b1-four-resource-core-v2",
        udf_policy="exclude_all_v2",
        visibility_policy_ref="fixture:visibility",
        independent_control_ref="fixture:controls",
        stable_extract_id="fixture:extract",
        cutoff_ref="fixture:cutoff",
        consistency="immutable_fixture",
    )
    if method == "database":
        return {
            **common,
            "schema_version": "sap-b1-database-config-v2",
            "engine": "sqlserver",
            "host": "db.fixture.test",
            "port": 1433,
            "database": "FIXTURE_ALPHA",
            "schema_name": "dbo",
            "driver_profile": {"name": "odbc18", "version": "18.5.1", "artifact_sha256": "a" * 64},
            "tls": {"ca_ref": "fixture:ca"},
            "authentication": "database_credentials",
            "query_set_version": "sap-b1-four-resource-select-v2",
        }
    return {
        **common,
        "schema_version": "sap-b1-di-api-config-v2",
        "server": {"db_server_type": "dst_MSSQL2019", "host": "sap.fixture.test"},
        "sld_server": "sld.fixture.test",
        "sld_port": 40000,
        "windows_identity_ref": "fixture:windows",
        "authentication": "sld_company_credentials",
        "enumeration_version": "sap-b1-four-resource-select-v2",
        "sdk_profile": {
            "b1_patch": "10.0-FP2608",
            "sdk_version": "10.0.2608",
            "bitness": 64,
            "windows_version": "Windows2022",
            "expected_company_version": 1000260,
            "approved_manifest_sha256": "b" * 64,
        },
    }


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_explicit_four_resource_profile_one_installation_digest(method, resource):
    config = REAL_CONFIG_ADAPTER.validate_python(profile(method, resource))
    assert config.resource == resource
    assert sap_b1_real_authority_digest(config) == sap_b1_real_authority_digest(
        REAL_CONFIG_ADAPTER.validate_python(profile(method))
    )
    assert config.udf_policy == "exclude_all_v2"
    assert config.bounds.max_records == 8 and config.bounds.max_header_rows == 9
    assert config.bounds.max_document_lines == 16 and config.bounds.max_page_lines == 128
    assert config.bounds.max_child_rows == 129 and config.bounds.max_response_bytes == 65536
    assert config.bounds.max_retries == 0 and config.bounds.contact_timeout_seconds == 2.0
    with pytest.raises(ValidationError):
        METHOD_CONFIG_ADAPTER.validate_python(profile(method, resource))


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize(
    "field",
    [
        "schema_version",
        "profile_version",
        "projection_version",
        "udf_policy",
        "visibility_policy_ref",
        "independent_control_ref",
        "stable_extract_id",
        "cutoff_ref",
        "credential_ref",
        "consistency",
    ],
)
def test_required_profile_fields_refuse_then_explicitly_correct(method, field):
    value = profile(method)
    del value[field]
    with pytest.raises(ValidationError):
        REAL_CONFIG_ADAPTER.validate_python(value)
    assert REAL_CONFIG_ADAPTER.validate_python(profile(method)).resource == "Items"


@pytest.mark.parametrize(
    "change",
    [
        {"resource": "Payments"},
        {"schema_version": "sap-b1-database-config-v1"},
        {"query_set_version": "unreviewed"},
        {"projection_version": "unreviewed"},
        {"udf_policy": "all"},
        {"consistency": "read_committed"},
        {"credential_ref": "password=secret"},
        {"sql": "SELECT * FROM OITM"},
        {"bounds": {"max_physical_calls": 7}},
        {"bounds": {"deadline_seconds": 15.0}},
        {"bounds": {"contact_timeout_seconds": 2}},
        {"bounds": {"max_pages": True}},
    ],
)
def test_closed_database_manifest_and_bounds(change):
    with pytest.raises(ValidationError):
        REAL_CONFIG_ADAPTER.validate_python({**profile(), **change})
    assert REAL_CONFIG_ADAPTER.validate_python(profile()).resource == "Items"


def test_hana_explicit_tenant_catalog_and_company_schema():
    config = SapB1DatabaseConfigV2.model_validate(
        {
            **profile(),
            "engine": "hana",
            "database": "TENANT",
            "schema_name": "FIXTURE_ALPHA",
            "port": 30013,
            "driver_profile": {"name": "hdbcli", "version": "2.24", "artifact_sha256": "c" * 64},
        }
    )
    assert config.database != config.company_db
    assert config.bounds.max_physical_calls == 6 and config.bounds.deadline_seconds == 16.0
    assert config.bounds.contact_timeout_seconds == 2.0
    assert (
        config.connect_timeout_seconds,
        config.schema_timeout_seconds,
        config.page_deadline_seconds,
    ) == (22.0, 6.0, 40.0)
    payload = config.model_dump(mode="json")
    runtime_fields = {"connect_timeout_seconds", "schema_timeout_seconds", "page_deadline_seconds"}
    assert runtime_fields.isdisjoint(payload)
    persisted = SapB1DatabaseConfigV2.model_validate(payload)
    assert sap_b1_real_authority_digest(persisted) == sap_b1_real_authority_digest(config)
    sql = SapB1DatabaseConfigV2.model_validate(profile())
    assert (
        sql.connect_timeout_seconds,
        sql.schema_timeout_seconds,
        sql.page_deadline_seconds,
    ) == (2.0, 2.0, 16.0)
    with pytest.raises(ValidationError):
        SapB1DatabaseConfigV2.model_validate({**config.model_dump(), "schema_name": "OTHER"})


def test_di_exact_endpoint_manifest_and_nested_work():
    value = profile("di_api")
    value["server"] = {
        "db_server_type": "dst_HANADB",
        "host": "hana.fixture.test",
        "system_port": 30013,
        "tenant_database": "TENANT",
    }
    config = SapB1DiApiConfigV2.model_validate(value)
    assert config.server.db_server_type == "dst_HANADB"
    bounds = config.bounds
    assert bounds.max_physical_calls == (
        bounds.max_connect_calls
        + bounds.max_identity_calls
        + bounds.max_schema_calls
        + bounds.max_enumeration_calls
        + bounds.max_child_calls
        + bounds.max_object_read_calls
        + bounds.max_cleanup_calls
    )
    assert (
        bounds.max_physical_calls,
        bounds.deadline_seconds,
        bounds.termination_grace_seconds,
    ) == (14, 32.0, 2.0)
    assert (
        bounds.max_recordset_rows,
        bounds.max_move_next_calls,
        bounds.max_eof_checks,
        bounds.max_field_cells,
        bounds.max_release_calls,
    ) == (160, 160, 163, 4096, 64)
    for field in ("system_port", "tenant_database"):
        invalid = {**value, "server": {k: v for k, v in value["server"].items() if k != field}}
        with pytest.raises(ValidationError):
            SapB1DiApiConfigV2.model_validate(invalid)
    for field, replacement in (("system_port", 30015), ("tenant_database", "OTHER")):
        changed = SapB1DiApiConfigV2.model_validate(
            {**value, "server": {**value["server"], field: replacement}}
        )
        assert sap_b1_real_authority_digest(changed) != sap_b1_real_authority_digest(config)


@pytest.mark.parametrize(
    "change",
    [
        {"authentication": "company_credentials"},
        {"database_credential_ref": "secret://other"},
        {"use_trusted": True},
        {"server": {"db_server_type": "dst_MSSQL2019", "host": "sap.test", "instance": "named"}},
        {"sld_port": True},
        {"sld_port": 40000.0},
        {"bounds": {"max_recordset_rows": 161}},
        {"bounds": {"max_release_calls": 65}},
        {"bounds": {"max_child_calls": 2}},
        {"bounds": {"max_startup_calls": 1}},
        {"bounds": {"deadline_seconds": 34.0}},
    ],
)
def test_di_no_implicit_authentication_endpoint_or_budget_fallback(change):
    with pytest.raises(ValidationError):
        SapB1DiApiConfigV2.model_validate({**profile("di_api"), **change})
    assert (
        SapB1DiApiConfigV2.model_validate(profile("di_api")).authentication
        == "sld_company_credentials"
    )


@pytest.mark.parametrize(
    "field,replacement",
    [
        ("expected_company_version", 0),
        ("expected_company_version", 2147483648),
        ("expected_company_version", True),
        ("expected_company_version", 1000260.0),
        ("approved_manifest_sha256", "unknown"),
        ("bitness", 64.0),
    ],
)
def test_di_preflight_profile_fields_strict(field, replacement):
    value = profile("di_api")
    value["sdk_profile"][field] = replacement
    with pytest.raises(ValidationError):
        SapB1DiApiConfigV2.model_validate(value)
    corrected = SapB1DiApiConfigV2.model_validate(profile("di_api"))
    for name, item in (
        ("approved_manifest_sha256", "c" * 64),
        ("expected_company_version", 1000261),
    ):
        changed = SapB1DiApiConfigV2.model_validate(
            {**profile("di_api"), "sdk_profile": {**profile("di_api")["sdk_profile"], name: item}}
        )
        assert sap_b1_real_authority_digest(changed) != sap_b1_real_authority_digest(corrected)


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_collections_profile_requires_matching_versions_and_preserves_old_profile(method):
    reader = "query_set_version" if method == "database" else "enumeration_version"
    legacy = profile(method, "IncomingPayments")
    with pytest.raises(ValidationError):
        REAL_CONFIG_ADAPTER.validate_python(legacy)
    values = {
        **legacy,
        "profile_version": COLLECTIONS_PROFILE_V1,
        "projection_version": "sap-b1-collections-core-v1",
        reader: "sap-b1-collections-select-v1",
    }
    config = REAL_CONFIG_ADAPTER.validate_python(values)
    assert config.resource == "IncomingPayments"
    invoice = REAL_CONFIG_ADAPTER.validate_python({**values, "resource": "Invoices"})
    assert sap_b1_real_authority_digest(config) == sap_b1_real_authority_digest(invoice)
    with pytest.raises(ValidationError):
        REAL_CONFIG_ADAPTER.validate_python({**values, reader: legacy[reader]})
    with pytest.raises(ValidationError):
        REAL_CONFIG_ADAPTER.validate_python({**values, "resource": "Items"})
    legacy_invoice = resource_manifest_v2("Invoices")
    collections_invoice = resource_manifest_v2("Invoices", profile_version=COLLECTIONS_PROFILE_V1)
    assert [field["name"] for field in collections_invoice["fields"]] == [
        *[field["name"] for field in legacy_invoice["fields"]],
        "DocDueDate",
        "DocStatus",
        "PaidToDate",
        "PaidFC",
    ]


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_native_payments_attach_by_payment_entry_and_roundtrip_exact_decimal(method):
    reader = "query_set_version" if method == "database" else "enumeration_version"
    config = REAL_CONFIG_ADAPTER.validate_python(
        {
            **profile(method, "IncomingPayments"),
            "profile_version": COLLECTIONS_PROFILE_V1,
            "projection_version": "sap-b1-collections-core-v1",
            reader: "sap-b1-collections-select-v1",
        }
    )
    header = {
        "DocEntry": 905,
        "DocNum": 1,
        "DocType": "C",
        "CardCode": "CUST",
        "DocDate": "2026-04-08",
        "DocCurr": "NPR",
        "Canceled": "N",
        "DocTotal": Decimal("900.125001"),
        "DocTotalFC": Decimal("0"),
    }
    application = {
        "DocNum": 905,
        "InvoiceId": 0,
        "DocEntry": 123,
        "InvType": "13",
        "SumApplied": Decimal("900.125001"),
        "AppliedFC": Decimal("0"),
    }
    headers = header, {**header, "DocEntry": 906, "DocNum": 2}
    records = assemble_native_documents_v2(
        "IncomingPayments", headers, (application,), profile_version=COLLECTIONS_PROFILE_V1
    )
    assert records == (
        {**header, "PaymentInvoices": [application]},
        {**headers[1], "PaymentInvoices": []},
    )
    with pytest.raises(SapB1Failure):
        assemble_native_documents_v2(
            "IncomingPayments",
            headers,
            ({**application, "DocNum": 1},),
            profile_version=COLLECTIONS_PROFILE_V1,
        )
    page = encode_native_extraction_v2(config, records, "", FINAL_CURSOR, True)
    assert decode_native_extraction_v2(config, page.raw_response).records == records
    for engine, quoted_parent in (("sqlserver", "[DocNum]"), ("hana", '"DocNum"')):
        query, parameters = fixed_query_v2(
            "IncomingPayments",
            engine,
            "FIXTURE",
            child_keys=(905,),
            profile_version=COLLECTIONS_PROFILE_V1,
        )
        assert f"WHERE {quoted_parent} IN (?)" in query and parameters == (905,)


def test_workflow_item_stock_uses_binary_parent_keys_and_unique_warehouse_codes():
    config = {"profile_version": WORKFLOWS_PROFILE_V1}
    sql, keys = fixed_query_v2("Items", "sqlserver", "dbo", child_keys=("L'01",), **config)
    assert "CONVERT(VARBINARY(100), [ItemCode]) IN (?)" in sql
    assert keys == ("L'01".encode("utf-16-le"),)
    sdk_sql, keys = fixed_query_v2(
        "Items", "hana", "FIXTURE_ALPHA", child_keys=("L'01",), sdk_text=True, **config
    )
    assert "HEXTOBIN('004c002700300031')" in sdk_sql
    assert keys == ()

    header = {
        "ItemCode": "L'01",
        "ItemName": "Cement",
        "validFor": "Y",
        "UpdateDate": None,
        "UpdateTS": None,
        "AvgPrice": Decimal("10"),
    }
    row = {
        "ItemCode": "L'01",
        "WhsCode": "W1",
        "OnHand": Decimal("5"),
        "IsCommited": None,
        "OnOrder": Decimal("0"),
    }
    (record,) = assemble_native_documents_v2("Items", (header,), (row,), **config)
    assert record["ItemWarehouseInfoCollection"] == [row]
    with pytest.raises(SapB1Failure):
        assemble_native_documents_v2("Items", (header,), (row, row), **config)


@pytest.mark.parametrize(
    ("resource", "body"),
    [
        ("ProductionOrders", b'{"value":[{"AbsoluteEntry":9}]}'),
        ("InventoryPostings", b'{"value":[{"DocumentEntry":9}]}'),
        ("Warehouses", b'{"value":[{"WarehouseCode":"YARD"}]}'),
    ],
)
def test_service_layer_workflows_use_their_resource_keys(resource, body):
    config = SapB1ConfigV1(
        resource=resource,
        service_root="https://sap.example.test/b1s/v2",
        company_db="FIXTURE_ALPHA",
    )
    assert len(decode_page(config, body).records) == 1
