"""Literal independent V2 examples; no ENGINE/SDK/SAP compatibility claim.

SAP 10.0 table references: OITM/OCRD/ORDR/OINV/RDR1/INV1 under
https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/ .
CAST/CASE via DoQuery remains actual SDK qualification work.
"""

from __future__ import annotations

import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.mapping import (
    assemble_native_documents_v2,
    decode_sdk_text_row_v2,
    fixed_query_v2,
    manifest_bytes_v2,
    manifest_sha256_v2,
    native_key_order_v2,
    resource_manifest_v2,
    validate_native_record_v2,
    validate_native_records_v2,
)
from fyralis.connectors.sap_b1.types import SapB1Failure

FIXTURE = Path(__file__).parent / "fixtures/sap_b1/real_v2/native.json"


def corpus():
    return json.loads(FIXTURE.read_text(), parse_float=Decimal)


def test_literal_native_values_precision_null_and_cancellation():
    data = corpus()
    for resource, records in data.items():
        checked = validate_native_records_v2(resource, tuple(records))
        assert list(checked) == records
        assert checked[0] is not records[0]
    assert data["Items"][0]["AvgPrice"] == Decimal("1234567890123.123456")
    assert data["Items"][1]["ItemName"] is None
    assert data["Orders"][0]["DocumentLines"][1]["LineNum"] == 3
    assert data["Invoices"][0]["CANCELED"] == "C"
    assert data["Invoices"][0]["DocumentLines"][0]["ItemCode"] is None
    assert data["Orders"][0]["DocTotal"] != data["Orders"][0]["DocTotalFC"]


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_required_fields_never_default_and_extras_never_silently_truncate(resource):
    original = corpus()[resource][0]
    for field in original:
        missing = copy.deepcopy(original)
        del missing[field]
        with pytest.raises(SapB1Failure, match="invalid_real_projection"):
            validate_native_record_v2(resource, missing)
    extra = {**original, "U_Secret": "not approved"}
    with pytest.raises(SapB1Failure, match="invalid_real_projection"):
        validate_native_record_v2(resource, extra)


@pytest.mark.parametrize(
    "field,value",
    [
        ("ItemCode", ""),
        ("ItemCode", "😀" * 26),
        ("ItemCode", "bad\nkey"),
        ("validFor", "tYES"),
        ("AvgPrice", 1.1),
        ("AvgPrice", Decimal("10000000000000.000000")),
        ("AvgPrice", Decimal("0.0000001")),
        ("AvgPrice", Decimal("NaN")),
        ("AvgPrice", Decimal("1E+999999999")),
        ("UpdateTS", True),
        ("UpdateTS", Decimal("93005")),
        ("UpdateDate", "2026-02-30"),
        ("UpdateDate", "2026-12-06T00:00:00Z"),
    ],
)
def test_native_type_boundaries(field, value):
    record = {**corpus()["Items"][0], field: value}
    with pytest.raises(SapB1Failure, match="invalid_real_projection"):
        validate_native_record_v2("Items", record)


def test_distinct_resource_enums_and_integer_keys():
    order = corpus()["Orders"][0]
    for mutation in ({"CANCELED": "C"}, {"DocEntry": True}, {"DocEntry": Decimal("7")}):
        with pytest.raises(SapB1Failure, match="invalid_real_projection"):
            validate_native_record_v2("Orders", {**order, **mutation})
    with pytest.raises(SapB1Failure, match="invalid_real_projection"):
        validate_native_record_v2(
            "BusinessPartners", {**corpus()["BusinessPartners"][0], "CardType": "X"}
        )


@pytest.mark.parametrize("fault", ["orphan", "duplicate", "reversed", "oversize", "empty", "extra"])
def test_child_integrity_is_one_document_not_join_fanout(fault):
    order = copy.deepcopy(corpus()["Orders"][0])
    lines = order["DocumentLines"]
    if fault == "orphan":
        lines[0]["DocEntry"] = 8
    elif fault == "duplicate":
        lines[1]["LineNum"] = 0
    elif fault == "reversed":
        lines.reverse()
    elif fault == "oversize":
        order["DocumentLines"] = [{**lines[0], "LineNum": i} for i in range(17)]
    elif fault == "empty":
        order["DocumentLines"] = []
    else:
        lines[0]["U_Line"] = "unmapped"
    with pytest.raises(SapB1Failure, match="invalid_real_projection"):
        validate_native_record_v2("Orders", order)


def test_independent_child_rows_assemble_with_parent_checks_and_bounds():
    order = copy.deepcopy(corpus()["Orders"][0])
    lines = tuple(order.pop("DocumentLines"))
    assert assemble_native_documents_v2("Orders", (order,), lines) == (corpus()["Orders"][0],)
    for bad in ((*lines, lines[0]), ({**lines[0], "DocEntry": 99},), lines * 65):
        with pytest.raises(SapB1Failure, match="invalid_real_children"):
            assemble_native_documents_v2("Orders", (order,), bad)
    with pytest.raises(SapB1Failure, match="invalid_real_projection"):
        validate_native_records_v2("Orders", (corpus()["Orders"][0],) * 2)


