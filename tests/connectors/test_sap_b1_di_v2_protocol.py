"""Compiled production ComSession through private IPC; no SAP/Windows dependency."""

from __future__ import annotations

import hashlib
import json
import os
import select
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src/fyralis/connectors/sap_b1/real_schema_v2.json"


@pytest.fixture(scope="module")
def executable(tmp_path_factory):
    dotnet = Path(os.environ["FYRALIS_DI_TEST_DOTNET"])
    output = Path(
        os.environ.get("FYRALIS_DI_TEST_OUTPUT", str(tmp_path_factory.mktemp("di-v2-build")))
    )
    subprocess.run(
        [
            str(dotnet),
            "build",
            str(ROOT / "services/sap-b1-di-helper/SapB1DiHelper.csproj"),
            "--no-restore",
            "--output",
            str(output),
            "--nologo",
        ],
        check=True,
        capture_output=True,
    )
    return (
        str(dotnet),
        str(output / "SapB1DiHelper.dll"),
    )


def prepare(tmp_path, resource="Items", engine="sqlserver"):
    registration = dict(
        schema_version="sap-b1-sdk-registration-v2",
        progid="SAPbobsCOM.Company",
        clsid="11111111-1111-1111-1111-111111111111",
        dll_path="C:\\SDK\\SAPbobsCOM.dll",
        dll_sha256="a" * 64,
        file_version="10.0.270.0",
        sdk_version="10.0.270",
        windows_version="Windows-fixture",
        os_version="10.0.26100.0",
        bitness=64,
        threading_model="Apartment",
        windows_identity_ref="fixture-windows",
        windows_identity_sid="S-1-5-21-111-222-333-1001",
    )
    raw = json.dumps(registration, separators=(",", ":"))
    observation = dict(
        clsid=registration["clsid"],
        dll_path=registration["dll_path"],
        dll_sha256=registration["dll_sha256"],
        file_version=registration["file_version"],
        os_version=registration["os_version"],
        process_bitness=64,
        dll_bitness=64,
        threading_model="Apartment",
        per_user_override=False,
        redirected=False,
        reparse_path=False,
        windows_identity_sid=registration["windows_identity_sid"],
    )
    public = tmp_path / "sdk.json"
    public.write_text('{"registration":' + raw + ',"observation":' + json.dumps(observation) + "}")
    server = (
        dict(db_server_type="dst_MSSQL2019", host="fixture.invalid")
        if engine == "sqlserver"
        else dict(
            db_server_type="dst_HANADB",
            host="fixture.invalid",
            system_port=30013,
            tenant_database="TENANT_ALPHA",
        )
    )
    request = dict(
        protocol="sap-b1-di-helper-v2",
        command="prepareRead",
        resource=resource,
        company_db="SDK_FIXTURE_ALPHA",
        server=server,
        sld_server="sld.invalid",
        sld_port=40000,
        windows_identity_ref="fixture-windows",
        sdk_profile=dict(
            b1_patch="FP270",
            sdk_version="10.0.270",
            bitness=64,
            windows_version="Windows-fixture",
            expected_company_version=1000270,
            approved_manifest_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        ),
        profile_version="sap-b1-real-schema-v2",
        projection_version="sap-b1-four-resource-core-v2",
        enumeration_version="sap-b1-four-resource-select-v2",
        udf_policy="exclude_all_v2",
        consistency="immutable_fixture",
        after=None,
        projection_manifest_sha256=hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
    )
    return public, request


