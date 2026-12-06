"""Independent production COM-kernel oracles via compiled private IPC, never SDK proof."""

import hashlib
import json
import os
import struct
import subprocess
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.di_api_v2 import (
    DiApiHelperCommandV2,
    read_di_api_page_v2,
    verify_local_helper_artifacts_v2,
)
from fyralis.connectors.sap_b1.mapping import manifest_sha256_v2
from fyralis.connectors.sap_b1.real_types import SapB1DiApiConfigV2
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure

SECRET = "QA_COM_SECRET_DO_NOT_ECHO_9843"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pairs(values):
    return [cell for value in values for cell in (value, "1" if value is None else "0")]


def provider(resource, engine, count=9):
    """Literal ordinal source specification, independent from production map builders."""
    date, integer = ("DATE", "INTEGER") if engine == "hana" else ("DATETIME", "INT")

    def field(table, name, kind, length="0", nullable="TRUE", precision="0", scale="0"):
        return [table, name, kind, length, precision, scale, nullable, "TRUE", "FALSE"]

    if resource in ("Items", "BusinessPartners"):
        item = resource == "Items"
        table, key, name, enum = (
            ("OITM", "ItemCode", "ItemName", "validFor")
            if item
            else ("OCRD", "CardCode", "CardName", "CardType")
        )
        metadata = [
            field(table, key, "NVARCHAR", "50" if item else "15", "FALSE"),
            field(table, name, "NVARCHAR", "200"),
            field(table, enum, "VARCHAR", "1", "FALSE"),
            field(table, "UpdateDate", date),
            field(table, "UpdateTS", integer),
        ]
        if item:
            metadata.append(field(table, "AvgPrice", "DECIMAL", precision="19", scale="6"))
        headers, expected = [], []
        for i in range(count):
            values = [
                f"QA'{i:02}",
                "स्वतन्त्र 🦊" if i % 2 else None,
                "N" if item else "S",
                "2024-02-29",
                "235959",
            ]
            row = dict(zip([key, name, enum, "UpdateDate", "UpdateTS"], values, strict=True))
            row["UpdateTS"] = 235959
            if item:
                values.append("-1234567890123.654321")
                row["AvgPrice"] = Decimal("-1234567890123.654321")
            headers.append(pairs(values))
            expected.append(row)
        children = []
    else:
        table, line = ("ORDR", "RDR1") if resource == "Orders" else ("OINV", "INV1")
        metadata = [
            field(table, "DocEntry", integer, nullable="FALSE"),
            field(table, "DocNum", integer),
            field(table, "DocType", "VARCHAR", "1", "FALSE"),
            field(table, "CardCode", "NVARCHAR", "15"),
            field(table, "DocDate", date),
            field(table, "DocCur", "NVARCHAR", "3"),
        ]
        metadata += [
            field(table, n, "DECIMAL", precision="19", scale="6")
            for n in ("DocTotal", "DocTotalFC", "DocTotalSy")
        ]
        metadata += [
            field(table, "CANCELED", "VARCHAR", "1", "FALSE"),
            field(table, "UpdateDate", date),
            field(table, "UpdateTS", integer),
            field(line, "DocEntry", integer, nullable="FALSE"),
            field(line, "LineNum", integer, nullable="FALSE"),
            field(line, "ItemCode", "NVARCHAR", "50"),
            field(line, "Dscription", "NVARCHAR", "200"),
            field(line, "Quantity", "DECIMAL", precision="19", scale="6"),
            field(line, "PriceBefDi", "DECIMAL", precision="19", scale="6"),
            field(line, "Currency", "NVARCHAR", "3"),
        ]
        headers, children, expected = [], [], []
        for i in range(count):
            values = [
                str(70 + i),
                str(900 + i),
                "I",
                "QA-C",
                "2024-02-29",
                "NPR",
                "123.000001",
                None,
                "0.000001",
                "Y",
                "2024-02-29",
                "0",
            ]
            headers.append(pairs(values))
            line_values = [str(70 + i), "0", None, "परीक्षण 🦊", "2.000001", "61.500000", "NPR"]
            children.append(pairs(line_values))
            expected.append(
                dict(
                    DocEntry=70 + i,
                    DocNum=900 + i,
                    DocType="I",
                    CardCode="QA-C",
                    DocDate="2024-02-29",
                    DocCur="NPR",
                    DocTotal=Decimal("123.000001"),
                    DocTotalFC=None,
                    DocTotalSy=Decimal("0.000001"),
                    CANCELED="Y",
                    UpdateDate="2024-02-29",
                    UpdateTS=0,
                    DocumentLines=[
                        dict(
                            DocEntry=70 + i,
                            LineNum=0,
                            ItemCode=None,
                            Dscription="परीक्षण 🦊",
                            Quantity=Decimal("2.000001"),
                            PriceBefDi=Decimal("61.500000"),
                            Currency="NPR",
                        )
                    ],
                )
            )
    return dict(
        company_db="QA_COMPANY",
        tenant_database="QA_TENANT",
        company_version=1000270,
        metadata=metadata,
        headers=headers,
        children=children,
    ), expected


