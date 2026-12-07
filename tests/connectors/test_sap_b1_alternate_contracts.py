"""ALT-01..03 component proof; fabricated declarations, no engine/SDK claim."""

import hashlib
from decimal import Decimal

import pytest
from pydantic import ValidationError

from fyralis.app.sap_b1_alternate_onboarding import evaluate_sap_b1_alternate_onboarding
from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest
from fyralis.connectors.sap_b1.alternate_types import (
    METHOD_CONFIG_ADAPTER,
    SapB1DatabaseConfigV1,
    SapB1DiApiConfigV1,
    sap_b1_alternate_authority_digest,
)
from fyralis.connectors.sap_b1.extraction import (
    decode_extraction,
    decode_key_cursor,
    encode_extraction,
    encode_key_cursor,
)
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import (
    FINAL_CURSOR,
    SapB1ConfigV1,
    SapB1Failure,
    sap_b1_canonical_json,
)


def profile(method="database"):
    common = dict(
        method=method,
        company_db="FIXTURE_ALPHA",
        credential_ref="secret://fixture/sap",
        visibility_policy_ref="fixture:visibility",
        independent_control_ref="fixture:independent",
        stable_extract_id="fixture:extract1",
        cutoff_ref="fixture:cutoff1",
        consistency="immutable_fixture",
    )
    if method == "database":
        return {
            **common,
            "engine": "sqlserver",
            "host": "db.fixture.test",
            "port": 1433,
            "database": "FIXTURE_ALPHA",
            "schema_name": "dbo",
            "driver_profile": {"name": "odbc18", "version": "18.5.1", "artifact_sha256": "a" * 64},
            "tls": {"ca_ref": "fixture:ca"},
        }
    return {
        **common,
        "server": "sap.fixture.test",
        "sld_server": "sld.fixture.test",
        "sld_port": 40000,
        "db_server_type": "dst_MSSQL2019",
        "windows_identity_ref": "fixture:windows-user",
        "sdk_profile": {
            "b1_patch": "10.0-FP2608",
            "sdk_version": "10.0.2608",
            "bitness": 64,
            "windows_version": "Windows2022",
        },
    }


def record(key="I-001"):
    return dict(
        ItemCode=key,
        ItemName="सामग्री",
        Valid="tYES",
        UpdateDate="2026-12-06",
        UpdateTime="10:20:30",
        AvgPrice=Decimal("12345678901234567890.123400"),
    )


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt01_explicit_readiness_and_fixed_budgets(method):
    value = profile(method)
    config = METHOD_CONFIG_ADAPTER.validate_python(value)
    report = evaluate_sap_b1_alternate_onboarding(value)
    assert report.status == "offline_ready" and not report.activation_authorized
    assert report.scope == "offline_declarations_only"
    assert config.bounds.max_records == 8 and config.bounds.max_response_bytes == 65536
    assert (config.bounds.max_physical_calls, config.bounds.deadline_seconds) == (
        (5, 12.0) if method == "database" else (12, 28.0)
    )
    assert config.bounds.max_retries == 0


@pytest.mark.parametrize(
    "change",
    [
        {"method": "auto"},
        {"schema_name": "dbo;DROP TABLE OITM"},
        {"host": "*.test"},
        {"password": "never-echo-this-secret"},
        {"credential_ref": "password=secret"},
        {"visibility_policy_ref": ""},
        {"independent_control_ref": ""},
        {"schema_name": ""},
        {"authentication": "kerberos"},
        {"bounds": {"max_physical_calls": 99}},
        {"database": "OTHER"},
        {"driver_profile": {"name": "hdbcli", "version": "2.24", "artifact_sha256": "a" * 64}},
    ],
)
def test_alt01_invalid_has_safe_feedback_and_corrected_success(change):
    report = evaluate_sap_b1_alternate_onboarding({**profile(), **change})
    assert report.status == "invalid_profile" and not report.activation_authorized
    assert "never-echo" not in report.model_dump_json()
    assert evaluate_sap_b1_alternate_onboarding(profile()).status == "offline_ready"


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt02_exact_authority_binding_and_raw_bytes(method):
    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    decoded = decode_extraction(config, page.raw_response)
    assert decoded.records == (record(),)
    assert decoded.raw_response == page.raw_response
    assert decoded.raw_digest == hashlib.sha256(page.raw_response).hexdigest()
    for field, replacement in (
        ("company_db", "OTHER"),
        ("stable_extract_id", "fixture:extract2"),
        ("credential_ref", "secret://rotated"),
        ("cutoff_ref", "fixture:cutoff2"),
    ):
        changed = config.model_copy(update={field: replacement})
        assert sap_b1_alternate_authority_digest(changed) != sap_b1_alternate_authority_digest(
            config
        )
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            decode_extraction(changed, page.raw_response)
    # Installation binding deliberately excludes only resource, as native grants bind it separately.
    assert sap_b1_alternate_authority_digest(
        config.model_copy(update={"resource": "Orders"})
    ) == sap_b1_alternate_authority_digest(config)


