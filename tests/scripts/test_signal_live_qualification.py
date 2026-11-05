from __future__ import annotations

import hashlib
import json
import socket
import stat
import subprocess
import threading
from pathlib import Path

import pytest

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.signal import SignalNativeAuthorityV1
from scripts import run_signal_live_qualification

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "signal" / "native_v1"
ACCOUNT_ACI = "11111111-1111-4111-8111-111111111111"


def _configuration(
    path: Path, executable: Path, *, enabled: bool = True
) -> SignalNativeAuthorityV1:
    configuration = SignalNativeAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-signal-live-synthetic",
        source_instance_id="signal:live-synthetic",
        connector_installation_id="signal-live-synthetic",
        installation_generation=4,
        account_aci=ACCOUNT_ACI,
        account_owner_principal_id="principal:signal-owner",
        account_wide_collection_approved=True,
        bridge_version="0.14.9",
        bridge_executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        unix_socket_path="/run/fyralis-signal-test/signal-cli.sock",
        local_state_directory_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SIGNAL_STATE_DIRECTORY"
        ),
        maximum_events_per_run=10,
    )
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _executable(path: Path) -> Path:
    path.write_bytes(b"synthetic pinned signal-cli executable")
    path.chmod(0o700)
    return path


def _arguments(configuration: Path, executable: Path, output: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--executable",
        str(executable),
        "--output-root",
        str(output),
        "--event-count",
        "2",
        "--acknowledge-unofficial-signal-cli",
        "--acknowledge-linked-device-side-effects",
        "--acknowledge-live-read",
    ]


