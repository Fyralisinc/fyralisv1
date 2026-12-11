"""Bounded, SELECT-only Items reader. The native executor owns admission and custody.

This initial six-column schema is a fabricated/offline projection, not an SAP patch map.
Driver factories are trusted composition, never source configuration or SQL input.
"""

from __future__ import annotations

import contextlib
import multiprocessing
import queue
import re
import threading
import time as clock
from collections.abc import Callable
from dataclasses import replace
from datetime import date, time
from typing import Any, Protocol

from .alternate_types import SapB1DatabaseBoundsV1, SapB1DatabaseConfigV1
from .extraction import decode_extraction, decode_key_cursor, encode_extraction, encode_key_cursor
from .types import FINAL_CURSOR, SapB1CredentialsV1, SapB1Failure, SapB1PageV1

FIELDS = ("ItemCode", "ItemName", "Valid", "UpdateDate", "UpdateTime", "AvgPrice")
# name, normalized SQL type, maximum UTF-16 units, precision, scale, nullable
SCHEMA = (
    ("ItemCode", "NVARCHAR", 256, 0, 0, False),
    ("ItemName", "NVARCHAR", 4096, 0, 0, True),
    ("Valid", "NVARCHAR", 4, 0, 0, False),
    ("UpdateDate", "DATE", 0, 0, 0, True),
    ("UpdateTime", "TIME", 0, 0, 0, True),
    ("AvgPrice", "DECIMAL", 0, 38, 12, True),
)


class DatabaseSession(Protocol):
    def identity(self) -> tuple[str, str]: ...
    def schema(self) -> tuple[tuple[Any, ...], ...]: ...
    def select(self, sql: str, parameters: tuple[Any, ...]) -> tuple[tuple[Any, ...], ...]: ...
    def cancel(self) -> None: ...
    def close(self) -> None: ...


DriverFactory = Callable[[SapB1DatabaseConfigV1, SapB1CredentialsV1], DatabaseSession]


def database_key_order(config: SapB1DatabaseConfigV1, key: str) -> bytes:
    """Exact query-v1 binary ordering; deliberately distinct engine encodings.

    SQL Server CONVERT(VARBINARY(512), NVARCHAR) is UTF-16LE. HANA's explicit
    STRTOBIN(..., 'UTF-16BE') uses UTF-16BE. No collation/case/space normalization.
    """
    try:
        if config.query_set_version != "sap-b1-items-select-v1" or type(key) is not str:
            raise ValueError()
        raw = key.encode({"sqlserver": "utf-16-le", "hana": "utf-16-be"}[config.engine])
        if (
            not 1 <= len(key) <= 256
            or len(raw) > 512
            or any(ord(c) < 32 or ord(c) == 127 for c in key)
        ):
            raise ValueError()
        return raw
    except (KeyError, UnicodeError, ValueError):
        raise SapB1Failure("database_invalid_key") from None