def test_alt02_cursor_exact_profile_resource_extract_and_method():
    config = SapB1DatabaseConfigV1.model_validate(profile())
    cursor = encode_key_cursor(config, "a'; SELECT 'सामग्री")
    assert decode_key_cursor(config, cursor) == "a'; SELECT 'सामग्री"
    assert decode_key_cursor(config, "") is None
    for other in (
        config.model_copy(update={"resource": "Orders"}),
        config.model_copy(update={"schema_name": "other"}),
        SapB1DiApiConfigV1.model_validate(profile("di_api")),
    ):
        with pytest.raises(SapB1Failure, match="invalid_continuation"):
            decode_key_cursor(other, cursor)
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        decode_key_cursor(config, FINAL_CURSOR)
    assert decode_key_cursor(config, cursor) == "a'; SELECT 'सामग्री"


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt03_terminal_empty_keyset_decimal_null_and_no_format_confusion(method):
    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    null = {
        **record("I-002"),
        "ItemName": None,
        "AvgPrice": None,
        "UpdateDate": None,
        "UpdateTime": None,
    }
    cursor = encode_key_cursor(config, null["ItemCode"])
    first = encode_extraction(config, (record(), null), "", cursor, False)
    assert decode_extraction(config, first.raw_response).records == (record(), null)
    terminal = encode_extraction(config, (), cursor, FINAL_CURSOR, True)
    assert terminal.cycle_complete and terminal.records == ()
    with pytest.raises(SapB1Failure):
        decode_extraction(config, b'{"value":[]}')
    old = SapB1ConfigV1(
        service_root="https://sap.test/b1s/v2", company_db="FIXTURE_ALPHA", resource="Items"
    )
    with pytest.raises(SapB1Failure):
        decode_page(old, first.raw_response)
    assert decode_page(old, b'{"value":[]}').cycle_complete


@pytest.mark.parametrize(
    "mutation",
    [
        lambda v: {**v, "schema_version": "unknown"},
        lambda v: {**v, "method": "di_api"},
        lambda v: {**v, "reader_version": "unknown"},
        lambda v: {**v, "field_types": {}},
        lambda v: {**v, "ordered_native_keys": ["wrong"]},
        lambda v: {**v, "cycle_complete": 1},
        lambda v: {**v, "records": [{**record(), "AvgPrice": "1.2"}]},
        lambda v: {**v, "records": [record()] * 9},
        lambda v: {**v, "records": [{**record(), "ItemCode": 1}]},
    ],
)
def test_alt03_corrupt_corrected_exact_replay(mutation):
    import json

    config = SapB1DatabaseConfigV1.model_validate(profile())
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    value = json.loads(page.raw_response, parse_float=Decimal)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(config, sap_b1_canonical_json(mutation(value)).encode())
    assert decode_extraction(config, page.raw_response).raw_digest == page.raw_digest


def test_alt03_duplicate_nonfinite_oversize_float_and_unchanged_v1_digest():
    config = SapB1DatabaseConfigV1.model_validate(profile())
    for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b" " * 65537):
        with pytest.raises(SapB1Failure):
            decode_extraction(config, raw)
    with pytest.raises(SapB1Failure):
        encode_extraction(config, ({**record(), "AvgPrice": 0.1},), "", FINAL_CURSOR, True)
    old = SapB1ConfigV1(
        service_root="https://sap.test/b1s/v2", company_db="FIXTURE_ALPHA", resource="Items"
    )
    expected = b'{"company_db":"FIXTURE_ALPHA","credential_ref":"secret://sap-b1","database_engine":"hana","service_root":"https://sap.test/b1s/v2"}'
    assert sap_b1_authority_digest(old) == hashlib.sha256(expected).hexdigest()
    with pytest.raises(ValidationError):
        SapB1DatabaseConfigV1.model_validate({**profile(), "query": "SELECT * FROM OITM"})


