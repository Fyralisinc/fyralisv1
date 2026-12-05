#!/usr/bin/env python3
"""Provider-free qualification of saved model requests; never dispatch fresh inference.

The current replacement for the October29 ad-hoc live helper is intentionally replay-only.
Run the frozen copy for preflight/cold proof. Keep failed copies until their missing proof is
resolved; retirement requires canonical receipts, full tiny-fixture custody and cold success.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from collections import Counter
from contextlib import ExitStack
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from threading import RLock
from time import perf_counter, process_time
from typing import Any, NoReturn
from unittest.mock import patch

import psycopg
from psycopg import sql

from scripts.support.assimilation_fail_fast_control import file_sha, save_new

WORK = Path(__file__).resolve().parents[1]
SQL_PROOF: Counter[str] = Counter()

# Qualification-only observation. Canonical runtime code never imports these counters.
_HOST_WORK: dict[str, Any] | None = None
_WORK_LOCK = RLock()


def _record_work(name: str, amount: int | float = 1) -> None:
    with _WORK_LOCK:
        if _HOST_WORK is not None:
            _HOST_WORK[name] = _HOST_WORK.get(name, 0) + amount


class _MeasuredCursor(psycopg.Cursor[Any]):
    def execute(self, query: Any, params: Any = None, **kwargs: Any) -> Any:
        started = perf_counter()
        try:
            return super().execute(query, params, **kwargs)
        finally:
            _record_work("sql_statements")
            _record_work("sql_seconds", perf_counter() - started)
            rendered = (
                query.as_string(self.connection) if hasattr(query, "as_string") else str(query)
            )
            upper = " ".join(rendered.upper().split())
            if re.match(r"(?:INSERT|UPDATE|DELETE)\b", upper):
                _record_work("write_statements")
            if "UPDATE SEMANTIC_RUNS.LEARNING_CONVERSATIONS SET ISSUED_CONTEXT=" in upper:
                _record_work("context_save_statements")


class _MeasuredConnection(psycopg.Connection[Any]):
    def _exec_command(self, command: Any, result_format: Any = 0) -> Any:
        # Both Connection.commit and transaction-context COMMIT use this inspected
        # psycopg generator. Count successful wire commands, not calls to commit().
        raw = (
            command.decode("ascii", errors="ignore") if isinstance(command, bytes) else str(command)
        )
        kind = raw.strip().split(" ", 1)[0].upper()
        if kind == "COMMIT":
            _record_work("transaction_commit_attempts")
        result = yield from super()._exec_command(command, result_format=result_format)
        if kind == "COMMIT":
            _record_work("transaction_commits")
        elif kind == "ROLLBACK":
            _record_work("transaction_rollbacks")
        return result


def _interval_union(intervals: list[tuple[float, float]]) -> float:
    total = 0.0
    end = 0.0
    for start, stop in sorted(intervals):
        total += max(0.0, stop - max(start, end))
        end = max(end, stop)
    return total


class ReplayCursor(psycopg.Cursor):
    """Permit current authorization and row locks, never data/schema/sequence writes."""

    def execute(self, query: Any, params: Any = None, **kwargs: Any) -> Any:
        rendered = query.as_string(self.connection) if hasattr(query, "as_string") else str(query)
        clean = re.sub(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|--[^\n]*|/\*[\s\S]*?\*/", " ", rendered)
        command = re.match(r"\s*([A-Za-z]+)", clean)
        allowed = command and command[1].upper() in {
            "SELECT",
            "WITH",
            "SHOW",
            "SET",
            "BEGIN",
            "COMMIT",
            "ROLLBACK",
            "SAVEPOINT",
            "RELEASE",
        }
        writes = (
            r"INSERT|UPDATE|DELETE|MERGE|CREATE|ALTER|DROP|TRUNCATE|COPY|CALL|DO|GRANT|"
            r"REVOKE|REFRESH|VACUUM|ANALYZE|REINDEX|COMMENT|CLUSTER"
        )
        if (
            not allowed
            or re.search(r"(?:^|[;()])\s*(?:" + writes + r")\b", clean, re.I)
            or re.search(r"\b(?:nextval|setval|pg_notify)\s*\(", clean, re.I)
        ):
            SQL_PROOF["write_attempts"] += 1
            raise AssertionError("Cold replay attempted a data/schema/sequence write")
        SQL_PROOF["statements"] += 1
        SQL_PROOF["row_lock_queries"] += bool(re.search(r"\bFOR\s+UPDATE\b", clean, re.I))
        return super().execute(query, params, **kwargs)


def load(path: Path) -> Any:
    return json.loads(path.read_text())


def verified(root: Path) -> None:
    for name, digest in load(root / "runtime-manifest.json")["files"].items():
        if file_sha(root / "runtime" / name) != digest:
            raise RuntimeError("Frozen qualification source changed: " + name)


def connect_owned(root: Path, *, cold: bool = False) -> Any:
    metadata = load(root / "database.json")
    if not re.fullmatch(r"fyralis_learning_gate_[a-f0-9]{16}", metadata["database"]):
        raise ValueError("Not an owned qualification database")
    connection = _MeasuredConnection.connect(
        dbname=metadata["database"], cursor_factory=ReplayCursor if cold else _MeasuredCursor
    )
    try:
        actual = connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        if actual != (metadata["oid"],):
            raise RuntimeError("Owned database identity changed")
        connection.commit()
    except BaseException:
        connection.close()
        raise
    return connection


def fingerprints(connect: Any) -> dict[str, Any]:
    with connect() as connection:
        tables = connection.execute(
            "SELECT schemaname,tablename FROM pg_tables WHERE schemaname NOT IN "
            "('pg_catalog','information_schema') ORDER BY 1,2"
        ).fetchall()
        return {
            schema + "." + table: list(
                connection.execute(
                    sql.SQL(
                        "SELECT count(*),md5(COALESCE(string_agg(d,'' ORDER BY d),'')) "
                        "FROM (SELECT md5(to_jsonb(t)::text) d FROM {} t) s"
                    ).format(sql.Identifier(schema, table))
                ).fetchone()
            )
            for schema, table in tables
        }


def preflight(root: Path) -> None:
    verified(root)
    # Preparation dependencies are checked before any fixture/database/native contact.
    from fyralis.semantic_loop.scientific_learning import PostgresScientificLearningLoop
    from tests.support.learning_authored_replay import (
        current_authored_arguments,
        expected_created_capabilities,
    )
    from tests.support.native_mcp import client
    from tests.support.semantic_loop_scientific_learning import _runtime

    assert callable(_runtime) and callable(client) and callable(PostgresScientificLearningLoop)
    assert callable(current_authored_arguments) and callable(expected_created_capabilities)
    for name in (
        "database.json",
        "outcome.json",
        "canonical.json",
        "custody.json",
        "cold-replay.json",
        "native-operation.json",
        "native-operation-failure.json",
        "complete-operation.json",
        "retired.json",
        "result.json",
    ):
        if (root / name).exists():
            raise FileExistsError("Qualification output already exists: " + name)
    save_new(root / "preflight.json", {"passed": True, "model_calls": 0})


def cold_replay(root: Path) -> None:
    cold_started = perf_counter()
    verified(root)
    # Replay imports only runtime contracts/stores, never fixture/evaluation builders.
    from fyralis.foundation import FrozenClock
    from fyralis.semantic_loop import PostgresInvestigationStore, PostgresObjectLocalStateStore
    from fyralis.semantic_loop.learning import PostgresLearningStateWriter
    from fyralis.semantic_loop.scientific_learning import (
        PostgresScientificLearningLoop,
        ScientificLearningFrontierRequest,
        ScientificLearningSeedRequest,
    )

    class NoModel:
        def __getattr__(self, name: str) -> Any:
            raise AssertionError("Cold replay attempted provider access: " + name)

    def connect() -> Any:
        return connect_owned(root, cold=True)

    clock = FrozenClock(datetime(2026, 8, 9, 12, tzinfo=UTC))
    states = PostgresObjectLocalStateStore(connect, clock=clock)
    loop = PostgresScientificLearningLoop(
        connect,
        NoModel(),
        states,
        PostgresLearningStateWriter(connect, states, clock=clock),
        PostgresInvestigationStore(connect, clock=clock),
        clock=clock,
    )
    before = fingerprints(connect)
    sql_before = dict(SQL_PROOF)
    replay_started = perf_counter()
    result = loop.run_pass_with_tools(
        ScientificLearningFrontierRequest.model_validate_json((root / "frontier.json").read_text()),
        ScientificLearningSeedRequest.model_validate_json((root / "seed.json").read_text()),
    )
    native_replay_seconds = perf_counter() - replay_started
    replay_sql = {key: value - sql_before.get(key, 0) for key, value in SQL_PROOF.items()}
    assert result.replayed
    assert result.model_dump(mode="json")["outcomes"] == load(root / "outcome.json")["outcomes"]
    assert fingerprints(connect) == before
    save_new(
        root / "cold-replay.json",
        {
            "passed": True,
            "providers": 0,
            "native_replay_seconds": native_replay_seconds,
            "native_replay_sql": replay_sql,
            "cold_proof_seconds": perf_counter() - cold_started,
            "sql": dict(SQL_PROOF),
            "unchanged_scopes": len(before),
            "outcome": result.model_dump(mode="json"),
        },
    )


def custody(root: Path) -> None:
    if (root / "custody.json").exists():
        return
    with connect_owned(root) as connection:
        tables = connection.execute(
            "SELECT schemaname,tablename FROM pg_tables WHERE schemaname NOT IN "
            "('pg_catalog','information_schema') ORDER BY 1,2"
        ).fetchall()
        rows = {
            s + "." + t: [
                r[0]
                for r in connection.execute(
                    sql.SQL("SELECT to_jsonb(t) FROM {} t").format(sql.Identifier(s, t))
                ).fetchall()
            ]
            for s, t in tables
        }
    save_new(root / "custody.json", rows)


def retire(root: Path) -> None:
    verified(root)
    if not load(root / "canonical.json")["passed"] or not load(root / "cold-replay.json")["passed"]:
        raise RuntimeError("Publication and cold replay must pass before retirement")
    custody_hash = file_sha(root / "custody.json")
    metadata = load(root / "database.json")
    # Revalidate ownership even when no application connection remains.
    if not re.fullmatch(r"fyralis_learning_gate_[a-f0-9]{16}", metadata["database"]):
        raise ValueError("Not an owned qualification database")
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        observed = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (metadata["database"],)
        ).fetchone()
        if observed != (metadata["oid"],):
            _retirement_blocked(
                root,
                metadata,
                "database_identity_changed",
                observed_oid=None if observed is None else observed[0],
            )
        columns = (
            "pid",
            "backend_type",
            "application_name",
            "state",
            "wait_event_type",
            "wait_event",
            "backend_start",
            "xact_start",
            "query_start",
            "database_now",
        )
        clients = [
            dict(zip(columns, row, strict=True))
            for row in admin.execute(
                "SELECT pid,backend_type,application_name,state,wait_event_type,wait_event,"
                "backend_start,xact_start,query_start,clock_timestamp() "
                "FROM pg_stat_activity WHERE datid=%s ORDER BY pid",
                (metadata["oid"],),
            ).fetchall()
        ]
        if clients:
            _retirement_blocked(root, metadata, "database_has_backends", backends=clients)
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(metadata["database"])))
        assert (
            admin.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (metadata["database"],)
            ).fetchone()
            is None
        )
    save_new(root / "retired.json", {**metadata, "absent": True, "custody_sha256": custody_hash})


def _retirement_blocked(
    root: Path, metadata: dict[str, Any], reason: str, **facts: Any
) -> NoReturn:
    """Keep each rejected attempt immutable; never disconnect a client to finish a proof."""
    path = root / ("retirement-blocked-" + uuid.uuid4().hex + ".json")
    save_new(
        path,
        {
            "reason": reason,
            "database": metadata["database"],
            "expected_oid": metadata["oid"],
            "observed_at_utc": datetime.now(UTC).isoformat(),
            **facts,
        },
    )
    raise AssertionError("Qualification retirement blocked; diagnostics=" + str(path))


def frozen_command(root: Path, action: str) -> list[str]:
    return [
        sys.executable,
        str(root / "runtime/scripts/qualify_learning_saved_flow.py"),
        action,
        "--root",
        str(root),
    ]


def run(root: Path, case: str) -> None:
    qualification_started = perf_counter()
    root.mkdir(parents=True, exist_ok=False)
    files = {}
    for directory in ("src", "scripts", "tests", "migrations", "fyralis_evaluation"):
        for source in sorted((WORK / directory).rglob("*")):
            if (
                source.is_file()
                and "__pycache__" not in source.parts
                and source.suffix not in {".pyc", ".pyo"}
            ):
                relative = source.relative_to(WORK)
                target = root / "runtime" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                files[str(relative)] = file_sha(target)
    save_new(root / "runtime-manifest.json", {"files": files})
    environment = {
        **os.environ,
        "PYTHONPATH": str(root / "runtime/src") + ":" + str(root / "runtime"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    subprocess.run(frozen_command(root, "preflight"), env=environment, check=True, timeout=30)
    freeze_and_preflight_seconds = perf_counter() - qualification_started
    database_started = perf_counter()
    database = "fyralis_learning_gate_" + uuid.uuid4().hex[:16]
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (database,)).fetchone()[
            0
        ]
    save_new(
        root / "database.json",
        {"database": database, "oid": oid, "source": "new tiny synthetic fixture"},
    )
    database_creation_seconds = perf_counter() - database_started
    try:
        execute_started = perf_counter()
        subprocess.run(
            [*frozen_command(root, "execute"), "--case", case],
            env=environment,
            check=True,
            timeout=120,
        )
        execute_process_seconds = perf_counter() - execute_started
        custody(root)
        cold_started = perf_counter()
        subprocess.run(frozen_command(root, "cold"), env=environment, check=True, timeout=60)
        cold_process_seconds = perf_counter() - cold_started
        retire(root)
        native = load(root / "native-operation.json")
        cold = load(root / "cold-replay.json")
        save_new(
            root / "complete-operation.json",
            {
                **native,
                "cold_replay_seconds": cold["native_replay_seconds"],
                "cold_proof_seconds": cold["cold_proof_seconds"],
                "cold_process_wall_seconds": cold_process_seconds,
                "cold_replay": {
                    "passed": cold["passed"],
                    "providers": cold["providers"],
                    "sql": cold["sql"],
                    "native_sql": cold["native_replay_sql"],
                },
                "retired": load(root / "retired.json")["absent"],
                "qualification_wall_seconds": perf_counter() - qualification_started,
                "setup": {
                    **native["setup"],
                    "freeze_and_preflight_seconds": freeze_and_preflight_seconds,
                    "database_creation_seconds": database_creation_seconds,
                    "execute_process_seconds": execute_process_seconds,
                },
            },
        )
        save_new(
            root / "result.json",
            {
                "passed": True,
                "model_calls": 0,
                "company_calls": 0,
                "case": case,
                "qualification_kind": "functional_saved_model_replay",
                "performance_qualified": False,
                "proof": "saved requests reconstructed; not original deleted DB",
            },
        )
    except BaseException as error:
        custody(root)
        save_new(
            root / "failure.json",
            {
                "type": type(error).__name__,
                "message": str(error),
                "database_retained_for_missing_proof": True,
            },
        )
        raise


def execute(root: Path, case: str) -> None:
    global _HOST_WORK
    verified(root)
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock, TenantId
    from fyralis.objects import ObjectRegistry
    from fyralis.providers import CodexCliConfig
    from fyralis.providers import codex_search_mcp as mcp_module
    from scripts.migrate import apply_migrations
    from tests.support.learning_authored_replay import (
        SavedMcpLearningProvider,
        current_authored_arguments,
        expected_created_capabilities,
    )
    from tests.support.native_mcp import client
    from tests.support.semantic_loop_scientific_learning import _runtime

    trace = load(WORK / "tests/fixtures/learning_contract" / (case + ".json"))
    seen = []
    driver_completed = False
    spans: list[dict[str, Any]] = []

    def span(
        name: str, kind: str, started: float, *, ended: float | None = None, **facts: Any
    ) -> None:
        stopped = perf_counter() if ended is None else ended
        with _WORK_LOCK:
            spans.append({"name": name, "kind": kind, "start": started, "end": stopped, **facts})

    original_http = mcp_module._BearerAuthApp.__call__

    async def measured_http(self: Any, scope: Any, receive: Any, send: Any) -> Any:
        if scope.get("type") != "http" or scope.get("method") != "POST":
            return await original_http(self, scope, receive, send)
        started = perf_counter()
        body: list[bytes] = []
        wire_end: list[float] = []
        description: dict[str, Any] = {}

        async def received() -> Any:
            message = await receive()
            if message.get("type") == "http.request":
                body.append(message.get("body", b""))
                if not message.get("more_body", False):
                    request = json.loads(b"".join(body))
                    description.update(
                        method=request.get("method"), tool=request.get("params", {}).get("name")
                    )
            return message

        async def sent(message: Any) -> None:
            await send(message)
            if message.get("type") == "http.response.body" and not message.get("more_body", False):
                wire_end.append(perf_counter())

        try:
            return await original_http(self, scope, received, sent)
        finally:
            span(
                description.get("tool") or description.get("method") or "mcp_post",
                "tool_post" if description.get("method") == "tools/call" else "mcp_post",
                started,
                ended=wire_end[-1] if wire_end else None,
                wire_response_complete=bool(wire_end),
                **description,
            )

    original_intercept = mcp_module._StrictSearchArguments.intercept_tool_call

    async def measured_intercept(self: Any, params: Any, ctx: Any, call_next: Any) -> Any:
        started = perf_counter()
        try:
            return await original_intercept(self, params, ctx, call_next)
        finally:
            span(params.name, "native_tool", started, tool=params.name)

    def measured_native(name: str, original: Any) -> Any:
        @wraps(original)
        def invoke(*args: Any, **kwargs: Any) -> Any:
            started = perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                span(name, "native_stage", started)

        return invoke

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No model or company call is authorized")

    def runner(
        command: Any, prompt: Any, workspace: Any, timeout: Any, environment: Any, abort: Any
    ) -> Any:
        nonlocal driver_completed
        provider_started = perf_counter()

        async def invoke() -> None:
            async with client(command, environment) as sdk:
                for row in trace["steps"]:
                    payload = current_authored_arguments(row["tool"], row["arguments"])
                    if row["inject_nested_fault"]:
                        payload["publication"]["changes"][0]["definition"]["steps"][0] = (
                            "CONTROLLED NESTED FIELD FAULT"
                        )
                    started = perf_counter()
                    try:
                        reply = await sdk.call_tool(row["tool"], payload)
                    finally:
                        span(row["tool"], "tool_round_trip", started, tool=row["tool"])
                    seen.append({"tool": row["tool"], "reply": reply.structured_content})
                    assert not reply.is_error, reply
                    assert reply.structured_content.get("status") == row["original_status"], reply
                    if row["inject_nested_fault"]:
                        assert reply.structured_content["issues"] == [
                            {
                                "path": "/publication/changes/0/definition/steps/0",
                                "code": "type",
                                "expected": "object",
                            }
                        ]

        try:
            asyncio.run(invoke())
            abort()
            Path(command[command.index("--output-last-message") + 1]).write_text(
                '{"status":"completed"}'
            )
            driver_completed = True
            return subprocess.CompletedProcess(command, 0, "", "")
        finally:
            span("scripted_provider", "scripted_provider", provider_started)

    def connect() -> Any:
        connection = connect_owned(root)
        # Fault-control fixtures can supply a standard connection factory. Native
        # SQL remains counted; successful wire COMMIT counting needs our subclass.
        connection.cursor_factory = _MeasuredCursor
        return connection

    migrations_started = perf_counter()
    with connect() as connection:
        apply_migrations(connection)
    migration_seconds = perf_counter() - migrations_started
    fixture_started = perf_counter()
    instant = datetime(2026, 8, 9, 12, tzinfo=UTC)
    clock = FrozenClock(instant)
    ledger = EvidenceLedger(connect, clock=clock)
    registry = ObjectRegistry(connect, ledger, clock=clock)
    provider = SavedMcpLearningProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), runner=forbidden, tool_runner=runner
    )
    loop, frontier, seed = _runtime(
        connect, instant, ledger, registry, TenantId("tenant-a"), provider, fallback_owner=True
    )
    save_new(root / "frontier.json", frontier.model_dump(mode="json"))
    save_new(root / "seed.json", seed.model_dump(mode="json"))

    def acquired_inputs() -> Any:
        with connect() as connection:
            return {
                "evidence": connection.execute(
                    "SELECT to_jsonb(t) FROM evidence.items t ORDER BY evidence_sequence"
                ).fetchall(),
                "observed_state": connection.execute(
                    "SELECT to_jsonb(t) FROM semantic_runs.object_local_state_entry_versions t "
                    "WHERE formation_mode='observed' ORDER BY entry_version_id"
                ).fetchall(),
            }

    inputs = acquired_inputs()
    fixture_seconds = perf_counter() - fixture_started
    work: dict[str, Any] = {"sql_statements": 0, "sql_seconds": 0.0, "transaction_commits": 0}
    canonical_readback: dict[str, Any] = {}

    def measurement(status: str, stopped: float) -> dict[str, Any]:
        values = [
            {
                **{k: v for k, v in item.items() if k not in {"start", "end"}},
                "start_seconds": item["start"] - operation_started,
                "end_seconds": item["end"] - operation_started,
                "duration_seconds": item["end"] - item["start"],
            }
            for item in spans
        ]
        post_seconds = _interval_union(
            [
                (item["start"], item["end"])
                for item in spans
                if item["kind"] in {"tool_post", "mcp_post"}
            ]
        )
        total = stopped - operation_started
        return {
            "format_version": 1,
            "qualification_kind": "synthetic_complete_native_learning_operation",
            "performance_qualified": False,
            "scope": "synthetic_saved_model_native_pass",
            "case": case,
            "status": status,
            "model_calls": 0,
            "company_calls": 0,
            "operation": "PostgresScientificLearningLoop.run_pass_with_tools",
            "start_boundary": "Immediately before native run_pass_with_tools dispatch",
            "end_boundary": "Successful canonical native return and exact durable pass readback",
            "total_host_seconds": total,
            "host_cpu_seconds": cpu_stopped - cpu_started,
            "spans": values,
            "work": dict(work),
            "canonical_readback": canonical_readback,
            "timing": {
                "mcp_post_union_seconds": post_seconds,
                "outside_mcp_post_seconds": max(0.0, total - post_seconds),
                "nested_spans_are_additive": False,
            },
            "setup": {
                "migrations_seconds": migration_seconds,
                "fixture_setup_seconds": fixture_seconds,
            },
            "runtime_manifest_sha256": file_sha(root / "runtime-manifest.json"),
            "saved_fixture_sha256": file_sha(
                WORK / "tests/fixtures/learning_contract" / (case + ".json")
            ),
            "scope_limits": "All timed wall is host in this scripted-provider tiny fixture. "
            "Includes native admission, preparation, every actual tool POST to "
            "final wire response, committed publication, effect/save, teardown, "
            "final pass ACK and exact readback. Migrations/fixture preparation, "
            "custody and independent cold replay are outside this hot operation. "
            "This cannot qualify retained Alpen scale or live-model latency.",
        }

    with ExitStack() as instrumentation:
        instrumentation.enter_context(
            patch.object(mcp_module._BearerAuthApp, "__call__", measured_http)
        )
        instrumentation.enter_context(
            patch.object(
                mcp_module._StrictSearchArguments,
                "intercept_tool_call",
                measured_intercept,
            )
        )
        for owner, attribute, name in (
            (loop.capabilities, "publish", "capability_publication"),
            (loop, "_acknowledge_batched_hypothesis_outputs", "effect_acknowledgement"),
            (loop, "_apply_final_output", "effect_publication"),
            (loop, "_complete_seed", "seed_completion"),
            (loop, "_finish_native_pass", "pass_finalization"),
        ):
            instrumentation.enter_context(
                patch.object(
                    owner,
                    attribute,
                    measured_native(name, getattr(owner, attribute)),
                )
            )
        operation_started = perf_counter()
        cpu_started = process_time()
        _HOST_WORK = work
        try:
            try:
                started = perf_counter()
                try:
                    result = loop.run_pass_with_tools(frontier, seed)
                finally:
                    span("native_pass", "operation", started)
            except BaseException as error:
                if not driver_completed:
                    raise AssertionError(
                        "Harness driver failed despite acknowledged recovery"
                    ) from error
                raise
            assert driver_completed, (
                "Harness driver failed despite acknowledged publication recovery"
            )
            started = perf_counter()
            with connect() as connection:
                durable = connection.execute(
                    "SELECT status,terminal_outcome FROM semantic_runs.learning_passes "
                    "WHERE tenant_id=%s AND learning_run_id=%s",
                    (str(frontier.tenant_id), str(frontier.learning_run_id)),
                ).fetchone()
            assert durable is not None and durable[0] == "completed"
            assert durable[1] == result.model_dump(mode="json")
            canonical_readback.update(
                status=durable[0],
                exact=True,
                result_sha256=hashlib.sha256(
                    json.dumps(
                        durable[1],
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest(),
            )
            span("durable_pass_readback", "readback", started)
            stopped = perf_counter()
            cpu_stopped = process_time()
        except BaseException as error:
            stopped = perf_counter()
            cpu_stopped = process_time()
            failed = {**measurement("failed", stopped), "failure": type(error).__name__}
            try:
                save_new(root / "native-operation-failure.json", failed)
            except BaseException as receipt_error:
                error.add_note("Host timing receipt failed: " + type(receipt_error).__name__)
            raise
        finally:
            _HOST_WORK = None
    operation_measurement = measurement("completed", stopped)
    save_new(root / "native.json", seen)
    assert len(seen) == len(trace["steps"]) and result.status == "completed"
    assert result.outcomes[0].disposition == trace["scientific_disposition"]
    assert acquired_inputs() == inputs, "Existing acquired knowledge changed"
    effect = next(
        r["arguments"]["result"] for r in trace["steps"] if r["tool"] == "submit_learning_result"
    )
    with connect() as connection:
        records = [
            r[0]
            for r in connection.execute(
                "SELECT record FROM semantic_runs.capability_versions "
                "ORDER BY capability_id,version"
            ).fetchall()
        ]
        (publication_id,) = connection.execute(
            "SELECT publication_id FROM semantic_runs.capability_publications"
        ).fetchone()
        if trace["scientific_disposition"] == "learned_belief":
            statements = connection.execute(
                "SELECT statement FROM semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized'"
            ).fetchall()
            assert statements == [(effect["proposal"]["text"],)]
        else:
            statements = connection.execute(
                "SELECT resolution_need FROM semantic_runs.investigations"
            ).fetchall()
            assert statements == [(effect["next_needed"],)]
    assert records == expected_created_capabilities(trace, publication_id)
    save_new(root / "outcome.json", result.model_dump(mode="json"))
    save_new(
        root / "canonical.json",
        {
            "passed": True,
            "records": records,
            "model_calls": 0,
            "scientific_content": statements,
            "acquired_knowledge_preserved": True,
        },
    )
    save_new(root / "native-operation.json", operation_measurement)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "preflight", "execute", "cold", "retire"))
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--case", choices=("normal", "nested"), default="normal")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.action == "run":
        run(root, args.case)
    elif args.action == "preflight":
        preflight(root)
    elif args.action == "execute":
        execute(root, args.case)
    elif args.action == "cold":
        cold_replay(root)
    else:
        retire(root)


if __name__ == "__main__":
    main()
