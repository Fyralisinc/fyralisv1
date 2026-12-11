"""Expanded fixed Recordset helper supervision; native owners retain durable state."""

from __future__ import annotations

import contextlib
import json
import queue
import struct
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .di_api import (
    DiApiHelperCommand,
    _child_environment,
    _clean_transport_loss,
    _LocalTransportLost,
    _pinned_managed,
)
from .di_api_v2 import _V2Pipe
from .extraction_v3 import (
    _wire_record,
    decode_native_cursor_v3,
    encode_native_cursor_v3,
    encode_native_extraction_v3,
    native_key_order_for_config_v3,
)
from .mapping_v3 import manifest_sha256_v3, native_key_values_v3, resource_manifest_v3
from .real_types_v3 import SapB1DiApiConfigV3
from .types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure, SapB1PageV1


@dataclass(frozen=True)
class DiApiHelperCommandV3:
    """Trusted managed executable/dependency pins; source configuration has no argv."""

    argv: tuple[str, ...]
    artifact_path: str
    artifact_sha256: str
    executable_sha256: str
    runtimeconfig_sha256: str
    deps_sha256: str


def _config(config: SapB1DiApiConfigV3) -> None:
    try:
        if type(config) is not SapB1DiApiConfigV3:
            raise ValueError()
        SapB1DiApiConfigV3.model_validate(config.model_dump(mode="python"))
    except ValueError:
        raise SapB1Failure("di_profile_mismatch") from None


def _command(config: SapB1DiApiConfigV3, command: DiApiHelperCommandV3) -> tuple[str, ...]:
    if type(command) is not DiApiHelperCommandV3:
        raise SapB1Failure("di_helper_pin_mismatch")
    argv, options = _pinned_managed(DiApiHelperCommand(**vars(command)))
    try:
        mode = options[0]
        required = {"--com-v3": 2, "--automation-v3": 3}[mode]
        if len(options) != required and not (
            len(options) == required + 2 and options[required] == "--trace"
        ):
            raise ValueError()
        if any(
            not Path(path).is_absolute()
            for path in (*options[1:required], *options[required + 1 :])
        ):
            raise ValueError()
        expected = "immutable_fixture" if mode == "--automation-v3" else "owner_stable_extract"
        if config.consistency != expected:
            raise SapB1Failure("di_profile_mismatch")
        return argv
    except (ValueError, KeyError, IndexError):
        raise SapB1Failure("di_helper_pin_mismatch") from None


def verify_local_helper_artifacts_v3(
    config: SapB1DiApiConfigV3, command: DiApiHelperCommandV3
) -> None:
    """Nonexecuting local artifact check; no SDK, provider file or secret access."""
    _config(config)
    _command(config, command)


class _V3Pipe(_V2Pipe):
    def _stdout(self) -> None:
        total = 0
        try:
            assert self.process.stdout is not None
            for _ in range(24):
                header = self.process.stdout.read(4)
                if not header:
                    raise EOFError()
                if len(header) != 4:
                    raise ValueError()
                size = struct.unpack(">I", header)[0]
                total += size + 4
                if not 1 <= size <= 1048576 or total > 2097152:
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


_ERRORS = frozenset(
    {
        "di_invalid_projection",
        "di_query_profile_mismatch",
        "di_recordset_failed",
        "di_credentials_mismatch",
        "di_key_type_mismatch",
        "di_object_read_failed",
        "di_query_failed",
        "di_profile_mismatch",
        "di_phase_mismatch",
        "di_contact_budget",
        "di_nested_budget",
        "di_sdk_call_failed",
        "di_sdk_type_mismatch",
        "di_sdk_identity_mismatch",
        "di_string_variant_required",
        "di_null_flag_mismatch",
        "di_invalid_unicode",
        "di_manifest_unavailable",
        "di_manifest_mismatch",
        "di_identity_mismatch",
        "di_schema_mismatch",
        "di_key_order_mismatch",
        "di_invalid_key",
        "di_child_limit",
        "di_page_limit",
        "di_missing_object",
        "di_object_identity_mismatch",
        "di_cleanup_failed",
        "di_release_failed",
        "di_row_limit",
        "di_thread_mismatch",
        "di_local_file_invalid",
        "di_fixture_invalid",
        "di_platform_unsupported",
        "di_sdk_unavailable",
        "di_sdk_manifest_mismatch",
        "di_sdk_profile_mismatch",
        "di_sdk_registration_mismatch",
        "di_windows_identity_mismatch",
        "di_authentication_failed",
        "di_license_failed",
        "di_permission_denied",
        "di_connection_lost",
        "di_company_version_mismatch",
        "di_timeout",
        "di_connect_failed",
        "di_protocol_failed",
    }
)


