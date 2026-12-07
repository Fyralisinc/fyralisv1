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


def config_from_request(request):
    from fyralis.connectors.sap_b1.real_types import SapB1DiApiConfigV2

    names = (
        "resource",
        "company_db",
        "server",
        "sld_server",
        "sld_port",
        "windows_identity_ref",
        "sdk_profile",
        "profile_version",
        "projection_version",
        "enumeration_version",
        "udf_policy",
        "consistency",
    )
    return SapB1DiApiConfigV2.model_validate(
        {
            **{name: request[name] for name in names},
            "schema_version": "sap-b1-di-api-config-v2",
            "method": "di_api",
            "credential_ref": "secret://fixture/company",
            "authentication": "sld_company_credentials",
            "visibility_policy_ref": "fixture:visibility",
            "independent_control_ref": "fixture:control",
            "stable_extract_id": "fixture:extract",
            "cutoff_ref": "fixture:cutoff",
        }
    )


def pinned_command(executable, public, directory, mode="--automation-v2"):
    from fyralis.connectors.sap_b1.di_api_v2 import DiApiHelperCommandV2

    binary, artifact = map(Path, executable)

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    argv = (
        (*executable, mode, str(public), str(directory))
        if mode == "--automation-v2"
        else (*executable, mode, str(public))
    )
    return DiApiHelperCommandV2(
        argv,
        str(artifact),
        digest(artifact),
        digest(binary),
        digest(artifact.with_suffix(".runtimeconfig.json")),
        digest(artifact.with_suffix(".deps.json")),
    )


@pytest.mark.parametrize("engine", ["sqlserver", "hana"])
@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_public_reader_exact_native_capture(executable, tmp_path, engine, resource):
    from decimal import Decimal

    from fyralis.connectors.sap_b1.di_api_v2 import read_di_api_page_v2
    from fyralis.connectors.sap_b1.extraction_v2 import decode_native_extraction_v2
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1

    public, request = prepare(tmp_path, resource, engine)
    provider(tmp_path, resource, engine)
    config = config_from_request(request)
    command = pinned_command(executable, public, tmp_path)
    cursor, total, contacts = "", 0, 0
    for page_number in range(4):
        page = read_di_api_page_v2(
            config,
            cursor,
            lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
            check_authority=lambda: None,
            helper_command=command,
        )
        decoded = decode_native_extraction_v2(
            config, page.raw_response, expected_cursor_before=cursor
        )
        assert len(decoded.records) == 8
        if resource == "Items":
            assert decoded.records[0]["AvgPrice"] == Decimal("1234567890123.123456")
        assert page.cycle_complete is (page_number == 3)
        total += len(decoded.records)
        contacts += page.physical_contacts
        cursor = page.cursor_after
    assert total == 32 and cursor == FINAL_CURSOR
    assert contacts == (56 if resource in ("Orders", "Invoices") else 52)


def test_authority_before_hashes_and_ready_before_credentials(executable, tmp_path, monkeypatch):
    from fyralis.connectors.sap_b1.di_api_v2 import (
        read_di_api_page_v2,
        verify_local_helper_artifacts_v2,
    )
    from fyralis.connectors.sap_b1.types import SapB1Failure

    public, request = prepare(tmp_path)
    config = config_from_request(request)
    command = pinned_command(executable, public, tmp_path / "absent")

    def denied():
        raise PermissionError("revoked")

    def no_credentials(_):
        raise AssertionError("credential accessed")

    original_read = Path.read_bytes
    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", lambda _: pytest.fail("hash I/O before authority"))
        with pytest.raises(PermissionError, match="revoked"):
            read_di_api_page_v2(
                config, "", no_credentials, check_authority=denied, helper_command=command
            )
    assert Path.read_bytes is original_read
    verify_local_helper_artifacts_v2(config, command)  # No provider file required.
    # Bad public SDK observation is refused before secret resolver; no provider payload exists.
    value = json.loads(public.read_text())
    value["observation"]["windows_identity_sid"] = "S-1-5-21-999-222-333-1001"
    # Preserve the exact independently hashed registration bytes.
    raw = public.read_text().split(',"observation":')[0]
    public.write_text(raw + ',"observation":' + json.dumps(value["observation"]) + "}")
    with pytest.raises(SapB1Failure, match="di_sdk_registration_mismatch"):
        read_di_api_page_v2(
            config, "", no_credentials, check_authority=lambda: None, helper_command=command
        )


