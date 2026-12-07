"""Independent A0 DB component witnesses, without implementation fixtures or I/O."""

import hashlib
import json
from decimal import Decimal

import pytest

from fyralis.app.sap_b1_alternate_onboarding import evaluate_sap_b1_alternate_onboarding
from fyralis.connectors import METHOD_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.alternate_types import sap_b1_alternate_authority_digest
from fyralis.connectors.sap_b1.extraction import (
    decode_extraction,
    decode_key_cursor,
    encode_extraction,
    encode_key_cursor,
)
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1Failure


def profile():
    # Literal independent fabricated profile; no fixture imported from implementation tests.
    return {
        "method": "database",
        "engine": "sqlserver",
        "company_db": "QA_COMPANY",
        "host": "qa-db.invalid",
        "port": 1433,
        "database": "QA_COMPANY",
        "schema_name": "qa_projection",
        "credential_ref": "secret://qa/database",
        "driver_profile": {"name": "odbc18", "version": "18.5.1", "artifact_sha256": "a" * 64},
        "tls": {"ca_ref": "qa/ca"},
        "visibility_policy_ref": "qa/items-visible-v1",
        "independent_control_ref": "qa/independent-32",
        "stable_extract_id": "qa/extract-7",
        "cutoff_ref": "qa/cutoff-7",
        "consistency": "immutable_fixture",
    }


def row(key="A'; DROP TABLE OITM;--", price=Decimal("123456789012345678.123456789012345678")):
    return {
        "ItemCode": key,
        "ItemName": "नेपाली / 雪",
        "Valid": "tYES",
        "UpdateDate": "2026-12-06",
        "UpdateTime": "12:34:56",
        "AvgPrice": price,
    }


def config():
    return METHOD_CONFIG_ADAPTER.validate_python(profile())


def assert_invalid_then_corrected(bad):
    result = evaluate_sap_b1_alternate_onboarding(bad)
    assert result.status == "invalid_profile"
    assert result.activation_authorized is False
    assert result.scope == "offline_declarations_only"
    assert "Correct the closed method profile" in result.action
    assert "password-super-secret" not in result.model_dump_json()
    corrected = evaluate_sap_b1_alternate_onboarding(profile())
    assert corrected.status == "offline_ready"
    assert corrected.activation_authorized is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("method", "odbc"),
        ("company_db", "OTHER_COMPANY"),
        ("database", "OTHER_COMPANY"),
        ("schema_name", "dbo];DROP TABLE OITM--"),
        ("schema_name", "other.dbo"),
        ("host", "qa-db.invalid;Password=x"),
        ("port", True),
        ("port", "1433"),
        ("port", 1433.0),
        ("credential_ref", "password-super-secret"),
        ("visibility_policy_ref", ""),
        ("independent_control_ref", ""),
        ("consistency", "read_uncommitted"),
        ("query_set_version", "SELECT * FROM OITM"),
        ("table", "OITM; DELETE FROM OITM"),
        ("sql", "EXEC sp_executesql"),
        ("password", "password-super-secret"),
    ],
)
def test_alt01_closed_database_profile_corrects(field, value):
    bad = profile()
    bad[field] = value
    assert_invalid_then_corrected(bad)


@pytest.mark.parametrize(
    "field",
    [
        "company_db",
        "schema_name",
        "driver_profile",
        "tls",
        "visibility_policy_ref",
        "independent_control_ref",
    ],
)
def test_alt01_missing_required_profile_corrects(field):
    bad = profile()
    del bad[field]
    assert_invalid_then_corrected(bad)


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_records", True),
        ("max_records", 8.0),
        ("max_records", "8"),
        ("max_records", 9),
        ("max_query_calls", 2),
        ("max_physical_calls", 4),
        ("max_retries", 1),
        ("contact_timeout_seconds", 2),
        ("deadline_seconds", 11.0),
    ],
)
def test_alt01_strict_finite_database_budgets_correct(field, value):
    bad = profile()
    bad["bounds"] = {field: value}
    assert_invalid_then_corrected(bad)


def test_alt01_engine_company_tls_corrections():
    bad = profile()
    bad["engine"] = "hana"
    assert_invalid_then_corrected(bad)
    bad["driver_profile"]["name"] = "hdbcli"
    bad["schema_name"] = "QA_COMPANY"
    assert evaluate_sap_b1_alternate_onboarding(bad).status == "offline_ready"
    bad["schema_name"] = "qa_company"
    assert_invalid_then_corrected(bad)
    for value in (False, 1, "true"):
        bad = profile()
        bad["tls"]["verify_hostname"] = value
        assert_invalid_then_corrected(bad)