@pytest.fixture
def setup(tmp_path):
    runtime = os.environ.get("FYRALIS_DI_TEST_DOTNET")
    assembly = os.environ.get("FYRALIS_QA_DI_COM_DLL")
    if not runtime or not assembly:
        pytest.skip("Explicit isolated runtime and privately built frozen helper required")
    dotnet, dll = Path(runtime), Path(assembly)
    assert dotnet.is_absolute() and dll.is_absolute()
    registration = dict(
        schema_version="sap-b1-sdk-registration-v2",
        progid="SAPbobsCOM.Company",
        clsid="92847af0-209c-4b33-a17e-b6053b1e2201",
        dll_path="C:\\QA\\SAPbobsCOM.dll",
        dll_sha256="b" * 64,
        file_version="10.0.270.0",
        sdk_version="qa-sdk",
        windows_version="qa-windows",
        os_version="10.0.26100.0",
        bitness=64,
        threading_model="Apartment",
        windows_identity_ref="qa:identity",
        windows_identity_sid="S-1-5-21-123-456-789-1001",
    )
    raw = json.dumps(registration, separators=(",", ":"))
    observation = {
        k: registration[k]
        for k in (
            "clsid",
            "dll_path",
            "dll_sha256",
            "file_version",
            "os_version",
            "threading_model",
            "windows_identity_sid",
        )
    }
    observation.update(
        process_bitness=64,
        dll_bitness=64,
        per_user_override=False,
        redirected=False,
        reparse_path=False,
    )
    public = tmp_path / "sdk.json"
    public.write_text('{"registration":' + raw + ',"observation":' + json.dumps(observation) + "}")
    trace = tmp_path / "trace.jsonl"
    command = DiApiHelperCommandV2(
        (
            str(dotnet),
            str(dll),
            "--automation-v2",
            str(public),
            str(tmp_path),
            "--trace",
            str(trace),
        ),
        str(dll),
        sha(dll),
        sha(dotnet),
        sha(dll.with_suffix(".runtimeconfig.json")),
        sha(dll.with_suffix(".deps.json")),
    )

    def make(resource="Items", engine="sqlserver", count=9):
        cfg = SapB1DiApiConfigV2(
            schema_version="sap-b1-di-api-config-v2",
            method="di_api",
            company_db="QA_COMPANY",
            resource=resource,
            credential_ref="secret://qa/com",
            profile_version="sap-b1-real-schema-v2",
            projection_version="sap-b1-four-resource-core-v2",
            udf_policy="exclude_all_v2",
            visibility_policy_ref="qa:visible",
            independent_control_ref="qa:literal",
            stable_extract_id="qa:stable",
            cutoff_ref="qa:cutoff",
            consistency="immutable_fixture",
            server=dict(db_server_type="dst_MSSQL2019", host="qa.invalid")
            if engine == "sqlserver"
            else dict(
                db_server_type="dst_HANADB",
                host="hana.qa.invalid",
                system_port=30013,
                tenant_database="QA_TENANT",
            ),
            sld_server="qa-sld.invalid",
            sld_port=40000,
            windows_identity_ref="qa:identity",
            sdk_profile=dict(
                b1_patch="qa-patch",
                sdk_version="qa-sdk",
                bitness=64,
                windows_version="qa-windows",
                expected_company_version=1000270,
                approved_manifest_sha256=hashlib.sha256(raw.encode()).hexdigest(),
            ),
            authentication="sld_company_credentials",
            enumeration_version="sap-b1-four-resource-select-v2",
        )
        data, expected = provider(resource, engine, count)
        path = tmp_path / (resource + ".json")
        path.write_text(json.dumps(data, ensure_ascii=False))
        return cfg, path, expected

    return make, command, public, trace