def test_dense_unicode_frames_and_true_overflow_corrected(executable, tmp_path):
    from fyralis.connectors.sap_b1.di_api_v2 import read_di_api_page_v2
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure

    public, request = prepare(tmp_path, "Orders")
    path = provider(tmp_path, "Orders")
    config, command = config_from_request(request), pinned_command(executable, public, tmp_path)
    source = json.loads(path.read_text())

    def capture():
        return read_di_api_page_v2(
            config,
            "",
            lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
            check_authority=lambda: None,
            helper_command=command,
        )

    for count in (70, 100, 50):
        for row in source["children"]:
            row[6] = "🪷" * count
        path.write_text(json.dumps(source))
        if count == 100:
            with pytest.raises(SapB1Failure, match="di_page_limit"):
                capture()
        else:
            page = capture()
            assert len(page.raw_response) <= 65536
            assert page.records[0]["DocumentLines"][0]["Dscription"] == "🪷" * count
            assert ("🪷" * count).encode() in page.raw_response


def test_midphase_permission_preserved_cleanup_and_corrected(executable, tmp_path):
    from dataclasses import replace

    from fyralis.connectors.sap_b1.di_api_v2 import read_di_api_page_v2
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1

    public, request = prepare(tmp_path)
    provider(tmp_path)
    config = config_from_request(request)
    trace = tmp_path / "trace.jsonl"
    command = pinned_command(executable, public, tmp_path)
    command = replace(command, argv=(*command.argv, "--trace", str(trace)))
    observations = 0

    def authority():
        nonlocal observations
        observations += 1
        if observations == 7:
            raise PermissionError("revoked in schema phase")

    def capture(check):
        return read_di_api_page_v2(
            config,
            "",
            lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
            check_authority=check,
            helper_command=command,
        )

    with pytest.raises(PermissionError, match="revoked in schema phase"):
        capture(authority)
    assert [json.loads(line)["operation"] for line in trace.read_text().splitlines()] == [
        "connect",
        "identity",
        "cleanup",
    ]
    assert observations == 8  # Fresh cleanup observation even after revocation.
    assert len(capture(lambda: None).records) == 8


def test_invalid_exact_numeric_source_no_retry_then_corrected(executable, tmp_path):
    from dataclasses import replace

    from fyralis.connectors.sap_b1.di_api_v2 import read_di_api_page_v2
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure

    public, request = prepare(tmp_path)
    path = provider(tmp_path)
    source = json.loads(path.read_text())
    source["headers"][0][10] = "1e999999999999999999999999999999"
    path.write_text(json.dumps(source))
    config = config_from_request(request)
    command = pinned_command(executable, public, tmp_path)
    trace = tmp_path / "numeric.jsonl"
    command = replace(command, argv=(*command.argv, "--trace", str(trace)))

    def capture():
        return read_di_api_page_v2(
            config,
            "",
            lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
            check_authority=lambda: None,
            helper_command=command,
        )

    with pytest.raises(SapB1Failure, match="di_invalid_projection"):
        capture()
    assert [json.loads(line)["operation"] for line in trace.read_text().splitlines()] == [
        "connect",
        "identity",
        "schema",
        "headers",
        "cleanup",
    ]
    provider(tmp_path)
    assert len(capture().records) == 8


def test_linux_com_preflight_is_actionable_before_secret(executable, tmp_path):
    from fyralis.connectors.sap_b1.di_api_v2 import read_di_api_page_v2
    from fyralis.connectors.sap_b1.types import SapB1Failure

    if os.name == "nt":
        pytest.skip("Linux platform refusal control")
    public, request = prepare(tmp_path)
    request["consistency"] = "owner_stable_extract"
    config = config_from_request(request)
    command = pinned_command(executable, public, tmp_path, "--com-v2")

    def forbidden(_):
        pytest.fail("credential resolution before supported preflight")

    with pytest.raises(SapB1Failure, match="di_platform_unsupported"):
        read_di_api_page_v2(
            config, "", forbidden, check_authority=lambda: None, helper_command=command
        )


@pytest.mark.parametrize("loss", ["eof", "unsent"])
def test_validated_candidate_survives_only_cleanup_transport_loss(
    executable, tmp_path, monkeypatch, loss
):
    import signal

    from fyralis.connectors.sap_b1 import di_api_v2 as reader
    from fyralis.connectors.sap_b1.extraction_v2 import decode_native_extraction_v2
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1

    public, request = prepare(tmp_path)
    provider(tmp_path)
    config, command = config_from_request(request), pinned_command(executable, public, tmp_path)
    original = reader._V2Pipe.send
    children = []

    def interrupted(pipe, value):
        if value.get("permit") == "cleanup":
            children.append(pipe.process)
            if loss == "eof":
                os.kill(pipe.process.pid, signal.SIGSTOP)
                original(pipe, value)  # A queued cleanup attempt, no ACK.
            pipe.process.kill()
            pipe.process.wait(timeout=2)
            if loss == "unsent":
                raise BrokenPipeError("local unsent cleanup")
            return
        original(pipe, value)

    with monkeypatch.context() as patch:
        patch.setattr(reader._V2Pipe, "send", interrupted)
        page = reader.read_di_api_page_v2(
            config,
            "",
            lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
            check_authority=lambda: None,
            helper_command=command,
        )
    assert page.session_cleanup_required and len(page.records) == 8
    assert page.logout_contacts == (0 if loss == "unsent" else 1)
    assert len(children) == 1 and children[0].poll() is not None
    # Custodied bytes remain independently decodable without invoking source again.
    with monkeypatch.context() as patch:
        patch.setattr(reader.subprocess, "Popen", lambda *a, **kw: pytest.fail("source reread"))
        recovered = decode_native_extraction_v2(
            config, page.raw_response, expected_cursor_before=""
        )
        assert recovered.raw_digest == page.raw_digest and recovered.records == page.records