@pytest.mark.parametrize(
    "change",
    [
        {"bounds": {"max_connect_calls": True}},
        {"bounds": {"max_connect_calls": 1.0}},
        {"tls": {"ca_ref": "fixture:ca", "verify_hostname": 1}},
        {"tls": {"ca_ref": "fixture:ca", "verify_certificate": False}},
    ],
)
def test_alt01_no_literal_numeric_boolean_coercion(change):
    assert evaluate_sap_b1_alternate_onboarding({**profile(), **change}).status == "invalid_profile"
    assert evaluate_sap_b1_alternate_onboarding(profile()).status == "offline_ready"


def test_alt01_hana_company_schema_distinct_from_tenant_database():
    value = {
        **profile(),
        "engine": "hana",
        "database": "TENANTDB",
        "schema_name": "FIXTURE_ALPHA",
        "port": 30015,
        "driver_profile": {"name": "hdbcli", "version": "2.24", "artifact_sha256": "b" * 64},
    }
    config = SapB1DatabaseConfigV1.model_validate(value)
    assert config.database != config.company_db and config.schema_name == config.company_db
    assert evaluate_sap_b1_alternate_onboarding(value).status == "offline_ready"
    assert (
        evaluate_sap_b1_alternate_onboarding({**value, "schema_name": "OTHER"}).status
        == "invalid_profile"
    )
    assert evaluate_sap_b1_alternate_onboarding(value).status == "offline_ready"


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt02_native_cursor_context_rejects_valid_foreign_previous_key(method):
    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    foreign = encode_key_cursor(config, "I-000")
    page = encode_extraction(config, (record(),), foreign, FINAL_CURSOR, True)
    # Cold replay may lack native cursor state; acquisition must supply exact context.
    assert decode_extraction(config, page.raw_response).records == (record(),)
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(config, page.raw_response, expected_cursor_before="")
    correct = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    assert decode_extraction(config, correct.raw_response, expected_cursor_before="").records == (
        record(),
    )
    assert decode_extraction(config, page.raw_response, expected_cursor_before=foreign).records == (
        record(),
    )


def test_alt01_exact_sdk_bitness_and_fixed_float_budget():
    for bitness in (64.0, True, "64"):
        value = profile("di_api")
        value["sdk_profile"]["bitness"] = bitness
        assert evaluate_sap_b1_alternate_onboarding(value).status == "invalid_profile"
    for budget in (1.0, 3.0, 2, True):
        assert (
            evaluate_sap_b1_alternate_onboarding(
                {**profile(), "bounds": {"contact_timeout_seconds": budget}}
            ).status
            == "invalid_profile"
        )
    assert (
        evaluate_sap_b1_alternate_onboarding(
            {**profile(), "bounds": {"contact_timeout_seconds": 2.0}}
        ).status
        == "offline_ready"
    )


def test_alt03_del_native_key_refused_and_corrected():
    config = SapB1DatabaseConfigV1.model_validate(profile())
    with pytest.raises(ValueError, match="invalid native key"):
        encode_key_cursor(config, "I-\x7f")
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        encode_extraction(config, (record("I-\x7f"),), "", FINAL_CURSOR, True)
    assert encode_extraction(config, (record(),), "", FINAL_CURSOR, True).records == (record(),)


@pytest.mark.parametrize("field", ["sld_port", "db_server_type"])
def test_alt01_di_connection_fields_required_and_explicitly_corrected(field):
    value = profile("di_api")
    del value[field]
    assert evaluate_sap_b1_alternate_onboarding(value).status == "invalid_profile"
    assert evaluate_sap_b1_alternate_onboarding(profile("di_api")).status == "offline_ready"