def read(config, command, cursor="", authority=lambda: None, resolve=None):
    return read_di_api_page_v2(
        config,
        cursor,
        resolve or (lambda ref: SapB1CredentialsV1("QA_COMPANY", "qa", SECRET)),
        check_authority=authority,
        helper_command=command,
    )


def phases(trace):
    return (
        [json.loads(line)["operation"] for line in trace.read_text().splitlines()]
        if trace.exists()
        else []
    )


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
def test_independent_production_projection_and_sentinel_paging(setup, resource, engine):
    make, command, _, trace = setup
    config, _, expected = make(resource, engine)
    first = read(config, command)
    second = read(config, command, first.cursor_after)
    assert list(first.records + second.records) == expected
    assert (
        not first.cycle_complete and second.cycle_complete and second.cursor_after == FINAL_CURSOR
    )
    assert (first.physical_contacts, second.physical_contacts) == (
        (13, 6) if resource in ("Items", "BusinessPartners") else (14, 7)
    )
    assert first.login_contacts == first.logout_contacts == 1
    assert SECRET not in trace.read_text()
    assert phases(trace).count("read") == 9 and phases(trace).count("cleanup") == 2
    assert len({json.loads(line)["thread"] for line in trace.read_text().splitlines()}) <= 2


@pytest.mark.parametrize(
    "defect,condition",
    [
        ("generated", "di_schema_mismatch"),
        ("variant", "di_string_variant_required"),
        ("nullflag", "di_null_flag_mismatch"),
        ("exponent", "di_invalid_projection"),
        ("overflow", "di_invalid_projection"),
        ("date", "di_invalid_projection"),
        ("duplicate", "di_key_order_mismatch"),
        ("sentinel", "di_invalid_projection"),
        ("company", "di_identity_mismatch"),
        ("tenant", "di_identity_mismatch"),
        ("version", "di_identity_mismatch"),
    ],
)
def test_source_faults_classified_no_object_reads_then_corrected(setup, defect, condition):
    make, command, _, trace = setup
    config, path, expected = make(engine="hana" if defect == "tenant" else "sqlserver")
    original = path.read_text()
    data = json.loads(original)
    if defect == "generated":
        data["metadata"][0][8] = "TRUE"
    elif defect == "variant":
        data["headers"][0][10] = 0.125
    elif defect == "nullflag":
        data["headers"][0][11] = "1"
    elif defect == "exponent":
        data["headers"][0][10] = "1e-6"
    elif defect == "overflow":
        data["headers"][0][10] = "12345678901234.000000"
    elif defect == "date":
        data["headers"][0][6] = "2023-02-29"
    elif defect == "duplicate":
        data["headers"][1][0] = data["headers"][0][0]
    elif defect == "sentinel":
        data["headers"][8][10] = "NaN"
    elif defect == "company":
        data["company_db"] = "QA_OTHER"
    elif defect == "tenant":
        data["tenant_database"] = "QA_OTHER"
    else:
        data["company_version"] = 1000260
    path.write_text(json.dumps(data))
    with pytest.raises(SapB1Failure) as caught:
        read(config, command)
    assert caught.value.kind == condition and SECRET not in str(caught.value)
    assert "read" not in phases(trace)
    assert phases(trace).count("cleanup") == 1
    path.write_text(original)
    assert list(read(config, command).records) == expected[:8]


@pytest.mark.parametrize(
    "field,value",
    [
        ("windows_identity_sid", "S-1-5-21-987-654-321-1001"),
        ("dll_sha256", "c" * 64),
        ("process_bitness", 32),
        ("per_user_override", True),
        ("redirected", True),
        ("reparse_path", True),
    ],
)
def test_sdk_snapshot_before_secrets_and_provider_then_corrects(setup, field, value):
    make, command, public, trace = setup
    cfg, _, expected = make(count=1)
    raw = public.read_text()
    data = json.loads(raw)
    data["observation"][field] = value
    # Keep registration bytes exact; digest is over that nested literal, not reserialized public JSON.
    public.write_text(
        raw[: raw.index(',"observation":')]
        + ',"observation":'
        + json.dumps(data["observation"])
        + "}"
    )
    resolutions = []
    with pytest.raises(SapB1Failure) as caught:
        read(cfg, command, resolve=lambda ref: resolutions.append(ref))
    assert caught.value.kind == "di_sdk_registration_mismatch"
    assert not resolutions and not trace.exists()
    public.write_text(raw)
    assert list(read(cfg, command).records) == expected


