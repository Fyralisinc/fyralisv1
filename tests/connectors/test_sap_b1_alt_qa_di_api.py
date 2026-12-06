"""Independent OFFLINE DI oracles. Never imports implementer tests or fixtures."""

import hashlib
import json
import os
import struct
import subprocess
import time
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.alternate_types import SapB1DiApiConfigV1
from fyralis.connectors.sap_b1.di_api import DiApiHelperCommand, read_di_api_page
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure

ROOT = Path(__file__).resolve().parents[2]
DLL = ROOT / "services/sap-b1-di-helper/bin/Release/net10.0/SapB1DiHelper.dll"
SECRET = "QA_DI_PRIVATE_SENTINEL_7821"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def config():
    return SapB1DiApiConfigV1(
        method="di_api",
        company_db="QA_ISOLATED",
        server="qa.invalid",
        sld_server="sld.qa.invalid",
        sld_port=40000,
        db_server_type="dst_MSSQL2019",
        windows_identity_ref="qa:identity",
        credential_ref="secret://qa/di",
        visibility_policy_ref="qa:visible",
        independent_control_ref="qa:literal",
        stable_extract_id="qa:immutable",
        cutoff_ref="qa:cutoff",
        consistency="immutable_fixture",
        sdk_profile=dict(
            b1_patch="qa-patch", sdk_version="qa-sdk", bitness=64, windows_version="qa-windows"
        ),
    )


@pytest.fixture
def inputs(tmp_path):
    runtime = os.environ.get("FYRALIS_DI_TEST_DOTNET")
    if not runtime:
        pytest.skip("Set FYRALIS_DI_TEST_DOTNET to the explicit isolated SDK executable")
    dotnet = Path(runtime)
    assert dotnet.is_absolute() and dotnet.is_file()
    assert DLL.is_file(), "Build services/sap-b1-di-helper with --configuration Release first"
    # The source numeric token is authored literally, never through the production mapper.
    records = [
        dict(
            ItemCode=f"QA-{i:02}",
            ItemName="स्वतन्त्र 漢字" if i % 2 else None,
            Valid="tNO" if i % 3 else "tYES",
            UpdateDate="2024-02-29",
            UpdateTime="23:59:59",
            AvgPrice="__DECIMAL_LITERAL__",
        )
        for i in range(32)
    ]
    fixture = tmp_path / "independent.json"
    fixture.write_text(
        json.dumps(dict(company="QA_ISOLATED", records=records), ensure_ascii=False).replace(
            '"__DECIMAL_LITERAL__"', "12345678901234567890.123456789012345678"
        )
    )
    trace = tmp_path / "trace.jsonl"
    command = DiApiHelperCommand(
        (str(dotnet), str(DLL), "--fake", str(fixture), "--trace", str(trace)),
        str(DLL),
        sha(DLL),
        sha(dotnet),
        sha(DLL.with_suffix(".runtimeconfig.json")),
        sha(DLL.with_suffix(".deps.json")),
    )
    return fixture, trace, command


def run(command, *, cfg=None, authority=lambda: None, resolve=None, cursor=""):
    return read_di_api_page(
        cfg or config(),
        cursor,
        resolve or (lambda ref: SapB1CredentialsV1("QA_ISOLATED", "qa-user", SECRET)),
        check_authority=authority,
        helper_command=command,
    )