_WORK_CAPS = {
    "owned_rcws": 524288,
    "activations": 1,
    "error_code_reads": 14,
    "identity_property_reads": 16,
    "connection_property_sets": 7,
    "recordset_rows": 4096,
    "eof_checks": 4104,
    "move_next": 4096,
    "field_cells": 524288,
    "column_count_reads": 8,
    "release_calls": 524288,
    **{
        "release_" + name: 524288
        for name in ("Company", "BusinessObject", "Recordset", "Fields", "Field")
    },
}


def _work(
    config: SapB1DiApiConfigV3,
    done: dict[str, Any],
    keys: list[Any],
    has_more: bool,
    records: list[dict[str, Any]],
) -> None:
    if set(done) != {"kind", "phase", "work", "local_work"} or done["local_work"] != {}:
        raise SapB1Failure("di_protocol_failed")
    values = done["work"]
    if type(values) is not dict or any(
        k not in _WORK_CAPS or type(v) is not int or not 0 <= v <= _WORK_CAPS[k]
        for k, v in values.items()
    ):
        raise SapB1Failure("di_protocol_failed")
    spec = resource_manifest_v3(config.resource)
    children = spec["children"] if keys else []
    metadata = len(spec["fields"]) + sum(len(c["fields"]) for c in spec["children"])
    rows = (
        1
        + metadata
        + len(keys)
        + int(has_more)
        + sum(len(r[c["property"]]) for c in children for r in records)
    )
    query_count = 3 + len(children)
    cells = (
        (2 if config.server.db_server_type == "dst_HANADB" else 1)
        + metadata * 9
        + (len(keys) + int(has_more)) * len(spec["fields"]) * 2
        + sum(len(r[c["property"]]) * len(c["fields"]) * 2 for c in children for r in records)
    )
    expected = {
        "activations": 1,
        "recordset_rows": rows,
        "move_next": rows,
        "eof_checks": rows + query_count,
        "field_cells": cells,
        "column_count_reads": query_count,
    }
    if any(values.get(k, 0) != v for k, v in expected.items()) or values.get(
        "release_calls", 0
    ) != sum(v for k, v in values.items() if k.startswith("release_") and k != "release_calls"):
        raise SapB1Failure("di_protocol_failed")