def test_cleanup_authority_denial_propagates_without_candidate(executable, tmp_path):
    from fyralis.connectors.sap_b1.di_api_v2 import read_di_api_page_v2
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1

    public, request = prepare(tmp_path)
    provider(tmp_path)
    config, command = config_from_request(request), pinned_command(executable, public, tmp_path)
    calls = 0

    def authority():
        nonlocal calls
        calls += 1
        if calls == 17:
            raise PermissionError("cleanup authority revoked")

    with pytest.raises(PermissionError, match="cleanup authority revoked"):
        read_di_api_page_v2(
            config,
            "",
            lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
            check_authority=authority,
            helper_command=command,
        )
    assert calls == 17


def test_failed_fixture_child_sort_reports_all_1536_key_reads(executable, tmp_path):
    public, request = prepare(tmp_path, "Orders")
    path = provider(tmp_path, "Orders")
    source = json.loads(path.read_text())
    # All512 bounded local candidates match selectedDocEntry0 and sort before Take129.
    for i, row in enumerate(source["children"]):
        row[0], row[2] = "0", str(i)
    path.write_text(json.dumps(source))
    process = start(executable, public, tmp_path, request)
    try:
        send(
            process, dict(kind="credentials", user_name="fixture-user", password="fixture-password")
        )
        for sequence, phase in enumerate(("connect", "identity", "schema", "headers")):
            send(process, dict(permit=phase, sequence=sequence))
            assert receive(process)["kind"] == "ok"
        send(process, dict(permit="children", sequence=4))
        assert receive(process) == dict(
            kind="error", condition="di_child_limit", cleanup_required=False
        )
        send(process, dict(permit="cleanup", sequence=5))
        done = receive(process)
        assert done["local_work"]["fixture_child_candidates"] == 512
        assert done["local_work"]["fixture_child_key_reads"] == 1536
        assert done["work"]["recordset_rows"] == 158
        assert done["work"]["field_cells"] == 2194
        assert process.wait(timeout=2) == 0
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)


@pytest.mark.parametrize("defect", ["json", "truncated", "unexpected", "trailing", "stderr"])
def test_cleanup_transport_recovery_never_accepts_invalid_output(
    executable, tmp_path, monkeypatch, defect
):
    from fyralis.connectors.sap_b1 import di_api_v2 as reader
    from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure

    public, request = prepare(tmp_path)
    provider(tmp_path)
    config, command = config_from_request(request), pinned_command(executable, public, tmp_path)
    original = reader._V2Pipe.send

    def injected(pipe, value):
        if value.get("permit") != "cleanup":
            return original(pipe, value)
        pipe.process.kill()
        pipe.process.wait(timeout=2)
        for thread in pipe.threads[:2]:
            thread.join(1)
        # Record ACKs came from the actual compiled helper; inject the adverse
        # post-candidate transport boundary, not a substitute business algorithm.
        with pipe.events.mutex:
            pipe.events.queue.clear()
        if defect == "json":
            pipe.events.put_nowait(b'{"kind":')
        elif defect == "unexpected":
            pipe.events.put_nowait(b'{"kind":"ok","phase":"read"}')
        elif defect == "truncated":
            pipe.invalid_output.set()
            pipe.events.put_nowait(ValueError())
        else:
            pipe.events.put_nowait(EOFError())
            if defect == "trailing":
                pipe.events.put_nowait(b"{}")
            else:
                pipe.stderr_overflow.set()

    with monkeypatch.context() as patch:
        patch.setattr(reader._V2Pipe, "send", injected)
        with pytest.raises(SapB1Failure, match="di_protocol_failed"):
            reader.read_di_api_page_v2(
                config,
                "",
                lambda _: SapB1CredentialsV1(config.company_db, "fixture-user", "fixture-password"),
                check_authority=lambda: None,
                helper_command=command,
            )
