#!/usr/bin/env python3
"""Run one exact incremental Learning checkpoint through provider-free or live execution."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import traceback
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg import Connection, sql

from fyralis.app.companyyear_bundle import (
    dump_postgres_database,
    file_digest,
    write_atomic_json,
    write_immutable_json,
)
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    LearningModelOutput,
    LearningModelRequest,
    LearningRunRequest,
    PostgresLearningLoop,
    PostgresLearningStateWriter,
    PostgresObjectLocalStateStore,
    render_learning_prompt,
)
from scripts import run_shadow_learning_connected_live_canary as connected_canary

ROOT = Path(__file__).resolve().parents[1]
KIND = "learning-runtime-live-v1"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v68.json"
LIVE_RECEIPT = ARTIFACT_ROOT / "live-receipt-v2.json"
CONNECTED_PREFLIGHT = connected_canary.PREFLIGHT
LEARNING_RUN_ID = RunId("learning-runtime-e2e-v1")
PHYSICAL_CALL_LIMIT = 1
ConnectionFactory = Callable[[], Connection[Any]]


class _ReferenceLearningModel:
    def __init__(self) -> None:
        self.requests: list[LearningModelRequest] = []

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        self.requests.append(request)
        basis = request.trajectories[:2]
        counterexample = request.trajectories[2]
        return LearningModelOutput(
            decision="transition",
            operation="add",
            dimension="manual review wait pattern",
            statement=(
                "Across the reviewed launches, manual security-review paths are associated with "
                "multi-day pre-release waits; the reviewed automated-path counterexample had no "
                "queue wait, so this does not establish causation."
            ),
            owner_object_id=request.eligible_owner_ids_nearest_first[0],
            basis_trajectory_ids=tuple(sorted(item.trajectory_id for item in basis)),
            basis_entry_version_ids=tuple(
                sorted(entry.entry_version_id for item in basis for entry in item.entries)
            ),
            counterexample_trajectory_ids=(counterexample.trajectory_id,),
            reason="Two independent launch trajectories support a qualified contrast.",
        )


class _CappedRecordingLearningModel:
    def __init__(self, delegate: CodexCliProvider, call_log: Path) -> None:
        self._delegate = delegate
        self._call_log = call_log
        self.requests: list[LearningModelRequest] = []
        self.responses: list[LearningModelOutput] = []

    def learn(self, request: LearningModelRequest) -> LearningModelOutput:
        if self.requests:
            raise RuntimeError("Learning runtime canary exceeded its one-call cap")
        self.requests.append(request)
        record: dict[str, object] = {
            "ordinal": 1,
            "request_digest": _digest(request.model_dump(mode="json")),
            "prompt": render_learning_prompt(request),
        }
        try:
            response = self._delegate.learn(request)
        except Exception as error:
            record.update(
                succeeded=False,
                error_type=type(error).__name__,
                error=str(error),
            )
            _append_jsonl(self._call_log, record)
            raise
        self.responses.append(response)
        record.update(succeeded=True, response=response.model_dump(mode="json"))
        _append_jsonl(self._call_log, record)
        return response


def main(argv: tuple[str, ...] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--provider-free", action="store_true")
    mode.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--preflight", type=Path, default=PREFLIGHT)
    parser.add_argument("--run-root", type=Path, default=RUN_ROOT)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh"),
        default="medium",
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    args = parser.parse_args(argv)

    live = bool(args.authorize_live)
    runtime = _runtime_manifest()
    base = connected_canary._validate_preflight(
        CONNECTED_PREFLIGHT, connected_canary._runtime_digest()
    )
    preflight: dict[str, object] | None = None
    if live:
        if runtime["git_dirty"]:
            raise RuntimeError("live Learning runtime canary requires committed, clean bytes")
        preflight = _validate_preflight(args.preflight, str(runtime["runtime_digest"]))

    run_id = (
        ("live" if live else "provider-free") + "-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir = args.run_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    receipt_path = args.receipt or (LIVE_RECEIPT if live else args.preflight)
    call_log = run_dir / "model-calls.jsonl"
    started_at = datetime.now(UTC)
    database: str | None = None
    model: _ReferenceLearningModel | _CappedRecordingLearningModel | None = None
    try:
        base_database = _base_database(base)
        database = _clone_database(base_database)
        database_url = f"postgresql:///{database}"
        connect = _connect_factory(database_url)
        viewer = PrincipalContext(
            tenant_id=TenantId(connected_canary.KIND),
            principal_id=PrincipalId("shadow-learning-connected-reviewer"),
            compartments=frozenset(),
            policy_version=1,
        )
        store = PostgresObjectLocalStateStore(
            connect, clock=FrozenClock(connected_canary.FROZEN_AT)
        )
        if live:
            model = _CappedRecordingLearningModel(
                CodexCliProvider(
                    CodexCliConfig(
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        timeout_seconds=args.timeout_seconds,
                    )
                ),
                call_log,
            )
        else:
            model = _ReferenceLearningModel()
        loop = PostgresLearningLoop(
            connect,
            model,
            PostgresLearningStateWriter(
                connect, store, clock=FrozenClock(connected_canary.FROZEN_AT)
            ),
            clock=FrozenClock(connected_canary.FROZEN_AT),
        )
        request = LearningRunRequest(
            tenant_id=TenantId(connected_canary.KIND),
            learning_run_id=LEARNING_RUN_ID,
            learning_scope="company",
            principal=viewer,
        )
        outcome = loop.run(request)
        replay = loop.run(request)
        if len(model.requests) != PHYSICAL_CALL_LIMIT:
            raise RuntimeError("Learning runtime canary did not use exactly one model call")
        model_request = model.requests[0]
        request_digest = _digest(model_request.model_dump(mode="json"))
        if live and preflight is not None and preflight["model_request_digest"] != request_digest:
            raise RuntimeError("live Learning model input changed after provider-free preflight")
        metrics = _database_metrics(connect)
        failures = []
        if outcome.disposition != "written":
            failures.append("one_admitted_synthesized_write")
        if outcome.provider_calls != 1:
            failures.append("exactly_one_provider_call")
        if not replay.replayed or len(model.requests) != 1:
            failures.append("completed_replay_without_provider")
        if metrics["synthesized_entry_versions"] != 1:
            failures.append("exactly_one_synthesized_entry_version")
        if metrics["checkpoint_matches_batch"] is not True:
            failures.append("checkpoint_advanced_atomically")

        database_dump = dump_postgres_database(database_url, run_dir / "database.dump")
        receipt = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": not failures,
            "failed_invariants": failures,
            "runtime": runtime,
            "model": None if not live else args.model,
            "reasoning_effort": None if not live else args.reasoning_effort,
            "physical_call_cap": 0 if not live else PHYSICAL_CALL_LIMIT,
            "physical_model_calls": 0 if not live else len(model.requests),
            "model_request_digest": request_digest,
            "model_request": model_request.model_dump(mode="json"),
            "model_response": (
                model.responses[0].model_dump(mode="json")
                if isinstance(model, _CappedRecordingLearningModel) and model.responses
                else None
            ),
            "outcome": outcome.model_dump(mode="json"),
            "replay": replay.model_dump(mode="json"),
            "database_metrics": metrics,
            "database": {"name": database, "retained": True},
            "artifacts": {
                "model_calls": _optional_artifact(call_log),
                "database_dump": database_dump.model_dump(mode="json"),
            },
            "proof_boundary": {
                "proved": [
                    "exact incremental checkpoint membership is frozen before the model call",
                    "one bounded connected cohort can produce one admitted synthesized State entry",
                    "completed replay makes no second model call or State write",
                ],
                "not_proved": [
                    "automatic analogous-Object discovery",
                    "background scheduling",
                    "large-corpus live quality",
                    "production deployment or operation",
                ],
            },
            "started_at": started_at,
            "finished_at": datetime.now(UTC),
        }
        receipt_digest = _digest(receipt)
        write_atomic_json(run_dir / "receipt.json", {**receipt, "receipt_digest": receipt_digest})
        target = receipt_path if not failures else run_dir / "failed-receipt.json"
        write_immutable_json(target, receipt, receipt_digest)
        print(
            json.dumps(
                {
                    "passed": not failures,
                    "failed_invariants": failures,
                    "physical_model_calls": 0 if not live else len(model.requests),
                    "receipt": str(target.resolve()),
                    "receipt_digest": receipt_digest,
                    "run_dir": str(run_dir.resolve()),
                    "database": database,
                },
                indent=2,
            )
        )
        return 0 if not failures else 1
    except Exception as error:
        failure = {
            "schema_version": 1,
            "kind": KIND,
            "provider_free": not live,
            "passed": False,
            "failed_invariants": ["runner_exception"],
            "runtime": runtime,
            "physical_call_cap": 0 if not live else PHYSICAL_CALL_LIMIT,
            "physical_model_calls": (
                0 if not isinstance(model, _CappedRecordingLearningModel) else len(model.requests)
            ),
            "error_type": type(error).__name__,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "database": {"name": database, "retained": database is not None},
            "started_at": started_at,
            "failed_at": datetime.now(UTC),
        }
        write_atomic_json(run_dir / "failed-receipt.json", failure)
        print(json.dumps(failure, indent=2, default=str))
        return 1


def _connect_factory(database_url: str) -> ConnectionFactory:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _base_database(preflight: dict[str, object]) -> str:
    database = preflight.get("database")
    name = database.get("name") if isinstance(database, dict) else None
    if not isinstance(name, str):
        raise RuntimeError("connected Learning preflight database is unavailable")
    return name


def _clone_database(base_database: str) -> str:
    database = f"fyralis_learning_runtime_{uuid.uuid4().hex[:12]}"
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(database), sql.Identifier(base_database)
            )
        )
    return database


def _database_metrics(connect: ConnectionFactory) -> dict[str, object]:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM semantic_runs.object_local_state_entry_versions
                 WHERE formation_mode = 'synthesized'),
                batch.status,
                batch.through_learning_sequence,
                checkpoint.last_processed_learning_sequence
            FROM semantic_runs.learning_batches AS batch
            JOIN semantic_runs.learning_checkpoints AS checkpoint
              ON checkpoint.tenant_id = batch.tenant_id
             AND checkpoint.learning_scope = batch.learning_scope
             AND checkpoint.access_scope_digest = batch.access_scope_digest
            WHERE batch.learning_run_id = %s
            """,
            (str(LEARNING_RUN_ID),),
        ).fetchone()
    if row is None:
        raise RuntimeError("Learning runtime canary journal is missing")
    return {
        "synthesized_entry_versions": int(row[0]),
        "batch_status": row[1],
        "through_learning_sequence": int(row[2]),
        "checkpoint_sequence": int(row[3]),
        "checkpoint_matches_batch": int(row[2]) == int(row[3]),
    }


