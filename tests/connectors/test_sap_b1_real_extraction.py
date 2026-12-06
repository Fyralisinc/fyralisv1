"""V2 native codec contract, distinct from permanent synthetic and OData V1 bytes."""

import base64
import copy
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.extraction import decode_extraction, decode_key_cursor
from fyralis.connectors.sap_b1.extraction_v2 import (
    CURSOR_PREFIX_V2,
    decode_native_cursor_v2,
    decode_native_extraction_v2,
    decode_projected_record_v2,
    encode_native_cursor_v2,
    encode_native_extraction_v2,
)
from fyralis.connectors.sap_b1.mapping import manifest_sha256_v2
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1Failure, sap_b1_canonical_json
from tests.connectors.test_sap_b1_alternate_contracts import profile as old_profile
from tests.connectors.test_sap_b1_real_contracts import profile

FIXTURE = Path(__file__).parent / "fixtures/sap_b1/real_v2/native.json"


def records(resource):
    return tuple(json.loads(FIXTURE.read_bytes(), parse_float=Decimal)[resource])


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_real_codec_exact_bytes_context_and_native_key_types(method, resource):
    config = REAL_CONFIG_ADAPTER.validate_python(profile(method, resource))
    key_name = {"Items": "ItemCode", "BusinessPartners": "CardCode"}.get(resource, "DocEntry")
    full_page = []
    for index in range(8):
        row = copy.deepcopy(records(resource)[0])
        row[key_name] = index + 100 if key_name == "DocEntry" else f"KEY-{index}"
        for child in row.get("DocumentLines", []):
            child["DocEntry"] = row[key_name]
        full_page.append(row)
    rows = tuple(full_page)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        encode_native_extraction_v2(
            config, rows[:7], "", encode_native_cursor_v2(config, rows[6][key_name]), False
        )
    cursor = encode_native_cursor_v2(config, rows[-1][key_name])
    page = encode_native_extraction_v2(config, rows, "", cursor, False)
    assert decode_native_extraction_v2(config, page.raw_response, expected_cursor_before="") == page
    assert page.records == rows and page.raw_digest == hashlib.sha256(page.raw_response).hexdigest()
    assert type(decode_native_cursor_v2(config, cursor)) is type(rows[-1][key_name])
    assert decode_native_cursor_v2(config, cursor) == rows[-1][key_name]
    value = json.loads(page.raw_response)
    assert value["manifest_sha256"] == manifest_sha256_v2()
    assert value["resource"] == resource and value["method"] == method
    assert value["native_field_tags"]["key"] == [key_name]
    final = encode_native_extraction_v2(config, (), cursor, FINAL_CURSOR, True)
    assert final.cycle_complete and final.records == ()
    assert (
        decode_native_extraction_v2(config, final.raw_response, expected_cursor_before=cursor)
        == final
    )
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_native_extraction_v2(config, final.raw_response, expected_cursor_before="")


@pytest.mark.parametrize(
    "resource,field", [("Items", "AvgPrice"), ("Orders", "DocTotal"), ("Invoices", "DocTotalFC")]
)
def test_wire_integer_decimal_recovery_preserves_native_integers_and_children(resource, field):
    record = copy.deepcopy(records(resource)[0])
    record[field] = Decimal("5")
    if "DocumentLines" in record:
        record["DocumentLines"][0]["Quantity"] = Decimal("1")
    content = sap_b1_canonical_json(record)
    checked = decode_projected_record_v2(resource, content)
    assert checked == record and type(checked[field]) is Decimal
    if "DocEntry" in record:
        assert type(checked["DocEntry"]) is int
        assert type(checked["DocumentLines"][0]["LineNum"]) is int
        invalid = copy.deepcopy(record)
        invalid["DocEntry"] = Decimal(str(record["DocEntry"]) + ".0")
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            decode_projected_record_v2(resource, sap_b1_canonical_json(invalid))


@pytest.mark.parametrize(
    "field",
    [
        "method",
        "resource",
        "authority_digest",
        "manifest_sha256",
        "reader_version",
        "schema_version",
        "native_field_tags",
        "ordered_native_keys",
        "cycle_complete",
    ],
)
def test_binding_and_version_corruption_refused_then_original_corrects(field):
    config = REAL_CONFIG_ADAPTER.validate_python(profile("database", "Orders"))
    page = encode_native_extraction_v2(config, records("Orders"), "", FINAL_CURSOR, True)
    value = json.loads(page.raw_response, parse_float=Decimal)
    if field == "native_field_tags":
        value[field]["fields"][0]["kind"] = "decimal"
    elif field == "ordered_native_keys":
        value[field][0] = Decimal("7.0")
    elif field == "cycle_complete":
        value[field] = 1
    else:
        value[field] = "unapproved"
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_native_extraction_v2(config, sap_b1_canonical_json(value).encode())
    assert decode_native_extraction_v2(config, page.raw_response) == page


@pytest.mark.parametrize(
    "mutation", ["extra_udf", "missing_child", "wrong_parent", "duplicate_line", "oversize_child"]
)
def test_document_projection_errors_refuse_then_correct(mutation):
    config = REAL_CONFIG_ADAPTER.validate_python(profile("di_api", "Orders"))
    row = copy.deepcopy(records("Orders")[0])
    if mutation == "extra_udf":
        row["U_Private"] = "not approved"
    elif mutation == "missing_child":
        del row["DocumentLines"]
    elif mutation == "wrong_parent":
        row["DocumentLines"][0]["DocEntry"] = 999
    elif mutation == "duplicate_line":
        row["DocumentLines"][1]["LineNum"] = row["DocumentLines"][0]["LineNum"]
    else:
        row["DocumentLines"] = [row["DocumentLines"][0]] * 17
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        encode_native_extraction_v2(config, (row,), "", FINAL_CURSOR, True)
    assert encode_native_extraction_v2(
        config, records("Orders"), "", FINAL_CURSOR, True
    ).records == records("Orders")


def test_cursor_cross_resource_wrong_type_and_v1_confusion_refused():
    config = REAL_CONFIG_ADAPTER.validate_python(profile("database", "Orders"))

    class StringSubclass(str):
        pass

    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_native_cursor_v2(config, StringSubclass(""))
    assert decode_native_cursor_v2(config, "") is None
    cursor = encode_native_cursor_v2(config, 7)
    wrong = REAL_CONFIG_ADAPTER.validate_python(profile("database", "Invoices"))
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_native_cursor_v2(wrong, cursor)
    for key in (True, "7", Decimal("7.0")):
        with pytest.raises(SapB1Failure, match="invalid_continuation"):
            encode_native_cursor_v2(config, key)
    raw = base64.urlsafe_b64decode(cursor[len(CURSOR_PREFIX_V2) :]).replace(
        b'"key":7', b'"key":1e9999999999999999999999'
    )
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_native_cursor_v2(config, CURSOR_PREFIX_V2 + base64.urlsafe_b64encode(raw).decode())
    from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER

    old = METHOD_CONFIG_ADAPTER.validate_python(old_profile())
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_key_cursor(old, cursor)
    page = encode_native_extraction_v2(config, records("Orders"), "", FINAL_CURSOR, True)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(old, page.raw_response)