def items_query(config: SapB1DatabaseConfigV1, key: str | None) -> tuple[str, tuple[Any, ...]]:
    """Only identifiers admitted by the closed contract enter template syntax."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", config.schema_name):
        raise SapB1Failure("database_schema_mismatch")
    if config.engine == "sqlserver":
        fields = ", ".join(f"[{name}]" for name in FIELDS)
        order = "CONVERT(VARBINARY(512), [ItemCode])"
        start, end, table = "SELECT TOP (8)", "", f"[{config.schema_name}].[OITM]"
    else:
        fields = ", ".join(f'"{name}"' for name in FIELDS)
        order = "STRTOBIN(\"ItemCode\", 'UTF-16BE')"
        start, end, table = "SELECT", " LIMIT 8", f'"{config.schema_name}"."OITM"'
    predicate = "" if key is None else f" WHERE {order} > ?"
    return f"{start} {fields} FROM {table}{predicate} ORDER BY {order}{end}", (
        () if key is None else (database_key_order(config, key),)
    )


def _records(
    config: SapB1DatabaseConfigV1, rows: Any, before: str | None
) -> tuple[dict[str, Any], ...]:
    if type(rows) is not tuple or len(rows) > 8:
        raise SapB1Failure("database_invalid_result")
    result = []
    previous = None if before is None else database_key_order(config, before)
    for row in rows:
        if type(row) is not tuple or len(row) != len(FIELDS):
            raise SapB1Failure("database_invalid_result")
        record = dict(zip(FIELDS, row, strict=True))
        key = database_key_order(config, record["ItemCode"])
        if previous is not None and key <= previous:
            raise SapB1Failure("database_key_order_mismatch")
        previous = key
        for name, expected in (("UpdateDate", date), ("UpdateTime", time)):
            value = record[name]
            if value is not None:
                if type(value) is not expected:
                    raise SapB1Failure("database_invalid_result")
                record[name] = value.isoformat()
        result.append(record)
    return tuple(result)


def _worker(
    pipe: Any,
    factory: Callable[..., DatabaseSession],
    config: Any,
    credentials: SapB1CredentialsV1,
    cursor: str,
    key: Any,
    *,
    phases: tuple[str, ...] = ("connect", "identity", "schema", "query", "cleanup"),
    schema_validator: Callable[[Any], None] | None = None,
    read_phase: Callable[[str, DatabaseSession], bytes | str | None] | None = None,
) -> None:
    """Private child: one grant per phase, cancellation never permits another read."""
    session: DatabaseSession | None = None
    try:
        pipe.send_bytes(b"ready")
        for phase in phases:
            command = pipe.recv()
            if command == "cleanup" and phase != "cleanup" and session is not None:
                pipe.send_bytes(b"cleanup_started")
                with contextlib.suppress(BaseException):
                    session.close()
                pipe.send_bytes(b"ok")
                return
            if command != phase:
                return
            done: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=1)

            def contact(phase: str = phase, done: queue.Queue[tuple[str, Any]] = done) -> None:
                nonlocal session
                try:
                    if phase == "connect":
                        session = factory(config, credentials)
                        value: Any = None
                    elif phase == "identity":
                        assert session is not None
                        if session.identity() != (config.database, config.schema_name):
                            raise SapB1Failure("database_identity_mismatch")
                        value = None
                    elif phase == "schema":
                        assert session is not None
                        actual_schema = session.schema()
                        if schema_validator is not None:
                            schema_validator(actual_schema)
                        elif (
                            actual_schema != SCHEMA
                            or type(actual_schema) is not tuple
                            or any(
                                type(row) is not tuple
                                or any(
                                    type(value) is not type(expected)
                                    for value, expected in zip(row, approved, strict=True)
                                )
                                for row, approved in zip(actual_schema, SCHEMA, strict=True)
                            )
                        ):
                            raise SapB1Failure("database_schema_mismatch")
                        value = None
                    elif read_phase is not None and (
                        phase in ("query", "children") or phase.startswith("children:")
                    ):
                        assert session is not None
                        value = read_phase(phase, session)
                    elif phase == "query":
                        assert session is not None
                        sql, parameters = items_query(config, key)
                        rows = _records(config, session.select(sql, parameters), key)
                        complete = len(rows) < 8
                        after = (
                            FINAL_CURSOR
                            if complete
                            else encode_key_cursor(config, rows[-1]["ItemCode"])
                        )
                        value = encode_extraction(
                            config, rows, cursor, after, complete
                        ).raw_response
                    else:
                        assert session is not None
                        session.close()
                        value = None
                    done.put(("ok", value))
                except BaseException as error:
                    # Never send repr/str/traceback from a vendor exception over IPC.
                    kind = error.kind if type(error) is SapB1Failure else f"database_{phase}_failed"
                    done.put(("error", kind))

            thread = threading.Thread(target=contact, daemon=True)
            thread.start()
            while thread.is_alive():
                if pipe.poll(0.01) and pipe.recv() == "cancel":
                    if session is not None and phase != "cleanup":
                        # Cancel and close are the one teardown phase, supervised too.
                        pipe.send_bytes(b"cleanup_started")
                        with contextlib.suppress(BaseException):
                            session.cancel()
                        with contextlib.suppress(BaseException):
                            session.close()
                    pipe.send_bytes(b"cancelled")
                    return
                thread.join(0.01)
            status, value = done.get_nowait()
            if status == "ok" and type(value) is bytes:
                pipe.send_bytes(b"ok:" + value)
            elif status == "ok" and value == "skip":
                pipe.send_bytes(b"skip")
            else:
                pipe.send_bytes((status + (":" + value if status == "error" else "")).encode())
            if status == "error":
                # Parent must grant teardown after a failed call, never another query.
                if session is not None and phase != "cleanup" and pipe.recv() == "cleanup":
                    pipe.send_bytes(b"cleanup_started")
                    with contextlib.suppress(BaseException):
                        session.close()
                    pipe.send_bytes(b"ok")
                return
    except (EOFError, OSError):
        return
    finally:
        pipe.close()


def read_database_page(
    config: SapB1DatabaseConfigV1,
    cursor: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    bounds: SapB1DatabaseBoundsV1 | None = None,
    *,
    check_authority: Callable[[], None],
    driver_factory: DriverFactory | None = None,
) -> SapB1PageV1:
    """No retries. Five source phases, each <=2s, complete subprocess <=12s.

    Page contact counters count top-level driver operations (connect, identity,
    schema, query and cleanup), not wire packets or internal cursor API methods.
    """
    if type(config) is not SapB1DatabaseConfigV1 or (
        bounds is not None and bounds != config.bounds
    ):
        raise SapB1Failure("database_profile_mismatch")
    # Revalidate even model_construct/model_copy input before credentials or driver work.
    try:
        SapB1DatabaseConfigV1.model_validate(config.model_dump(mode="python"))
    except ValueError:
        raise SapB1Failure("database_profile_mismatch") from None
    key = decode_key_cursor(config, cursor)
    if key is not None:
        database_key_order(config, key)
    if driver_factory is None:
        raise SapB1Failure("database_driver_unavailable")
    check_authority()
    try:
        credentials = resolve_credential(config.credential_ref)
    except Exception:
        raise SapB1Failure("database_credentials_unavailable") from None
    if (
        type(credentials) is not SapB1CredentialsV1
        or type(credentials.company_db) is not str
        or credentials.company_db != config.company_db
        or any(
            type(value) is not str or not 1 <= len(value) <= 4096 or "\x00" in value
            for value in (credentials.user_name, credentials.password)
        )
    ):
        raise SapB1Failure("database_credentials_mismatch")
    return _supervise_database_page(
        config,
        cursor,
        credentials,
        key,
        driver_factory,
        check_authority,
        worker_target=_worker,
        phases=("connect", "identity", "schema", "query", "cleanup"),
        decode=lambda raw: decode_extraction(config, raw, expected_cursor_before=cursor),
    )


def _supervise_database_page(
    config: Any,
    cursor: str,
    credentials: SapB1CredentialsV1,
    key: Any,
    driver_factory: Callable[..., DatabaseSession],
    check_authority: Callable[[], None],
    *,
    worker_target: Callable[..., None],
    phases: tuple[str, ...],
    decode: Callable[[bytes], SapB1PageV1],
    deadline_seconds: float = 12.0,
    connect_timeout_seconds: float = 2.0,
    schema_timeout_seconds: float = 2.0,
    data_phases: tuple[str, ...] = ("query",),
    safe_conditions: frozenset[str] = frozenset(),
) -> SapB1PageV1:
    """One parent supervisor for both versions; native admission/custody stay outside."""
    start = clock.monotonic()
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(
        target=worker_target,
        args=(child, driver_factory, config, credentials, cursor, key),
        daemon=True,
    )
    page: SapB1PageV1 | None = None
    counts = dict.fromkeys(phases, 0)
    phase_timeouts = {"connect": connect_timeout_seconds, "schema": schema_timeout_seconds}
    active = ""
    outstanding = False
    try:
        process.start()
        child.close()
        # Bootstrap/import is not a remote connect. It still consumes the total deadline.
        if (
            not parent.poll(max(0, deadline_seconds - 1.0 - (clock.monotonic() - start)))
            or parent.recv_bytes(16) != b"ready"
        ):
            raise SapB1Failure("database_worker_failed")
        for phase in counts:
            active = phase
            check_authority()
            counts[phase] += 1
            parent.send(phase)
            outstanding = True
            phase_timeout = phase_timeouts.get(phase, 2.0)
            timeout = min(phase_timeout, deadline_seconds - 1.0 - (clock.monotonic() - start))
            if timeout <= 0 or not parent.poll(timeout):
                raise SapB1Failure("database_timeout")
            response = parent.recv_bytes(config.bounds.max_response_bytes + 3)
            outstanding = False
            if (phase == "children" or phase.startswith("children:")) and response == b"skip":
                counts[phase] = 0
            elif phase in data_phases and response.startswith(b"ok:"):
                page = decode(response[3:])
            elif response != b"ok":
                kind = (
                    response[6:].decode()
                    if response.startswith(b"error:")
                    else "database_protocol_failed"
                )
                if kind not in safe_conditions | {
                    "database_identity_mismatch",
                    "database_schema_mismatch",
                    "database_invalid_result",
                    "database_key_order_mismatch",
                    "database_invalid_key",
                    "invalid_extraction",
                    "database_driver_profile_mismatch",
                    "database_query_not_approved",
                    *(f"database_{name}_failed" for name in counts),
                }:
                    kind = "database_protocol_failed"
                raise SapB1Failure(kind)
        assert page is not None
        return replace(
            page,
            physical_contacts=sum(counts.values()),
            login_contacts=1,
            read_contacts=sum(
                value for name, value in counts.items() if name not in ("connect", "cleanup")
            ),
            logout_contacts=1,
        )
    except BaseException as error:
        # An acknowledged page survives teardown failure; native custody persists pause.
        if process.is_alive() and (active != "cleanup" or not counts["cleanup"]):
            with contextlib.suppress(BaseException):
                check_authority()
            with contextlib.suppress(BaseException):
                parent.send("cancel" if outstanding else "cleanup")
                if not counts["cleanup"]:
                    counts["cleanup"] = 1
                until = min(start + deadline_seconds - 1.0, clock.monotonic() + 2.0)
                while clock.monotonic() < until and parent.poll(max(0, until - clock.monotonic())):
                    if parent.recv_bytes(128) in (b"ok", b"cancelled"):
                        break
        # A cleanup permit send can fail before outstanding is set. Its count
        # advances only after the fresh authority check; denial keeps count zero.
        cleanup_transport_lost = type(error) in (
            EOFError,
            OSError,
            BrokenPipeError,
            ConnectionResetError,
            ConnectionAbortedError,
        )
        if (
            page is not None
            and active == "cleanup"
            and counts["cleanup"] == 1
            and (
                cleanup_transport_lost
                or (
                    type(error) is SapB1Failure
                    and error.kind in ("database_cleanup_failed", "database_timeout")
                )
            )
        ):
            return replace(
                page,
                physical_contacts=sum(counts.values()),
                login_contacts=1,
                read_contacts=sum(
                    value for name, value in counts.items() if name not in ("connect", "cleanup")
                ),
                logout_contacts=counts["cleanup"],
                session_cleanup_required=True,
            )
        if type(error) in (EOFError, OSError, ValueError):
            raise SapB1Failure("database_worker_failed") from None
        raise
    finally:
        if process.pid is not None:
            process.join(0.05)
            if process.is_alive():
                process.terminate()
                process.join(0.2)
            if process.is_alive():
                process.kill()
                process.join(0.2)
        parent.close()
        child.close()
