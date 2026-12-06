"""Executed .NET fake/helper proof; no actual Windows, COM or SAP qualification."""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.alternate_types import SapB1DiApiConfigV1
from fyralis.connectors.sap_b1.di_api import DiApiHelperCommand, di_api_key_order, read_di_api_page
from fyralis.connectors.sap_b1.extraction import decode_extraction
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/connectors/fixtures/sap_b1/di/items-32.json"


def di_config(**changes):
    value = dict(
        method="di_api",
        company_db="DI_FIXTURE_ALPHA",
        server="fixture.invalid",
        sld_server="sld.invalid",
        sld_port=40000,
        db_server_type="dst_MSSQL2019",
        windows_identity_ref="fixture-windows",
        credential_ref="secret://di-fixture",
        sdk_profile=dict(
            b1_patch="fake-offline",
            sdk_version="fake-offline",
            bitness=64,
            windows_version="fake-offline",
        ),
        visibility_policy_ref="items-visible",
        independent_control_ref="independent-items-32",
        stable_extract_id="di-offline-extract",
        cutoff_ref="cutoff-1",
        consistency="immutable_fixture",
    )
    value.update(changes)
    return SapB1DiApiConfigV1.model_validate(value)


@pytest.fixture(scope="module")
def helper():
    executable = Path(os.environ["FYRALIS_DI_TEST_DOTNET"])
    artifact = ROOT / "services/sap-b1-di-helper/bin/Debug/net10.0/SapB1DiHelper.dll"
    assert executable.is_file() and artifact.is_file(), (
        "Build the pinned helper before this explicit test target"
    )
    return DiApiHelperCommand(
        (str(executable), str(artifact), "--fake", str(FIXTURE)),
        str(artifact),
        hashlib.sha256(artifact.read_bytes()).hexdigest(),
        hashlib.sha256(executable.read_bytes()).hexdigest(),
    )


def credentials(_):
    return SapB1CredentialsV1("DI_FIXTURE_ALPHA", "fixture-user", "fixture-password")


def read(helper, config=None, cursor="", check=lambda: None):
    return read_di_api_page(
        config or di_config(), cursor, credentials, check_authority=check, helper_command=helper
    )


@pytest.mark.parametrize("engine", ["dst_MSSQL2019", "dst_HANADB"])
def test_32_items_five_pages_exact_values_and_finite_trace(helper, tmp_path, engine):
    trace = tmp_path / "trace.jsonl"
    helper = replace(helper, argv=(*helper.argv, "--trace", str(trace)))
    config = di_config(db_server_type=engine)
    records = []
    pages = []
    cursor = ""
    for _ in range(5):
        page = read(helper, config, cursor)
        assert (
            decode_extraction(config, page.raw_response, expected_cursor_before=cursor).records
            == page.records
        )
        pages.append(page)
        records.extend(page.records)
        cursor = page.cursor_after
    assert [len(p.records) for p in pages] == [8, 8, 8, 8, 0]
    assert cursor == FINAL_CURSOR and sum(p.physical_contacts for p in pages) == 52
    expected = {
        "A",
        "A ",
        "a",
        "Ā",
        "'; DROP TABLE OITM;--",
        "中",
        "é",
        *(f"P{i:02}" for i in range(25)),
    }
    assert {r["ItemCode"] for r in records} == expected and len(records) == 32
    assert [r["ItemCode"] for r in records] == sorted(
        expected, key=lambda k: k.encode("utf-16-le" if engine == "dst_MSSQL2019" else "utf-16-be")
    )
    by_key = {r["ItemCode"]: r for r in records}
    assert by_key["A"] == dict(
        ItemCode="A", ItemName=None, Valid="tYES", UpdateDate=None, UpdateTime=None, AvgPrice=None
    )
    assert by_key["A "]["AvgPrice"] == Decimal("12345678901234567890.123456789012345678")
    assert by_key["A "]["ItemName"] == "नाम A " and by_key["A "]["UpdateTime"] == "12:34:56"
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    for op, count in [
        ("connect", 5),
        ("identity", 5),
        ("enumerate", 5),
        ("read", 32),
        ("cleanup", 5),
        ("property_reads", 192),
        ("iterator_steps", 32),
    ]:
        assert sum(e["count"] for e in events if e["operation"] == op) == count
    assert sum(e["operation"] == "owner_exit" for e in events) == 5


@pytest.mark.parametrize(
    "fault,kind",
    [
        ("connect", "di_connect_failed"),
        ("identity", "di_identity_failed"),
        ("enumerate", "di_enumerate_failed"),
        ("read", "di_read_failed"),
        ("secret_error", "di_read_failed"),
        ("death", "di_protocol_failed"),
        ("hang_read", "di_timeout"),
    ],
)
def test_failure_is_safe_bounded_and_corrected(helper, fault, kind):
    start = time.monotonic()
    with pytest.raises(SapB1Failure) as failure:
        read(replace(helper, argv=(*helper.argv, "--fault", fault)))
    assert failure.value.kind == kind and time.monotonic() - start < 6
    assert "secret" not in str(failure.value) and "vendor" not in str(failure.value)
    assert len(read(helper).records) == 8


