from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from pydantic import ValidationError

from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyError,
    TrialCaptureAuthorityV1,
    TrialCustodyError,
    TrialFileCustody,
)
from fyralis.connectors.signal import (
    SignalNativeAuthorityV1,
    SignalNativeError,
    SignalNativeMalformedEvent,
    SignalNativeObservationV1,
    custody_and_parse_signal_event_v1,
    parse_signal_cli_event_v1,
    signal_coverage_receipt_v1,
)

_SOURCE = "signal"
_RESOURCE = "receive-stream"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_VERSION = re.compile(r"(?:^|\s)signal-cli\s+(0\.14\.[0-9]+)(?:\s|$)")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one bounded, unofficial Signal linked-device qualification"
    )
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--event-count", type=int, required=True)
    parser.add_argument("--startup-timeout-seconds", type=int, default=30)
    parser.add_argument("--event-timeout-seconds", type=int, default=60)
    parser.add_argument("--acknowledge-unofficial-signal-cli", action="store_true")
    parser.add_argument("--acknowledge-linked-device-side-effects", action="store_true")
    parser.add_argument("--acknowledge-live-read", action="store_true")
    parser.add_argument("--replay-only", action="store_true")
    return parser


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _protected_file(path: Path, label: str) -> tuple[Path, bytes]:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is unavailable")
    resolved = path.resolve()
    if stat.S_IMODE(resolved.stat().st_mode) != 0o600:
        raise ValueError(f"{label} must use mode 0600")
    return resolved, resolved.read_bytes()


def _protected_external_directory(path: Path, label: str, *, create: bool) -> Path:
    if path.is_symlink():
        raise ValueError(f"{label} cannot be a symlink")
    resolved = path.resolve()
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError(f"{label} must be outside the repository")
    if create:
        resolved.mkdir(parents=True, exist_ok=True)
        resolved.chmod(0o700)
    if not resolved.is_dir() or stat.S_IMODE(resolved.stat().st_mode) != 0o700:
        raise ValueError(f"{label} must use mode 0700")
    return resolved


def _configuration(path: Path) -> tuple[SignalNativeAuthorityV1, bytes, Path]:
    resolved, raw = _protected_file(path, "Signal configuration")
    if resolved == _REPOSITORY_ROOT or _REPOSITORY_ROOT in resolved.parents:
        raise ValueError("Signal configuration must be outside the repository")
    try:
        configuration = SignalNativeAuthorityV1.model_validate_json(raw, strict=True)
    except ValidationError as error:
        raise ValueError("Signal configuration is malformed") from error
    if not configuration.enabled:
        raise ValueError("Signal configuration is disabled")
    if int(configuration.bridge_version.rsplit(".", 1)[1]) < 6:
        raise ValueError("Signal qualification requires signal-cli 0.14.6+ for ACI selection")
    reference = configuration.local_state_directory_reference.variable_name
    if not reference.startswith("FYRALIS_SIGNAL_"):
        raise ValueError("Signal state reference is outside the allowed namespace")
    return configuration, raw, resolved


def _state_directory(configuration: SignalNativeAuthorityV1) -> Path:
    reference = configuration.local_state_directory_reference.variable_name
    value = os.environ.get(reference)
    if not value:
        raise ValueError("Signal bridge-state reference is unavailable")
    return _protected_external_directory(Path(value), "Signal bridge-state directory", create=False)


def _socket_boundary(configuration: SignalNativeAuthorityV1) -> Path:
    path = Path(configuration.unix_socket_path)
    if path.is_symlink() or path.exists():
        raise ValueError("Signal Unix socket path must be absent before daemon startup")
    parent = path.parent.resolve()
    if not parent.is_dir() or stat.S_IMODE(parent.stat().st_mode) != 0o700:
        raise ValueError("Signal Unix socket parent must use mode 0700")
    return path


