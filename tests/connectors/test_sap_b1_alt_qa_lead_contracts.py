"""Independent A0 component witnesses; no native/ENGINE/SDK acceptance implied."""

import json
from decimal import Decimal

import pytest

from fyralis.app.sap_b1_alternate_onboarding import evaluate_sap_b1_alternate_onboarding
from fyralis.connectors import METHOD_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.alternate_types import sap_b1_alternate_authority_digest
from fyralis.connectors.sap_b1.extraction import (
    decode_extraction,
    encode_extraction,
    encode_key_cursor,
)
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1ConfigV1, SapB1Failure


def declaration(method):
    common = {
        "method": method,
        "company_db": "QA_COMPANY",
        "credential_ref": "secret://qa/credential",
        "visibility_policy_ref": "qa:visible-only",
        "independent_control_ref": "qa:literal-expectations",
        "stable_extract_id": "qa:immutable-1",
        "cutoff_ref": "qa:cutoff-1",
        "consistency": "immutable_fixture",
    }
    if method == "database":
        return {
            **common,
            "engine": "sqlserver",
            "host": "qa.invalid",
            "port": 1433,
            "database": "QA_COMPANY",
            "schema_name": "qa_view",
            "driver_profile": {"name": "odbc18", "version": "18.6", "artifact_sha256": "c" * 64},
            "tls": {"ca_ref": "qa:ca"},
        }
    return {
        **common,
        "server": "qa.invalid",
        "sld_server": "qa-sld.invalid",
        "sld_port": 40000,
        "db_server_type": "dst_MSSQL2019",
        "windows_identity_ref": "qa:service-identity",
        "sdk_profile": {
            "b1_patch": "qa-patch",
            "sdk_version": "qa-build",
            "bitness": 32,
            "windows_version": "qa-windows",
        },
    }