def _prepare(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:  # type: ignore[no-untyped-def]
    executable = _executable(tmp_path / "signal-cli")
    configuration = tmp_path / "signal.json"
    _configuration(configuration, executable)
    state = tmp_path / "bridge-state"
    state.mkdir(mode=0o700)
    monkeypatch.setenv("FYRALIS_SIGNAL_STATE_DIRECTORY", str(state))
    monkeypatch.setattr(
        run_signal_live_qualification,
        "_socket_boundary",
        lambda configuration: Path(configuration.unix_socket_path),
    )
    monkeypatch.setattr(
        run_signal_live_qualification,
        "_verified_executable",
        lambda path, configuration: path,
    )
    return configuration, executable, tmp_path / "qualification"


def test_runner_captures_through_v3_core_and_replays_without_process_or_socket(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration, executable, output = _prepare(tmp_path, monkeypatch)
    events = (
        (FIXTURES / "incoming_message.json").read_bytes().rstrip(b"\n"),
        (FIXTURES / "reaction.json").read_bytes().rstrip(b"\n"),
    )
    live_calls = 0
    v3_calls = 0
    original = run_signal_live_qualification.custody_and_parse_signal_event_v1

    def live(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal live_calls
        live_calls += 1
        for index, event in enumerate(events, start=1):
            kwargs["on_event"](event, index)

    def through_v3(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal v3_calls
        v3_calls += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(run_signal_live_qualification, "_live_events", live)
    monkeypatch.setattr(
        run_signal_live_qualification, "custody_and_parse_signal_event_v1", through_v3
    )

    assert run_signal_live_qualification.main(_arguments(configuration, executable, output)) == 0
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert live_calls == 1
    assert v3_calls == 2
    assert receipt["capture"]["event_count"] == 2
    assert receipt["capture"]["unique_event_count"] == 2
    assert receipt["privacy"] == {
        "attachment_content_captured": False,
        "attachment_downloads_enabled": False,
        "automatic_read_receipts_enabled": False,
        "protocol_delivery_receipts_may_be_emitted": True,
        "story_reception_enabled": False,
    }
    assert receipt["coverage"]["history_backfill_complete"] is False
    assert receipt["coverage"]["provider_inventory_complete"] is False
    assert receipt["coverage"]["restart_boundary"] == ("daemon_restart_not_resumable_fail_closed")
    assert receipt["claims"] == {
        "canonical_write": False,
        "database_write": False,
        "model_egress": False,
        "production_activation": False,
        "production_qualified": False,
        "signal_content_mutation": False,
        "think_activation": False,
    }
    assert ACCOUNT_ACI not in receipt_bytes.decode()
    assert "provider-free Signal fixture" not in receipt_bytes.decode()
    assert len(tuple((output / "normalized").glob("*.json"))) == 2
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert stat.S_IMODE((output / "capture").stat().st_mode) == 0o700
    assert stat.S_IMODE((output / "qualification-receipt.json").stat().st_mode) == 0o600
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in output.rglob("*.json"))
    assert "credential_logged=false content_logged=false" in capsys.readouterr().out

    def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("provider process/socket path constructed during replay")

    monkeypatch.setattr(run_signal_live_qualification, "_live_events", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_verified_executable", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_socket_boundary", forbidden)
    monkeypatch.delenv("FYRALIS_SIGNAL_STATE_DIRECTORY")
    replay = _arguments(configuration, executable, output)
    replay = [item for item in replay if not item.startswith("--acknowledge-")]
    replay.append("--replay-only")
    assert run_signal_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


@pytest.mark.parametrize(
    ("removed", "expected"),
    [
        ("--acknowledge-unofficial-signal-cli", "unofficial signal-cli"),
        ("--acknowledge-linked-device-side-effects", "side effects"),
        ("--acknowledge-live-read", "live Signal read"),
    ],
)
def test_runner_constructs_no_process_or_socket_without_every_acknowledgement(
    tmp_path: Path, monkeypatch, capsys, removed: str, expected: str
) -> None:
    configuration, executable, output = _prepare(tmp_path, monkeypatch)
    constructions = 0

    def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal constructions
        constructions += 1
        raise AssertionError("live boundary must not be constructed")

    monkeypatch.setattr(run_signal_live_qualification, "_live_events", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_state_directory", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_socket_boundary", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_verified_executable", forbidden)
    command = _arguments(configuration, executable, output)
    command.remove(removed)
    assert run_signal_live_qualification.main(command) == 1
    assert constructions == 0
    assert expected in capsys.readouterr().err


def test_runner_constructs_no_process_or_socket_for_disabled_or_unprotected_inputs(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    executable = _executable(tmp_path / "signal-cli")
    configuration = tmp_path / "signal.json"
    _configuration(configuration, executable, enabled=False)
    state = tmp_path / "bridge-state"
    state.mkdir(mode=0o700)
    monkeypatch.setenv("FYRALIS_SIGNAL_STATE_DIRECTORY", str(state))
    constructions = 0

    def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal constructions
        constructions += 1
        raise AssertionError("live boundary must not be constructed")

    monkeypatch.setattr(run_signal_live_qualification, "_live_events", forbidden)
    command = _arguments(configuration, executable, tmp_path / "disabled")
    assert run_signal_live_qualification.main(command) == 1
    assert constructions == 0
    assert "disabled" in capsys.readouterr().err

    _configuration(configuration, executable)
    configuration.chmod(0o644)
    assert run_signal_live_qualification.main(command) == 1
    assert constructions == 0
    assert "mode 0600" in capsys.readouterr().err

    configuration.chmod(0o600)
    state.chmod(0o755)
    assert run_signal_live_qualification.main(command) == 1
    assert constructions == 0
    assert "mode 0700" in capsys.readouterr().err


def test_runner_rejects_configuration_inside_repository_before_live_construction(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir(mode=0o700)
    executable = _executable(tmp_path / "signal-cli")
    configuration = repository / "signal.json"
    _configuration(configuration, executable)
    monkeypatch.setattr(run_signal_live_qualification, "_REPOSITORY_ROOT", repository.resolve())
    constructions = 0

    def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal constructions
        constructions += 1
        raise AssertionError("live boundary must not be constructed")

    monkeypatch.setattr(run_signal_live_qualification, "_state_directory", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_socket_boundary", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_verified_executable", forbidden)
    monkeypatch.setattr(run_signal_live_qualification, "_live_events", forbidden)

    assert (
        run_signal_live_qualification.main(
            _arguments(configuration, executable, tmp_path / "qualification")
        )
        == 1
    )
    assert constructions == 0
    assert "outside the repository" in capsys.readouterr().err


def test_executable_digest_is_rejected_before_any_version_process(
    tmp_path: Path, monkeypatch
) -> None:
    executable = _executable(tmp_path / "signal-cli")
    configuration_path = tmp_path / "signal.json"
    configuration = _configuration(configuration_path, executable).model_copy(
        update={"bridge_executable_sha256": "f" * 64}
    )
    called = False

    def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal called
        called = True
        raise AssertionError("version process must not run for a mismatched digest")

    monkeypatch.setattr(run_signal_live_qualification.subprocess, "run", forbidden)
    with pytest.raises(ValueError, match="digest"):
        run_signal_live_qualification._verified_executable(executable, configuration)
    assert not called


def test_executable_reported_version_must_match_the_digest_bound_authority(
    tmp_path: Path, monkeypatch
) -> None:
    executable = _executable(tmp_path / "signal-cli")
    configuration_path = tmp_path / "signal.json"
    configuration = _configuration(configuration_path, executable)

    monkeypatch.setattr(
        run_signal_live_qualification.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=(str(executable), "--version"),
            returncode=0,
            stdout="signal-cli 0.14.8\n",
            stderr="",
        ),
    )
    with pytest.raises(ValueError, match="version"):
        run_signal_live_qualification._verified_executable(executable, configuration)

    monkeypatch.setattr(
        run_signal_live_qualification.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=(str(executable), "--version"),
            returncode=0,
            stdout="signal-cli 0.14.9\n",
            stderr="",
        ),
    )
    assert run_signal_live_qualification._verified_executable(executable, configuration) == (
        executable
    )


def test_daemon_command_disables_downloads_and_does_not_enable_read_receipts(
    tmp_path: Path,
) -> None:
    executable = _executable(tmp_path / "signal-cli")
    configuration_path = tmp_path / "signal.json"
    configuration = _configuration(configuration_path, executable)
    command = run_signal_live_qualification._daemon_command(
        configuration,
        executable=executable,
        state_directory=tmp_path / "state",
        socket_path=Path(configuration.unix_socket_path),
    )
    assert "--receive-mode" in command
    assert command[command.index("--receive-mode") + 1] == "manual"
    assert {
        "--ignore-attachments",
        "--ignore-avatars",
        "--ignore-stickers",
        "--ignore-stories",
        "--no-receive-stdout",
        "--scrub-log",
    } <= set(command)
    assert "--send-read-receipts" not in command


def test_supervisor_requires_private_socket_readiness_and_streams_exact_notification(
    tmp_path: Path, monkeypatch
) -> None:
    executable = _executable(tmp_path / "signal-cli")
    configuration_path = tmp_path / "signal.json"
    configuration = _configuration(configuration_path, executable)
    socket_path = tmp_path / "signal-cli.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(socket_path))
    socket_path.chmod(0o600)
    listener.listen(2)
    event = (FIXTURES / "incoming_message.json").read_bytes().rstrip(b"\n")
    received_request: list[dict[str, object]] = []

    def serve() -> None:
        probe, _ = listener.accept()
        probe.close()
        connection, _ = listener.accept()
        with connection.makefile("rwb", buffering=0) as stream:
            received_request.append(json.loads(stream.readline()))
            stream.write(
                b'{"id":"fyralis-signal-qualification-subscription","jsonrpc":"2.0","result":0}\n'
            )
            stream.write(event + b"\n")
        connection.close()
        listener.close()

    server = threading.Thread(target=serve, daemon=True)
    server.start()

    class _Process:
        stopped = False

        def poll(self):  # type: ignore[no-untyped-def]
            return 0 if self.stopped else None

        def terminate(self) -> None:
            self.stopped = True

        def wait(self, timeout: int):  # type: ignore[no-untyped-def]
            return 0

        def kill(self) -> None:
            self.stopped = True

    process = _Process()
    monkeypatch.setattr(
        run_signal_live_qualification.subprocess,
        "Popen",
        lambda *args, **kwargs: process,
    )
    daemon = run_signal_live_qualification._SignalCliDaemon(
        configuration,
        executable=executable,
        state_directory=tmp_path / "state",
        socket_path=socket_path,
        startup_timeout_seconds=1,
    )
    captured: list[bytes] = []
    try:
        client = daemon.client(timeout_seconds=1, maximum_event_bytes=1_048_576)
        try:
            client.receive(
                ACCOUNT_ACI,
                1,
                on_event=lambda raw, index: captured.append(raw),
            )
        finally:
            client.close()
    finally:
        daemon.close()
    server.join(timeout=1)

    assert not server.is_alive()
    assert captured == [event]
    assert received_request == [
        {
            "id": "fyralis-signal-qualification-subscription",
            "jsonrpc": "2.0",
            "method": "subscribeReceive",
            "params": {"account": ACCOUNT_ACI},
        }
    ]
    assert process.stopped


def test_runner_fails_closed_instead_of_resuming_unsealed_daemon_memory(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    configuration, executable, output = _prepare(tmp_path, monkeypatch)
    event = (FIXTURES / "incoming_message.json").read_bytes().rstrip(b"\n")
    original = run_signal_live_qualification.custody_and_parse_signal_event_v1

    def malformed_after_external_custody(*args, **kwargs):  # type: ignore[no-untyped-def]
        original(*args, **kwargs)
        raise ValueError("synthetic post-custody interruption")

    def interrupted_live(*args, **kwargs):  # type: ignore[no-untyped-def]
        kwargs["on_event"](event, 1)

    monkeypatch.setattr(run_signal_live_qualification, "_live_events", interrupted_live)
    monkeypatch.setattr(
        run_signal_live_qualification,
        "custody_and_parse_signal_event_v1",
        malformed_after_external_custody,
    )
    assert run_signal_live_qualification.main(_arguments(configuration, executable, output)) == 1
    assert "synthetic post-custody interruption" in capsys.readouterr().err

    calls = 0

    def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        raise AssertionError("daemon must not restart over an unsealed capture")

    monkeypatch.setattr(run_signal_live_qualification, "_live_events", forbidden)
    assert run_signal_live_qualification.main(_arguments(configuration, executable, output)) == 1
    assert calls == 0
    assert "cannot resume" in capsys.readouterr().err
