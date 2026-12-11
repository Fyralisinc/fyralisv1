"""Bounded four-resource COM helper supervision; native owner retains durable state."""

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
    _Pipe,
)
from .extraction_v2 import (
    _json,
    _wire_record,
    decode_native_cursor_v2,
    encode_native_cursor_v2,
    encode_native_extraction_v2,
    native_key_order_for_config_v2,
)
from .mapping import (
    COLLECTIONS_PROFILE_V1,
    WORKFLOWS_PROFILE_V1,
    manifest_sha256_v2,
    resource_manifest_v2,
)
from .real_types import SapB1DiApiConfigV2
from .types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure, SapB1PageV1


@dataclass(frozen=True)
class DiApiHelperCommandV2:
    """Trusted managed executable/dependency pins; source configuration has no argv."""

    argv: tuple[str, ...]
    artifact_path: str
    artifact_sha256: str
    executable_sha256: str
    runtimeconfig_sha256: str
    deps_sha256: str


def _config(config: SapB1DiApiConfigV2) -> None:
    try:
        if type(config) is not SapB1DiApiConfigV2:
            raise ValueError()
        SapB1DiApiConfigV2.model_validate(config.model_dump(mode="python"))
    except ValueError:
        raise SapB1Failure("di_profile_mismatch") from None


def _command(config: SapB1DiApiConfigV2, command: DiApiHelperCommandV2) -> tuple[str, ...]:
    if type(command) is not DiApiHelperCommandV2:
        raise SapB1Failure("di_helper_pin_mismatch")
    argv, options = _pinned_managed(DiApiHelperCommand(**vars(command)))
    try:
        mode = options[0]
        required = {"--com-v2": 2, "--automation-v2": 3}[mode]
        if len(options) != required and not (
            len(options) == required + 2 and options[required] == "--trace"
        ):
            raise ValueError()
        if any(
            not Path(path).is_absolute()
            for path in (*options[1:required], *options[required + 1 :])
        ):
            raise ValueError()
        expected = "immutable_fixture" if mode == "--automation-v2" else "owner_stable_extract"
        if config.consistency != expected:
            raise SapB1Failure("di_profile_mismatch")
        return argv
    except (ValueError, KeyError, IndexError):
        raise SapB1Failure("di_helper_pin_mismatch") from None


def verify_local_helper_artifacts_v2(
    config: SapB1DiApiConfigV2, command: DiApiHelperCommandV2
) -> None:
    """Nonexecuting local artifact check; no SDK, provider file or secret access."""
    _config(config)
    _command(config, command)


class _V2Pipe(_Pipe):
    def send(self, value: dict[str, Any]) -> None:
        if self.process.poll() is not None or self.write_error.is_set():
            raise _LocalTransportLost()
        raw = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
        if len(raw) > 16384:
            raise SapB1Failure("di_request_limit")
        try:
            # Secret has no acknowledgment; allow its writer to drain before permit.
            self.outgoing.put(struct.pack(">I", len(raw)) + raw, timeout=0.05)
        except queue.Full:
            raise SapB1Failure("di_protocol_failed") from None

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
            result = _json(raw)

            def depth(item: Any, level: int = 0) -> None:
                if level > 16:
                    raise ValueError()
                if type(item) is dict:
                    for child in item.values():
                        depth(child, level + 1)
                elif type(item) is list:
                    for child in item:
                        depth(child, level + 1)

            depth(result)
            if type(result) is not dict:
                raise ValueError()
            return result
        except (ValueError, UnicodeError, RecursionError):
            raise SapB1Failure("di_protocol_failed") from None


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
    "owned_rcws": 64,
    "activations": 1,
    "error_code_reads": 14,
    "identity_property_reads": 16,
    "connection_property_sets": 7,
    "recordset_rows": 160,
    "eof_checks": 163,
    "move_next": 160,
    "field_cells": 4096,
    "column_count_reads": 4,
    "release_calls": 64,
    **{
        "release_" + name: 64
        for name in ("Company", "BusinessObject", "Recordset", "Fields", "Field")
    },
}
_LOCAL_CAPS = {
    "fixture_bytes": 4194304,
    "fixture_preparation_rows": 564,
    "fixture_preparation_cells": 8116,
    "fixture_header_candidates": 32,
    "fixture_child_candidates": 512,
    "fixture_lookup_candidates": 256,
    "fixture_key_reads": 288,
    "fixture_child_key_reads": 1536,
}