def literal_item(key="qa-A"):
    return {
        "ItemCode": key,
        "ItemName": "स्वतन्त्र QA 漢字",
        "Valid": "tNO",
        "UpdateDate": "2024-02-29",
        "UpdateTime": "23:59:59",
        "AvgPrice": Decimal("99999999999999999999.000000000000000001"),
    }


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_independent_admission_refusal_correction_is_pure_and_content_free(method, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("admission must not perform file/network I/O")

    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr("socket.create_connection", forbidden)
    corrected = declaration(method)
    for change in (
        {"password": "QA_SECRET_DO_NOT_ECHO"},
        {"credential_ref": "QA_SECRET_DO_NOT_ECHO"},
        {"method": "fallback"},
        {"visibility_policy_ref": None},
        {"bounds": {"max_records": 9}},
    ):
        denied = evaluate_sap_b1_alternate_onboarding({**corrected, **change})
        assert denied.status == "invalid_profile"
        assert denied.activation_authorized is False
        assert "QA_SECRET_DO_NOT_ECHO" not in denied.model_dump_json()
        assert "Correct the closed method profile" in denied.action
        accepted = evaluate_sap_b1_alternate_onboarding(corrected)
        assert accepted.status == "offline_ready"
        assert accepted.scope == "offline_declarations_only"
        assert accepted.activation_authorized is False


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_independent_exact_cursor_context_and_corrected_decimal_replay(method):
    config = METHOD_CONFIG_ADAPTER.validate_python(declaration(method))
    previous = encode_key_cursor(config, "qa-previous")
    raw = encode_extraction(config, (literal_item(),), previous, FINAL_CURSOR, True).raw_response
    assert b'"AvgPrice":99999999999999999999.000000000000000001' in raw
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(config, raw, expected_cursor_before="")
    corrected = encode_extraction(config, (literal_item(),), "", FINAL_CURSOR, True).raw_response
    decoded = decode_extraction(config, corrected, expected_cursor_before="")
    assert decoded.raw_response == corrected
    assert decoded.records[0]["AvgPrice"] == Decimal("99999999999999999999.000000000000000001")
    assert decoded.records[0]["AvgPrice"].as_tuple().exponent == -18
    assert decoded.records[0]["ItemName"] == "स्वतन्त्र QA 漢字"
    assert decoded.records[0]["UpdateDate"] == "2024-02-29"
    assert decoded.records[0]["Valid"] == "tNO"


def test_independent_cross_method_format_confusion_and_corrected_empty_pages():
    db = METHOD_CONFIG_ADAPTER.validate_python(declaration("database"))
    di = METHOD_CONFIG_ADAPTER.validate_python(declaration("di_api"))
    sl = SapB1ConfigV1(
        service_root="https://qa.invalid/b1s/v1", company_db="QA_COMPANY", resource="Items"
    )
    for config, other in ((db, di), (di, db)):
        raw = encode_extraction(config, (), "", FINAL_CURSOR, True).raw_response
        for invalid in (
            b'{"value":[]}',
            raw.replace(b"typed-extraction-v1", b"typed-extraction-v9"),
        ):
            with pytest.raises(SapB1Failure, match="invalid_extraction"):
                decode_extraction(config, invalid)
        with pytest.raises(SapB1Failure):
            decode_extraction(other, raw)
        with pytest.raises(SapB1Failure):
            decode_page(sl, raw)
        assert decode_extraction(config, raw).records == ()
    assert decode_page(sl, b'{"value":[]}').cycle_complete


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_independent_authority_changes_bind_all_selected_security_fields(method):
    original = declaration(method)
    config = METHOD_CONFIG_ADAPTER.validate_python(original)
    digest = sap_b1_alternate_authority_digest(config)
    fields = {
        "credential_ref": "secret://qa/successor",
        "visibility_policy_ref": "qa:changed-visibility",
        "independent_control_ref": "qa:changed-controls",
        "stable_extract_id": "qa:immutable-2",
        "cutoff_ref": "qa:cutoff-2",
    }
    if method == "di_api":
        fields.update(server="other.invalid", windows_identity_ref="qa:changed-identity")
    else:
        fields.update(host="other.invalid", schema_name="other_view")
    raw = encode_extraction(config, (literal_item(),), "", FINAL_CURSOR, True).raw_response
    for name, replacement in fields.items():
        changed = METHOD_CONFIG_ADAPTER.validate_python({**original, name: replacement})
        assert sap_b1_alternate_authority_digest(changed) != digest
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            decode_extraction(changed, raw)
    assert decode_extraction(config, raw).records == (literal_item(),)


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_independent_ambiguous_json_and_float_rejected_before_corrected_success(method):
    config = METHOD_CONFIG_ADAPTER.validate_python(declaration(method))
    raw = encode_extraction(config, (literal_item(),), "", FINAL_CURSOR, True).raw_response
    for invalid in (raw[:-1], raw + b" ", b'{"records":[],"records":[]}', b'{"x":Infinity}'):
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            decode_extraction(config, invalid)
    assert json.loads(raw)["records"][0]["ItemCode"] == "qa-A"
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        encode_extraction(config, ({**literal_item(), "AvgPrice": 0.1},), "", FINAL_CURSOR, True)
    assert decode_extraction(config, raw).records[0]["AvgPrice"] == Decimal(
        "99999999999999999999.000000000000000001"
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("db_server_type", None),
        ("sld_port", None),
        ("db_server_type", "dst_MSSQL"),
        ("sld_port", True),
        ("sld_port", "40000"),
        ("sld_port", 40000.0),
        ("sld_port", 0),
        ("sld_port", 65536),
    ],
)
def test_di_profile_requires_exact_server_type_and_sld_port_then_corrects(field, value):
    invalid = declaration("di_api")
    if value is None:
        del invalid[field]
    else:
        invalid[field] = value
    denied = evaluate_sap_b1_alternate_onboarding(invalid)
    assert denied.status == "invalid_profile" and denied.activation_authorized is False
    corrected = evaluate_sap_b1_alternate_onboarding(declaration("di_api"))
    assert corrected.status == "offline_ready" and corrected.activation_authorized is False


@pytest.mark.parametrize("field,value", [("db_server_type", "dst_HANADB"), ("sld_port", 40001)])
def test_di_profile_server_type_and_sld_port_bind_retained_bytes(field, value):
    original = METHOD_CONFIG_ADAPTER.validate_python(declaration("di_api"))
    changed = METHOD_CONFIG_ADAPTER.validate_python({**declaration("di_api"), field: value})
    assert sap_b1_alternate_authority_digest(original) != sap_b1_alternate_authority_digest(changed)
    raw = encode_extraction(original, (literal_item(),), "", FINAL_CURSOR, True).raw_response
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(changed, raw)
    assert decode_extraction(original, raw).records == (literal_item(),)