@pytest.mark.parametrize("deny_at", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
def test_fresh_authority_each_phase_including_cleanup_returns_no_candidate(setup, deny_at):
    make, command, _, trace = setup
    cfg, _, expected = make(count=1)
    checks = []
    resolved = []

    def authority():
        checks.append(None)
        if len(checks) >= deny_at:
            raise PermissionError("QA_REVOKED")

    def resolve(ref):
        resolved.append(ref)
        return SapB1CredentialsV1("QA_COMPANY", "qa", SECRET)

    with pytest.raises(PermissionError, match="QA_REVOKED"):
        read(cfg, command, authority=authority, resolve=resolve)
    if deny_at <= 3:
        assert not resolved
    operations = phases(trace)
    assert operations.count("connect") == int(deny_at > 5)
    assert operations.count("identity") == int(deny_at > 6)
    assert operations.count("schema") == int(deny_at > 7)
    assert operations.count("headers") == int(deny_at > 8)
    assert operations.count("read") == int(deny_at > 9)
    if deny_at > 5:
        assert operations.count("cleanup") == 1
    assert list(read(cfg, command).records) == expected


@pytest.mark.parametrize(
    "pin", ["artifact_sha256", "executable_sha256", "runtimeconfig_sha256", "deps_sha256"]
)
def test_helper_pin_failure_before_child_or_secret_then_corrected(setup, monkeypatch, pin):
    make, command, _, trace = setup
    cfg, _, expected = make(count=1)
    launches = []
    original = subprocess.Popen

    def spawn(*args, **kwargs):
        launches.append(None)
        return original(*args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spawn)
    with pytest.raises(SapB1Failure) as caught:
        read(cfg, replace(command, **{pin: "0" * 64}))
    assert caught.value.kind == "di_helper_pin_mismatch" and not launches and not trace.exists()
    assert list(read(cfg, command).records) == expected


def test_nonexecuting_readiness_does_not_open_sdk_or_provider(setup):
    make, command, public, trace = setup
    cfg, path, expected = make(count=1)
    source = path.read_text()
    sdk = public.read_text()
    path.unlink()
    public.unlink()
    verify_local_helper_artifacts_v2(cfg, command)
    assert not trace.exists()
    public.write_text(sdk)
    path.write_text(source)
    assert list(read(cfg, command).records) == expected


def request(cfg):
    names = (
        "resource",
        "company_db",
        "sld_server",
        "sld_port",
        "windows_identity_ref",
        "sdk_profile",
        "profile_version",
        "projection_version",
        "enumeration_version",
        "udf_policy",
        "consistency",
        "server",
    )
    raw = cfg.model_dump(mode="json")
    return {
        **{n: raw[n] for n in names},
        "protocol": "sap-b1-di-helper-v2",
        "command": "prepareRead",
        "after": None,
        "projection_manifest_sha256": manifest_sha256_v2(),
    }


def frame(value):
    raw = json.dumps(value).encode()
    return struct.pack(">I", len(raw)) + raw


def frames(raw):
    result = []
    while raw:
        length = struct.unpack(">I", raw[:4])[0]
        assert 0 < length <= 65536 and len(raw) >= length + 4
        result.append(json.loads(raw[4 : length + 4]))
        raw = raw[length + 4 :]
    return result


@pytest.mark.parametrize(
    "permit",
    [
        {"permit": "Add", "sequence": 0},
        {"permit": "read", "index": 0, "sequence": 0},
        {"permit": "connect", "sequence": 1},
        {"permit": "connect", "sequence": 0, "sql": "DROP TABLE OITM"},
    ],
)
def test_actual_compiled_ipc_has_no_write_or_phase_bypass(setup, permit):
    make, command, _, trace = setup
    cfg, _, expected = make(count=1)
    raw = (
        frame(request(cfg))
        + frame(dict(kind="credentials", user_name="qa", password=SECRET))
        + frame(permit)
    )
    done = subprocess.run(command.argv, input=raw, capture_output=True, timeout=4)
    assert done.returncode != 0
    assert frames(done.stdout)[-1]["condition"] in ("di_phase_mismatch", "di_protocol_failed")
    assert "connect" not in phases(trace)
    assert SECRET.encode() not in done.stdout + done.stderr
    assert list(read(cfg, command).records) == expected
