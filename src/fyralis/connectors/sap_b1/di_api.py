"""Supervised private DI helper. Native acquisition owns all durable state.

Counts describe top-level SDK operations, never hidden SDK network packets.
No Windows package is imported into the Fyralis Python process.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import queue
import re
import struct
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Any

from .alternate_types import SapB1DiApiConfigV1
from .extraction import decode_key_cursor, encode_extraction, encode_key_cursor
from .types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure, SapB1PageV1


@dataclass(frozen=True)
class DiApiHelperCommand:
    """Trusted composition pins every executed managed helper artifact."""

    argv: tuple[str, ...]
    artifact_path: str
    artifact_sha256: str
    executable_sha256: str
    runtimeconfig_sha256: str
    deps_sha256: str


def di_api_key_order(config: SapB1DiApiConfigV1, key: str) -> bytes:
    try:
        if config.enumeration_version != "sap-b1-items-keys-v1" or type(key) is not str:
            raise ValueError()
        raw = key.encode(
            {"dst_MSSQL2019": "utf-16-le", "dst_HANADB": "utf-16-be"}[config.db_server_type]
        )
        if (
            not 1 <= len(key) <= 256
            or len(raw) > 512
            or any(ord(c) < 32 or ord(c) == 127 for c in key)
        ):
            raise ValueError()
        return raw
    except (ValueError, KeyError, UnicodeError):
        raise SapB1Failure("di_invalid_key") from None


def _pairs(values: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in values:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _decode(raw: bytes) -> dict[str, Any]:
    def invalid(_: str) -> None:
        raise ValueError()

    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_pairs,
            parse_float=Decimal,
            parse_int=Decimal,
            parse_constant=invalid,
        )
    except DecimalException:
        # Invalid decimal exponents are malformed protocol numbers, not vendor errors.
        raise ValueError("invalid protocol number") from None

    def depth(item: Any, level: int = 0) -> None:
        if level > 16:
            raise ValueError()
        if type(item) is dict:
            for child in item.values():
                depth(child, level + 1)
        elif type(item) is list:
            for child in item:
                depth(child, level + 1)

    depth(value)
    if type(value) is not dict:
        raise ValueError()
    return value


def _pinned_managed(
    command: DiApiHelperCommand,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    try:
        if (
            type(command) is not DiApiHelperCommand
            or type(command.argv) is not tuple
            or not 1 <= len(command.argv) <= 8
        ):
            raise ValueError()
        if any(
            type(arg) is not str or not 1 <= len(arg) <= 4096 or "\x00" in arg
            for arg in command.argv
        ):
            raise ValueError()
        executable, artifact = Path(command.argv[0]), Path(command.artifact_path)
        if (
            not executable.is_absolute()
            or not executable.is_file()
            or not artifact.is_absolute()
            or not artifact.is_file()
        ):
            raise ValueError()
        if str(artifact) not in command.argv or not re.fullmatch(
            "[0-9a-f]{64}", command.artifact_sha256
        ):
            raise ValueError()
        if not re.fullmatch("[0-9a-f]{64}", command.executable_sha256):
            raise ValueError()
        if (
            executable.stat().st_size > 16 * 1024 * 1024
            or hashlib.sha256(executable.read_bytes()).hexdigest() != command.executable_sha256
        ):
            raise ValueError()
        if (
            artifact.stat().st_size > 4 * 1024 * 1024
            or hashlib.sha256(artifact.read_bytes()).hexdigest() != command.artifact_sha256
        ):
            raise ValueError()
        if (
            executable.name in {"dotnet", "dotnet.exe"}
            and len(command.argv) > 1
            and command.argv[1] == str(artifact)
            and artifact.suffix == ".dll"
        ):
            options = command.argv[2:]
        else:
            raise ValueError()
        # These exact files are loaded before Main. Reject unpinned development probing.
        for suffix, expected in (
            (".runtimeconfig.json", command.runtimeconfig_sha256),
            (".deps.json", command.deps_sha256),
        ):
            sibling = artifact.with_suffix(suffix)
            if (
                not re.fullmatch("[0-9a-f]{64}", expected)
                or not sibling.is_file()
                or sibling.stat().st_size > 65536
                or hashlib.sha256(sibling.read_bytes()).hexdigest() != expected
            ):
                raise ValueError()
        if artifact.with_suffix(".runtimeconfig.dev.json").exists():
            raise ValueError()
        return command.argv, options
    except (ValueError, OSError, TypeError):
        raise SapB1Failure("di_helper_pin_mismatch") from None


def _pinned(command: DiApiHelperCommand) -> tuple[str, ...]:
    try:
        _, options = _pinned_managed(command)
        if options == ("--com",):
            return command.argv
        if (
            len(options) < 2
            or options[0] != "--fake"
            or not Path(options[1]).is_absolute()
            or not Path(options[1]).is_file()
        ):
            raise ValueError()
        seen = set()
        for index in range(2, len(options), 2):
            flag = options[index]
            if index + 1 >= len(options) or flag in seen or flag not in {"--fault", "--trace"}:
                raise ValueError()
            seen.add(flag)
            value = options[index + 1]
            if flag == "--fault" and value not in {
                "connect",
                "identity",
                "enumerate",
                "read",
                "cleanup",
                "secret_error",
                "death",
                "hang_connect",
                "hang_read",
                "hang_cleanup",
            }:
                raise ValueError()
            if flag == "--trace" and not Path(value).is_absolute():
                raise ValueError()
        return command.argv
    except (ValueError, OSError, TypeError):
        raise SapB1Failure("di_helper_pin_mismatch") from None


def _child_environment() -> dict[str, str]:
    """No central credentials, .NET startup hooks, added deps or probing inherited."""
    environment = {
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_MULTILEVEL_LOOKUP": "0",
        "DOTNET_EnableDiagnostics": "0",
    }
    if os.name == "nt":
        system_root = os.environ.get("SYSTEMROOT", "")
        if system_root and Path(system_root).is_absolute():
            environment["SYSTEMROOT"] = system_root
    return environment


class _LocalTransportLost(Exception):
    """Local pipe loss, never malformed or untrusted protocol content."""


class _Pipe:
    def __init__(self, process: subprocess.Popen[bytes]):
        self.process = process
        self.events: queue.Queue[bytes | Exception] = queue.Queue(maxsize=40)
        self.stderr_overflow = threading.Event()
        self.outgoing: queue.Queue[bytes | None] = queue.Queue(maxsize=1)
        self.write_error = threading.Event()
        self.invalid_output = threading.Event()
        self.threads = [
            threading.Thread(target=self._stdout, daemon=True),
            threading.Thread(target=self._stderr, daemon=True),
            threading.Thread(target=self._stdin, daemon=True),
        ]
        for thread in self.threads:
            thread.start()

    def _stdout(self) -> None:
        total = 0
        try:
            assert self.process.stdout is not None
            for _ in range(32):
                header = self.process.stdout.read(4)
                if not header:
                    raise EOFError()
                if len(header) != 4:
                    raise ValueError()
                size = struct.unpack(">I", header)[0]
                total += size + 4
                if not 1 <= size <= 65536 or total > 131072:
                    raise ValueError()
                raw = self.process.stdout.read(size)
                if len(raw) != size:
                    raise ValueError()
                self.events.put_nowait(raw)
            raise ValueError()
        except Exception as error:
            with contextlib.suppress(queue.Full):
                if type(error) is EOFError:
                    event: Exception = EOFError()
                elif isinstance(error, OSError):
                    event = _LocalTransportLost()
                else:
                    self.invalid_output.set()
                    event = ValueError()
                self.events.put_nowait(event)

    def _stderr(self) -> None:
        assert self.process.stderr is not None
        # Drain incrementally; never retain or emit vendor text.
        total = 0
        try:
            while True:
                raw = os.read(self.process.stderr.fileno(), min(1024, 8193 - total))
                if not raw:
                    return
                total += len(raw)
                if total > 8192:
                    self.stderr_overflow.set()
                    with contextlib.suppress(queue.Full):
                        self.events.put_nowait(ValueError())
                    return
        except OSError:
            return

    def send(self, value: dict[str, Any]) -> None:
        if self.process.poll() is not None or self.write_error.is_set():
            raise _LocalTransportLost()
        raw = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
        if len(raw) > 16384:
            raise SapB1Failure("di_request_limit")
        try:
            self.outgoing.put_nowait(struct.pack(">I", len(raw)) + raw)
        except queue.Full:
            raise SapB1Failure("di_protocol_failed") from None

    def _stdin(self) -> None:
        try:
            assert self.process.stdin is not None
            while True:
                frame = self.outgoing.get()
                if frame is None:
                    return
                self.process.stdin.write(frame)
                self.process.stdin.flush()
        except (OSError, ValueError):
            self.write_error.set()
            with contextlib.suppress(queue.Full):
                self.events.put_nowait(_LocalTransportLost())

    def receive(self, until: float) -> dict[str, Any]:
        remaining = until - time.monotonic()
        if remaining <= 0:
            raise SapB1Failure("di_timeout")
        try:
            raw = self.events.get(timeout=remaining)
        except queue.Empty:
            raise SapB1Failure("di_timeout") from None
        if self.stderr_overflow.is_set() or self.invalid_output.is_set():
            raise SapB1Failure("di_protocol_failed")
        if type(raw) is EOFError or isinstance(raw, _LocalTransportLost):
            raise _LocalTransportLost()
        if isinstance(raw, Exception) or self.write_error.is_set():
            raise SapB1Failure("di_protocol_failed")
        try:
            return _decode(raw)
        except (ValueError, UnicodeError, RecursionError):
            raise SapB1Failure("di_protocol_failed") from None


def _clean_transport_loss(pipe: _Pipe, until: float) -> bool:
    """Stop/drain before preserving: late malformed output or stderr still rejects."""
    process = pipe.process
    if process.poll() is None:
        with contextlib.suppress(OSError):
            process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=max(0.001, min(2.0, until - time.monotonic())))
    for thread in pipe.threads[:2]:
        thread.join(max(0.0, min(0.2, until - time.monotonic())))
    return (
        process.poll() is not None
        and not pipe.invalid_output.is_set()
        and not pipe.stderr_overflow.is_set()
        and not any(thread.is_alive() for thread in pipe.threads[:2])
        and all(
            type(item) is EOFError or isinstance(item, _LocalTransportLost)
            for item in list(pipe.events.queue)
        )
    )


_ERRORS = {
    "di_identity_mismatch",
    "di_missing_item",
    "di_invalid_result",
    "di_profile_unsupported",
    "di_platform_unsupported",
    "di_sdk_unavailable",
    "di_exact_field_profile_unsupported",
    "di_connect_failed",
    "di_identity_failed",
    "di_enumerate_failed",
    "di_read_failed",
    "di_cleanup_failed",
}


def read_di_api_page(
    config: SapB1DiApiConfigV1,
    cursor: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    *,
    check_authority: Callable[[], None],
    helper_command: DiApiHelperCommand,
) -> SapB1PageV1:
    """One process/page, no retries; 26s work + at most 2s termination.

    Fresh parent permission gates credentials and every SDK contact. A page already
    received before failed cleanup can reach custody with cleanup-required set.
    """
    try:
        if type(config) is not SapB1DiApiConfigV1:
            raise ValueError()
        SapB1DiApiConfigV1.model_validate(config.model_dump(mode="python"))
    except ValueError:
        raise SapB1Failure("di_profile_mismatch") from None
    key = decode_key_cursor(config, cursor)
    if key is not None:
        di_api_key_order(config, key)
    check_authority()
    argv = _pinned(helper_command)
    mode = "com" if argv[2:] == ("--com",) else "fake"
    if config.consistency != {"fake": "immutable_fixture", "com": "owner_stable_extract"}[mode]:
        raise SapB1Failure("di_profile_mismatch")
    # No COM backend exists for the current fabricated exact-field profile.
    # Refuse statically before touching credentials or creating a helper process.
    if mode == "com":
        raise SapB1Failure("di_profile_unsupported")
    try:
        credentials = resolve_credential(config.credential_ref)
    except Exception:
        raise SapB1Failure("di_credentials_unavailable") from None
    if (
        type(credentials) is not SapB1CredentialsV1
        or type(credentials.company_db) is not str
        or credentials.company_db != config.company_db
        or any(
            type(v) is not str or not 1 <= len(v) <= 1024 or "\x00" in v
            for v in (credentials.user_name, credentials.password)
        )
    ):
        raise SapB1Failure("di_credentials_mismatch")
    check_authority()
    request = {
        "protocol": "sap-b1-di-helper-v1",
        "command": "readItems",
        "company": config.company_db,
        "server": config.server,
        "sldServer": config.sld_server,
        "sldPort": config.sld_port,
        "dbServerType": config.db_server_type,
        "after": key,
        "user": credentials.user_name,
        "password": credentials.password,
        "bitness": config.sdk_profile.bitness,
        "sdkVersion": config.sdk_profile.sdk_version,
        "b1Patch": config.sdk_profile.b1_patch,
        "windowsVersion": config.sdk_profile.windows_version,
    }
    # Bound serialization before creating the child, including escaped secrets.
    if len(json.dumps(request, ensure_ascii=True, separators=(",", ":")).encode()) > 16384:
        raise SapB1Failure("di_request_limit")
    start = time.monotonic()
    try:
        process = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            env=_child_environment(),
        )
    except OSError:
        raise SapB1Failure("di_worker_failed") from None
    pipe = _Pipe(process)
    counts = {"connect": 0, "identity": 0, "enumerate": 0, "read": 0, "cleanup": 0}
    page = None
    active = ""
    sequence = 0
    cleanup_attempted = False
    cleanup_denial: BaseException | None = None
    try:
        pipe.send(request)
        if pipe.receive(start + 2) != {"kind": "ready"}:
            raise SapB1Failure("di_protocol_failed")

        def contact(
            phase: str, index: int | None = None, *, cleanup: bool = False
        ) -> dict[str, Any]:
            nonlocal active, sequence, cleanup_attempted, cleanup_denial
            active = phase
            if cleanup:
                cleanup_attempted = True
                # Teardown remains permitted, but revocation never publishes a candidate.
                try:
                    check_authority()
                except BaseException as denied:
                    cleanup_denial = denied
            else:
                check_authority()
            counts[phase] += 1
            if sum(counts.values()) > 12 or counts[phase] > (8 if phase == "read" else 1):
                raise SapB1Failure("di_contact_budget")
            permit: dict[str, Any] = {"permit": phase, "sequence": sequence}
            if index is not None:
                permit["index"] = index
            sequence += 1
            try:
                pipe.send(permit)
            except (_LocalTransportLost, BrokenPipeError):
                counts[phase] -= 1  # Confirmed unsent permit, not a source contact.
                raise _LocalTransportLost() from None
            response = pipe.receive(min(start + 26, time.monotonic() + 2))
            if response.get("kind") == "error":
                if set(response) != {"kind", "condition"} or response["condition"] not in _ERRORS:
                    raise SapB1Failure("di_protocol_failed")
                raise SapB1Failure(response["condition"])
            if response.get("kind") != "ok" or response.get("phase") != phase:
                raise SapB1Failure("di_protocol_failed")
            return response

        if contact("connect") != {"kind": "ok", "phase": "connect"}:
            raise SapB1Failure("di_protocol_failed")
        if contact("identity") != {"kind": "ok", "phase": "identity"}:
            raise SapB1Failure("di_protocol_failed")
        enumeration = contact("enumerate")
        if (
            set(enumeration) != {"kind", "phase", "keys"}
            or type(enumeration["keys"]) is not list
            or len(enumeration["keys"]) > 8
        ):
            raise SapB1Failure("di_protocol_failed")
        keys = enumeration["keys"]
        previous = None if key is None else di_api_key_order(config, key)
        records = []
        for index, item_key in enumerate(keys):
            order = di_api_key_order(config, item_key)
            if previous is not None and order <= previous:
                raise SapB1Failure("di_key_order_mismatch")
            previous = order
            response = contact("read", index)
            if (
                set(response) != {"kind", "phase", "record"}
                or type(response["record"]) is not dict
                or response["record"].get("ItemCode") != item_key
            ):
                raise SapB1Failure("di_invalid_result")
            records.append(response["record"])
        complete = len(records) < 8
        after = FINAL_CURSOR if complete else encode_key_cursor(config, keys[-1])
        page = encode_extraction(config, tuple(records), cursor, after, complete)
        if contact("cleanup", cleanup=True) != {"kind": "ok", "phase": "cleanup"}:
            raise SapB1Failure("di_protocol_failed")
        if cleanup_denial is not None:
            raise cleanup_denial from None
        pipe.outgoing.put_nowait(None)
        process.wait(timeout=max(0.001, min(0.2, start + 26 - time.monotonic())))
        if process.returncode != 0 or pipe.stderr_overflow.is_set():
            raise SapB1Failure("di_protocol_failed")
        # Exactly one EOF event may follow; additional response frames are invalid.
        pipe.threads[0].join(0.2)
        trailing = list(pipe.events.queue)
        if len(trailing) != 1 or type(trailing[0]) is not EOFError:
            raise SapB1Failure("di_protocol_failed")
        return replace(
            page,
            physical_contacts=sum(counts.values()),
            login_contacts=counts["connect"],
            read_contacts=counts["identity"] + counts["enumerate"] + counts["read"],
            logout_contacts=counts["cleanup"],
        )
    except BaseException as error:
        if not cleanup_attempted and process.poll() is None and active:
            with contextlib.suppress(BaseException):
                contact("cleanup", cleanup=True)
        if cleanup_denial is not None:
            raise cleanup_denial from None
        transport_loss = isinstance(error, _LocalTransportLost)
        if (
            page is not None
            and active == "cleanup"
            and (
                transport_loss
                or (
                    type(error) is SapB1Failure
                    and error.kind in {"di_timeout", "di_cleanup_failed"}
                )
            )
            and _clean_transport_loss(pipe, start + 28)
        ):
            return replace(
                page,
                physical_contacts=sum(counts.values()),
                login_contacts=counts["connect"],
                read_contacts=counts["identity"] + counts["enumerate"] + counts["read"],
                logout_contacts=counts["cleanup"],
                session_cleanup_required=True,
            )
        if transport_loss:
            raise SapB1Failure("di_protocol_failed") from None
        if type(error) in (OSError, EOFError, ValueError, subprocess.TimeoutExpired):
            raise SapB1Failure("di_worker_failed") from None
        raise
    finally:
        if process.poll() is None:
            with contextlib.suppress(OSError):
                process.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=max(0.001, min(2, start + 28 - time.monotonic())))
        with contextlib.suppress(queue.Full):
            pipe.outgoing.put_nowait(None)
        # Closing a buffered stream while a failed-to-reap child still owns the pipe
        # can wait forever on the reader lock. Daemon I/O threads never block return.
        if process.poll() is not None:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    with contextlib.suppress(OSError):
                        stream.close()
        for thread in pipe.threads:
            thread.join(0.01)