def _write_once(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError("Signal qualification artifact contains different bytes")
        path.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _verified_executable(path: Path, configuration: SignalNativeAuthorityV1) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Signal bridge executable is unavailable")
    resolved = path.resolve()
    if not os.access(resolved, os.X_OK):
        raise ValueError("Signal bridge executable is not executable")
    digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
    if digest != configuration.bridge_executable_sha256:
        raise ValueError("Signal bridge executable digest does not match configuration")
    try:
        result = subprocess.run(
            (str(resolved), "--version"),
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
            env=_child_environment(),
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("Signal bridge version check failed safely") from error
    match = _VERSION.search(result.stdout.strip())
    if result.returncode != 0 or match is None or match.group(1) != configuration.bridge_version:
        raise ValueError("Signal bridge version does not match configuration")
    return resolved


def _child_environment() -> dict[str, str]:
    allowed = ("JAVA_HOME", "LANG", "LC_ALL", "PATH", "TZ")
    return {name: os.environ[name] for name in allowed if name in os.environ}


def _daemon_command(
    configuration: SignalNativeAuthorityV1,
    *,
    executable: Path,
    state_directory: Path,
    socket_path: Path,
) -> tuple[str, ...]:
    return (
        str(executable),
        "--scrub-log",
        "--config",
        str(state_directory),
        "-a",
        configuration.account_aci,
        "daemon",
        "--socket",
        str(socket_path),
        "--receive-mode",
        "manual",
        "--ignore-attachments",
        "--ignore-avatars",
        "--ignore-stickers",
        "--ignore-stories",
        "--no-receive-stdout",
    )


class _SignalCliDaemon:
    def __init__(
        self,
        configuration: SignalNativeAuthorityV1,
        *,
        executable: Path,
        state_directory: Path,
        socket_path: Path,
        startup_timeout_seconds: int,
    ) -> None:
        command = _daemon_command(
            configuration,
            executable=executable,
            state_directory=state_directory,
            socket_path=socket_path,
        )
        if "--send-read-receipts" in command:
            raise ValueError("Signal daemon must not enable automatic read receipts")
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=_child_environment(),
                start_new_session=True,
            )
        except OSError as error:
            raise ValueError("Signal daemon failed to start safely") from error
        self._socket_path = socket_path
        try:
            self._wait_ready(startup_timeout_seconds)
        except Exception:
            self.close()
            raise

    def _wait_ready(self, timeout_seconds: int) -> None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise ValueError("Signal daemon stopped before readiness")
            try:
                metadata = self._socket_path.stat()
                if not stat.S_ISSOCK(metadata.st_mode):
                    raise ValueError("Signal daemon path is not a Unix socket")
                if stat.S_IMODE(metadata.st_mode) != 0o600:
                    raise ValueError("Signal Unix socket must use mode 0600")
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                    probe.settimeout(0.25)
                    probe.connect(str(self._socket_path))
                return
            except FileNotFoundError:
                pass
            except (ConnectionError, TimeoutError, OSError):
                pass
            time.sleep(0.05)
        raise ValueError("Signal daemon readiness timed out")

    def client(self, *, timeout_seconds: int, maximum_event_bytes: int) -> _SignalSocketClient:
        return _SignalSocketClient(
            self._socket_path,
            timeout_seconds=timeout_seconds,
            maximum_event_bytes=maximum_event_bytes,
        )

    def close(self) -> None:
        process = getattr(self, "_process", None)
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


class _SignalSocketClient:
    def __init__(self, path: Path, *, timeout_seconds: int, maximum_event_bytes: int) -> None:
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.settimeout(timeout_seconds)
        try:
            self._socket.connect(str(path))
        except OSError as error:
            self._socket.close()
            raise ValueError("Signal Unix socket connection failed safely") from error
        self._stream: socket.SocketIO = self._socket.makefile("rwb", buffering=0)
        self._maximum_event_bytes = maximum_event_bytes

    def receive(
        self,
        account_aci: str,
        count: int,
        *,
        on_event: Callable[[bytes, int], None],
    ) -> None:
        request = _canonical_bytes(
            {
                "id": "fyralis-signal-qualification-subscription",
                "jsonrpc": "2.0",
                "method": "subscribeReceive",
                "params": {"account": account_aci},
            }
        )
        self._stream.write(request)
        event_count = 0
        subscribed = False
        while event_count < count:
            raw = self._stream.readline(self._maximum_event_bytes + 2)
            if not raw:
                raise ValueError("Signal daemon closed the receive subscription")
            if len(raw) > self._maximum_event_bytes + 1 or not raw.endswith(b"\n"):
                raise ValueError("Signal daemon response exceeded the configured boundary")
            raw = raw[:-1]
            if subscribed:
                event_count += 1
                on_event(raw, event_count)
                continue
            try:
                value = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError("Signal daemon returned malformed JSON") from error
            if not isinstance(value, dict):
                raise ValueError("Signal daemon returned a non-object JSON-RPC value")
            if value.get("id") != "fyralis-signal-qualification-subscription" or not isinstance(
                value.get("result"), int
            ):
                raise ValueError("Signal receive subscription acknowledgement is malformed")
            subscribed = True

    def close(self) -> None:
        self._stream.close()
        self._socket.close()


def _live_events(
    configuration: SignalNativeAuthorityV1,
    *,
    executable: Path,
    state_directory: Path,
    socket_path: Path,
    count: int,
    startup_timeout_seconds: int,
    event_timeout_seconds: int,
    on_event: Callable[[bytes, int], None],
) -> None:
    daemon = _SignalCliDaemon(
        configuration,
        executable=executable,
        state_directory=state_directory,
        socket_path=socket_path,
        startup_timeout_seconds=startup_timeout_seconds,
    )
    try:
        client = daemon.client(
            timeout_seconds=event_timeout_seconds,
            maximum_event_bytes=configuration.maximum_event_bytes,
        )
        try:
            client.receive(configuration.account_aci, count, on_event=on_event)
        finally:
            client.close()
    finally:
        daemon.close()


def _fail_closed_unsealed(custody: TrialFileCustody) -> None:
    checkpoint = custody.checkpoint(_SOURCE, _RESOURCE)
    if checkpoint.sequence and not custody.is_sealed():
        raise ValueError(
            "Signal capture is unsealed and cannot resume across the daemon-memory boundary; "
            "preserve it and use a new output root"
        )


def _custody_live_event(
    custody: TrialFileCustody,
    configuration: SignalNativeAuthorityV1,
    raw: bytes,
    *,
    index: int,
    total: int,
    objects: InMemoryRawObjectStore,
    broker: InMemoryRawBroker,
) -> SignalNativeObservationV1:
    cursor_before = None if index == 1 else f"capture-position:{index - 1}"
    cursor_after = None if index == total else f"capture-position:{index}"
    custody.commit_page(
        source_type=_SOURCE,
        resource_id=_RESOURCE,
        cursor_before=cursor_before,
        cursor_after=cursor_after,
        complete=index == total,
        raw_response=raw,
    )
    custodied = custody_and_parse_signal_event_v1(
        configuration,
        raw,
        captured_at=datetime.now(tz=UTC),
        objects=objects,
        broker=broker,
        current_authority=lambda: configuration,
    )
    return custodied.observation


def _replay(
    custody: TrialFileCustody, configuration: SignalNativeAuthorityV1
) -> tuple[SignalNativeObservationV1, ...]:
    observations = tuple(
        parse_signal_cli_event_v1(configuration, raw)
        for _, raw in custody.read_resource_pages(_SOURCE, _RESOURCE)
    )
    if not observations:
        raise ValueError("Signal replay contains no receive events")
    return observations


def _normalized(
    observations: tuple[SignalNativeObservationV1, ...], output: Path
) -> tuple[str, ...]:
    digests: list[str] = []
    for observation in observations:
        raw = _canonical_bytes(observation.model_dump(mode="json"))
        digest = hashlib.sha256(raw).hexdigest()
        _write_once(output / "normalized" / f"{digest}.json", raw)
        digests.append(digest)
    stored = {path.stem for path in (output / "normalized").glob("*.json")}
    if stored != set(digests):
        raise ValueError("Signal normalized directory contains unexpected artifacts")
    return tuple(sorted(digests))


def _receipt(
    configuration: SignalNativeAuthorityV1,
    *,
    observations: tuple[SignalNativeObservationV1, ...],
    normalized_digests: tuple[str, ...],
    capture_digest: str,
) -> dict[str, object]:
    observed_at = datetime.fromtimestamp(
        max(item.envelope_timestamp for item in observations) / 1000,
        tz=UTC,
    )
    coverage = signal_coverage_receipt_v1(configuration, observations, observed_at=observed_at)
    return {
        "schema_version": "signal-live-qualification-v1",
        "authority": {
            "account_aci_digest": hashlib.sha256(configuration.account_aci.encode()).hexdigest(),
            "authority_digest": configuration.authority_digest,
            "bridge_kind": configuration.bridge_kind,
            "bridge_version": configuration.bridge_version,
            "installation_generation": configuration.installation_generation,
        },
        "capture": {
            "capture_digest": capture_digest,
            "event_count": coverage.event_count,
            "event_digests": list(coverage.exact_event_digests),
            "event_kinds": [str(item) for item in coverage.event_kinds],
            "normalized_digests": list(normalized_digests),
            "replayed_event_count": coverage.replayed_event_count,
            "unique_event_count": coverage.unique_event_count,
        },
        "privacy": {
            "attachment_content_captured": False,
            "attachment_downloads_enabled": False,
            "automatic_read_receipts_enabled": False,
            "protocol_delivery_receipts_may_be_emitted": True,
            "story_reception_enabled": False,
        },
        "coverage": {
            "acquisition_scope": coverage.acquisition_scope,
            "bridge_officially_supported_by_signal": False,
            "contact_profile_inventory_complete": False,
            "deletion_complete": False,
            "group_membership_inventory_complete": False,
            "history_backfill_complete": False,
            "provider_inventory_complete": False,
            "restart_boundary": "daemon_restart_not_resumable_fail_closed",
        },
        "claims": {
            "canonical_write": False,
            "database_write": False,
            "model_egress": False,
            "production_activation": False,
            "production_qualified": False,
            "signal_content_mutation": False,
            "think_activation": False,
        },
    }


def _run(args: argparse.Namespace) -> dict[str, object]:
    configuration, raw_configuration, _ = _configuration(args.configuration)
    if not 1 <= args.event_count <= configuration.maximum_events_per_run:
        raise ValueError("Signal qualification event count is outside the configured bound")
    if not 1 <= args.startup_timeout_seconds <= 300:
        raise ValueError("Signal startup timeout is outside the qualification bound")
    if not 1 <= args.event_timeout_seconds <= 3600:
        raise ValueError("Signal event timeout is outside the qualification bound")
    output = _protected_external_directory(
        args.output_root, "Signal qualification output", create=True
    )
    custody = TrialFileCustody(output / "capture")
    custody.bind_authority(
        TrialCaptureAuthorityV1(
            tenant_id=configuration.tenant_id,
            source_instance_id=configuration.source_instance_id,
            connector_installation_id=configuration.connector_installation_id,
            installation_generation=configuration.installation_generation,
            configuration_digest=hashlib.sha256(raw_configuration).hexdigest(),
        )
    )

    if args.replay_only:
        manifest = custody.verify_sealed()
        observations = _replay(custody, configuration)
    else:
        _fail_closed_unsealed(custody)
        if not args.acknowledge_unofficial_signal_cli:
            raise ValueError("unofficial signal-cli support was not acknowledged")
        if not args.acknowledge_linked_device_side_effects:
            raise ValueError("Signal linked-device side effects were not acknowledged")
        if not args.acknowledge_live_read:
            raise ValueError("live Signal read was not acknowledged")
        state_directory = _state_directory(configuration)
        socket_path = _socket_boundary(configuration)
        executable = _verified_executable(args.executable, configuration)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        collected: list[SignalNativeObservationV1] = []

        def custody_event(raw: bytes, index: int) -> None:
            collected.append(
                _custody_live_event(
                    custody,
                    configuration,
                    raw,
                    index=index,
                    total=args.event_count,
                    objects=objects,
                    broker=broker,
                )
            )

        _live_events(
            configuration,
            executable=executable,
            state_directory=state_directory,
            socket_path=socket_path,
            count=args.event_count,
            startup_timeout_seconds=args.startup_timeout_seconds,
            event_timeout_seconds=args.event_timeout_seconds,
            on_event=custody_event,
        )
        observations = tuple(collected)
        manifest = custody.seal(_SOURCE, (_RESOURCE,))

    if manifest.source_type != _SOURCE or manifest.resource_ids != (_RESOURCE,):
        raise ValueError("Signal sealed capture does not match the receive boundary")
    if len(observations) != args.event_count:
        raise ValueError("Signal sealed event count does not match the requested bound")
    normalized_digests = _normalized(observations, output)
    receipt = _receipt(
        configuration,
        observations=observations,
        normalized_digests=normalized_digests,
        capture_digest=manifest.capture_digest,
    )
    _write_once(output / "qualification-receipt.json", _canonical_bytes(receipt))
    return receipt


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        receipt = _run(args)
    except (
        OSError,
        RawCustodyError,
        SignalNativeError,
        SignalNativeMalformedEvent,
        TrialCustodyError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Signal live qualification failed safely: {error}", file=sys.stderr)
        return 1
    capture = cast(dict[str, object], receipt["capture"])
    print(
        "Signal live qualification sealed: "
        f"events={capture['event_count']} credential_logged=false content_logged=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