def _work(
    config: SapB1DiApiConfigV2,
    done: dict[str, Any],
    keys: list[Any],
    has_more: bool,
    records: list[dict[str, Any]],
) -> None:
    if set(done) != {"kind", "phase", "work", "local_work"}:
        raise SapB1Failure("di_protocol_failed")
    work_caps = _WORK_CAPS
    local_caps = _LOCAL_CAPS
    if config.profile_version == WORKFLOWS_PROFILE_V1:
        work_caps = {
            **work_caps,
            **dict.fromkeys(("owned_rcws", "release_calls"), 128),
            **dict.fromkeys((key for key in work_caps if key.startswith("release_")), 128),
            "recordset_rows": 171,
            "move_next": 171,
            "eof_checks": 175,
            "field_cells": 8192,
        }
        local_caps = {
            **local_caps,
            "fixture_preparation_rows": 576,
            "fixture_preparation_cells": 32768,
        }
    elif config.profile_version == COLLECTIONS_PROFILE_V1:
        # At most 23 metadata columns for expanded invoices, plus header and child work.
        work_caps = {**work_caps, "recordset_rows": 161, "move_next": 161, "eof_checks": 165}
        local_caps = {
            **local_caps,
            "fixture_preparation_rows": 568,
            "fixture_preparation_cells": 8408,
        }
    for name, caps in (("work", work_caps), ("local_work", local_caps)):
        values = done[name]
        if type(values) is not dict or any(
            key not in caps or type(value) is not int or not 0 <= value <= caps[key]
            for key, value in values.items()
        ):
            raise SapB1Failure("di_protocol_failed")
    values = done["work"]
    spec = resource_manifest_v2(config.resource, profile_version=config.profile_version)
    fields = len(spec["fields"])
    child_fields = len(spec.get("child", {}).get("fields", []))
    child_property = spec.get("child", {}).get("property")
    lines = sum(len(record.get(child_property, [])) for record in records)
    metadata_rows = fields + child_fields
    headers = len(keys) + int(has_more)
    query_count = 3 + int(bool(child_fields and keys))
    rows = 1 + metadata_rows + headers + lines
    cells = (
        (2 if config.server.db_server_type == "dst_HANADB" else 1)
        + metadata_rows * 9
        + headers * fields * 2
        + lines * child_fields * 2
    )
    expected = {
        "activations": 1,
        "recordset_rows": rows,
        "move_next": rows,
        "eof_checks": rows + query_count,
        "field_cells": cells,
        "column_count_reads": query_count,
    }
    if any(values.get(name, 0) != count for name, count in expected.items()) or values.get(
        "release_calls", 0
    ) != sum(
        value
        for name, value in values.items()
        if name.startswith("release_") and name != "release_calls"
    ):
        raise SapB1Failure("di_protocol_failed")


def _strictly_after(left: bytes | int, right: bytes | int) -> bool:
    if isinstance(left, int):
        return isinstance(right, int) and left > right
    return isinstance(right, bytes) and left > right


def read_di_api_page_v2(
    config: SapB1DiApiConfigV2,
    cursor: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    *,
    check_authority: Callable[[], None],
    helper_command: DiApiHelperCommandV2,
) -> SapB1PageV1:
    """One bounded process/page; Ready precedes credentials, each source phase fenced."""
    _config(config)
    key = decode_native_cursor_v2(config, cursor)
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
        protocol="sap-b1-di-helper-v2",
        command="prepareRead",
        after=key,
        server=config.server.model_dump(mode="json"),
        sdk_profile=config.sdk_profile.model_dump(mode="json"),
        projection_manifest_sha256=manifest_sha256_v2(config.profile_version),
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
    pipe = _V2Pipe(process)
    counts = {
        phase: 0
        for phase in ("connect", "identity", "schema", "headers", "children", "read", "cleanup")
    }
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
        if counts[phase] > (8 if phase == "read" else 1) or sum(counts.values()) > 14:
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
            read_contacts=sum(
                counts[p] for p in ("identity", "schema", "headers", "children", "read")
            ),
            logout_contacts=counts["cleanup"],
            session_cleanup_required=cleanup_required,
        )

    try:
        pipe.send(request)
        backend = "automation_fixture" if argv[2] == "--automation-v2" else "windows_com"
        if receive() != dict(
            kind="ready",
            protocol="sap-b1-di-helper-v2",
            backend=backend,
            projection_manifest_sha256=manifest_sha256_v2(config.profile_version),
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
            set(header) != {"kind", "phase", "keys", "has_more"}
            or type(header["keys"]) is not list
            or len(header["keys"]) > 8
            or type(header["has_more"]) is not bool
            or (header["has_more"] and len(header["keys"]) != 8)
        ):
            raise SapB1Failure("di_protocol_failed")
        keys = header["keys"]
        previous = None if key is None else native_key_order_for_config_v2(config, key)
        for item in keys:
            order = native_key_order_for_config_v2(config, item)
            if previous is not None and not _strictly_after(order, previous):
                raise SapB1Failure("di_key_order_mismatch")
            previous = order
        spec = resource_manifest_v2(config.resource, profile_version=config.profile_version)
        if "child" in spec and keys and contact("children") != dict(kind="ok", phase="children"):
            raise SapB1Failure("di_protocol_failed")
        records = []
        key_name = spec["key"][0]
        for index, item in enumerate(keys):
            result = contact("read", index)
            if set(result) != {"kind", "phase", "record"}:
                raise SapB1Failure("di_protocol_failed")
            # Reparse exact numeric JSON without any Decimal->float conversion.
            record = result["record"]
            if type(record) is not dict or record.get(key_name) != item:
                raise SapB1Failure("di_invalid_result")
            try:
                record = _wire_record(config.resource, record, config.profile_version)
            except (ValueError, TypeError, KeyError, UnicodeError):
                raise SapB1Failure("di_invalid_result") from None
            records.append(record)
        complete = not header["has_more"]
        after = FINAL_CURSOR if complete else encode_native_cursor_v2(config, keys[-1])
        page = encode_native_extraction_v2(config, tuple(records), cursor, after, complete)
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