@pytest.mark.parametrize(
    "field,replacement",
    [
        ("sld_port", 0),
        ("sld_port", 65536),
        ("sld_port", True),
        ("sld_port", 40000.0),
        ("sld_port", "40000"),
        ("db_server_type", "dst_MSSQL"),
        ("db_server_type", 15),
    ],
)
def test_alt01_di_connection_fields_closed_and_strict(field, replacement):
    assert (
        evaluate_sap_b1_alternate_onboarding({**profile("di_api"), field: replacement}).status
        == "invalid_profile"
    )
    assert evaluate_sap_b1_alternate_onboarding(profile("di_api")).status == "offline_ready"


def test_alt02_di_authority_binds_exact_sld_port_and_database_server_type():
    config = SapB1DiApiConfigV1.model_validate(profile("di_api"))
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    for field, replacement in (("sld_port", 40001), ("db_server_type", "dst_HANADB")):
        changed = SapB1DiApiConfigV1.model_validate({**profile("di_api"), field: replacement})
        assert sap_b1_alternate_authority_digest(changed) != sap_b1_alternate_authority_digest(
            config
        )
        with pytest.raises(SapB1Failure, match="invalid_extraction"):
            decode_extraction(changed, page.raw_response)
    assert decode_extraction(config, page.raw_response).records == (record(),)


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "extra",
        "duplicate",
        "enum",
        "date",
        "time",
        "key",
        "name",
        "money_string",
        "money_precision",
        "money_exponent",
        "noncanonical",
        "byte_bound",
    ],
)
def test_projected_record_validator_reuses_typed_schema_and_corrected_integer_money(mutation):
    from fyralis.connectors.sap_b1.extraction import decode_projected_record_v1

    value = record()
    if mutation == "missing":
        del value["ItemName"]
    elif mutation == "extra":
        value["Unexpected"] = "field"
    elif mutation == "enum":
        value["Valid"] = "tMAYBE"
    elif mutation == "date":
        value["UpdateDate"] = "not-a-date"
    elif mutation == "time":
        value["UpdateTime"] = "25:00:00"
    elif mutation == "key":
        value["ItemCode"] = "X" * 257
    elif mutation == "name":
        value["ItemName"] = "X" * 4097
    elif mutation == "money_string":
        value["AvgPrice"] = "12.34"
    elif mutation == "money_precision":
        value["AvgPrice"] = Decimal("1" * 39)
    elif mutation == "byte_bound":
        value["ItemName"] = "X" * 65536
    content = sap_b1_canonical_json(value)
    if mutation == "duplicate":
        content = content[:-1] + ',"ItemName":null}'
    elif mutation == "money_exponent":
        content = content.replace(str(value["AvgPrice"]), "1e9999999999999999999999")
    elif mutation == "noncanonical":
        content = " " + content
    with pytest.raises(SapB1Failure) as failure:
        decode_projected_record_v1(content)
    assert failure.value.kind == "invalid_extraction"
    corrected = record() | {"AvgPrice": Decimal("5")}
    assert decode_projected_record_v1(sap_b1_canonical_json(corrected)) == corrected
    assert type(decode_projected_record_v1(sap_b1_canonical_json(corrected))["AvgPrice"]) is Decimal


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("entry", ["page", "cursor"])
def test_huge_numeric_exponent_has_fixed_codec_condition_then_corrected_positive(method, entry):
    import base64

    from fyralis.connectors.sap_b1.extraction import CURSOR_PREFIX

    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    cursor = encode_key_cursor(config, "I-001")
    if entry == "page":
        raw = page.raw_response.replace(
            str(record()["AvgPrice"]).encode(), b"1e999999999999999999999999999999"
        )
        with pytest.raises(SapB1Failure) as failure:
            decode_extraction(config, raw, expected_cursor_before="")
        assert failure.value.kind == "invalid_extraction"
    else:
        raw = base64.urlsafe_b64decode(cursor[len(CURSOR_PREFIX) :]).replace(
            b'"key":"I-001"', b'"key":1e999999999999999999999999999999'
        )
        corrupted = CURSOR_PREFIX + base64.urlsafe_b64encode(raw).decode()
        with pytest.raises(SapB1Failure) as failure:
            decode_key_cursor(config, corrupted)
        assert failure.value.kind == "invalid_continuation"
    assert decode_extraction(config, page.raw_response, expected_cursor_before="") == page
    assert decode_key_cursor(config, cursor) == "I-001"