def test_manifest_is_one_exact_immutable_copy_and_real_engine_metadata():
    raw = manifest_bytes_v2()
    value = json.loads(raw)
    assert value["profile_version"] == "sap-b1-real-schema-v2"
    assert value["projection_version"] == "sap-b1-four-resource-core-v2"
    assert value["query_set_version"] == "sap-b1-four-resource-select-v2"
    assert value["udf_policy"] == "exclude_all_v2"
    assert set(value["resources"]) == {"Items", "BusinessPartners", "Orders", "Invoices"}
    assert manifest_sha256_v2() == hashlib.sha256(raw).hexdigest()
    item = resource_manifest_v2("Items")
    assert item["required_unique_key"] == ["ItemCode"]
    assert item["fields"][3]["engine_types"] == {
        "sqlserver": ["DATETIME", "DATE"],
        "hana": ["DATE"],
    }
    item["fields"][0]["name"] = "changed"
    assert resource_manifest_v2("Items")["fields"][0]["name"] == "ItemCode"


def test_fixed_native_query_literals_and_injection_stays_parameter_data():
    sql, parameters = fixed_query_v2("BusinessPartners", "sqlserver", "dbo")
    assert sql == (
        "SELECT TOP (9) [CardCode], [CardName], [CardType], [UpdateDate], [UpdateTS] "
        "FROM [dbo].[OCRD] ORDER BY CONVERT(VARBINARY(100), [CardCode])"
    )
    assert parameters == ()
    hostile = "x';DROP TABLE OITM--"
    for engine, encoding in (("sqlserver", "utf-16-le"), ("hana", "utf-16-be")):
        sql, values = fixed_query_v2("Items", engine, "Company", cursor=hostile)
        assert hostile not in sql and "?" in sql
        assert values == (hostile.encode(encoding),)
        sdk, values = fixed_query_v2("Items", engine, "Company", cursor=hostile, sdk_text=True)
        assert hostile not in sdk and values == () and hostile.encode(encoding).hex() in sdk
        assert "CASE WHEN" in sdk and "AS NVARCHAR(1)" in sdk
    with pytest.raises(SapB1Failure, match="invalid_real_query"):
        fixed_query_v2("Items", "sqlserver", "dbo];DROP TABLE OITM--")


def test_child_query_is_bounded_fixed_parent_set_and_comparison_keys_are_exact():
    sql, values = fixed_query_v2("Invoices", "hana", "Company", child_keys=(7, 9))
    assert 'FROM "Company"."INV1" WHERE "DocEntry" IN (?, ?)' in sql
    assert sql.endswith('ORDER BY "DocEntry", "LineNum" LIMIT 129')
    assert values == (7, 9)
    assert native_key_order_v2("Items", "sqlserver", "A") != native_key_order_v2(
        "Items", "sqlserver", "a"
    )
    assert native_key_order_v2("Invoices", "hana", 7) == 7
    for keys in ((), (True,), (1, 1), tuple(range(9)), ("1); DELETE FROM OINV",)):
        with pytest.raises(SapB1Failure, match="invalid_real_query"):
            fixed_query_v2("Orders", "sqlserver", "dbo", child_keys=keys)


def test_sdk_row_is_literal_string_pairs_before_decimal_conversion():
    row = (
        "A",
        "0",
        "",
        "0",
        "Y",
        "0",
        "2026-12-06",
        "0",
        "93005",
        "0",
        "1234567890123.123456",
        "0",
    )
    actual = decode_sdk_text_row_v2("Items", row)
    assert actual == {
        "ItemCode": "A",
        "ItemName": "",
        "validFor": "Y",
        "UpdateDate": "2026-12-06",
        "UpdateTS": 93005,
        "AvgPrice": Decimal("1234567890123.123456"),
    }
    assert (
        decode_sdk_text_row_v2(
            "Items", ("A", "0", None, "1", "N", "0", None, "1", "", "1", None, "1")
        )["AvgPrice"]
        is None
    )
    for column, value in (
        (10, 1.0),
        (10, Decimal("1")),
        (11, 0),
        (11, "2"),
        (8, "093005"),
        (10, "1e-6"),
    ):
        bad = list(row)
        bad[column] = value
        with pytest.raises(SapB1Failure, match="invalid_real_text_row"):
            decode_sdk_text_row_v2("Items", tuple(bad))
    with pytest.raises(SapB1Failure, match="invalid_real_text_row"):
        decode_sdk_text_row_v2(
            "Items", ("A", "0", "hidden", "1", "Y", "0", None, "1", None, "1", None, "1")
        )