@pytest.mark.parametrize("fault", ["cleanup", "hang_cleanup"])
def test_failed_cleanup_retains_page_and_counts(helper, fault):
    page = read(replace(helper, argv=(*helper.argv, "--fault", fault)))
    assert len(page.records) == 8 and page.session_cleanup_required
    assert (
        page.physical_contacts,
        page.login_contacts,
        page.read_contacts,
        page.logout_contacts,
    ) == (12, 1, 10, 1)
    assert not read(helper).session_cleanup_required


def test_fresh_fence_stops_before_next_read(helper, tmp_path):
    trace = tmp_path / "trace.jsonl"
    calls = 0

    def check():
        nonlocal calls
        calls += 1
        if calls == 7:
            raise SapB1Failure("withdrawn")

    with pytest.raises(SapB1Failure, match="withdrawn"):
        read(replace(helper, argv=(*helper.argv, "--trace", str(trace))), check=check)
    events = [json.loads(line)["operation"] for line in trace.read_text().splitlines()]
    assert events.count("read") == 1 and events.count("cleanup") == 1
    assert len(read(helper).records) == 8


def test_identity_is_independent_of_requested_company(helper):
    with pytest.raises(SapB1Failure, match="di_credentials_mismatch"):
        read(helper, di_config(company_db="OTHER_COMPANY"))
    other = di_config(company_db="OTHER_COMPANY")
    with pytest.raises(SapB1Failure, match="di_identity_mismatch"):
        read_di_api_page(
            other,
            "",
            lambda _: SapB1CredentialsV1("OTHER_COMPANY", "u", "p"),
            check_authority=lambda: None,
            helper_command=helper,
        )
    assert len(read(helper).records) == 8


def test_profile_pin_and_secret_validation_precede_child(helper):
    calls = []
    with pytest.raises(SapB1Failure, match="di_helper_pin_mismatch"):
        read_di_api_page(
            di_config(),
            "",
            lambda _: calls.append("secret"),
            check_authority=lambda: None,
            helper_command=replace(helper, executable_sha256="0" * 64),
        )
    assert calls == []
    with pytest.raises(SapB1Failure, match="di_profile_mismatch"):
        read(helper, di_config().model_copy(update={"sld_port": 0}))
    with pytest.raises(SapB1Failure, match="di_credentials_mismatch"):
        read_di_api_page(
            di_config(),
            "",
            lambda _: SapB1CredentialsV1("DI_FIXTURE_ALPHA", "", "p"),
            check_authority=lambda: None,
            helper_command=helper,
        )
    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        read(helper, cursor=FINAL_CURSOR)
    assert di_api_key_order(di_config(), "Ā") == b"\x00\x01"


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"{}",
        b'{"command":"Add"}',
        b'{"command":"Update"}',
        b'{"command":"Remove"}',
        b'{"command":"DoQuery","query":"SELECT * FROM OITM"}',
        b'{"command":"readItems","command":"Add"}',
        b'{"nested":' + b"[" * 18 + b"0" + b"]" * 18 + b"}",
    ],
)
def test_helper_itself_rejects_malformed_and_forbidden_commands(helper, payload):
    import struct
    import subprocess

    result = subprocess.run(
        helper.argv,
        input=struct.pack(">I", len(payload)) + payload,
        capture_output=True,
        timeout=3,
        check=False,
    )
    assert result.returncode != 0 and result.stderr == b""
    size = struct.unpack(">I", result.stdout[:4])[0]
    assert size <= 65536 and len(result.stdout) == size + 4
    assert json.loads(result.stdout[4:]) in [
        dict(kind="error", condition="di_invalid_result"),
        dict(kind="error", condition="di_profile_unsupported"),
    ]


@pytest.mark.parametrize("header", [b"\x00\x00\x40\x01", b"\xff\xff\xff\xff"])
def test_helper_rejects_oversize_frame_before_body(helper, header):
    import subprocess

    result = subprocess.run(helper.argv, input=header, capture_output=True, timeout=3, check=False)
    assert result.returncode != 0 and b"di_invalid_result" in result.stdout and result.stderr == b""


def test_closed_composition_rejects_arbitrary_flags_before_secrets(helper):
    calls = []
    for argv in [
        (*helper.argv, "--eval", "Add"),
        (helper.argv[0], "-c", "arbitrary-code", helper.artifact_path),
        (*helper.argv, "--trace", "relative-path"),
    ]:
        with pytest.raises(SapB1Failure, match="di_helper_pin_mismatch"):
            read_di_api_page(
                di_config(),
                "",
                lambda _: calls.append("secret"),
                check_authority=lambda: None,
                helper_command=replace(helper, argv=argv),
            )
    assert calls == []