@pytest.mark.parametrize(
    "field,value",
    [
        ("stable_extract_id", "qa/extract-8"),
        ("cutoff_ref", "qa/cutoff-8"),
        ("visibility_policy_ref", "qa/different-visibility"),
        ("schema_name", "another_projection"),
        ("credential_ref", "secret://qa/rotated"),
    ],
)
def test_alt02_cursor_and_extraction_bound_to_exact_profile(field, value):
    original = config()
    changed = profile()
    changed[field] = value
    changed = METHOD_CONFIG_ADAPTER.validate_python(changed)
    assert sap_b1_alternate_authority_digest(original) != sap_b1_alternate_authority_digest(changed)
    cursor = encode_key_cursor(original, "CaseSensitive鍵")
    page = encode_extraction(original, (row(),), "", FINAL_CURSOR, True)
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_key_cursor(changed, cursor)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(changed, page.raw_response)
    assert decode_key_cursor(original, cursor) == "CaseSensitive鍵"
    assert decode_extraction(original, page.raw_response).records == (row(),)


def test_alt03_hostile_keys_exact_decimal_nulls_and_case_are_preserved():
    cfg = config()
    records = (row(), row("a", None), row("A", Decimal("-0.000000000000000001")))
    page = encode_extraction(cfg, records, "", FINAL_CURSOR, True)
    assert page.records == records
    assert page.records[0]["AvgPrice"].as_tuple() == records[0]["AvgPrice"].as_tuple()
    assert page.raw_digest == hashlib.sha256(page.raw_response).hexdigest()
    assert b"123456789012345678.123456789012345678" in page.raw_response
    assert decode_extraction(cfg, page.raw_response, expected_cursor_before="").records == records
    for key in (records[0]["ItemCode"], "A", "a", "雪"):
        assert decode_key_cursor(cfg, encode_key_cursor(cfg, key)) == key


@pytest.mark.parametrize(
    "field,value",
    [
        ("ItemCode", 1),
        ("ItemCode", "bad\nkey"),
        ("ItemName", 3),
        ("Valid", True),
        ("AvgPrice", 0.1),
        ("AvgPrice", "0.1"),
        ("AvgPrice", Decimal("NaN")),
        ("AvgPrice", Decimal("1e-39")),
        ("UpdateDate", "2026-02-30"),
        ("UpdateTime", "12:34:56+00:00"),
    ],
)
def test_alt03_driver_type_refusal_and_corrected_capture(field, value):
    bad = row()
    bad[field] = value
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        encode_extraction(config(), (bad,), "", FINAL_CURSOR, True)
    assert encode_extraction(config(), (row(),), "", FINAL_CURSOR, True).records == (row(),)


@pytest.mark.parametrize(
    "raw",
    [b'{"value":[]}', b"<BOM><BO/></BOM>", b"{}", b"null", b"\xff", b'{"x":1,"x":2}', b" " * 65537],
)
def test_alt03_format_confusion_and_corrected_exact_replay(raw):
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(config(), raw)
    page = encode_extraction(config(), (), "", FINAL_CURSOR, True)
    assert decode_extraction(config(), page.raw_response).records == ()


@pytest.mark.parametrize(
    "field,value",
    [
        ("method", "di_api"),
        ("schema_version", "sap-b1-typed-extraction-v99"),
        ("authority_digest", "0" * 64),
        ("ordered_native_keys", ["other"]),
        ("field_types", {"ItemCode": "integer"}),
        ("cycle_complete", 1),
        ("cursor_after", ""),
        ("records", []),
    ],
)
def test_alt03_corrupt_envelope_refusal_and_original_replay(field, value):
    page = encode_extraction(config(), (row(price=None),), "", FINAL_CURSOR, True)
    bad = json.loads(page.raw_response)
    bad[field] = value
    raw = json.dumps(bad, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(config(), raw)
    assert decode_extraction(config(), page.raw_response).raw_response == page.raw_response


def test_alt03_page_cursor_context_and_terminal_cannot_restart():
    cfg = config()
    cursor = encode_key_cursor(cfg, "first")
    page = encode_extraction(cfg, (row("second"),), cursor, FINAL_CURSOR, True)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(cfg, page.raw_response, expected_cursor_before="")
    assert decode_extraction(cfg, page.raw_response, expected_cursor_before=cursor).cycle_complete
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_key_cursor(cfg, FINAL_CURSOR)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        encode_extraction(cfg, (row("first"),), cursor, FINAL_CURSOR, True)
    assert encode_extraction(cfg, (row("second"),), cursor, FINAL_CURSOR, True).cycle_complete


def test_alt03_truncation_whitespace_duplicate_fields_and_corrected_bytes():
    cfg = config()
    page = encode_extraction(cfg, (row(price=None),), "", FINAL_CURSOR, True)
    duplicate = page.raw_response.replace(
        b'"cycle_complete":true', b'"cycle_complete":true,"cycle_complete":true'
    )
    for bad in (page.raw_response[:-1], page.raw_response + b"\n", duplicate):
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            decode_extraction(cfg, bad)
    assert decode_extraction(cfg, page.raw_response).raw_digest == page.raw_digest