def _runtime_digest() -> str:
    digest = hashlib.sha256()
    files = [
        path
        for root in (ROOT / "src" / "fyralis", ROOT / "migrations")
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".json", ".py", ".sql"}
    ]
    files.extend(
        (
            Path(__file__).resolve(),
            Path(connected_canary.__file__).resolve(),
        )
    )
    for path in sorted(files):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _runtime_manifest() -> dict[str, object]:
    commit = subprocess.run(
        ("git", "rev-parse", "HEAD"), cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    dirty = subprocess.run(
        ("git", "status", "--porcelain"),
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return {
        "runtime_digest": _runtime_digest(),
        "git_commit": commit,
        "git_dirty": bool(dirty),
        "git_dirty_paths": dirty,
        "python_version": platform.python_version(),
    }


def _validate_preflight(path: Path, runtime_digest: str) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError("Learning runtime preflight must be a JSON object")
    checks = (
        value.get("provider_free") is True,
        value.get("passed") is True,
        value.get("physical_model_calls") == 0,
        value.get("runtime", {}).get("runtime_digest") == runtime_digest,
        isinstance(value.get("model_request_digest"), str),
    )
    if not all(checks):
        raise RuntimeError("live Learning runtime canary requires a matching passing preflight")
    return cast(dict[str, object], value)


def _optional_artifact(path: Path) -> dict[str, object] | None:
    if not path.exists():
        return None
    return {"path": str(path.resolve()), "sha256": file_digest(path), "bytes": path.stat().st_size}


def _append_jsonl(path: Path, value: dict[str, object]) -> None:
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str) + "\n")


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
    ).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
