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
    artifact = Path(
        os.environ.get(
            "FYRALIS_DI_TEST_ARTIFACT",
            str(ROOT / "services/sap-b1-di-helper/bin/Debug/net10.0/SapB1DiHelper.dll"),
        )
    )
    assert executable.is_file() and artifact.is_file(), (
        "Build the pinned helper before this explicit test target"
    )
    return DiApiHelperCommand(
        (str(executable), str(artifact), "--fake", str(FIXTURE)),
        str(artifact),
        hashlib.sha256(artifact.read_bytes()).hexdigest(),
        hashlib.sha256(executable.read_bytes()).hexdigest(),
        hashlib.sha256(artifact.with_suffix(".runtimeconfig.json").read_bytes()).hexdigest(),
        hashlib.sha256(artifact.with_suffix(".deps.json").read_bytes()).hexdigest(),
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
        ("iterator_steps", 160),
        ("key_property_reads", 160),
        ("selected_keys", 32),
        ("lookup_steps", 1024),
        ("lookup_key_property_reads", 1024),
        ("projection_serializations", 32),
        ("release", 5),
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


def test_denied_authority_precedes_file_pin_reads_and_child(helper, monkeypatch):
    import fyralis.connectors.sap_b1.di_api as reader

    calls = []
    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", lambda _: calls.append("file"))
        patch.setattr(reader.subprocess, "Popen", lambda *a, **k: calls.append("child"))

        def deny():
            raise PermissionError("authority-withdrawn")

        with pytest.raises(PermissionError, match="authority-withdrawn"):
            read_di_api_page(
                di_config(),
                "",
                lambda _: calls.append("secret"),
                check_authority=deny,
                helper_command=helper,
            )
        assert calls == []
    assert len(read(helper).records) == 8


@pytest.mark.parametrize("field", ["runtimeconfig_sha256", "deps_sha256"])
def test_managed_support_file_pin_failure_before_secret_or_child(helper, monkeypatch, field):
    import fyralis.connectors.sap_b1.di_api as reader

    calls = []
    with monkeypatch.context() as patch:
        patch.setattr(reader.subprocess, "Popen", lambda *a, **k: calls.append("child"))
        with pytest.raises(SapB1Failure, match="di_helper_pin_mismatch"):
            read_di_api_page(
                di_config(),
                "",
                lambda _: calls.append("secret"),
                check_authority=lambda: None,
                helper_command=replace(helper, **{field: "0" * 64}),
            )
        assert calls == []
    assert len(read(helper).records) == 8


def test_consistency_profile_is_bound_to_helper_backend(helper):
    with pytest.raises(SapB1Failure, match="di_profile_mismatch"):
        read(helper, di_config(consistency="owner_stable_extract"))
    com = replace(helper, argv=(*helper.argv[:2], "--com"))
    with pytest.raises(SapB1Failure, match="di_profile_mismatch"):
        read(com)
    assert len(read(helper).records) == 8


def test_child_environment_excludes_hooks_additional_deps_and_central_secrets(helper, monkeypatch):
    import fyralis.connectors.sap_b1.di_api as reader

    actual = reader.subprocess.Popen
    observed = []
    for name in (
        "DOTNET_STARTUP_HOOKS",
        "DOTNET_ADDITIONAL_DEPS",
        "DOTNET_SHARED_STORE",
        "CORECLR_PROFILER_PATH",
        "FYRALIS_CENTRAL_PASSWORD",
    ):
        monkeypatch.setenv(name, "vendor-secret-marker-invalid-injection")

    def spawn(*args, **kwargs):
        observed.append(kwargs["env"])
        return actual(*args, **kwargs)

    monkeypatch.setattr(reader.subprocess, "Popen", spawn)
    assert len(read(helper).records) == 8
    assert len(observed) == 1
    assert set(observed[0]) <= {
        "DOTNET_CLI_TELEMETRY_OPTOUT",
        "DOTNET_MULTILEVEL_LOOKUP",
        "DOTNET_EnableDiagnostics",
        "SYSTEMROOT",
    }
    assert "vendor-secret-marker" not in json.dumps(observed)


def test_permission_error_midphase_preserved_and_cleanup_fresh(helper, tmp_path):
    trace = tmp_path / "permission.jsonl"
    calls = 0

    def check():
        nonlocal calls
        calls += 1
        if calls >= 7:
            raise PermissionError("authority-withdrawn")

    with pytest.raises(PermissionError, match="authority-withdrawn"):
        read(replace(helper, argv=(*helper.argv, "--trace", str(trace))), check=check)
    assert calls == 8
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    assert sum(e["operation"] == "read" for e in events) == 1
    assert sum(e["operation"] == "cleanup" for e in events) == 1
    assert len({e["thread"] for e in events}) == 1
    assert len(read(helper).records) == 8


def _wire_request():
    # Independently authored protocol fields, no reader request encoder under test.
    return dict(
        protocol="sap-b1-di-helper-v1",
        command="readItems",
        company="DI_FIXTURE_ALPHA",
        server="fixture.invalid",
        sldServer="sld.invalid",
        sldPort=40000,
        dbServerType="dst_MSSQL2019",
        after=None,
        user="fixture-user",
        password="fixture-password",
        bitness=64,
        sdkVersion="fake-offline",
        b1Patch="fake-offline",
        windowsVersion="fake-offline",
    )


def _send(stream, value):
    import struct

    raw = json.dumps(value, separators=(",", ":")).encode()
    stream.write(struct.pack(">I", len(raw)) + raw)
    stream.flush()


def _receive(stream):
    import struct

    header = stream.read(4)
    assert len(header) == 4
    size = struct.unpack(">I", header)[0]
    assert size <= 65536
    return json.loads(stream.read(size))


def test_ready_does_not_open_provider_fixture_then_connect_is_classified(helper, tmp_path):
    import subprocess

    missing = tmp_path / "does-not-exist.json"
    process = subprocess.Popen(
        (*helper.argv[:2], "--fake", str(missing)),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        _send(process.stdin, _wire_request())
        assert _receive(process.stdout) == dict(kind="ready")
        _send(process.stdin, dict(permit="connect", sequence=0))
        assert _receive(process.stdout) == dict(kind="error", condition="di_connect_failed")
        _send(process.stdin, dict(permit="cleanup", sequence=1))
        assert _receive(process.stdout) == dict(kind="ok", phase="cleanup")
        assert process.wait(timeout=3) == 0
        assert process.stderr.read() == b""
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=3)
    assert len(read(helper).records) == 8


def test_connected_ipc_eof_cleans_once_on_owner_thread(helper, tmp_path):
    import subprocess

    trace = tmp_path / "eof.jsonl"
    process = subprocess.Popen(
        (*helper.argv, "--trace", str(trace)),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        _send(process.stdin, _wire_request())
        assert _receive(process.stdout) == dict(kind="ready")
        _send(process.stdin, dict(permit="connect", sequence=0))
        assert _receive(process.stdout) == dict(kind="ok", phase="connect")
        process.stdin.close()
        assert process.wait(timeout=3) != 0
        assert process.stderr.read() == b""
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=3)
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    assert [e["operation"] for e in events].count("cleanup") == 1
    assert [e["operation"] for e in events].count("release") == 1
    assert len({e["thread"] for e in events}) == 1


def test_stderr_8193rd_byte_is_detected_promptly():
    import subprocess
    import sys

    from fyralis.connectors.sap_b1.di_api import _Pipe

    child = subprocess.Popen(
        (sys.executable, "-c", 'import os,time;os.write(2,b"x"*8193);time.sleep(3)'),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pipe = _Pipe(child)
    start = time.monotonic()
    try:
        with pytest.raises(SapB1Failure, match="di_protocol_failed"):
            pipe.receive(start + 1)
        assert pipe.stderr_overflow.is_set() and time.monotonic() - start < 1
    finally:
        child.kill()
        child.wait(timeout=2)
        pipe.outgoing.put_nowait(None)
        for stream in (child.stdin, child.stdout, child.stderr):
            stream.close()
        for thread in pipe.threads:
            thread.join(0.1)


def test_independent_watchdog_terminates_hung_owner_after_lost_ipc(helper):
    import subprocess

    child = subprocess.Popen(
        (*helper.argv, "--fault", "hang_read"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    start = time.monotonic()
    try:
        _send(child.stdin, _wire_request())
        assert _receive(child.stdout) == dict(kind="ready")
        for sequence, phase in enumerate(("connect", "identity", "enumerate")):
            _send(child.stdin, dict(permit=phase, sequence=sequence))
            response = _receive(child.stdout)
            assert response["kind"] == "ok" and response["phase"] == phase
        _send(child.stdin, dict(permit="read", sequence=3, index=0))
        child.stdin.close()
        assert child.wait(timeout=31) == 124
        assert 26 <= time.monotonic() - start < 31
        assert child.stderr.read() == b""
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=3)


def test_unreaped_child_never_blocks_on_buffered_stream_close(helper, monkeypatch):
    import queue
    import subprocess

    import fyralis.connectors.sap_b1.di_api as reader

    calls = []

    class BlockedStream:
        def close(self):
            calls.append("closed-buffered-stream")
            raise AssertionError("closing this stream could block on its reader lock")

    class UnreapedProcess:
        stdin = stdout = stderr = BlockedStream()

        def poll(self):
            return None

        def kill(self):
            calls.append("kill")

        def wait(self, timeout):
            calls.append(("wait", timeout))
            raise subprocess.TimeoutExpired("pinned-helper", timeout)

    class ControlledPipe:
        outgoing = queue.Queue(maxsize=1)
        threads = ()

        def __init__(self, _):
            self.responses = iter(
                [
                    dict(kind="ready"),
                    dict(kind="error", condition="di_connect_failed"),
                    dict(kind="ok", phase="cleanup"),
                ]
            )

        def send(self, _):
            pass

        def receive(self, _):
            return next(self.responses)

    with monkeypatch.context() as patch:
        patch.setattr(reader.subprocess, "Popen", lambda *a, **k: UnreapedProcess())
        patch.setattr(reader, "_Pipe", ControlledPipe)
        start = time.monotonic()
        with pytest.raises(SapB1Failure, match="di_connect_failed"):
            read(helper)
        assert time.monotonic() - start < 0.5
    assert calls[0] == "kill" and len(calls) == 2
    assert calls[1][0] == "wait" and 0 < calls[1][1] <= 2
    assert len(read(helper).records) == 8


def test_unimplemented_com_refused_before_credentials_or_child_then_fake_succeeds(
    helper, monkeypatch
):
    import fyralis.connectors.sap_b1.di_api as reader

    calls = []
    com = replace(helper, argv=(*helper.argv[:2], "--com"))
    with monkeypatch.context() as patch:
        patch.setattr(reader.subprocess, "Popen", lambda *a, **k: calls.append("child"))
        with pytest.raises(SapB1Failure) as failure:
            read_di_api_page(
                di_config(consistency="owner_stable_extract"),
                "",
                lambda _: calls.append("credentials"),
                check_authority=lambda: calls.append("authority"),
                helper_command=com,
            )
        assert failure.value.kind == "di_profile_unsupported"
        assert calls == ["authority"]
    assert len(read(helper).records) == 8


@pytest.mark.parametrize("mutation", ["extra", "missing", "duplicate"])
def test_explicit_projection_preserves_strict_provider_field_set(helper, tmp_path, mutation):
    original = FIXTURE.read_text()
    if mutation == "extra":
        raw = original.replace(
            '"ItemName": null,', '"ItemName": null, "UnexpectedField": "must-not-drop",', 1
        )
    elif mutation == "missing":
        raw = original.replace('"ItemName": null,', "", 1)
    else:
        raw = original.replace(
            '"ItemName": null,', '"ItemName": null, "ItemName": "must-not-hide-duplicate",', 1
        )
    assert raw != original
    changed = tmp_path / "provider-drift.json"
    changed.write_text(raw)
    command = replace(helper, argv=(*helper.argv[:3], str(changed)))
    with pytest.raises(SapB1Failure) as failure:
        read(command)
    assert failure.value.kind == "di_invalid_result"
    assert len(read(helper).records) == 8


def test_huge_exponent_is_a_fixed_protocol_failure_with_cleanup_and_corrected_fake(
    helper, tmp_path
):
    original = FIXTURE.read_text()
    raw = original.replace(
        "12345678901234567890.123456789012345678", "1e999999999999999999999999999999", 1
    )
    assert raw != original and len(json.loads(raw, parse_float=str)["records"]) == 32
    changed = tmp_path / "huge-exponent.json"
    changed.write_text(raw)
    trace = tmp_path / "huge-exponent-trace.jsonl"
    command = replace(helper, argv=(*helper.argv[:3], str(changed), "--trace", str(trace)))
    with pytest.raises(SapB1Failure) as failure:
        read(command)
    assert failure.value.kind == "di_protocol_failed"
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    counts = {
        operation: sum(e["count"] for e in events if e["operation"] == operation)
        for operation in (
            "connect",
            "identity",
            "enumerate",
            "read",
            "cleanup",
            "release",
            "owner_exit",
        )
    }
    assert counts == dict(
        connect=1, identity=1, enumerate=1, read=5, cleanup=1, release=1, owner_exit=1
    )
    corrected = read(helper)
    assert len(corrected.records) == 8 and corrected.physical_contacts == 12
    assert not corrected.session_cleanup_required


def test_decimal_decoder_reclassifies_extreme_exponent_as_value_error():
    from fyralis.connectors.sap_b1.di_api import _decode

    with pytest.raises(ValueError, match="invalid protocol number"):
        _decode(b'{"AvgPrice":1e999999999999999999999999999999}')


@pytest.mark.parametrize("loss", ["eof", "unsent"])
def test_legacy_validated_candidate_survives_cleanup_transport_loss(helper, monkeypatch, loss):
    import signal

    from fyralis.connectors.sap_b1 import di_api as reader
    from fyralis.connectors.sap_b1.extraction import decode_extraction

    original = reader._Pipe.send
    children = []

    def interrupted(pipe, value):
        if value.get("permit") == "cleanup":
            children.append(pipe.process)
            if loss == "eof":
                os.kill(pipe.process.pid, signal.SIGSTOP)
                original(pipe, value)
            pipe.process.kill()
            pipe.process.wait(timeout=2)
            if loss == "unsent":
                raise BrokenPipeError("local unsent cleanup")
            return
        original(pipe, value)

    with monkeypatch.context() as patch:
        patch.setattr(reader._Pipe, "send", interrupted)
        page = read(helper)
    assert page.session_cleanup_required and len(page.records) == 8
    assert page.logout_contacts == (0 if loss == "unsent" else 1)
    assert len(children) == 1 and children[0].poll() is not None
    with monkeypatch.context() as patch:
        patch.setattr(reader.subprocess, "Popen", lambda *a, **kw: pytest.fail("source reread"))
        recovered = decode_extraction(di_config(), page.raw_response, expected_cursor_before="")
        assert recovered.raw_digest == page.raw_digest


def test_legacy_cleanup_authority_denial_returns_no_candidate(helper):
    calls = 0

    def authority():
        nonlocal calls
        calls += 1
        if calls == 14:
            raise PermissionError("cleanup authority revoked")

    with pytest.raises(PermissionError, match="cleanup authority revoked"):
        read(helper, check=authority)
    assert calls == 14


@pytest.mark.parametrize("defect", ["json", "truncated", "unexpected", "trailing", "stderr"])
def test_legacy_cleanup_transport_recovery_rejects_invalid_output(helper, monkeypatch, defect):
    from fyralis.connectors.sap_b1 import di_api as reader

    original = reader._Pipe.send

    def injected(pipe, value):
        if value.get("permit") != "cleanup":
            return original(pipe, value)
        pipe.process.kill()
        pipe.process.wait(timeout=2)
        for thread in pipe.threads[:2]:
            thread.join(1)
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
        patch.setattr(reader._Pipe, "send", injected)
        with pytest.raises(SapB1Failure, match="di_protocol_failed"):
            read(helper)


@pytest.mark.parametrize(
    "output", [b"\x00\x00\x00", b"\x00\x00\x00\x03x", b"\x00\x01\x00\x01", b"\x00\x00\x00\x01{"]
)
def test_actual_pipe_malformed_bytes_are_never_transport_loss(output):
    import subprocess
    import sys

    from fyralis.connectors.sap_b1.di_api import _Pipe

    child = subprocess.Popen(
        (sys.executable, "-c", "import os;os.write(1," + repr(output) + ")"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pipe = _Pipe(child)
    try:
        with pytest.raises(SapB1Failure, match="di_protocol_failed"):
            pipe.receive(time.monotonic() + 2)
    finally:
        child.wait(timeout=2)
        pipe.outgoing.put_nowait(None)
        for thread in pipe.threads:
            thread.join(0.2)
        for stream in (child.stdin, child.stdout, child.stderr):
            stream.close()