def read_di_api_page_v3(
    config: SapB1DiApiConfigV3,
    cursor: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    *,
    check_authority: Callable[[], None],
    helper_command: DiApiHelperCommandV3,
) -> SapB1PageV1:
    """One bounded process/page; Ready precedes credentials, each source phase fenced."""
    _config(config)
    key = decode_native_cursor_v3(config, cursor)
    check_authority()  # Fresh authorization BEFORE executable or artifact filesystem I/O.
    started = time.monotonic()
    argv = _command(config, helper_command)
    request = {
        name: getattr(config, name)
        for name in (
            "resource",
            "company_db",
            "sld_server",
            "sld_port",
            "windows_identity_ref",
            "profile_version",
            "projection_version",
            "enumeration_version",
            "udf_policy",
            "consistency",
        )
    }
    request.update(
        protocol="sap-b1-di-helper-v3",
        command="prepareRead",
        after=key,
        server=config.server.model_dump(mode="json"),
        sdk_profile=config.sdk_profile.model_dump(mode="json"),
        projection_manifest_sha256=manifest_sha256_v3(),
    )
    if len(json.dumps(request, ensure_ascii=True).encode()) > 16384:
        raise SapB1Failure("di_request_limit")
    check_authority()
    if time.monotonic() >= started + 30:
        raise SapB1Failure("di_timeout")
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
    pipe = _V3Pipe(process)
    child_phases = tuple(
        "children:" + c["property"] for c in resource_manifest_v3(config.resource)["children"]
    )
    counts = dict.fromkeys(
        ("connect", "identity", "schema", "headers", *child_phases, "cleanup"), 0
    )
    sequence = 0
    active = ""
    page = None
    cleanup_attempted = False
    cleanup_denial: BaseException | None = None

    def receive(deadline: float | None = None) -> dict[str, Any]:
        answer = pipe.receive(
            min(started + 30, deadline if deadline is not None else time.monotonic() + 2)
        )
        if answer.get("kind") == "error":
            if (
                set(answer) != {"kind", "condition", "cleanup_required"}
                or type(answer["condition"]) is not str
                or answer["condition"] not in _ERRORS
                or type(answer["cleanup_required"]) is not bool
            ):
                raise SapB1Failure("di_protocol_failed")
            raise SapB1Failure(answer["condition"])
        return answer

    def contact(phase: str, index: int | None = None) -> dict[str, Any]:
        nonlocal sequence, active, cleanup_attempted, cleanup_denial
        if phase == "cleanup":
            cleanup_attempted = True
            try:
                check_authority()
            except BaseException as denied:
                cleanup_denial = denied
        else:
            check_authority()
        active = phase
        counts[phase] += 1
        if counts[phase] > 1 or sum(counts.values()) > 10:
            raise SapB1Failure("di_contact_budget")
        permit: dict[str, Any] = {"permit": phase, "sequence": sequence}
        if index is not None:
            permit["index"] = index
        sequence += 1
        deadline = time.monotonic() + 2
        try:
            pipe.send(permit)
        except (_LocalTransportLost, BrokenPipeError):
            counts[phase] -= 1
            raise _LocalTransportLost() from None
        result = receive(deadline)
        if result.get("kind") != "ok" or result.get("phase") != phase:
            raise SapB1Failure("di_protocol_failed")
        return result

    def counted(cleanup_required: bool = False) -> SapB1PageV1:
        assert page is not None
        return replace(
            page,
            physical_contacts=sum(counts.values()),
            login_contacts=counts["connect"],
            read_contacts=sum(v for p, v in counts.items() if p not in ("connect", "cleanup")),
            logout_contacts=counts["cleanup"],
            session_cleanup_required=cleanup_required,
        )

    try:
        pipe.send(request)
        backend = "automation_fixture" if argv[2] == "--automation-v3" else "windows_com"
        if receive() != dict(
            kind="ready",
            protocol="sap-b1-di-helper-v3",
            backend=backend,
            projection_manifest_sha256=manifest_sha256_v3(),
            sdk_manifest_sha256=config.sdk_profile.approved_manifest_sha256,
        ):
            raise SapB1Failure("di_protocol_failed")
        check_authority()
        try:
            credential = resolve_credential(config.credential_ref)
        except Exception:
            raise SapB1Failure("di_credentials_unavailable") from None
        if (
            type(credential) is not SapB1CredentialsV1
            or type(credential.company_db) is not str
            or credential.company_db != config.company_db
            or any(
                type(value) is not str or not 1 <= len(value) <= 1024 or "\x00" in value
                for value in (credential.user_name, credential.password)
            )
        ):
            raise SapB1Failure("di_credentials_mismatch")
        check_authority()
        pipe.send(
            dict(kind="credentials", user_name=credential.user_name, password=credential.password)
        )
        for phase in ("connect", "identity", "schema"):
            if contact(phase) != dict(kind="ok", phase=phase):
                raise SapB1Failure("di_protocol_failed")
        header = contact("headers")
        if (
            set(header) != {"kind", "phase", "keys", "has_more", "records"}
            or type(header["keys"]) is not list
            or len(header["keys"]) > 8
            or type(header["has_more"]) is not bool
            or (header["has_more"] and len(header["keys"]) != 8)
        ):
            raise SapB1Failure("di_protocol_failed")
        keys = header["keys"]
        previous = None if key is None else native_key_order_for_config_v3(config, key)
        for item in keys:
            order = native_key_order_for_config_v3(config, item)
            if previous is not None and order <= previous:
                raise SapB1Failure("di_key_order_mismatch")
            previous = order
        captured = header["records"]
        if keys:
            for phase in child_phases:
                if captured is not None:
                    raise SapB1Failure("di_protocol_failed")
                response = contact(phase)
                if set(response) != {"kind", "phase", "records"}:
                    raise SapB1Failure("di_protocol_failed")
                captured = response["records"]
        if type(captured) is not list or len(captured) != len(keys):
            raise SapB1Failure("di_protocol_failed")
        records = []
        for item, record in zip(keys, captured, strict=True):
            try:
                record = _wire_record(config.resource, record)
                if list(native_key_values_v3(config.resource, record)) != item:
                    raise ValueError()
            except (ValueError, TypeError, KeyError, UnicodeError, SapB1Failure):
                raise SapB1Failure("di_invalid_result") from None
            records.append(record)
        complete = not header["has_more"]
        after = FINAL_CURSOR if complete else encode_native_cursor_v3(config, keys[-1])
        page = encode_native_extraction_v3(config, tuple(records), cursor, after, complete)
        done = contact("cleanup")
        _work(config, done, keys, header["has_more"], records)
        if cleanup_denial is not None:
            raise cleanup_denial from None
        pipe.outgoing.put_nowait(None)
        process.wait(timeout=max(0.001, min(0.2, started + 30 - time.monotonic())))
        pipe.threads[0].join(0.2)
        trailing = list(pipe.events.queue)
        if (
            process.returncode != 0
            or pipe.stderr_overflow.is_set()
            or len(trailing) != 1
            or type(trailing[0]) is not EOFError
        ):
            raise SapB1Failure("di_protocol_failed")
        return counted()
    except BaseException as error:
        if active and not cleanup_attempted and process.poll() is None:
            with contextlib.suppress(BaseException):
                contact("cleanup")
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
                    and error.kind in {"di_timeout", "di_cleanup_failed", "di_release_failed"}
                )
            )
            and _clean_transport_loss(pipe, started + 32)
        ):
            return counted(True)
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
            process.wait(timeout=max(0.001, min(2, started + 32 - time.monotonic())))
        with contextlib.suppress(queue.Full):
            pipe.outgoing.put_nowait(None)
        if process.poll() is not None:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    with contextlib.suppress(OSError):
                        stream.close()
        for thread in pipe.threads:
            thread.join(0.01)