def events(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_independent_literal_32_items_terminal_page_and_exact_counts(inputs):
    _, trace, command = inputs
    cursor = ""
    rows = []
    contacts = []
    for page_index in range(5):
        page = run(command, cursor=cursor)
        rows.extend(page.records)
        contacts.append(page.physical_contacts)
        assert page.login_contacts == page.logout_contacts == 1
        assert page.read_contacts == (10 if page_index < 4 else 2)
        cursor = page.cursor_after
    assert cursor == FINAL_CURSOR
    assert contacts == [12, 12, 12, 12, 4]
    assert [r["ItemCode"] for r in rows] == [f"QA-{i:02}" for i in range(32)]
    for i, row in enumerate(rows):
        assert row == dict(
            ItemCode=f"QA-{i:02}",
            ItemName="स्वतन्त्र 漢字" if i % 2 else None,
            Valid="tNO" if i % 3 else "tYES",
            UpdateDate="2024-02-29",
            UpdateTime="23:59:59",
            AvgPrice=Decimal("12345678901234567890.123456789012345678"),
        )
    logged = events(trace)
    assert [e["operation"] for e in logged].count("read") == 32
    assert [e["operation"] for e in logged].count("cleanup") == 5
    assert [e["operation"] for e in logged].count("owner_exit") == 5
    assert SECRET not in trace.read_text()


@pytest.mark.parametrize(
    "phase,kind",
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
def test_fault_classification_reaping_no_retry_then_corrects(inputs, monkeypatch, phase, kind):
    _, trace, command = inputs
    processes = []
    original = subprocess.Popen

    def launch(*args, **kwargs):
        child = original(*args, **kwargs)
        processes.append(child)
        return child

    monkeypatch.setattr(subprocess, "Popen", launch)
    started = time.monotonic()
    with pytest.raises(SapB1Failure) as caught:
        run(replace(command, argv=(*command.argv, "--fault", phase)))
    assert caught.value.kind == kind
    assert SECRET not in str(caught.value)
    assert time.monotonic() - started < 7
    assert all(p.poll() is not None for p in processes)
    log = events(trace)
    assert sum(e["operation"] == "connect" for e in log) == 1
    assert sum(e["operation"] == "read" for e in log) <= 1
    if phase not in ("death", "hang_read"):
        assert sum(e["operation"] == "cleanup" for e in log) == 1
        assert len({e["thread"] for e in log}) == 1
    assert len(run(command).records) == 8


@pytest.mark.parametrize("fault", ["cleanup", "hang_cleanup"])
def test_completed_bytes_survive_cleanup_fault_and_corrected_positive(inputs, fault):
    _, trace, command = inputs
    start = time.monotonic()
    page = run(replace(command, argv=(*command.argv, "--fault", fault)))
    assert time.monotonic() - start < 5
    assert page.session_cleanup_required
    assert page.physical_contacts == 12
    corrected = run(command)
    assert corrected.raw_response == page.raw_response
    assert not corrected.session_cleanup_required
    assert SECRET not in trace.read_text()


@pytest.mark.parametrize("deny_at", [1, 2, 3, 4, 5, 6])
def test_fresh_authority_denial_stops_next_source_contact_then_corrects(inputs, deny_at):
    _, trace, command = inputs
    checks = []
    resolutions = []

    def authority():
        checks.append(None)
        if len(checks) >= deny_at:
            raise PermissionError("QA authority revoked")

    def credential(ref):
        resolutions.append(ref)
        return SapB1CredentialsV1("QA_ISOLATED", "qa", SECRET)

    with pytest.raises(PermissionError, match="revoked"):
        run(command, authority=authority, resolve=credential)
    if deny_at == 1:
        assert not resolutions
    log = events(trace) if trace.exists() else []
    ops = [e["operation"] for e in log]
    assert ops.count("connect") == (1 if deny_at >= 4 else 0)
    assert ops.count("identity") == (1 if deny_at >= 5 else 0)
    assert ops.count("enumerate") == (1 if deny_at >= 6 else 0)
    assert "read" not in ops
    if deny_at >= 4:
        assert ops.count("cleanup") == ops.count("release") == 1
    assert len(run(command).records) == 8


@pytest.mark.parametrize(
    "pin", ["artifact_sha256", "executable_sha256", "runtimeconfig_sha256", "deps_sha256"]
)
def test_artifact_pin_refusal_precedes_credentials_and_spawn(inputs, pin):
    _, trace, command = inputs

    def forbidden(ref):
        pytest.fail("credentials resolved for invalid helper")

    with pytest.raises(SapB1Failure) as caught:
        run(replace(command, **{pin: "0" * 64}), resolve=forbidden)
    assert caught.value.kind == "di_helper_pin_mismatch"
    assert not trace.exists()
    assert len(run(command).records) == 8


def test_child_minimal_environment_shell_and_exact_command(inputs, monkeypatch):
    _, _, command = inputs
    monkeypatch.setenv("DATABASE_URL", SECRET)
    monkeypatch.setenv("DOTNET_STARTUP_HOOKS", SECRET)
    monkeypatch.setenv("DOTNET_ADDITIONAL_DEPS", SECRET)
    original = subprocess.Popen
    captured = []

    def launch(argv, **kwargs):
        captured.append((argv, kwargs))
        return original(argv, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", launch)
    assert len(run(command).records) == 8
    argv, kwargs = captured[0]
    assert argv == command.argv and kwargs["shell"] is False
    assert kwargs["env"] == {
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_MULTILEVEL_LOOKUP": "0",
        "DOTNET_EnableDiagnostics": "0",
    }
    assert SECRET not in repr(captured)


def request():
    return dict(
        protocol="sap-b1-di-helper-v1",
        command="readItems",
        company="QA_ISOLATED",
        server="qa.invalid",
        sldServer="sld.qa.invalid",
        sldPort=40000,
        dbServerType="dst_MSSQL2019",
        after=None,
        user="qa",
        password=SECRET,
        bitness=64,
        sdkVersion="qa-sdk",
        b1Patch="qa-patch",
        windowsVersion="qa-windows",
    )


def frame(value):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return struct.pack(">I", len(raw)) + raw


def decode_frames(raw):
    frames = []
    while raw:
        size = struct.unpack(">I", raw[:4])[0]
        assert 0 < size <= 65536 and len(raw) >= size + 4
        frames.append(json.loads(raw[4 : 4 + size]))
        raw = raw[4 + size :]
    return frames


@pytest.mark.parametrize(
    "operation", ["Add", "Update", "Remove", "DoQuery", "GetBusinessObject", "readInvoices"]
)
def test_real_helper_protocol_has_no_write_or_arbitrary_dispatch(inputs, operation):
    _, trace, command = inputs
    bad = {**request(), "command": operation}
    completed = subprocess.run(command.argv, input=frame(bad), capture_output=True, timeout=4)
    assert completed.returncode != 0
    assert decode_frames(completed.stdout) == [
        {"kind": "error", "condition": "di_profile_unsupported"}
    ]
    assert not trace.exists()
    assert SECRET.encode() not in completed.stdout + completed.stderr
    assert len(run(command).records) == 8


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"\x00",
        b"\x00\x00\x00\x00",
        struct.pack(">I", 16385),
        frame(b'{"protocol":1,"protocol":2}'),
        frame(b"\xff"),
        frame(b'{"x":NaN}'),
    ],
)
def test_real_helper_rejects_invalid_framing_without_provider_effects(inputs, bad):
    _, trace, command = inputs
    result = subprocess.run(command.argv, input=bad, capture_output=True, timeout=4)
    assert result.returncode != 0
    assert decode_frames(result.stdout) == [{"kind": "error", "condition": "di_invalid_result"}]
    assert not trace.exists()
    assert SECRET.encode() not in result.stdout + result.stderr
    assert len(run(command).records) == 8


def test_real_helper_lost_ipc_after_connect_releases_once_on_owner(inputs):
    _, trace, command = inputs
    result = subprocess.run(
        command.argv,
        input=frame(request()) + frame(dict(permit="connect", sequence=0)),
        capture_output=True,
        timeout=4,
    )
    assert result.returncode != 0
    log = events(trace)
    assert [e["operation"] for e in log] == [
        "connect",
        "fixture_preparation_records",
        "cleanup",
        "release",
        "owner_exit",
    ]
    assert len({e["thread"] for e in log}) == 1
    assert len(run(command).records) == 8


def test_wrong_company_is_classified_and_corrected_without_object_reads(inputs):
    fixture, trace, command = inputs
    original = fixture.read_text()
    fixture.write_text(original.replace("QA_ISOLATED", "QA_OTHER"))
    with pytest.raises(SapB1Failure) as caught:
        run(command)
    assert caught.value.kind == "di_identity_mismatch"
    assert "read" not in [e["operation"] for e in events(trace)]
    fixture.write_text(original)
    assert len(run(command).records) == 8


def test_helper_independent_watchdog_bounds_hang_after_parent_eof(inputs):
    _, trace, command = inputs
    started = time.monotonic()
    result = subprocess.run(
        (*command.argv, "--fault", "hang_connect"),
        input=frame(request()) + frame(dict(permit="connect", sequence=0)),
        capture_output=True,
        timeout=32,
    )
    assert result.returncode == 124
    assert 26 <= time.monotonic() - started < 32
    assert [e["operation"] for e in events(trace)] == ["connect"]
    assert SECRET.encode() not in result.stdout + result.stderr
    assert len(run(command).records) == 8


def test_unimplemented_com_startup_preserves_safe_actionable_classification(inputs, monkeypatch):
    _, trace, command = inputs
    com = replace(command, argv=(command.argv[0], str(DLL), "--com"))
    cfg = config().model_copy(update={"consistency": "owner_stable_extract"})
    resolutions, children = [], []
    original = subprocess.Popen

    def resolve(ref):
        resolutions.append(ref)
        return SapB1CredentialsV1("QA_ISOLATED", "qa", SECRET)

    def spawn(*args, **kwargs):
        child = original(*args, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(subprocess, "Popen", spawn)
    with pytest.raises(SapB1Failure) as caught:
        run(com, cfg=cfg, resolve=resolve)
    observed = caught.value.kind, len(resolutions), len(children)
    assert not trace.exists()
    assert all(child.poll() is not None for child in children)
    assert len(run(command).records) == 8
    # A known absent backend needs explicit readiness refusal before secret access.
    assert observed == ("di_profile_unsupported", 0, 0)


@pytest.mark.parametrize(
    "change,kind",
    [
        ({"company_db": "QA_OTHER"}, "di_credentials_mismatch"),
        ({"consistency": "owner_stable_extract"}, "di_profile_mismatch"),
    ],
)
def test_exact_company_and_backend_mode_refuse_before_source_then_correct(inputs, change, kind):
    _, trace, command = inputs
    with pytest.raises(SapB1Failure) as caught:
        run(command, cfg=config().model_copy(update=change))
    assert caught.value.kind == kind
    assert not trace.exists()
    assert len(run(command).records) == 8


@pytest.mark.parametrize(
    "permit",
    [
        dict(permit="Add", sequence=1),
        dict(permit="identity", sequence=2),
        dict(permit="enumerate", sequence=1),
        dict(permit="identity", sequence=1, sql="SELECT secret"),
    ],
)
def test_closed_permit_sequence_cleanup_without_unauthorized_operations(inputs, permit):
    _, trace, command = inputs
    result = subprocess.run(
        command.argv,
        input=frame(request()) + frame(dict(permit="connect", sequence=0)) + frame(permit),
        capture_output=True,
        timeout=4,
    )
    assert result.returncode != 0
    assert decode_frames(result.stdout)[-1] == {"kind": "error", "condition": "di_invalid_result"}
    assert [e["operation"] for e in events(trace)] == [
        "connect",
        "fixture_preparation_records",
        "cleanup",
        "release",
        "owner_exit",
    ]
    assert len(run(command).records) == 8