def provider(tmp_path, resource="Items", engine="sqlserver", *, tenant="TENANT_ALPHA"):
    # Independent literal provider schema/values, never derived from implementation manifest.
    date, integer = ("DATE", "INTEGER") if engine == "hana" else ("DATETIME", "INT")

    def field(table, name, kind, length, nullable="TRUE", precision="0", scale="0"):
        return [table, name, kind, str(length), precision, scale, nullable, "TRUE", "FALSE"]

    def pairs(values):
        return [part for value in values for part in (value, "1" if value is None else "0")]

    children = []
    if resource == "Items":
        metadata = [
            field("OITM", "ItemCode", "NVARCHAR", 50, "FALSE"),
            field("OITM", "ItemName", "NVARCHAR", 200),
            field("OITM", "validFor", "VARCHAR", 1, "FALSE"),
            field("OITM", "UpdateDate", date, 8),
            field("OITM", "UpdateTS", integer, 4),
            field("OITM", "AvgPrice", "DECIMAL", 19, precision="19", scale="6"),
        ]
        headers = [
            pairs([f"K{i:03}", "नेपाल 🪷", "Y", "2026-12-06", "93005", "1234567890123.123456"])
            for i in range(32)
        ]
    elif resource == "BusinessPartners":
        metadata = [
            field("OCRD", "CardCode", "NVARCHAR", 15, "FALSE"),
            field("OCRD", "CardName", "NVARCHAR", 200),
            field("OCRD", "CardType", "VARCHAR", 1, "FALSE"),
            field("OCRD", "UpdateDate", date, 8),
            field("OCRD", "UpdateTS", integer, 4),
        ]
        headers = [pairs([f"K{i:03}", "ग्राहक", "C", "2026-12-06", "93005"]) for i in range(32)]
    else:
        table, line = ("ORDR", "RDR1") if resource == "Orders" else ("OINV", "INV1")
        metadata = [
            field(table, "DocEntry", integer, 4, "FALSE"),
            field(table, "DocNum", integer, 4),
            field(table, "DocType", "VARCHAR", 1, "FALSE"),
            field(table, "CardCode", "NVARCHAR", 15),
            field(table, "DocDate", date, 8),
            field(table, "DocCur", "NVARCHAR", 3),
        ]
        metadata += [
            field(table, name, "DECIMAL", 19, precision="19", scale="6")
            for name in ("DocTotal", "DocTotalFC", "DocTotalSy")
        ]
        metadata += [
            field(table, "CANCELED", "VARCHAR", 1, "FALSE"),
            field(table, "UpdateDate", date, 8),
            field(table, "UpdateTS", integer, 4),
            field(line, "DocEntry", integer, 4, "FALSE"),
            field(line, "LineNum", integer, 4, "FALSE"),
            field(line, "ItemCode", "NVARCHAR", 50),
            field(line, "Dscription", "NVARCHAR", 200),
            field(line, "Quantity", "DECIMAL", 19, precision="19", scale="6"),
            field(line, "PriceBefDi", "DECIMAL", 19, precision="19", scale="6"),
            field(line, "Currency", "NVARCHAR", 3),
        ]
        headers = [
            pairs(
                [
                    str(i),
                    str(1000 + i),
                    "I",
                    "C-001",
                    "2026-12-06",
                    "USD",
                    "150.000001",
                    "1.000001",
                    "2.000001",
                    "N",
                    "2026-12-06",
                    "235959",
                ]
            )
            for i in range(32)
        ]
        children = [
            pairs([str(i), str(j), "A", "सेवा", "1.000001", "0.100001", "USD"])
            for i in range(32)
            for j in range(16)
        ]
    path = tmp_path / (resource + ".json")
    path.write_text(
        json.dumps(
            dict(
                company_db="SDK_FIXTURE_ALPHA",
                tenant_database=tenant,
                company_version=1000270,
                metadata=metadata,
                headers=headers,
                children=children,
            )
        )
    )
    return path


def send(process, value):
    raw = json.dumps(value).encode()
    process.stdin.write(struct.pack(">I", len(raw)) + raw)
    process.stdin.flush()


def receive(process):
    assert select.select([process.stdout], [], [], 3)[0], "bounded helper response missing"
    size = struct.unpack(">I", process.stdout.read(4))[0]
    assert 0 < size <= 65536
    return json.loads(process.stdout.read(size))


def start(executable, public, directory, request):
    process = subprocess.Popen(
        (*executable, "--automation-v2", str(public), str(directory)),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    send(process, request)
    ready = receive(process)
    assert ready == dict(
        kind="ready",
        protocol="sap-b1-di-helper-v2",
        backend="automation_fixture",
        projection_manifest_sha256=request["projection_manifest_sha256"],
        sdk_manifest_sha256=request["sdk_profile"]["approved_manifest_sha256"],
    )
    return process


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_compiled_production_four_page_capture(executable, tmp_path, engine, resource):
    public, request = prepare(tmp_path, resource, engine)
    provider(tmp_path, resource, engine)
    allkeys = []
    for page in range(4):
        process = start(executable, public, tmp_path, request)
        try:
            send(
                process,
                dict(kind="credentials", user_name="fixture-user", password="fixture-password"),
            )
            sequence = 0

            def phase(name, process=process, **extra):
                nonlocal sequence
                send(process, dict(permit=name, sequence=sequence, **extra))
                sequence += 1
                answer = receive(process)
                assert answer["kind"] == "ok", answer
                assert answer["phase"] == name
                return answer

            for name in ("connect", "identity", "schema"):
                assert phase(name) == dict(kind="ok", phase=name)
            header = phase("headers")
            assert len(header["keys"]) == 8 and header["has_more"] is (page < 3)
            if resource in ("Orders", "Invoices"):
                phase("children")
            for i, key in enumerate(header["keys"]):
                record = phase("read", index=i)["record"]
                assert (
                    record[
                        {"Items": "ItemCode", "BusinessPartners": "CardCode"}.get(
                            resource, "DocEntry"
                        )
                    ]
                    == key
                )
                if resource in ("Orders", "Invoices"):
                    assert len(record["DocumentLines"]) == 16
            done = phase("cleanup")
            assert done["work"]["recordset_rows"] <= 160
            assert done["work"]["field_cells"] <= 4096
            assert done["local_work"]["fixture_header_candidates"] == 32
            assert done["local_work"]["fixture_lookup_candidates"] == 256
            assert sequence == (14 if resource in ("Orders", "Invoices") else 13)
            assert process.wait(timeout=2) == 0
            assert process.stderr.read() == b""
            allkeys.extend(header["keys"])
            request["after"] = header["keys"][-1]
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=2)
    assert len(set(allkeys)) == 32


def test_ready_does_not_open_missing_provider(executable, tmp_path):
    public, request = prepare(tmp_path)
    process = start(executable, public, tmp_path / "absent", request)
    try:
        send(
            process, dict(kind="credentials", user_name="fixture-user", password="fixture-password")
        )
        send(process, dict(permit="connect", sequence=0))
        assert receive(process) == dict(
            kind="error", condition="di_local_file_invalid", cleanup_required=False
        )
        send(process, dict(permit="cleanup", sequence=1))
        assert receive(process)["kind"] == "ok"
        assert process.wait(timeout=2) == 0
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)
